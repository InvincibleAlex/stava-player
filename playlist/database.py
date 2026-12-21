import sqlite3
import os

class DatabaseManager:
    def __init__(self, cache_dir, db_name="stava_library.db"):
        self.db_path = os.path.join(cache_dir, db_name)
        self.conn = self.open_connection()
        self.create_tables()

    def open_connection(self):
        # Fiecare fir deschide și închide propria conexiune.
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA cache_size=-8000")
        conn.execute("PRAGMA temp_store=MEMORY")
        return conn

    def create_tables(self):
        """ Crearea tabelelor pentru Foldere și Piese """
        
        # 1. Tabel FOLDERS
        # Folosim 'path' ca cheie primară pentru că este unic
        query_folders = """
        CREATE TABLE IF NOT EXISTS folders (
            path TEXT PRIMARY KEY,
            song_count INTEGER,
            total_duration REAL
        )
        """
        self.execute(query_folders)

        # 2. Tabel SONGS
        # Stocăm metadatele și calea către artwork-ul cache-uit (art_path)
        query_songs = """
        CREATE TABLE IF NOT EXISTS songs (
            path TEXT PRIMARY KEY,
            title TEXT,
            artist TEXT,
            album TEXT,
            duration REAL,
            play_count INTEGER DEFAULT 0,
            skip_count INTEGER DEFAULT 0,
            listened_seconds REAL DEFAULT 0,
            last_played REAL DEFAULT 0,
            art_path TEXT,
            art_small_path TEXT,
            lyrics TEXT,
            waveform BLOB
        )
        """
        self.execute(query_songs)

        # 3. Tabel QUEUE_STATE
        # Coada de redare (queue / shuffled_queue), salvata aici in loc de QSettings,
        # unde toata lista era salvata ca un singur string uriaș la fiecare pornire.
        query_queue = """
        CREATE TABLE IF NOT EXISTS queue_state (
            queue_name TEXT NOT NULL,
            position INTEGER NOT NULL,
            path TEXT NOT NULL,
            PRIMARY KEY (queue_name, position)
        )
        """
        self.execute(query_queue)

        # Migrare pentru tabele existente (dacă coloana lipsește)
        # Verificăm întâi dacă există coloana pentru a evita eroarea în consolă
        cursor = self.execute("PRAGMA table_info(songs)")
        if cursor:
            columns = [row['name'] for row in cursor.fetchall()]
            if 'art_small_path' not in columns:
                self.execute("ALTER TABLE songs ADD COLUMN art_small_path TEXT")
            if 'waveform' not in columns:
                self.execute("ALTER TABLE songs ADD COLUMN waveform BLOB")
            if 'lyrics' not in columns:
                self.execute("ALTER TABLE songs ADD COLUMN lyrics TEXT")
            if 'play_count' not in columns:
                self.execute("ALTER TABLE songs ADD COLUMN play_count INTEGER DEFAULT 0")
            if 'skip_count' not in columns:
                self.execute("ALTER TABLE songs ADD COLUMN skip_count INTEGER DEFAULT 0")
            if 'listened_seconds' not in columns:
                self.execute("ALTER TABLE songs ADD COLUMN listened_seconds REAL DEFAULT 0")
            if 'last_played' not in columns:
                self.execute("ALTER TABLE songs ADD COLUMN last_played REAL DEFAULT 0")
        
        # 🔥 OPTIMIZARE: Index-uri pentru căutare rapidă
        self.execute("CREATE INDEX IF NOT EXISTS idx_artist ON songs(artist);")
        self.execute("CREATE INDEX IF NOT EXISTS idx_album ON songs(album);")
        self.execute("CREATE INDEX IF NOT EXISTS idx_title ON songs(title);")
        self.execute("CREATE INDEX IF NOT EXISTS idx_play_count ON songs(play_count DESC);")
        self.execute("CREATE INDEX IF NOT EXISTS idx_skip_count ON songs(skip_count DESC);")
        self.execute("CREATE INDEX IF NOT EXISTS idx_last_played ON songs(last_played DESC);")

        self.execute("CREATE INDEX IF NOT EXISTS idx_folder_duration ON songs(path COLLATE NOCASE, duration)")
        self.execute("CREATE INDEX IF NOT EXISTS idx_title_nocase ON songs(title COLLATE NOCASE)")

    def execute(self, query, params=()):
        if self.conn.in_transaction:
            return self.conn.execute(query, params)
        with self.conn:
            return self.conn.execute(query, params)

    def fetch_all(self, query, params=()):
        """ Returnează toate rezultatele unei interogări (SELECT) - fără overhead tranzacții """
        try:
            cursor = self.conn.execute(query, params)
            return cursor.fetchall() if cursor else []
        except Exception as e:
            print(f"DB Fetch Error: {query} | {e}")
            return []

    def fetch_one(self, query, params=()):
        """ Returnează un singur rezultat - fără overhead tranzacții """
        try:
            cursor = self.conn.execute(query, params)
            return cursor.fetchone() if cursor else None
        except Exception as e:
            print(f"DB Fetch Error: {query} | {e}")
            return None
        
    def save_queue(self, queue_name, paths):
        self.save_queues({queue_name: paths})

    def save_queues(self, queues):
        # O eroare la inserare restaurează ambele cozi.
        with self.conn:
            for name, paths in queues.items():
                self.conn.execute("DELETE FROM queue_state WHERE queue_name = ?", (name,))
                self.conn.executemany(
                    "INSERT INTO queue_state (queue_name, position, path) VALUES (?, ?, ?)",
                    ((name, index, path) for index, path in enumerate(paths)),
                )

    def load_queue(self, queue_name):
        """ Returnează coada salvată (listă de căi, în ordine) """
        rows = self.fetch_all(
            "SELECT path FROM queue_state WHERE queue_name = ? ORDER BY position",
            (queue_name,)
        )
        return [row['path'] for row in rows]

    def close(self):
        if self.conn:
            self.conn.close()