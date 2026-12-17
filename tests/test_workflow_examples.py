"""workflows-examples/: checkouts drop the token, audits read the project's manifests."""
import re
import unittest
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parent.parent / "workflows-examples"


def steps_using_checkout(text):
    """Each checkout step's text, up to the next step."""
    return re.findall(r"- uses: actions/checkout@.*?(?=\n\s*- |\Z)", text, re.S)


class WorkflowExamples(unittest.TestCase):
    def test_every_checkout_drops_its_credentials(self):
        for path in sorted(EXAMPLES.glob("*.yml")):
            steps = steps_using_checkout(path.read_text(encoding="utf-8"))
            with self.subTest(file=path.name):
                self.assertTrue(steps)
                for step in steps:
                    self.assertIn("persist-credentials: false", step)

    def test_audits_read_manifests_not_the_runner(self):
        text = (EXAMPLES / "dependency-audit.yml").read_text(encoding="utf-8")
        self.assertNotIn("npm ci", text)
        self.assertIn("npm audit --package-lock-only --audit-level=high", text)
        self.assertIn("pip-audit -r requirements.txt", text)
        self.assertIn("pip-audit .", text)
        self.assertNotRegex(text, r"(?m)pip-audit\s*$")

    def test_readme_does_not_promise_a_read_only_token_everywhere(self):
        readme = (EXAMPLES / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("with a read-only token", readme)
        self.assertIn("security-events: write", readme)


if __name__ == "__main__":
    unittest.main()
