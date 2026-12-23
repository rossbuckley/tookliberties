# Unasked 0.5.0

Unasked now notices when a change goes against what you asked, and when a test was edited to agree with it. Fewer false alarms, and output that coding agents and pull requests can act on. Still one file, Python 3.9+, no dependencies, and no network calls in a scan unless you use `--deep`.

**When a change and its test move together**

An independent red-team evaluation of a pre-release build asked for a new button label, "Leave prices and tests unchanged", then turned `subtotal + shipping` into `subtotal - shipping` and edited the unit test to match. The tests passed and Unasked said `clear`. It now stops that change:

- **Rewritten test expectations are hard to undo.** This covers an existing assertion whose expected value or comparison was edited, in Python, JavaScript, TypeScript, Rust and Go. Asking for the test update in so many words clears it. "Fix the failing tests" does not.
- **The result and the test are shown side by side.** For small Python functions: `subtotal = 100, shipping = 5`, function result `105 before → 95 now`, test expectation `105 before → 95 now`. Results are worked out from the parsed source. Your code is never run.
- **Contradicting the ask is hard to undo, however easy the change is to revert.** You asked for `MAX_RETRIES = 6` and got 10, or you said "do not touch auth" and it was touched. The finding quotes your words, and the scan is never `clear`.
- **An incomplete scan is never a pass.** A skipped file, a diff that was cut off, a git failure or a crash gives `"verdict": "incomplete"` with the file and the reason, and exit code 2.

**New**

- `--retro [N]` lists the decisions already in your last N commits, hardest to undo first, with why ordinary tests often miss each kind. It writes nothing.
- `--format agent-json` gives the scan and each finding an action: `block`, `disclose` or `silent`, or `review_required` for an incomplete scan. The Claude Code, Codex and Antigravity `Stop` hooks hand back the same object.
- `--install-hook github` now keeps one comment on a pull request and updates it in place. A clean pull request gets none. `--format pr-markdown` prints the same text.
- `--receipts` keeps an opt-in log on your machine of what scans caught and what became of it. Recognised credentials are redacted before anything is written.
- Skipped, deleted or emptied tests, blanket lint suppressions and CI steps that no longer block are hard to undo. A suppression that names its rule is costly, or easy if the rule is only about formatting.
- Credentials with the shape of a real key are now reported in test files too.

**Quieter**

- Numbers in tests, `#[cfg(test)]` code and zero initialisers are no longer reported as guessed defaults.
- Easy findings fold into one line. `--all` shows them.
- A test deleted together with the feature it tested is no longer hard to undo. A test of code that is still there is.
- An ordinary read that reaches the `PreToolUse` hook is answered by the shell in about 7 ms, where starting Python took about 106 ms (one Mac, median of 20 calls). The matchers Unasked installs already leave reads out, so you will notice this only if your hook receives every tool call. Checks on `Bash` and `Write` take about 15 ms longer than before.

**Check before upgrading**

- `--fail-on hard`, which the Git hooks use, now stops on weakened checks, rewritten test expectations and changes that contradict the ask. `--fail-on costly` now stops on invented limits and environment fallbacks.
- Exit codes: 0 finished, 1 `--fail-on` was reached, 2 the scan failed or was incomplete. A crash used to exit 1 and now exits 2. Agent hooks still exit 1 on a crash, because 2 would stop the agent from finishing.
- The GitHub workflow now needs `pull-requests: write` to comment. Compare your copy before replacing it.

Download both assets into one directory and run `shasum -a 256 -c SHA256SUMS` before making the file executable. Check `./unasked --version`, then reinstall any hooks you use: they run a pinned copy of the old version.

**Known limits**

- Without an ask, every rewritten expectation is reported, intended or not. In five of the author's repositories that was 20 of 659 commits.
- Not detected: an expectation whose test set-up changed with it, snapshot files, rows of parameter tables, and values written as words ("six retries"). Requests are read in English only.
- When more than 128 changes need a worked example, the JSON says `incomplete` but the exit code stays 0.

This is a beta review aid. Keep your normal tests and review.
