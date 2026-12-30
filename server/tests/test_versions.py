import unittest

from app.versions import _uniq, normalize_version


class VersionNormalizeTests(unittest.TestCase):
    def test_github_and_windows_tags(self):
        self.assertEqual(normalize_version("rust-v0.180.0"), "0.180.0")
        self.assertEqual(normalize_version("v2.56.1.windows.2"), "2.56.1")
        self.assertEqual(normalize_version("Rust 1.101.0"), "1.101.0")

    def test_uniq_skips_prerelease(self):
        versions = _uniq(["v1.2.3", "1.2.3", "1.3.0-rc1", "1.2.2"])
        self.assertEqual(versions, ["1.2.3", "1.2.2"])


if __name__ == "__main__":
    unittest.main()
