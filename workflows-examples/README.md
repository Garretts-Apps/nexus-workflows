# CI examples (opt-in)

Copy workflows into `.github/workflows/` and tune triggers. They use upstream actions; nothing runs until you enable them in GitHub.

| File | Purpose |
| --- | --- |
| `secret-scan.yml` | TruffleHog on push and pull_request |
| `dependency-audit.yml` | Ecosystem audits via matrix (Node, Rust, Python) |
| `codeql-analysis.yml` | CodeQL init/analyze for JavaScript and Python (add `java-kotlin` and a build step if you need it) |

All three run on `ubuntu-latest`. The token is read-only (`contents: read`) except in `codeql-analysis.yml`, whose job needs `security-events: write` to upload results. Every checkout sets `persist-credentials: false`, so the token is not left in `.git/config` for later steps. Every `uses:` is pinned to a full commit SHA with a version comment, and the audit tools in `dependency-audit.yml` are pinned to exact versions. Dependabot does not read workflow files in this folder, so refresh the pins by hand when you copy them.