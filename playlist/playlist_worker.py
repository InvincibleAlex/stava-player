import os
import time
from contextlib import closing

from PyQt6.QtCore import QThread, pyqtSignal

from .playlist_scanner import PlaylistScanner


class LibraryScannerThread(QThread):
    progress_update = pyqtSignal(str)
    progress_percent = pyqtSignal(int)

    METADATA = """
        INSERT INTO songs (path, title, artist, album, duration) VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(path) DO UPDATE SET title=excluded.title, artist=excluded.artist,
            album=excluded.album, duration=excluded.duration
        WHERE songs.title IS NOT excluded.title OR songs.artist IS NOT excluded.artist
            OR songs.album IS NOT excluded.album OR songs.duration IS NOT excluded.duration
    """
    ARTWORK = "UPDATE songs SET art_path=?, art_small_path=? WHERE path=?"
    WAVEFORM = "UPDATE songs SET waveform=? WHERE path=?"

    def __init__(self, logic, audio_engine=None, scan_root=None, refresh=False):
        super().__init__()
        self.db = logic.db
        self.cache_dir = logic.cache_dir
        self.small_dir = logic.cache_small_dir
        self.audio_engine = audio_engine
        self.scan_root = scan_root or logic.library_root
        self.refresh = refresh
        self.files = []
        self.error = None
        self.completed = False
        self._fallback = {}
        self._last_source = None
        self._last_art = None

    def stop(self):
        self.requestInterruption()

    @staticmethod
    def _walk_error(error):
        # Nu eliminăm intrări dintr-un folder pe care nu l-am putut citi.
        raise error

    def run(self):
        try:
            self.progress_update.emit("Finding files...")
            self.files = PlaylistScanner.get_all_songs_recursive(
                self.scan_root, cancelled=self.isInterruptionRequested, onerror=self._walk_error
            )
            if self.isInterruptionRequested():
                return
            with closing(self.db.open_connection()) as conn:
                self._stage(conn, 1, "Metadata", self.METADATA, self._metadata, 200)
                self._stage(conn, 2, "Artwork", self.ARTWORK, self._artwork, 100)
                if self.audio_engine:
                    self._stage(conn, 3, "Waveforms", self.WAVEFORM, self._waveform, 16)
                if self.isInterruptionRequested():
                    return
                self._finish_scan(conn)
            if self.isInterruptionRequested():
                return
            self.completed = True
            self.progress_percent.emit(100)
        except Exception as exc:
            self.error = str(exc)
        finally:
            self._fallback.clear()

    def _stage(self, conn, step, name, sql, prepare, limit):
        if self.isInterruptionRequested():
            return
        total = len(self.files)
        batch = []
        last_report = last_write = 0.0
        for index, path in enumerate(self.files):
            if self.isInterruptionRequested():
                return
            now = time.monotonic()
            if now - last_report >= 0.1:
                self.progress_update.emit(f"Step {step}/3: {name} ({index}/{total})")
                self.progress_percent.emit(((step - 1) * total + index) * 100 // (3 * total))
                last_report = now
            row = prepare(path)
            if self.isInterruptionRequested():
                return
            if row is not None:
                batch.append(row)
            # Decodarea, citirea tagurilor și scrierea imaginilor se fac
            # întotdeauna în afara tranzacției SQLite.
            if batch and (len(batch) >= limit or now - last_write >= 0.25 or index + 1 == total):
                with conn:
                    conn.executemany(sql, batch)
                batch.clear()
                last_write = now

    def _metadata(self, path):
        title, artist, album, duration, _ = PlaylistScanner.get_track_metadata(path)
        return path, title, artist, album, duration

    def _artwork(self, path):
        source = PlaylistScanner.resolve_audio_path(path)
        if source != self._last_source:
            self._last_art = PlaylistScanner.cache_artwork(
                source, self.cache_dir, self.small_dir, fallback_cache=self._fallback,
                refresh=self.refresh, cancelled=self.isInterruptionRequested
            )
            self._last_source = source
        large, small = self._last_art
        return large or "", small or "", path

    def _waveform(self, path):
        if PlaylistScanner.is_cue_virtual_path(path):
            return None
        data = self.audio_engine.get_waveform_bytes(path, cancelled=self.isInterruptionRequested)
        return (data, path) if data else None

    def _finish_scan(self, conn):
        if self.refresh:
            # Tabelul temporar aparține exclusiv conexiunii de scanare.
            with conn:
                conn.execute("CREATE TEMP TABLE found(path TEXT PRIMARY KEY) WITHOUT ROWID")
                conn.executemany("INSERT OR IGNORE INTO found VALUES (?)", ((p,) for p in self.files))
        if self.isInterruptionRequested():
            return
        with conn:
            if self.refresh:
                prefix = os.path.join(self.scan_root, "")
                pattern = prefix.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
                conn.execute("""
                    DELETE FROM songs WHERE path LIKE ? ESCAPE '!'
                    AND path NOT IN (SELECT path FROM found)
                """, (pattern,))
            # Cache-ul agregat include și părinții folderului actualizat.
            conn.execute("DELETE FROM folders")
