# Tookliberties 0.8.0

Look at your own last 30 commits in one command, and try the hooks without being stopped by what they find. Still one file, Python 3.9+, no dependencies, and no network calls in a scan unless you use `--deep`.

**New**

- **`tookliberties --recent 30`.** Reads your last 30 commits, each on its own, and lists only what is hard or impossible to undo, grouped by commit. It compares each commit with its own message, reads no agent session, writes nothing and exits 0 whatever it finds. `--json` prints everything under the schema `unasked.recent/v1`. A commit with a file of your own over 20,000 changed lines is counted as "not fully read", never as clean. On the two repositories we timed, 30 commits took about 1 and 3 seconds on a moderately busy Mac, and two to three times that under heavy load.
- **`tookliberties init --warn`.** Installs the same hooks in a mode that stops no commit, push or finished agent session: they show what they find and let the work go on. Dangerous agent commands are still refused, approvals still count only when a person gives them, and an edited pinned copy still refuses to run. `--doctor` shows which hooks only warn. Run `tookliberties init` to make them block.

**Fixed**

- **An auth check moved into a guard that runs from a route table.** When a Python check moves into a new function in the same file, and a loop runs that function before each row of a route table, the finding was "Removed auth check", hard to undo. If the source shows that the routes it protected still ask for it, it is now "Auth check moved in the same file, verify route coverage", costly to undo. It is never left out.

**What changes for you**

- That one finding no longer makes the GitHub Action comment, and no longer trips `--fail-on hard`. On 264 commits from two repositories, it was the only finding that differs from 0.7.1.
- Exit codes, the existing `--json` fields and the pull request comment format are unchanged.
- Hooks you already installed keep working, and blocking, on their old copy. Run `tookliberties init` in each repository to move them.

This release carries the file under both names, `tookliberties` and `unasked`. Download the one you want with `SHA256SUMS` into one directory and run `shasum -a 256 --ignore-missing -c SHA256SUMS` before making it executable.

This is a beta review aid. It raises false alarms: [the numbers](https://github.com/rossbuckley/tookliberties/blob/v0.8.0/README.md#what-we-have-measured). Keep your normal tests and review.
