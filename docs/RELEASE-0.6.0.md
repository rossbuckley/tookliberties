# Tookliberties 0.6.0

Unasked is now called **Tookliberties**. It is the same tool, with a name that says what it looks for: the liberties your coding agent took with your code. Still one file, Python 3.9+, no dependencies, and no network calls in a scan unless you use `--deep`. The project home is [tookliberties.com](https://tookliberties.com).

**What changes for you**

- The command is `tookliberties`. To keep typing the old one, run `ln -sf tookliberties ~/.local/bin/unasked`. For something shorter, `ln -s tookliberties ~/.local/bin/tookl`.
- Hooks you already installed keep working on their old copy. Run `tookliberties --install-hook all` in each repository to move them. The new lines replace the old ones.
- `tookliberties --setup` installs the agent skill under the new name and removes the old one.
- The GitHub workflow has new text, so `--install-hook github` asks you to compare it before replacing it.
- Your saved approvals, receipts, environment variables and JSON consumers need no change. Those names stay as they were. The [full list](REFERENCE.md#renamed-from-unasked) is in the reference.

**Fixed**

- Patterns that a scanner searches for are no longer reported as if the code did them. A rule that looks for `DROP TABLE` is not a dropped table. Credentials are still reported wherever they appear.
- Deleting a test command from CI is now reported even when a shell comparison such as `test "$A" = "1"` stays behind. The two used to be taken for the same check.
- A file with megabytes on one line, such as embedded base64, no longer stalls the scan. One 2 MB line took more than ten minutes in the check for passwords in URLs. That check now takes well under a second, and still finds a password in the middle of such a line.
- `--retro` says when it ignores `--ask`. It compares each commit with that commit's own message.

This release carries the file under both names, `tookliberties` and `unasked`. Download the one you want with `SHA256SUMS` into one directory and run `shasum -a 256 --ignore-missing -c SHA256SUMS` before making it executable.

This is a beta review aid. Keep your normal tests and review.
