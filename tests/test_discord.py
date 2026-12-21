import json
import tempfile
import unittest
from urllib.error import HTTPError
from unittest.mock import Mock, MagicMock, patch

from core.discord_artwork_lookup import DiscordArtworkLookup
from core.discord_presence import DiscordPresenceManager


def response(payload):
    reply = MagicMock()
    body = reply.__enter__.return_value
    body.read.return_value = json.dumps(payload).encode()
    body.headers.get_content_charset.return_value = "utf-8"
    return reply


class ArtworkTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with patch("core.discord_artwork_lookup.get_cache_root", return_value=folder.name):
            self.lookup = DiscordArtworkLookup()

    @patch("urllib.request.urlopen")
    def test_album_reuses_both_requests(self, fetch):
        fetch.side_effect = [
            response({"releases": [{"id": "test"}]}),
            response({"images": [{"front": True, "image": "https://example.org/art"}]}),
        ]
        for song in ("one", "two", "three"):
            self.assertEqual(self.lookup.resolve(song, "artist", "album"), "https://example.org/art")
        self.assertEqual(fetch.call_count, 2)

    @patch("urllib.request.urlopen")
    def test_perfect_itunes_match(self, fetch):
        fetch.return_value = response({"results": [{
            "trackName": "song", "artistName": "artist", "collectionName": "album",
            "kind": "song", "artworkUrl100": "https://example.org/art",
        }]})
        metadata = self.lookup._normalize_metadata("song", "artist", "album")
        self.assertTrue(self.lookup._lookup_itunes_artwork(metadata))
        fetch.assert_called_once()

    @patch("urllib.request.urlopen")
    def test_interrupted_requests_do_not_cache_misses(self, fetch):
        self.lookup.cancelled = lambda: True
        self.lookup.resolve("title", "artist", "album")
        fetch.assert_not_called()
        self.lookup.cancelled = lambda: False
        fetch.side_effect = TimeoutError()
        with patch.object(self.lookup, "_store_cache") as store:
            self.lookup.resolve("title", "artist", "album")
            store.assert_not_called()
        self.assertTrue(fetch.called)

    @patch("urllib.request.urlopen")
    def test_rate_limit_is_per_host(self, fetch):
        url = "https://example.org/a"
        fetch.side_effect = [HTTPError(url, 429, "", {"Retry-After": "30"}, None), response({"ok": True})]
        self.lookup._request_json(url)
        self.lookup._request_json(url + "b")
        self.assertEqual(self.lookup._request_json("https://example.com/"), {"ok": True})
        self.assertEqual(fetch.call_count, 2)


class PresenceTests(unittest.TestCase):
    def setUp(self):
        settings = Mock()
        settings.value.side_effect = lambda key, default, **kwargs: default
        self.manager = DiscordPresenceManager(settings)
        self.manager.enabled = True
        self.manager._worker_thread = Mock()

    def test_pending_updates_and_clear(self):
        m = self.manager
        m._enqueue_command("publish", {"track": "old"})
        m.clear()
        for i in range(100):
            m._enqueue_command("publish", {"track": i})
        self.assertEqual(m._command_queue.qsize(), 3)
        m._worker_publish = Mock(side_effect=lambda _: m._enqueue_command("shutdown"))
        m._worker_loop()
        m._worker_publish.assert_called_once_with({"track": 99})

    def test_repeat_and_reconnect(self):
        m = self.manager
        m._presence_class = Mock()
        m._publish_payload = Mock()
        for _ in range(5):
            m._worker_publish({"details": "song"})
        m._publish_payload.assert_called_once()
        m._worker_disconnect()
        m._worker_publish({"details": "song"})
        self.assertEqual(m._publish_payload.call_count, 2)

    def test_artwork_keeps_playback_clock(self):
        m = self.manager
        m.online_artwork_enabled = False
        with patch("core.discord_presence.time.time", return_value=1000):
            m.update_metadata("song", "artist", "album", "", 180, is_playing=True, elapsed=20)
        m._on_artwork_resolved(m._artwork_lookup_generation, "https://example.org/art")
        self.assertEqual(m._build_payload()["start"], 980)
