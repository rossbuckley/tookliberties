# Tookliberties 0.6.0

Unasked is now called **Tookliberties**. It is the same tool, with a name that says what it looks for: the liberties your coding agent took with your code. Still one file, Python 3.9+, no dependencies, and no network calls in a scan unless you use `--deep`. The project home is [tookliberties.com](https://tookliberties.com).

**What changes for you**

- The command is `tookliberties`. To keep typing the old one, run `ln -sf tookliberties ~/.local/bin/unasked`. For something shorter, `ln -s tookliberties ~/.local/bin/tookl`.
- Hooks you already installed keep working on their old copy. Run `tookliberties --install-hook all` in each repository to move them. The new lines replace the old ones.
- `tookliberties --setup` installs the agent skill under the new name and removes the old one.
- The GitHub workflow has new text, so `--install-hook github` asks you to compare it before replacing it.
- Your saved approvals, receipts, environment variables and JSON consumers need no change. Those names stay as they were. The [full list](REFERENCE.md#renamed-from-unasked) is in the reference.

**Fixed**

- Code that only names a danger is no longer reported as if it did it: a regex that looks for `DROP TABLE`, `"verify=False"` in a list, help text or a docstring. Strings that are run, or that hold a call such as `get(url, verify=False)`, still count.
- An auth check moved into a helper in the same file is no longer reported as removed from the routes that now run that helper, in Python, JavaScript and TypeScript. Each route is judged on its own. A route that does not run the helper is still reported, and so is every route when the helper refuses nobody, asks for less, or has its answer ignored.
- When two routes lost the same check and only one of them got the helper, the other one used to go unreported if the helper repeated the check word for word. It is now reported.
- `bin/license.py` is no longer reported as a changed licence. `LICENSE-MIT`, `COPYING.LESSER`, `NOTICE` and `UNLICENSE` now are.
- In Python tests, writing the same expected value another way (`f"ok"` to `"ok"`, `r"abc"` to `"abc"`) is no longer a rewritten expectation. Changing `1` to `True` now is one.
- Suppressions that name their rule, such as `# noqa: E402`, take one row for all files together in the report and the pull request comment. `--all` lists each one, and `--json` is unchanged apart from the order of rows with the same score.
- `token = m.group(0)` and `password = values[0]` in source code are no longer reported as hardcoded credentials. In a `.env` file, where the text itself could be the password, they still are.
- A real key inside a regex, such as `re.compile("sk_live_…")`, is now reported. Earlier versions skipped it.
- Deleting a test command from CI is now reported even when a shell comparison such as `test "$A" = "1"` stays behind. The two used to be taken for the same check.
- A file with megabytes on one line, such as embedded base64, no longer stalls the scan. One 2 MB line took more than ten minutes in the check for passwords in URLs. That check now takes well under a second, and still finds a password in the middle of such a line.
- `--retro` says when it ignores `--ask`. It compares each commit with that commit's own message.

This release carries the file under both names, `tookliberties` and `unasked`. Download the one you want with `SHA256SUMS` into one directory and run `shasum -a 256 --ignore-missing -c SHA256SUMS` before making it executable.

This is a beta review aid. Keep your normal tests and review.
