# Unreleased, after 0.8.0

Not tagged and not published. When it is, move this to `docs/RELEASE-<version>.md`, and change the version in the file, the README and the docs.

**Setting it up and taking it out**

- Running `init` again after an upgrade, or going from `init --warn` to `init`, no longer blocks your next commit when the agent settings are in Git. 0.8.0 called its own new hook an attack that nobody could approve.
- `tookliberties uninstall` takes the hooks out of the repository and the skill off the machine. `--uninstall-setup` used to leave the hooks, which went on stopping commits.
- A commit or push with nothing costly to report gets one line instead of seven.
- `--help` shows the commands most people need. `--help-all` shows every option.

**The guard**

- Agents are refused commands that destroy cloud resources, clusters, buckets, databases and repositories, unless you asked for that by name.
- `git push --force-with-lease` to your own feature branch is let through.

**Test expectations**

- Rewritten expectations are also read in Java, Kotlin, C# and PHP, and in the rows of a pytest parameter table.
- Tests in those languages are known by their `@Test`, `[Fact]` and the like, so a deleted one is reported by name.
- Changed snapshots, and rewritten expectations in languages that are not read, are named. The verdict is then `limited`, where it was `clear`.

**False alarms gone**

- A check that was only laid out over other lines.
- A helper that looks up an id or an address (`getOAuthClientId`), taken for an auth check.
- A Python function that became a property of its class, reported as a broken interface with every file that says its name.

**Approving**

- When a result and its test changed together, one approval covers both.

**If a program reads the JSON**

- `verdict` can now be `limited`. Code that treats everything except `clear` as a problem will notice.
- `unread` is new in `--json` and in the agent directive.
- The first line of `--recent` says "with nothing hard to undo" where it said "clean".

**Checked**

- 939 commits of public projects in TypeScript, JavaScript, Python, Kotlin, Java, Ruby, PHP and Go, and of this repository, were read by 0.8.0 and by this build. The differences: the false alarms above went (one commit each); two deleted Kotlin tests were found or named better, both real; ten commits that edit Ruby expectations went from `clear` to `limited`. The false alarms were known before, so this does not show how many are left. C# and most of the PHP rules have only been run on constructed tests.
