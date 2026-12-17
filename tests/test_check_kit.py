"""check_kit.py's own lists point at real files; the README states the scanners' exit codes truly."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_kit  # noqa: E402


class CheckKit(unittest.TestCase):
    def test_voice_exemptions_exist(self):
        for rel in sorted(check_kit.VOICE_EXEMPT):
            with self.subTest(path=rel):
                self.assertTrue((ROOT / rel).is_file())

    def test_readme_exit_codes_match_the_scripts(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("The scanners report and exit 0.", readme)
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp, "a.md")
            doc.write_text("```bash\nls\n```\n", encoding="utf-8")
            lint = subprocess.run([sys.executable, str(ROOT / "scripts" / "lint_blocks.py"), str(doc)],
                                  capture_output=True, text=True)
        self.assertEqual(lint.returncode, 1)
        self.assertIn("`scripts/lint_blocks.py` exits 1", readme)


if __name__ == "__main__":
    unittest.main()
