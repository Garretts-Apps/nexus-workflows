"""scan_secrets.py: literal secrets are caught; code that merely says "secret" is not."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "scan_secrets.py"
# Built from parts so this file does not look like it holds a key.
KEY = "sk-" + "q7Rm2vXc9LpT4wZb8NdK3hJs"
PW = "pass" + "word"
VALUE = "h4" * 6
BODY = "q7Rm2vXc9LpT4wZb8NdK3hJsYt6"
# One sample per key shape, each glued from parts; slug scan_secrets prints.
SHAPES = {
    "sk-" + "proj-" + BODY: "openai_project_key",
    "sk-" + "ant-" + "api03-" + BODY: "anthropic_key",
    "sk-" + "ant-" + "oat01-" + BODY: "anthropic_key",
    "github" + "_pat_" + BODY: "github_token",
    "gh" + "s_" + BODY: "github_token",
    "gh" + "o_" + BODY: "github_token",
    "gh" + "u_" + BODY: "github_token",
    "gh" + "r_" + BODY: "github_token",
    "sk" + "_live_" + BODY: "stripe_live_key",
    "rk" + "_live_" + BODY: "stripe_live_key",
    "xo" + "xb-" + "1234567890-" + BODY: "slack_token",
    "xo" + "xp-" + "1234567890-" + BODY: "slack_token",
    "AI" + "za" + "Sy" + "B" * 33: "google_api_key",
    "-----BEGIN " + "ENCRYPTED PRIVATE" + " KEY-----": "private_key",
}


def scan(files):
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in files.items():
            target = Path(tmp, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        out = subprocess.run([sys.executable, str(SCRIPT), "--report", tmp],
                             capture_output=True, text=True, check=True).stdout
    return out.splitlines()


class ScanSecrets(unittest.TestCase):
    def test_literals_are_caught(self):
        got = scan({
            "app.py": f'{PW} = "{VALUE}"\n',
            "conf.json": '{"apiKey": "' + VALUE + '"}\n',
            ".env": f"DB_{PW.upper()}={VALUE}\n",
            "k.ts": f"const k = '{KEY}';\n",
        })
        self.assertEqual(got, [".env:1:labeled_secret", "app.py:1:labeled_secret",
                               "conf.json:1:labeled_secret", "k.ts:1:api_key_shape"])

    def test_code_and_placeholders_are_not(self):
        got = scan({
            "auth.rs": "pub client_secret: Option<String>,\nlet secret = dir.join(\"keys\");\n"
                       "access_token: String::new(),\n",
            "ci.yml": "github-token: token-for-the-mock\napi_key: ${{ env.KEY }}\n",
            "doc.md": 'Set api_key = "your-key-here" first.\n',
            "oauth.rs": 'token_endpoint: "https://login.example/token",\n',
        })
        self.assertEqual(got, [])

    def test_test_files_come_last_and_say_so(self):
        line = f'token = "{VALUE}"\n'
        got = scan({"src/a.py": line, "tests/test_a.py": line})
        self.assertEqual(got, ["src/a.py:1:labeled_secret", "tests/test_a.py:1:labeled_secret:test"])


class Placeholders(unittest.TestCase):
    def test_placeholder_words_inside_a_value_do_not_hide_it(self):
        got = scan({
            "a.py": f'{PW} = "Zq81mockQ7xample"\n',
            "b.py": "api_" + 'key = "9fKyourQ2Lr8sT"\n',
            "c.py": f'{PW} = "/9fKq2Lr8sTmB"\n',
            "d.env": "SECRET=/9fKq2Lr8sTmB\n",
        })
        self.assertEqual(got, ["a.py:1:labeled_secret", "b.py:1:labeled_secret",
                               "c.py:1:labeled_secret", "d.env:1:labeled_secret"])

    def test_whole_value_placeholders_and_path_keys_are_not(self):
        got = scan({
            "a.py": 'api_key = "<your-api-key>"\n'
                    f'{PW} = "xxxxxxxx"\n'
                    'token = "example-token-123"\n'
                    'secret = "${SECRET_VALUE}"\n'
                    f'{PW} = "********"\n'
                    'api_key = "YOUR_API_KEY"\n'
                    'token = "changeme"\n',
            "b.yaml": "secret_path: /run/secrets/db_pass\ntoken_url: https://auth.local/oauth/token\n",
        })
        self.assertEqual(got, [])


class KeyShapes(unittest.TestCase):
    def test_each_shape_is_caught_once(self):
        for value, slug in SHAPES.items():
            with self.subTest(slug=slug, value=value[:12]):
                self.assertEqual(scan({"notes.txt": f"see {value} here\n"}), [f"notes.txt:1:{slug}"])


class SkipDirsAreRelative(unittest.TestCase):
    def test_repo_under_a_build_folder_is_scanned(self):
        # SKIP_DIRS applies inside the tree, not to the folders above it.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "build", "repo")
            (repo / "dist").mkdir(parents=True)
            (repo / "app.py").write_text(f'{PW} = "{VALUE}"\n', encoding="utf-8")
            (repo / "dist" / "app.py").write_text(f'{PW} = "{VALUE}"\n', encoding="utf-8")
            out = subprocess.run([sys.executable, str(SCRIPT), "--report", str(repo)],
                                 capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.splitlines(), ["app.py:1:labeled_secret"])


class Targets(unittest.TestCase):
    def test_a_file_argument_scans_only_that_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("a.py", "b.py"):
                Path(tmp, name).write_text(f'{PW} = "{VALUE}"\n', encoding="utf-8")
            out = subprocess.run([sys.executable, str(SCRIPT), "--report", str(Path(tmp, "a.py"))],
                                 capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.splitlines(), ["a.py:1:labeled_secret"])

    def test_ci_exits_1_on_findings_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean = subprocess.run([sys.executable, str(SCRIPT), "--ci", tmp], capture_output=True, text=True)
            Path(tmp, "a.py").write_text(f'{PW} = "{VALUE}"\n', encoding="utf-8")
            dirty = subprocess.run([sys.executable, str(SCRIPT), "--ci", tmp], capture_output=True, text=True)
            report = subprocess.run([sys.executable, str(SCRIPT), "--report", tmp], capture_output=True, text=True)
        self.assertEqual((clean.returncode, dirty.returncode, report.returncode), (0, 1, 0))
        self.assertIn("a.py:1:labeled_secret", dirty.stdout)


if __name__ == "__main__":
    unittest.main()
