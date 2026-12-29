import unittest
from unittest.mock import Mock

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget

from tabs.tab_eq import EqTab
from tabs.tab_player import PlayerTab


class DisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])

    def test_vertical_eq_retains_controls_and_values(self):
        eq = EqTab()
        host = QWidget()
        host.resize(1500, 900)
        eq.setParent(host)
        host.show()
        self.addCleanup(host.close)
        eq.resize(1080, 620)
        eq.show()
        for count in (10, 5, 15, 31):
            eq.regenerate_bands(count)
            controls = list(eq.sliders)
            values = [(i * 3) % 49 - 24 for i in range(count)]
            for slider, value in zip(controls, values):
                slider.setValue(value)
            for width, zoom in ((560, 1), (1440, 1.5), (690, 1), (740, 1)):
                eq.resize(width, 550)
                eq.set_zoom_factor(zoom)
                QApplication.processEvents()
                self.assertEqual(eq.sliders, controls)
                self.assertEqual([s.value() for s in eq.sliders], values)
                self.assertTrue(all(s.orientation() == Qt.Orientation.Vertical for s in controls))
                self.assertEqual(eq.scroll_area.verticalScrollBar().maximum(), 0)
            if count == 10:
                self.assertEqual(eq.scroll_area.horizontalScrollBar().maximum(), 0)
        QTest.qWait(30)

    def test_long_metadata_and_wide_short_window(self):
        player = PlayerTab(Mock())
        player.set_mode_mini(deferred_refresh=False)
        host = QWidget()
        player.setParent(host)
        host.resize(900, 1500)
        host.show()
        self.addCleanup(host.close)
        player.show()
        for width, height in ((640, 1370), (260, 550), (640, 550), (260, 550)):
            player.resize(width, height)
            for text in ("Long artist and track name " * 12, "Short"):
                player.set_track_info(text, text)
                QTest.qWait(30)
                self.assertEqual(player.width(), width)
                art = player.artwork_container
                self.assertEqual(art.width(), art.height())
                previous = 0
                for widget in (art, player.title_pill, player.artist_pill, player.btn_repeat, player.waveform):
                    top = widget.mapTo(player, widget.rect().topLeft()).y()
                    self.assertGreaterEqual(top, previous)
                    previous = top + widget.height()
                self.assertLessEqual(previous, height)
