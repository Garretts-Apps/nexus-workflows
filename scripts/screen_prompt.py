#!/usr/bin/env python3
"""UserPromptSubmit: stop a prompt that holds a credential. Exit 2 to block.

A known key shape blocks. A labeled value (password = ..., token: ...)
blocks only when it looks like a literal secret: quoted with no spaces or
parentheses, or a long random-looking word. Anything else labeled gets a
warning on stderr and goes through.
"""
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# _secret_patterns.py sits beside this file, or one folder up when the
# installer has put this file in hooks/UserPromptSubmit/.
sys.path[:0] = [str(HERE), str(HERE.parent)]
try:
    from _secret_patterns import LABEL, key_hits
except ImportError:
    print(f"screen_prompt.py: _secret_patterns.py not found next to {HERE} or in its parent; prompts are not screened",
          file=sys.stderr)
    sys.exit(1)

LABELED = re.compile(r"""(?i)\b(""" + LABEL + r""")\s*[:=]\s*(?:"([^"\n]*)"|'([^'\n]*)'|(\S+))""")


def entropy(word):
    counts = {c: word.count(c) for c in set(word)}
    return -sum(n / len(word) * math.log2(n / len(word)) for n in counts.values())


def looks_real(quoted, bare):
    """A quoted literal with no spaces or parens, or a long random-looking bare token."""
    if quoted is not None:
        return len(quoted) >= 8 and not re.search(r"[\s()]", quoted)
    # Key alphabet only (no dots, brackets or $ as in process.env.X or
    # os.environ["X"]), 16+ characters, and a digit (identifiers rarely have one).
    if len(bare) < 16 or not re.fullmatch(r"[A-Za-z0-9+/=_-]+", bare) or not re.search(r"[0-9]", bare):
        return False
    classes = sum(bool(re.search(rx, bare)) for rx in (r"[a-z]", r"[A-Z]", r"[0-9]"))
    return classes >= 2 and entropy(bare) >= 3.5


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
    for m in LABELED.finditer(prompt):
        quoted = m.group(2) if m.group(2) is not None else m.group(3)
        if looks_real(quoted, m.group(4) or ""):
            deny(f"prompt may contain a credential (labeled secret: {m.group(1)}); "
                 "remove it and use env or a secret store")
    labels = sorted({m.group(1) for m in LABELED.finditer(prompt)})
    if labels:
        print(f"screen_prompt: warning: {', '.join(labels)} is followed by a value; "
              "if that value is a real secret, take it out", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()