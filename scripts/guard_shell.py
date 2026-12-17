#!/usr/bin/env python3
"""PreToolUse guard for risky shell commands. Reads hook JSON from stdin. Exit 2 to block.

The command is split on ; && || & | and newlines, outside quotes, and each
piece is judged by its own argv after sudo, env and similar wrappers are
peeled off. So `echo "git push -f origin main"` is an echo, and
`sudo rm -rf "/"` is an rm of /. Code inside $(...), <(...), backticks,
subshells and `sh -c '...'` is judged the same way. A heredoc body is
data, unless a shell reads it as its script or it is unquoted and holds $(...).
"""
import json
import re
import shlex
import sys

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "mksh", "fish", "ash"}
INTERPRETERS = SHELLS | {"perl", "ruby", "node", "nodejs", "php"}
PYTHON = re.compile(r"^python[0-9.]*$")
DOWNLOADERS = {"curl", "wget"}
# Flags after which an interpreter runs an argument, not stdin.
CODE_FLAGS = {"-c", "-m", "-e", "-E", "-r", "--command", "--eval"}
# sudo/doas options that take a value.
SUDO_VALUE = {"-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U", "-T", "-R"}
# git options before the subcommand that take a value.
GIT_VALUE = {"-c", "-C", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
KEYWORDS = {"{", "}", "!", "if", "then", "else", "elif", "do", "while", "until", "time"}
ROOTS = {"/", "/*", "~", "~/*", "$home", "$home/*", "${home}", "${home}/*", "..", "../*"}
DRIVE = re.compile(r"^[a-z]:[\\/]*\*?$")
FETCH_SUBST = re.compile(r"(<\(|\$\(|`)\s*(?:sudo\s+)?(?:curl|wget)\b")
HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
MARK = "__heredoc"
MARKER = re.compile(MARK + r"(\d+)__")
FORK_BOMB = re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;")


def command_from(payload):
    ti = payload.get("tool_input") or {}
    return (ti.get("command") or "").strip()


def deny(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def close_paren(cmd, i):
    """Index just past the ) matching the ( at cmd[i], quotes respected."""
    depth, quote, n = 0, None, len(cmd)
    while i < n:
        c = cmd[i]
        if quote:
            if c == "\\" and quote == '"':
                i += 1
            elif c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == "\\":
            i += 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def split(cmd):
    """(pipelines, nested): each pipeline is a list of stage strings; nested
    holds the code inside $(...), <(...), (...) and backticks."""
    pipelines, cur, nested = [[]], [], []
    quote, i, n = None, 0, len(cmd)

    def end_stage():
        pipelines[-1].append("".join(cur))
        cur.clear()

    while i < n:
        c = cmd[i]
        if quote == "'":
            cur.append(c)
            quote = None if c == "'" else quote
            i += 1
            continue
        if c == "\\":
            cur.append(cmd[i : i + 2])
            i += 2
            continue
        # $(...) and backticks run inside double quotes too; <(...) and (...) only bare.
        if c == "`" or cmd.startswith("$(", i) or (not quote and (c == "(" or cmd.startswith(("<(", ">("), i))):
            if c == "`":
                j = cmd.find("`", i + 1)
                j = n if j < 0 else j + 1
                nested.append(cmd[i + 1 : j - 1])
            else:
                start = i if c == "(" else i + 1
                j = close_paren(cmd, start)
                nested.append(cmd[start + 1 : j - 1])
            cur.append(cmd[i:j] if c != "(" else " ")
            i = j
            continue
        if quote == '"':
            cur.append(c)
            quote = None if c == '"' else quote
            i += 1
            continue
        if c in "'\"":
            quote = c
            cur.append(c)
            i += 1
            continue
        if c == "#" and (not cur or cur[-1][-1:].isspace()):
            j = cmd.find("\n", i)
            i = n if j < 0 else j
            continue
        two = cmd[i : i + 2]
        prev = cur[-1][-1:] if cur else ""
        if two in ("&&", "||"):
            end_stage()
            pipelines.append([])
            i += 2
            continue
        if c == "|" and prev != ">":
            end_stage()  # next stage of the same pipeline
            i += 2 if two == "|&" else 1
            continue
        if c in ";\n" or (c == "&" and prev not in "<>" and cmd[i + 1 : i + 2] != ">"):
            end_stage()
            pipelines.append([])
            i += 1
            continue
        cur.append(c)
        i += 1
    end_stage()
    return [[s for s in p if s.strip()] for p in pipelines], nested


def argv_of(stage):
    if "\\" in stage:
        # Windows paths: keep backslashes, then drop the quotes by hand.
        try:
            parts = shlex.split(stage, posix=False)
        except ValueError:
            parts = stage.split()
        return [p[1:-1] if len(p) > 1 and p[0] == p[-1] and p[0] in "'\"" else p for p in parts]
    try:
        return shlex.split(stage)
    except ValueError:
        return stage.split()


def name_of(word):
    base = re.split(r"[\\/]", word)[-1].lower()
    return base[:-4] if base.endswith(".exe") else base


def unwrap(argv):
    """Drop sudo, env, nohup and friends, VAR=value and shell keywords."""
    i, n = 0, len(argv)
    while i < n:
        word, name = argv[i], name_of(argv[i])
        if word in KEYWORDS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word):
            i += 1
        elif name in ("sudo", "doas"):
            i += 1
            while i < n and argv[i].startswith("-"):
                flag = argv[i]
                i += 2 if flag in SUDO_VALUE else 1
                if flag == "--":
                    break
        elif name == "env":
            i += 1
            while i < n and (argv[i].startswith("-") or "=" in argv[i]):
                i += 2 if argv[i] in ("-u", "-C", "--unset", "--chdir") else 1
        elif name in ("command", "builtin", "exec", "nohup", "nice", "stdbuf", "timeout"):
            i += 1
            while i < n and argv[i].startswith("-"):
                i += 2 if argv[i] in ("-n", "-s", "-k") else 1
            if name == "timeout" and i < n:
                i += 1  # the duration
        else:
            break
    return argv[i:]


def shell_code_flag(args):
    """Index of -c, or a cluster with c in it (-lc, -ec), in a shell's args."""
    for i, arg in enumerate(args):
        if arg == "--" or not arg.startswith("-"):
            return None
        if not arg.startswith("--") and "c" in arg[1:]:
            return i
    return None


def runs_stdin(name, args):
    if name not in INTERPRETERS and not PYTHON.match(name):
        return False
    if name in SHELLS and shell_code_flag(args) is not None:
        return False
    for arg in args:
        if arg in CODE_FLAGS:
            return False
        if arg in ("-", "-s"):
            return True
        if not arg.startswith("-"):
            return False  # a script file
    return True


def check_rm(args):
    flags, targets, done = "", [], False
    for arg in args:
        if done or not arg.startswith("-") or arg == "-":
            targets.append(arg)
        elif arg == "--":
            done = True
        elif arg.startswith("--"):
            flags += "r" if arg == "--recursive" else ""
        else:
            flags += arg[1:]
    if "r" not in flags.lower():
        return None
    for target in targets:
        t = re.sub(r"/+", "/", target.strip()).lower()
        if len(t) > 1 and t.endswith("/"):
            t = t[:-1]
        if t in ROOTS or DRIVE.match(t):
            return "recursive delete of root or home"
    return None


def check_git(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_VALUE else 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1 :]
    shorts = "".join(a[1:] for a in rest if a.startswith("-") and not a.startswith("--"))
    if sub == "reset" and "--hard" in rest:
        return "git reset --hard throws away uncommitted work; git stash first, or ask"
    if sub == "clean":
        force = "f" in shorts or "--force" in rest
        dry = "n" in shorts or "--dry-run" in rest
        if force and not dry:
            return "git clean -f deletes untracked files for good; run git clean -n first, or ask"
    if sub == "push":
        refs = [a for a in rest if not a.startswith("-")]
        forced = "f" in shorts or "--force" in rest or any(r.startswith("+") for r in refs)
        default = any(r.lstrip("+").split(":")[-1].replace("refs/heads/", "") in ("main", "master") for r in refs)
        if forced and default:
            return "force push to default branch"
    return None


def check_stage(argv, raw, depth, bodies):
    name, args = name_of(argv[0]), argv[1:]
    if name in ("rm", "rmdir") and (reason := check_rm(args)):
        return reason
    if name == "git" and (reason := check_git(args)):
        return reason
    if name in ("shutdown", "reboot"):
        return f"{name} command"
    if name.startswith("mkfs"):
        return "filesystem format"
    if name == "format" and any(re.match(r"^[a-z]:$", a, re.I) for a in args):
        return "format drive"
    if name == "dd" and any(re.match(r"^of=/dev/(sd|hd|nvme|disk)", a) for a in args):
        return "raw disk write"
    if re.search(r">\s*/dev/(sd|hd|nvme|disk)", raw):
        return "raw disk write"
    if name in ("del", "erase", "rd") or (name == "rmdir" and any(a.lower() == "/s" for a in args)):
        flags = {a.lower() for a in args if a.startswith("/") and len(a) == 2}
        if (flags & {"/f", "/q", "/s"}) and any(re.match(r"^[c-z]:\\", a, re.I) or "\\windows" in a.lower()
                                                for a in args):
            return "destructive Windows tree delete"
    if (name in INTERPRETERS or PYTHON.match(name) or name in ("source", ".", "eval")) and FETCH_SUBST.search(raw):
        return "run a download in an interpreter"
    flag = shell_code_flag(args) if name in SHELLS else None
    if flag is not None and flag + 1 < len(args):
        return analyze(args[flag + 1], depth + 1, bodies)
    if name == "eval":
        return analyze(" ".join(args), depth + 1, bodies)
    return None


def cut_heredocs(cmd, bodies):
    """Take heredoc bodies out of cmd, so a quote or paren in one cannot
    unbalance the rest. Each <<WORD becomes a marker; its body and whether
    WORD was quoted go on bodies."""
    lines, out, i = cmd.split("\n"), [], 0
    while i < len(lines):
        line, ops = lines[i], []

        def mark(m, line=line, ops=ops):
            if m.start() and line[m.start() - 1] == "<":
                return m.group(0)  # <<< is a here-string, not a heredoc
            ops.append((m.group(1) == "-", bool(m.group(2)), m.group(3)))
            return f" {MARK}{len(bodies) + len(ops) - 1}__ "

        marked = HEREDOC.sub(mark, line)
        found, j = [], i + 1
        for dash, quoted, word in ops:
            k = j
            while k < len(lines) and (lines[k].lstrip("\t") if dash else lines[k]) != word:
                k += 1
            if k >= len(lines):
                found = None  # no closing line: not a heredoc after all
                break
            found.append(("\n".join(lines[j:k]), quoted))
            j = k + 1
        if not ops or found is None:
            out.append(line)
            i += 1
            continue
        bodies.extend(found)
        out.append(marked)
        i = j
    return "\n".join(out)


def substitutions(text):
    """The code inside each $(...) and backtick pair in text."""
    for m in re.finditer(r"\$\(", text):
        end = close_paren(text, m.start() + 1)
        yield text[m.start() + 2 : end - 1]
    yield from re.findall(r"`([^`]*)`", text)


def check_heredocs(argv, raw, depth, bodies):
    """A shell reading a heredoc runs it; an unquoted body still runs $(...)."""
    name = name_of(argv[0])
    args = [a for a in argv[1:] if not MARKER.fullmatch(a)]
    for n in MARKER.findall(raw):
        body, quoted = bodies[int(n)]
        if name in SHELLS and runs_stdin(name, args):
            reason = analyze(body, depth + 1, bodies)
            if reason:
                return reason
        if not quoted:
            for inner in substitutions(body):
                reason = analyze(inner, depth + 1, bodies)
                if reason:
                    return reason
    return None


def analyze(cmd, depth=0, bodies=None):
    """The reason to block cmd, or None."""
    if depth > 6 or not cmd.strip():
        return None
    if FORK_BOMB.search(cmd):
        return "fork bomb pattern"
    bodies = [] if bodies is None else bodies
    pipelines, nested = split(cut_heredocs(cmd, bodies))
    for pipeline in pipelines:
        downloaded = False
        for raw in pipeline:
            argv = unwrap(argv_of(raw))
            if not argv:
                continue
            name = name_of(argv[0])
            stdin_args = [a for a in argv[1:] if not MARKER.fullmatch(a)]
            if downloaded and runs_stdin(name, stdin_args):
                return "pipe download into an interpreter"
            downloaded = downloaded or name in DOWNLOADERS
            reason = check_stage(argv, raw, depth, bodies) or check_heredocs(argv, raw, depth, bodies)
            if reason:
                return reason
    for inner in nested:
        reason = analyze(inner, depth + 1, bodies)
        if reason:
            return reason
    return None


def main():
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)
    cmd = command_from(payload)
    if not cmd:
        sys.exit(0)
    reason = analyze(cmd)
    if reason:
        deny(f"blocked shell: {reason}")
    sys.exit(0)


if __name__ == "__main__":
    main()
