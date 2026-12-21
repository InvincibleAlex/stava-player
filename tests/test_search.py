import os
import tempfile
import unittest
from unittest.mock import MagicMock

from PyQt6.QtCore import QCoreApplication, QObject, Qt

from playlist.database import DatabaseManager
from playlist.playlist_logic import PlaylistLogic
from playlist.playlist_views import PlaylistViewManager
from playlist.playlist_widgets import ROLE_INFO


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.app = QCoreApplication.instance() or QCoreApplication([])
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        logic = PlaylistLogic.__new__(PlaylistLogic)
        logic.library_root = directory.name
        logic.meta_cache = {}
        logic.art_paths_cache = {}
        logic.db = DatabaseManager(directory.name)
        conn = logic.db.conn
        self.addCleanup(conn.close)
        self.folder = os.path.join(directory.name, "Mix_1")
        with conn:
            conn.executemany(
                "INSERT INTO songs(path,title,artist,album,duration) VALUES (?,?,?,?,?)",
                ((os.path.join(self.folder, f"{i}.flac"), f"Track {i}", "DJ", "Mix", 65)
                 for i in range(10000)),
            )
        self.tab = QObject()
        self.tab.logic = logic
        self.tab.global_zoom = 1
        self.tab.file_list = MagicMock()
        self.tab.ui = self.tab.stack = self.tab.lbl_path = self.tab.list_virtualizer = MagicMock()
        self.view = PlaylistViewManager(self.tab)
        self.view._hydrate_folder_stats_later = MagicMock()
        self.append = self.tab.file_list.model().appendItems

    def search(self, text):
        self.view.on_search_text_changed(text)
        self.view._execute_pending_search()
        self.assertTrue(self.view._search_pool.waitForDone(5000))

    def test_latest_results_only(self):
        self.search("Track")
        self.search("Mix")
        self.app.processEvents()
        self.append.assert_called_once()
        items = self.append.call_args.args[0]
        self.assertEqual(len(items), 103)
        self.assertEqual(items[1].data(Qt.ItemDataRole.UserRole), self.folder)
        self.assertEqual(items[3].data(ROLE_INFO), "1:05 | FLAC")
        self.assertEqual(len(self.tab.logic.meta_cache), 100)

    def test_navigation_invalidates_queued_results(self):
        self.search("DJ")
        self.view._next_population_generation()
        self.app.processEvents()
        self.append.assert_not_called()

    def test_stats_and_no_matches(self):
        logic = self.tab.logic
        results = logic.search_results(logic.db.conn, "Mix")
        self.assertEqual(results[3][self.folder], (10000, 650000))
        self.assertEqual(logic.search_results(logic.db.conn, "absent"), ([], [], [], {}))
