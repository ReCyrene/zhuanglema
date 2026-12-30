import unittest

from app.catalog import match_preset, names_compatible


class MatchPresetTests(unittest.TestCase):
    def test_codex_is_not_vscode(self):
        for query in ("Codex", "我想装 Codex", "codex cli", "OpenAI Codex"):
            hit = match_preset(query)
            self.assertIsNotNone(hit, query)
            self.assertEqual(hit["slug"], "codex", query)

    def test_vscode_still_matches(self):
        for query in ("VS Code", "vscode", "我想装 VS Code", "code"):
            hit = match_preset(query)
            self.assertIsNotNone(hit, query)
            self.assertEqual(hit["slug"], "vscode", query)

    def test_sentence_mysql(self):
        hit = match_preset("我想装 MySQL")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["slug"], "mysql")

    def test_go_does_not_match_django(self):
        self.assertIsNone(match_preset("django"))

    def test_reject_ai_substitution(self):
        self.assertFalse(names_compatible("Codex", "VS Code", "vscode"))
        self.assertTrue(names_compatible("我想装 Codex", "Codex", "codex"))
        self.assertTrue(names_compatible("我想装 MySQL", "MySQL", "mysql"))


if __name__ == "__main__":
    unittest.main()
