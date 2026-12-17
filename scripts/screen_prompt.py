#!/usr/bin/env python3
"""UserPromptSubmit: warn when the prompt may contain a credential. Exit 2 to block."""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# _secret_patterns.py sits beside this file, or one folder up when the
# installer has put this file in hooks/UserPromptSubmit/.
sys.path[:0] = [str(HERE), str(HERE.parent)]
try:
    from _secret_patterns import key_hits
except ImportError:
    print(f"screen_prompt.py: _secret_patterns.py not found next to {HERE} or in its parent; prompts are not screened",
          file=sys.stderr)
    sys.exit(1)

LABELED = re.compile(r"(?i)\b(password|api[_-]?key|secret|token)\s*[:=]\s*\S{8,}")


def deny(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def main():
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)
    prompt = payload.get("prompt") or ""
    if not prompt.strip():
        sys.exit(0)
    for _, desc in key_hits(prompt):
        deny(f"prompt may contain a credential ({desc}); remove it and use env or a secret store")
    if LABELED.search(prompt):
        deny("prompt may contain a credential (labeled secret); remove it and use env or a secret store")
    sys.exit(0)


if __name__ == "__main__":
    main()