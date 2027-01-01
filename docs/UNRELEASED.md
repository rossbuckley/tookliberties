# Unreleased, after 0.8.0

Not tagged and not published. When it is, move this to `docs/RELEASE-<version>.md`, and change the version in the file, the README and the docs.

**Setting it up and taking it out**

- Running `init` again after an upgrade, or going from `init --warn` to `init`, no longer blocks your next commit when the agent settings are in Git. 0.8.0 called its own new hook an attack that nobody could approve.
- `tookliberties uninstall` takes the hooks out of the repository and the skill off the machine. `--uninstall-setup` used to leave the hooks, which went on stopping commits.
- A commit or push with nothing costly to report gets one line instead of seven.
- `tookliberties` alone, in a terminal with nothing uncommitted, reads your last 10 commits. Scripts, hooks and any option still get the last commit.
- `tookliberties self update` fetches a release from GitHub, checks it against `SHA256SUMS`, and moves this repository's hooks to it, each in the mode it had.
- `--help` shows the commands most people need. `--help-all` shows every option.

**The guard**

- Agents are refused commands that destroy cloud resources, clusters, buckets, databases and repositories, unless you asked for that by name.
- `git push --force-with-lease` to your own feature branch is let through.
- Agents may not run `approve`, `self update` or `uninstall`, or comment `/tookliberties approve` through `gh` or `curl`.

**Test expectations**

- Rewritten expectations are also read in Java, Kotlin, C# and PHP, and in the rows of a pytest parameter table.
- Tests in those languages are known by their `@Test`, `[Fact]` and the like, so a deleted one is reported by name.
- Changed snapshots, and rewritten expectations in languages that are not read, are named. The verdict is then `limited`, where it was `clear`.

**Checks that moved**

- A removed check that now runs in a helper (Python across files; Rust, Go, TypeScript and JavaScript within one file) is costly instead of hard, with the reason. It has to compare the same values, on every path, before the same work, and hand the refusal on.
- A guard that is still called but can no longer refuse, as in `self._guard(OPEN)`, is hard to undo, and the report shows why.

**False alarms gone**

- Placeholder keys in test files, and keys that a test asserts are redacted.
- A new optional parameter is never hard to undo. It is listed as costly, and says that existing calls still work. Declarations that run over several lines are read as well, so some that 0.8.0 passed over now appear there.
- `--recent` leaves out migrations that only add. A column that must not be null and has no default is still listed.
- A check that was only laid out over other lines.
- A helper that looks up an id or an address (`getOAuthClientId`), taken for an auth check.
- A Python function that became a property of its class, reported as a broken interface with every file that says its name.

**Approving**

- `tookliberties approve` goes through the findings in a terminal. It refuses to run through a pipe.
- On GitHub, a person with write access can comment `/tookliberties approve <id> <reason>`, if the workflow also runs on `issue_comment`. It counts for the commit and base branch that were on show, by GitHub's clock and not by the dates in the commits.
- When a result and its test changed together, one approval covers both.

**If a program reads the JSON**

- **`verdict` can now be `limited`:** nothing was found, but expected results changed in a file that no rule here can read (Ruby expectations, recorded snapshots). It was `clear`. `complete` stays `true` and the exit code does not change. Code that treats everything except `clear` as a problem will notice.
- `unread`, the list of those files, is new in `--json` and in the agent directive.
- `causal_proof`, with a `verdict` and a `trace`, is new in `--json` on a removed check that went somewhere else.
- The first line of `--recent` says "with nothing hard to undo" where it said "clean".

**Security**

- `self update` downloads only over HTTPS and only from `github.com`, `api.github.com`, `objects.githubusercontent.com` and `release-assets.githubusercontent.com`, redirects included. No variable or option changes that.
- Control characters in a diff are shown as `<U+001B>`. Printed raw, a changed line could redraw the terminal and hide what you were about to approve.
- A proof never quotes a recognised key, also where the line is cut short.

**Known limits**

- A guard moved into a helper that is itself called on one line under a new condition (`if fast { check(x)?; }`) can go unreported. 0.8.0 has the same gap.
- In Go, `return err` and `return fmt.Errorf(…)` are not recognised as refusals, so removing one is not reported as a removed check.
- The author of a pull request who has write access can approve it in a comment.

**Checked**

- 1,378 commits of public projects in TypeScript, JavaScript, Python, Kotlin, Java, Ruby, PHP and Go, and of this repository, were read by 0.8.0 and by this build. What is new: two deleted Kotlin tests found by name and two exported TypeScript functions that gained a required parameter, all real; costly lines for optional parameters in wrapped declarations; and two functions that moved into a class and one deleted file, listed lower than before. Ten commits that edit Ruby expectations went from `clear` to `limited`. What went: the false alarms above. Those were known before, so this does not show how many are left. C# and most of the PHP rules have only been run on constructed tests.
