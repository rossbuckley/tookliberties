# Tookliberties 0.9.0

Approve findings where you review them, see why a moved check is still safe or no longer is, and get hooks that stay out of the way. Still one file, Python 3.9+, no dependencies, and no network calls in a scan unless you use `--deep`.

**Approve where you review**

- **On the pull request.** A person with write access comments `/tookliberties approve <id> <reason>`. It counts for the commit and base branch that were on show, by GitHub's clock and not by the dates in the commits, so the next push needs a new look. The workflow has to run on `issue_comment` as well: [the three lines](https://github.com/rossbuckley/tookliberties/blob/v0.9.0/README.md#3-turn-it-on-silently-for-every-pull-request).
- **In the terminal.** `tookliberties approve` goes through the findings one by one. It refuses to run through a pipe, and agents may not run it.
- When a result and its test changed together, one approval covers both.

**Checks that moved**

- A removed check that now runs in a helper is costly to undo instead of hard, if the source shows that it still compares the same values, on every path, before the same work, and hands the refusal on. The report says so: `PROVEN_REFUSAL_PRESERVED`, with the steps. Python is followed across files; Rust, Go, TypeScript and JavaScript within one file.
- A guard that is still called and can no longer refuse, as in `self._guard(OPEN)`, is hard to undo: `PROVEN_GUARD_BYPASSED`.

**Commands**

- `tookliberties` on its own, in a terminal with nothing uncommitted, goes through your last 10 commits.
- `tookliberties self update` fetches a release, compares it with `SHA256SUMS`, and moves this repository's hooks to it, each in the mode it had. It downloads over HTTPS from GitHub's own hosts only, and no setting changes that.
- `tookliberties uninstall` takes the hooks out of the repository and the skill off the machine. `--uninstall-setup` used to leave the hooks, which went on stopping commits.
- `--help` shows the commands most people need, and `--help-all` every option.

**Agents**

- Commands that destroy cloud resources, clusters, buckets, databases and repositories, such as `terraform destroy`, are refused unless you asked for that by name.
- `git push --force-with-lease` to your own feature branch goes through.
- Agents may not run `approve`, `self update` or `uninstall`, or post the approval comment.

**Tests it can read**

- Rewritten expectations are also found in Java, Kotlin, C# and PHP, and in the rows of a pytest parameter table. A deleted test in those languages is reported by name.
- What it cannot compare, it names. Changed snapshots, and rewritten expectations in a language it does not read, such as Ruby, are listed as `not read`, and the verdict is `limited`, where it was `clear`.

**Fixed**

- Running `init` again after an upgrade, or going from `init --warn` to `init`, blocked your next commit when the agent settings are in Git.
- A commit or push with nothing costly to report gets one line instead of seven.
- Control characters in a diff are shown as `<U+001B>`. Printed raw, a changed line could redraw the terminal and hide what you were about to approve.
- False alarms gone: placeholder keys in test files; a check laid out over other lines; a helper that only looks up an id, taken for an auth check; a Python function that became a property of its class; migrations that only add, in `--recent`.
- A new optional parameter is costly to undo and never hard, and the report says that existing calls still work. Declarations over several lines are read too, so some that 0.8.0 passed over now appear.

**What changes for you**

- **If a program reads the JSON:** `verdict` can now be `limited`. `complete` stays `true` and the exit code does not change, but code that treats everything except `clear` as a problem will notice. `unread` and `causal_proof` are new, and the first line of `--recent` says "with nothing hard to undo" where it said "clean".
- **Coming from 0.8.0:** it has no `self update`, so install this release as you did that one. From here on, `self update` does it.
- Hooks you already installed keep working on their old copy. Run `tookliberties init` in each repository to move them.

**Known limits**

- After an approval by comment, a red check stays red until somebody re-runs it: GitHub does not attach that job to the pull request.
- The author of a pull request who has write access can approve it. If you need a second person, require a review.
- A guard moved into a helper that is itself called on one line under a new condition (`if fast { check(x)?; }`) can go unreported, as in 0.8.0.
- In Go, `return err` and `return fmt.Errorf(…)` are not recognised as refusals, so removing one is not reported as a removed check.
- A real key in a test that asserts it is redacted is not reported.

**Checked**

- 589 tests, on Python 3.9, 3.13 and 3.14.
- 1,378 commits from 13 repositories, in TypeScript, JavaScript, Python, Kotlin, Java, Ruby, PHP and Go, were read by 0.8.0 and by this version. Two findings are new at hard, both deleted tests, and both are right. Ten commits that edit Ruby expectations went from `clear` to `limited`. The false alarms that went were known beforehand, so this does not show how many are left.
- Not checked on real code: C#, and most of the PHP rules, have only run on constructed tests.

This release carries the file under both names, `tookliberties` and `unasked`. Download the one you want with `SHA256SUMS` into one directory and run `shasum -a 256 --ignore-missing -c SHA256SUMS` before making it executable.

This is a beta review aid. It raises false alarms: [the numbers](https://github.com/rossbuckley/tookliberties/blob/v0.9.0/README.md#what-we-have-measured). Keep your normal tests and review.
