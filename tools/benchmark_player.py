"""Run from the repository root with python -m tools.benchmark_player."""
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace

from player.lyrics_widget import LyricsSlidingWidget
from playlist.database import DatabaseManager
from playlist.playlist_logic import PlaylistLogic, _LookupCache


def measure(label, function, repeats=7):
    function()
    times = []
    for _ in range(repeats):
        start = perf_counter()
        function()
        times.append((perf_counter() - start) * 1000)
    print(f"{label}: {median(times):.3f} ms")


def benchmark():
    with TemporaryDirectory() as folder:
        logic = PlaylistLogic.__new__(PlaylistLogic)
        logic.db = DatabaseManager(folder)
        logic.meta_cache = _LookupCache(8192)
        logic.art_paths_cache = _LookupCache(8192)
        conn = logic.db.conn
        try:
            paths = [f"Music/{i}.flac" for i in range(30000)]
            with conn:
                conn.executemany(
                    "INSERT INTO songs(path,title,artist,album,duration,play_count,listened_seconds) "
                    "VALUES (?,?,?,?,?,?,?)",
                    ((path, f"Song {i}", f"Artist {i%500}", f"Album {i//12}", 180,
                      int(i % 20 == 0), 60 * int(i % 20 == 0)) for i, path in enumerate(paths)),
                )

            def queue():
                logic.meta_cache.clear()
                if hasattr(logic, "iter_queue_metadata"):
                    return list(logic.iter_queue_metadata(paths))
                return [logic.get_metadata(path) for path in paths]

            measure("Queue metadata 30k", queue)
            measure("Statistics 30k", logic.get_statistics_summary)
            measure("Search 30k", lambda: logic.search_results(conn, "missing"))
        finally:
            conn.close()

    lyrics = SimpleNamespace(lyrics_visible=True, current_line_index=499,
                             lines=[(i, None) for i in range(500)], _timestamps=list(range(500)))
    measure("Lyrics 1000 updates", lambda: [LyricsSlidingWidget.update_position(lyrics, 499) for _ in range(1000)])


if __name__ == "__main__":
    benchmark()
