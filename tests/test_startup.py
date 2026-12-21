import unittest
from unittest.mock import Mock, patch

from core.discord_presence import DiscordPresenceManager
from core.playback_controller import PlaybackController
from tabs.tab_settings import SettingsTab


class StartupTests(unittest.TestCase):
    def setUp(self):
        settings = Mock()
        settings.value.side_effect = lambda key, default, **kwargs: default
        self.manager = DiscordPresenceManager(settings)
        self.addCleanup(self.manager.shutdown)

    def test_disabled_discord_stays_idle(self):
        with patch("core.discord_presence.threading.Thread") as thread:
            self.manager.update_metadata("track", "artist", "album", "")
            self.manager.update_state(True)
            self.manager.shutdown()
            thread.assert_not_called()
        self.assertTrue(self.manager._command_queue.empty())

    def test_only_latest_pending_artwork_is_requested(self):
        manager = self.manager
        manager.enabled = True
        with patch.object(manager, "_request_publish"), patch("core.discord_presence.threading.Thread") as thread:
            for i in range(50):
                manager.update_metadata(str(i), "artist", "album", "")
            thread.assert_called_once()
        with patch("core.discord_artwork_lookup.DiscordArtworkLookup") as lookup:
            lookup.return_value.resolve.return_value = ""
            manager._resolve_artwork()
            lookup.return_value.resolve.assert_called_once_with(title="49", artist="artist", album="album")
        self.assertFalse(manager._artwork_running)

    def test_hidden_stats_skip_database_work(self):
        controller = Mock()
        visible = controller.main.ui_settings.group_statistics.isVisible
        visible.return_value = False
        PlaybackController._notify_statistics_changed(controller)
        controller.main._refresh_statistics_panel.assert_not_called()
        visible.return_value = True
        PlaybackController._notify_statistics_changed(controller)
        controller.main._refresh_statistics_panel.assert_called_once()

    def test_version_labels(self):
        panel = Mock()
        panel._collect_library_versions.return_value = SettingsTab._collect_library_versions(panel)
        SettingsTab._populate_info_versions(panel)
        for key in ("runtime", "qt", "mutagen", "pillow", "discord", "sqlite"):
            getattr(panel, "_version_" + key).setText.assert_called_once()
        self.assertFalse(panel._info_pending)
