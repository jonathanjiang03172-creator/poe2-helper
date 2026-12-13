import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

from poe2_helper.neversink import (
    STRICTNESS_LEVELS,
    download_strictness,
    fetch_latest_version,
    get_cached_filter,
    is_valid_neversink_filter,
    parse_filter_version,
)

SAMPLE_FILTER = (
    "#========================================\n"
    "# NeverSink's Indepth Loot Filter - for Path of Exile 2\n"
    "# VERSION:  1.0.0a\n"
    "# TYPE:     0-SOFT\n"
    "Show\n\tClass == \"Stackable Currency\"\n\tSetFontSize 40\n"
)


class TestNeverSink(unittest.TestCase):
    def test_strictness_levels_has_all_seven(self):
        keys = [k for k, _, _ in STRICTNESS_LEVELS]
        self.assertEqual(keys[0], "0-SOFT")
        self.assertEqual(keys[-1], "6-UBER-PLUS-STRICT")
        self.assertEqual(len(keys), 7)

    def test_parse_and_validate_filter(self):
        self.assertEqual(parse_filter_version(SAMPLE_FILTER), "1.0.0a")
        self.assertTrue(is_valid_neversink_filter(SAMPLE_FILTER))
        commented_crlf = (
            "# NeverSink's Indepth Loot Filter - for Path of Exile 2\r\n"
            "# VERSION: 1.0.0a\r\n"
            "Show # $type->currency $tier->t0\r\n"
            '\tClass == "Stackable Currency"\r\n'
        )
        self.assertTrue(is_valid_neversink_filter(commented_crlf))
        self.assertFalse(is_valid_neversink_filter("<html>404 Not Found</html>"))
        self.assertFalse(is_valid_neversink_filter(""))

    def test_fetch_latest_version_uses_api_then_raw_fallback_on_403(self):
        def ok_api(url):
            return json.dumps({"tag_name": "1.0.0a"}).encode("utf-8")

        self.assertEqual(fetch_latest_version(fetcher=ok_api), "1.0.0a")

        def rate_limited_api(url):
            if "api.github.com" in url:
                raise HTTPError(url, 403, "rate limit", {}, None)
            return SAMPLE_FILTER.encode("utf-8")

        self.assertEqual(fetch_latest_version(fetcher=rate_limited_api), "1.0.0a")

    def test_fetch_latest_version_offline_returns_empty_string(self):
        def offline(url):
            raise URLError("offline")

        self.assertEqual(fetch_latest_version(fetcher=offline), "")

    def test_download_validates_and_caches_filter(self):
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td)
            path, ver = download_strictness(
                "0-SOFT",
                cache_dir,
                fetcher=lambda u: SAMPLE_FILTER.encode("utf-8"),
            )
            self.assertEqual(ver, "1.0.0a")
            self.assertTrue(path.exists())
            content, cached_ver = get_cached_filter("0-SOFT", cache_dir)
            self.assertEqual(cached_ver, "1.0.0a")
            self.assertIn("NeverSink", content)

    def test_download_rejects_invalid_payload(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                download_strictness(
                    "0-SOFT",
                    Path(td),
                    fetcher=lambda u: b"<html>error</html>",
                )
            content, ver = get_cached_filter("0-SOFT", Path(td))
            self.assertIsNone(content)
            self.assertEqual(ver, "")

    def test_download_unknown_strictness_raises(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(KeyError):
                download_strictness("99-FAKE", Path(td), fetcher=lambda u: SAMPLE_FILTER.encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
