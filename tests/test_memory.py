import unittest
from types import SimpleNamespace

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QApplication

from playlist.playlist_logic import _LookupCache
from playlist.playlist_widgets import (
    ArtworkCache, ListVirtualizer, PlaylistModelItem, ROLE_ART_PATH, SmoothListWidget,
)


class MemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])

    def test_lookup_recency(self):
        cache = _LookupCache(2)
        cache["a"] = 1
        cache["b"] = 2
        self.assertEqual(cache.get("a"), 1)
        cache["c"] = 3
        self.assertEqual(list(cache), ["a", "c"])

    def test_pixel_budget(self):
        pix = QPixmap(128, 128)
        cost = pix.width() * pix.height() * ((pix.depth() + 7) // 8)
        cache = ArtworkCache(max_bytes=2 * cost)
        for key in ("a", "b", "b"):
            cache.put(key, pix)
        self.assertIs(cache.get("a"), pix)
        cache.put("c", pix)
        self.assertIsNone(cache.get("b"))
        cache.put("c", QPixmap(512, 512))
        self.assertEqual(cache._bytes, cost)
        cache.clear()
        self.assertEqual(cache._bytes, 0)

    def test_scroll_and_late_result(self):
        view = SmoothListWidget()
        view.resize(400, 420)
        loader = ListVirtualizer(view, SimpleNamespace(zoom=1))
        rows = [PlaylistModelItem() for _ in range(5000)]
        for row in rows:
            row.setSizeHint(QSize(100, 84))
            row.setData(ROLE_ART_PATH, "cover")
        view.model().appendItems(rows)
        view.doItemsLayout()
        loader.cache.put("cover", QPixmap(128, 128))
        loader.set_enabled(True)
        role = Qt.ItemDataRole.DecorationRole
        self.assertIsNotNone(rows[0].data(role))
        bar = view.verticalScrollBar()
        for position in range(0, bar.maximum(), 4000):
            bar.setValue(position)
        loader.loading["cover"] = {0}
        loader._on_loaded(0, "cover", QImage(32, 32, QImage.Format.Format_RGB32), 0)
        self.assertIsNone(rows[0].data(role))
        self.assertLessEqual(sum(r.data(role) is not None for r in rows), 37)
        bar.setValue(0)
        self.assertIsNotNone(rows[0].data(role))
        loader.bump_generation()
        self.assertFalse(any(r.data(role) is not None for r in rows))
