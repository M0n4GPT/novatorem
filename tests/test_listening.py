from http.server import HTTPServer
from threading import Thread
import os
import unittest
from unittest.mock import patch, MagicMock
from urllib.request import urlopen
import xml.etree.ElementTree as ET
from api import listening as app


class CardTests(unittest.TestCase):
    def setUp(self):
        for p in (patch.dict(os.environ, LASTFM_USERNAME="demo"),
                  patch.object(app.requests, "get")):
            self.fetch = p.start()
            self.addCleanup(p.stop)
        self.track = {"name": "Night & <day>", "artist": {"#text": "演奏者"}, "@attr": {"nowplaying": "true"}}
        self.response = MagicMock(status_code=200)
        self.response.json.return_value = {"track": self.track}
        self.fetch.return_value = self.response

    def test_playing(self):
        svg = app.card()
        self.assertIn("NOW PLAYING", svg)
        self.assertIn("演奏者", svg)
        self.assertIn("&lt;day&gt;", svg)
        self.assertEqual(self.fetch.call_args.args[0], app.API.format("demo"))
        ET.fromstring(svg)

    def test_scrobble(self):
        del self.track["@attr"]
        self.track["name"] = "世界"*120
        self.assertIn("LAST PLAYED", app.card())
        self.assertIn("…", app.card())

    def test_empty(self):
        for data in ({}, {"error": 6}, {"track": []}, {"track": "none"}, {"track": {}}):
            self.response.json.return_value = data
            self.assertEqual(app.card(), app.FALLBACK)

    def test_non_json(self):
        self.response.json.side_effect = ValueError()
        self.assertEqual(app.card(), app.FALLBACK)

    def test_rate_limit(self):
        self.response.status_code = 429
        self.assertEqual(app.card(), app.FALLBACK)

    def test_timeout(self):
        self.fetch.side_effect = app.requests.Timeout()
        self.assertEqual(app.card(), app.FALLBACK)

    def test_no_config(self):
        os.environ["LASTFM_USERNAME"] = ""
        self.assertEqual(app.card(), app.FALLBACK)
        self.fetch.assert_not_called()

    def test_invalid_username(self):
        os.environ["LASTFM_USERNAME"] = "abc/foo?test"
        self.assertEqual(app.card(), app.FALLBACK)
        self.fetch.assert_not_called()

    def test_current_cdn(self):
        self.track["image"] = [{"size": "large", "#text": "https://lastfm-img.freetls.fastly.net/i/u/174s/abc.jpg"}]
        self.fetch.side_effect = [self.response, app.requests.Timeout()]
        self.assertIn("NOW PLAYING", app.card())
        self.assertEqual(self.fetch.call_count, 2)

    def test_image_hosts(self):
        self.track["image"] = [{"size": "large", "#text": "https://example.org/cover.jpg"}]
        self.assertIn("NOW PLAYING", app.card())
        self.assertEqual(self.fetch.call_count, 1)

    def test_cover(self):
        self.track["image"] = [{"size": "large", "#text": "https://lastfm.freetls.fastly.net/i/u/174s/abcdef.jpg"}]
        for size in (22, app.MAX_ART+1):
            art = MagicMock()
            r = art.__enter__.return_value
            r.status_code, r.headers = 200, {"Content-Type": "image/jpeg"}
            r.iter_content.return_value = [b"\xff\xd8\xff"+b"x"*size]
            self.fetch.side_effect = [self.response, art]
            svg = app.card()
            self.assertEqual("data:image/jpeg" in svg, size < app.MAX_ART)
            ET.fromstring(svg)

    def test_missing_cover_keeps_track(self):
        self.track["image"] = [{"size": "large", "#text": "https://[invalid"}]
        svg = app.card()
        self.assertIn("NOW PLAYING", svg)
        self.assertNotIn("xlink:href=", svg)
        ET.fromstring(svg)

    def test_http(self):
        with HTTPServer(("127.0.0.1", 0), app.handler) as server:
            thread = Thread(target=server.handle_request, daemon=True)
            thread.start()
            with urlopen(f"http://127.0.0.1:{server.server_port}/api/listening",timeout=3) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(r.headers.get_content_type(), "image/svg+xml")
                self.assertIn("NOW PLAYING",r.read().decode())
            thread.join(2)
