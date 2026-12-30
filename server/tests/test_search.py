import unittest

from app.ai import extract_script
from app.search import extract_install_commands


CODEX_README = """
Run the following on Mac or Linux to install Codex CLI:

```shell
curl -fsSL https://chatgpt.com/codex/install.sh | sh
```

Run the following on Windows to install Codex CLI:

```shell
powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"
```

```shell
# Install using npm
npm install -g @openai/codex
```
"""


class OfficialInstallNotesTests(unittest.TestCase):
    def test_windows_prefers_official_codex_commands(self):
        commands = extract_install_commands(CODEX_README, "windows")
        joined = "\n".join(commands).lower()
        self.assertIn("install.ps1", joined)
        self.assertIn('iex"', joined)
        self.assertIn("npm install -g @openai/codex", joined)
        self.assertNotIn("install.sh", joined)

    def test_extract_script_uses_full_block(self):
        markdown = """
```powershell
npm install -g @openai/codex@0.180.0
```

```powershell
# full script
npm install -g @openai/codex@0.180.0
codex --version
Write-Host done
```
"""
        script = extract_script(markdown, "windows")
        self.assertIn("Write-Host done", script)
        self.assertGreater(len(script.splitlines()), 2)


if __name__ == "__main__":
    unittest.main()
