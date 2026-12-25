# Tookliberties 0.7.1

Three small fixes to what the terminal and the hooks tell you. What is reported, how it is ranked, exit codes, `--json` and the pull request comment work as they did in 0.7.0. Still one file, Python 3.9+, no dependencies, and no network calls in a scan unless you use `--deep`.

**Fixed**

- **How to approve is on the finding.** In a local scan, a finding that is hard or impossible to undo now ends with the exact command a person can run to approve it, with its ID and the same scope, such as `--staged`. Before, you had to look the ID up in `--json`. Findings that can never be approved, such as credentials, do not get the line, and neither does a diff read from standard input.
- **Deleted files that git never had.** When an untracked file was deleted during a session, the `Stop` hook called it "Recoverable from git". It now says the file was untracked and git cannot restore it. Files that were tracked, or committed during the session, are still called recoverable.
- **Why pasted text is left out.** The header now says that pasted blocks are left out as untrusted, because they may carry injected instructions.

**What changes for you**

- Hooks you already installed keep working on their old copy. Run `tookliberties init` in each repository to move them.

This release carries the file under both names, `tookliberties` and `unasked`. Download the one you want with `SHA256SUMS` into one directory and run `shasum -a 256 --ignore-missing -c SHA256SUMS` before making it executable.

This is a beta review aid. It raises false alarms: [the numbers](https://github.com/rossbuckley/tookliberties/blob/v0.7.1/README.md#what-we-have-measured). Keep your normal tests and review.
