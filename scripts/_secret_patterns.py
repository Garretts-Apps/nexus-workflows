"""Key shapes shared by scan_secrets.py and screen_prompt.py. Not a hook; nothing to run.

Each entry is (regex, slug, description). The slug is what scan_secrets.py
prints; the description is what screen_prompt.py says when it stops a prompt.
The shapes do not overlap, so one key gives one finding.
"""
import re

KEY_PATTERNS = [
    (r"\bsk-proj-[A-Za-z0-9_-]{20,}", "openai_project_key", "OpenAI project key"),
    (r"\bsk-ant-(?:api|admin)\d\d-[A-Za-z0-9_-]{20,}", "anthropic_key", "Anthropic API key"),
    (r"\bsk-(?!proj-|ant-)[A-Za-z0-9]{20,}\b", "api_key_shape", "API key shape (sk-)"),
    (r"\b[sr]k_live_[A-Za-z0-9]{20,}\b", "stripe_live_key", "Stripe live key"),
    (r"\bAKIA[0-9A-Z]{16}\b", "aws_access_key", "AWS access key id"),
    (r"\bgh[pousr]_[A-Za-z0-9]{20,}\b", "github_token", "GitHub token"),
    (r"\bgithub_pat_[A-Za-z0-9_]{22,}", "github_token", "GitHub token"),
    (r"\bxox[abposr]-[A-Za-z0-9-]{10,}", "slack_token", "Slack token"),
    (r"\bAIza[0-9A-Za-z_-]{35}", "google_api_key", "Google API key"),
    (r"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----", "private_key", "private key block"),
]
COMPILED = [(re.compile(pat), slug, desc) for pat, slug, desc in KEY_PATTERNS]

# Names that label a secret: db_password, API_KEY, client_secret, authToken.
LABEL = r"\w*(?:password|passwd|api[_-]?key|secret|token)\w*"


def key_hits(text):
    """(slug, description) for each key shape in text, once per slug."""
    seen = []
    for rx, slug, desc in COMPILED:
        if slug not in (s for s, _ in seen) and rx.search(text):
            seen.append((slug, desc))
    return seen
