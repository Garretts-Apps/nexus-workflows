#!/usr/bin/env python3
"""PostToolUse: strip invisible Unicode from a written file. Stdlib only; Windows-safe."""
import json
import os
import sys
import unicodedata
from pathlib import Path

# Zero-width space, word joiner, and a byte order mark anywhere but the start.
STRIP = {0x200B, 0x2060, 0xFEFF}
BIDI = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))
TAG = set(range(0xE0000, 0xE007F + 1))
# Zero-width joiner and non-joiner build emoji (a family, a flag) and are
# spelling in Persian and Indic scripts. They stay between two non-ASCII
# letters, marks or symbols, and go anywhere else (inside an ASCII name).
JOINERS = {0x200C, 0x200D}


def joinable(ch):
    return ord(ch) > 0x7F and unicodedata.category(ch)[0] in "LMS"


# Tools that write files, by the names harnesses use. A payload with some
# other tool_name (a read, a search) is none of this guard's business.
WRITE_TOOLS = {
    "write", "edit", "multiedit", "notebookedit",
    "write_file", "edit_file", "multi_edit", "create_file", "remove_path", "move_path", "create_dir",
}


def is_write(payload):
    name = str(payload.get("tool_name") or "").lower()
    return not name or name in WRITE_TOOLS


def scrub(text):
    out = []
    for i, ch in enumerate(text):
        cp = ord(ch)
        if cp == 0xFEFF and i == 0:
            out.append(ch)  # a leading BOM is the file's encoding mark
            continue
        if cp in JOINERS:
            if 0 < i < len(text) - 1 and joinable(text[i - 1]) and joinable(text[i + 1]):
                out.append(ch)
            continue
        if cp in STRIP or cp in BIDI or cp in TAG:
            continue
        out.append(ch)
    return "".join(out)


def main():
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)
    if not is_write(payload):
        sys.exit(0)  # after a read, leave the file alone
    ti = payload.get("tool_input") or {}
    fp = ti.get("file_path") or ti.get("notebook_path") or ti.get("path")
    if not fp:
        sys.exit(0)
    cwd = Path(payload.get("cwd") or os.getcwd())
    path = Path(fp)
    if not path.is_absolute():
        path = cwd / path
    if not path.is_file():
        sys.exit(0)
    # newline="" both ways: CRLF stays CRLF. open() rather than
    # Path.read_text/write_text, whose newline argument needs 3.10 or later.
    try:
        with open(path, encoding="utf-8", newline="") as f:
            raw = f.read()
    except (OSError, UnicodeDecodeError):
        sys.exit(0)
    cleaned = scrub(raw)
    if cleaned != raw:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(cleaned)
    sys.exit(0)


if __name__ == "__main__":
    main()