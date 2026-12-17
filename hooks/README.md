# Hook examples (opt-in)

Nothing here runs until you wire it into your harness's settings. buildwithnexus reads hooks from `~/.buildwithnexus/settings.json` or a trusted project's `.buildwithnexus/settings.json`; the `.claude/` layout reads `.claude/settings.json`. Both take the matcher names below (`Bash`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit`), and bwn maps them onto its own tools.

## buildwithnexus: one command

bwn runs any script it finds in `~/.buildwithnexus/hooks/<Event>/`, for every tool call, with no settings entry. The installer puts each guard in its event's folder:

```bash
python3 scripts/install_kit.py --layout bwn --only scripts --hooks --dry-run
# expect: hooks/PreToolUse/guard_shell.py
```

Drop `--dry-run` to turn them on. Remove a file from its folder to turn that guard off. The guards ignore tools that aren't theirs: the write guard and the Unicode stripper skip reads, so wiring them to every call is safe.

## Setup by hand

1. Copy every `*.py` from `scripts/` into `~/.buildwithnexus/hooks/` (or a path you control).
2. Merge `settings.example.json` into your settings `hooks` object. Replace `${KIT_ROOT}/scripts` in each `command` with the directory you copied the scripts to. Nothing expands `KIT_ROOT` for you; it is a placeholder, not a promise.
3. The example uses `python3`. On Windows, where `python3` is often missing, change it to `python` or `py -3`. Scripts use only the Python standard library.

## What each script does

| Script | Event | Behavior |
| --- | --- | --- |
| `guard_shell.py` | PreToolUse (shell) | Blocks recursive deletes of root or home, force pushes to main, `git reset --hard`, `git clean -f` without `-n`, piping or substituting a download into a shell or interpreter, disk formats. Splits the command on `;`, `&&`, `\|\|`, `\|` outside quotes and reads each part's own arguments after `sudo` or `env`, so a quoted `git push -f` in an `echo` passes. A heredoc body is data unless a shell reads it as its script, or it is unquoted and holds `$(...)` |
| `guard_writes.py` | PreToolUse (write/edit) | Blocks writes outside the session `cwd` |
| `screen_prompt.py` | UserPromptSubmit | Exit 2 on a known key shape, or a labeled value that looks literal (quoted with no spaces or parentheses, or a long random-looking word). Other labeled values (`token: undefined`, `password = getPassword()`) get a warning on stderr and exit 0 |
| `strip_invisible.py` | PostToolUse (write/edit) | Removes zero-width spaces, bidi controls and tag characters from the file just written. Keeps line endings, a leading BOM, and joiners inside emoji and Persian or Indic words |

`screen_prompt.py` imports its key shapes from `scripts/_secret_patterns.py` (shared with `scripts/scan_secrets.py`). Keep that module in the same folder as the hook or one folder above it; `--hooks` puts it in `hooks/`.

Exit code `2` means deny (PreToolUse / UserPromptSubmit). PostToolUse hooks only add context; `strip_invisible.py` edits the file in place and always exits 0 on success.

## Tests

`python3 scripts/check_kit.py` runs `tests/test_hooks.py`, which feeds each guard the JSON a harness would. To poke one by hand:

```bash
echo '{"tool_input":{"command":"git push -f origin main"}}' | python3 scripts/guard_shell.py; echo exit:$?
# expect: exit:2
```

Exit 2 and a reason on stderr means blocked.