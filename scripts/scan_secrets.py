#!/usr/bin/env python3
"""Report likely secret patterns in text files. Stdlib only; read-only.

Prints path:line:label, and :test after it for hits in test files and
fixtures, which are listed last.
"""
import argparse
import re
import sys
from pathlib import Path

# The key shapes live beside this file; -I runs drop the script's folder from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _secret_patterns import LABEL, key_hits  # noqa: E402

SKIP_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    "target",
    "vendor",
    ".venv",
    "venv",
    "__pycache__",
    "coverage",
    ".next",
}
# A labeled secret is a literal value, not code: `api_key = "..."` counts,
# `client_secret: Option<String>` and `let secret = dir.join("keys")` do not.
QUOTED = re.compile(r"(?i)\b(" + LABEL + r""")["']?\s*[:=]\s*["']([^"'\s]{8,})["']""")
# Config files also hold bare values: API_KEY=abc123... on a line of its own.
BARE = re.compile(r"(?i)^\s*(?:export\s+)?[\"']?(" + LABEL + r""")["']?\s*[:=]\s*([^\s"'#$<{\[][^\s"']{7,})\s*$""")
CONFIG_SUFFIX = {".env", ".ini", ".cfg", ".conf", ".properties", ".yaml", ".yml", ".toml"}
# A placeholder is the whole value, not a word inside it: "your-key-here"
# and "<token>" are placeholders, "Zq8mockQ7" is not.
PLACEHOLDER = re.compile(
    r"(?i)^(?:your[_-]?.*|<.*>|\$\{.*\}|\$\(.*\)|\*+|x{3,}|\.{3,}"
    r"|(?:example|sample|dummy|fake|mock|placeholder|redacted|changeme|change_me|replace_?me)(?:[_.-].*)?)$"
)
# A key named for a location (token_url, secret_path) holds a URL or a path.
LOCATION_KEY = re.compile(r"(?i)(url|uri|endpoint|path|file|dir|host)")
LOCATION_VALUE = re.compile(r"(?i)^(?:[a-z][a-z0-9+.-]*://|/|\./|\.\./|~/)")
# Fake keys belong in tests; a hit there is listed, but after the real ones.
TEST_DIRS = {"test", "tests", "__tests__", "spec", "fixtures", "test-fixtures", "testdata", "__fixtures__"}
TEST_NAME = re.compile(r"(?i)(^test_|_test\.|\.test\.|\.spec\.|_tests?\.rs$)")


def is_config(path: Path) -> bool:
    return path.suffix.lower() in CONFIG_SUFFIX or path.name.startswith(".env")


def is_test(rel: str) -> bool:
    parts = rel.split("/")
    return bool(TEST_DIRS & set(p.lower() for p in parts[:-1])) or bool(TEST_NAME.search(parts[-1]))


def labeled(line: str, config: bool) -> bool:
    for pattern in (QUOTED, BARE) if config else (QUOTED,):
        match = pattern.search(line)
        if not match:
            continue
        key, value = match.group(1), match.group(2)
        if PLACEHOLDER.match(value):
            continue
        if LOCATION_KEY.search(key) and LOCATION_VALUE.match(value):
            continue
        return True
    return False


def iter_files(root: Path):
    root = root.resolve()
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        if any(p in SKIP_DIRS for p in path.relative_to(root).parts):
            continue
        try:
            if b"\0" in path.read_bytes()[:4096]:
                continue
        except OSError:
            continue
        yield path


def scan(root: Path):
    findings = []
    for path in iter_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = path.relative_to(root).as_posix()
        config, test = is_config(path), is_test(rel)
        for i, line in enumerate(text.splitlines(), 1):
            hits = [slug for slug, _ in key_hits(line)]
            if not hits and labeled(line, config):
                hits.append("labeled_secret")
            for label in hits:
                findings.append((test, rel, i, label))
    return findings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true")
    parser.add_argument("paths", nargs="*", type=Path)
    args = parser.parse_args()
    roots = args.paths or [Path.cwd()]
    all_f = []
    for root in roots:
        if not root.exists():
            print(f"missing: {root}", file=sys.stderr)
            return 2
        root = root.resolve()
        base = root if root.is_dir() else root.parent
        all_f.extend(scan(base))
    # Real files first; test and fixture hits after, marked so.
    for test, rel, line, label in sorted(all_f):
        print(f"{rel}:{line}:{label}" + (":test" if test else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())