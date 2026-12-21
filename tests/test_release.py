import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from player.lyrics_widget import LyricsSlidingWidget
from playlist.playlist_logic import PlaylistLogic


class LibraryRegressionTests(unittest.TestCase):
    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        with patch("playlist.playlist_logic.get_cache_root", return_value=cache.name):
            self.logic = PlaylistLogic()
        self.conn = self.logic.db.conn
        self.addCleanup(self.conn.close)
        self.paths = [f"Music/{i}.flac" for i in range(805)]
        with self.conn:
            self.conn.executemany(
                "INSERT INTO songs(path,title,artist,album,duration,art_path) VALUES (?,?,?,?,?,?)",
                ((path, str(i), "Artist", "Album", 90, "cover.jpg") for i, path in enumerate(self.paths)),
            )

    def test_queue_batches_preserve_duplicates_and_order(self):
        paths = self.paths[::-1] + [self.paths[-1]]
        self.logic.meta_cache.limit = 10
        with patch.object(self.logic.db, "fetch_all", wraps=self.logic.db.fetch_all) as fetch:
            result = list(self.logic.iter_queue_metadata(paths))
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual([r[0] for r in result], [str(i) for i in reversed(range(805))] + ["804"])
        self.assertEqual(result[-1][3:], ("1:30", "FLAC"))
        self.assertEqual(self.logic.art_paths_cache[paths[-1]], "cover.jpg")

    def test_missing_track_uses_existing_fallback(self):
        with patch.object(self.logic, "get_metadata", return_value=("fallback",)) as load:
            rows = list(self.logic.iter_queue_metadata([self.paths[0], "missing"]))
        self.assertEqual(rows[1], ("fallback",))
        load.assert_called_once_with("missing")

    def test_statistics_keep_partial_listens_and_ties(self):
        empty = self.logic.get_statistics_summary()
        self.assertIsNone(empty["top_album"])
        with self.conn:
            self.conn.execute("UPDATE songs SET play_count=1, listened_seconds=10 WHERE title IN ('1','2')")
            self.conn.execute("UPDATE songs SET listened_seconds=20, last_played=9 WHERE title='2'")
            self.conn.execute("UPDATE songs SET listened_seconds=12, skip_count=2 WHERE title='3'")
        stats = self.logic.get_statistics_summary()
        self.assertEqual(stats["total_tracks"], 805)
        self.assertEqual(stats["top_album"]["total_listened_seconds"], 42)
        self.assertEqual(stats["top_played"]["title"], "2")
        self.assertEqual(stats["top_skipped"]["title"], "3")
        self.assertEqual(stats["last_played"]["title"], "2")

    def test_lyrics_seek_and_equal_timestamps(self):
        times = [1, 2, 2, 8]
        widget = SimpleNamespace(lyrics_visible=True, current_line_index=-1, _timestamps=times,
                                 lines=[(t, Mock()) for t in times], _smooth_scroll_to=Mock())
        for position, expected in [(0, -1), (0.8, 0), (1.8, 2), (10, 3), (1, 0), (0, -1)]:
            LyricsSlidingWidget.update_position(widget, position)
            self.assertEqual(widget.current_line_index, expected)
