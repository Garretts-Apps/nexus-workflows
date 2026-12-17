"""measure_entropy.py: a copied block is one finding with both ranges, not one per line."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "measure_entropy.py"
BODY = "".join(f"value_{n} = compute_something_long({n}, flag=True)\n" for n in range(20))


def dups(files):
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in files.items():
            target = Path(tmp, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        out = subprocess.run([sys.executable, str(SCRIPT), "--report", tmp],
                             capture_output=True, text=True, check=True).stdout
    return [line.split("\t")[2] for line in out.splitlines() if line.startswith("DUP_BLOCK")]


class DuplicateBlocks(unittest.TestCase):
    def test_one_copy_is_one_finding(self):
        got = dups({"a.py": BODY, "b.py": "import os\n\n" + BODY})
        self.assertEqual(got, ["b.py:3-22 = a.py:1-20 (20 lines)"])

    def test_longest_copy_comes_first(self):
        short = "".join(f"other_{n} = compute_something_long({n}, flag=False)\n" for n in range(6))
        got = dups({"a.py": BODY + short, "b.py": short, "c.py": BODY})
        self.assertEqual(len(got), 2)
        self.assertTrue(got[0].endswith("(20 lines)"), got)

    def test_fixtures_and_data_are_not_duplication(self):
        got = dups({"a.py": BODY, "tests/fixtures/a.py": BODY, "data.json": BODY})
        self.assertEqual(got, [])


class SkipDirsAreRelative(unittest.TestCase):
    def test_repo_under_an_out_folder_is_measured(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "out", "repo")
            repo.mkdir(parents=True)
            (repo / "big.py").write_text("x = 1\n" * 500, encoding="utf-8")
            out = subprocess.run([sys.executable, str(SCRIPT), "--report", str(repo)],
                                 capture_output=True, text=True, check=True).stdout
        self.assertIn("LARGE_FILE\tbig.py\t500", out)


def measure(target, cwd=None):
    return subprocess.run([sys.executable, str(SCRIPT), "--report", str(target)], cwd=cwd,
                          capture_output=True, text=True, check=True).stdout.splitlines()


class Targets(unittest.TestCase):
    def test_a_file_argument_measures_only_that_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "a.py").write_text(BODY * 25, encoding="utf-8")
            Path(tmp, "b.py").write_text(BODY * 25, encoding="utf-8")
            got = measure(Path(tmp, "a.py"))
        self.assertEqual(got, ["LARGE_FILE\ta.py\t500"])

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_churn_stays_inside_the_scan_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t.invalid",
                   "-c", "commit.gpgsign=false"]
            subprocess.run(git + ["init", "-q"], check=True)
            for n in range(3):
                for name in ("sub/a.py", "other/b.py"):
                    Path(tmp, name).parent.mkdir(exist_ok=True)
                    Path(tmp, name).write_text(f"x = {n}\n", encoding="utf-8")
                subprocess.run(git + ["add", "-A"], check=True)
                subprocess.run(git + ["commit", "-q", "-m", f"c{n}"], check=True)
            churn = [line for line in measure(Path(tmp, "sub")) if line.startswith("GIT_CHURN")]
            single = [line for line in measure(Path(tmp, "sub", "a.py")) if line.startswith("GIT_CHURN")]
        self.assertEqual(churn, ["GIT_CHURN\ta.py\t3"])
        self.assertEqual(single, ["GIT_CHURN\ta.py\t3"])


if __name__ == "__main__":
    unittest.main()
