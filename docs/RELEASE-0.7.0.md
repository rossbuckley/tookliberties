# Tookliberties 0.7.0

A GitHub Action in one line, one command to set up a machine, and fewer false alarms. Still one file, Python 3.9+, no dependencies, and no network calls in a scan unless you use `--deep`.

**New**

- **A GitHub Action.** `uses: rossbuckley/tookliberties@v0.7.0` checks a pull request against its own title and description. It says nothing on a clean one, keeps to one comment on others, and marks that comment resolved when a later push fixes it. It fails the check only if you set `fail-on`. [How it works](https://github.com/rossbuckley/tookliberties/blob/v0.7.0/docs/REFERENCE.md#github-action).
- **`tookliberties init`** installs the agent skill and, inside a repository, the agent and Git hooks. Agents may not run it.
- **`uvx` and `pipx`.** The same file can be run as a package.
- `--ask-pr` takes the request from the pull request in GitHub Actions. `--comment-on cant|hard|costly` sets what is worth a comment.

**Fixed: reported less**

- **Words about access.** A removed name or string that only mentions authorisation, such as `RateLimitModel`, `loadActorAcl`, a step called "Set up npm auth" or `"has_permission"` in a list, is no longer a removed auth check. Checks, decorators, middleware and permission classes still are.
- **Long sessions.** The `Stop` hook no longer hands back work that has been merged since the session began. Whatever the session committed itself is still judged once, even if it was merged in the same turn. [The details](https://github.com/rossbuckley/tookliberties/blob/v0.7.0/docs/REFERENCE.md#merged-work-in-a-long-session).
- A test expectation that only follows the project's own version number is easy to undo, not hard.
- Reading a hook settings file or the approvals file in a loop, a condition or a heredoc is no longer refused. Writing one still is.
- Calls, URLs and made-up words taken for credentials; `DROP CONSTRAINT` taken for a dropped column; a base class taken for a parameter; new line endings; a new folder that brings its own licence.

**Fixed: reported now**

- A test job deleted from CI was missed when a similar job for another folder stayed.
- A request that was only pasted into the agent was ignored. Its instructions can now be contradicted. It still excuses nothing.
- A session without a request no longer borrows one from another session.
- Work committed during a turn and left on another branch is judged at the end of that turn.

**What changes for you**

- Hooks you already installed keep working on their old copy. Run `tookliberties init` in each repository to move them.
- A `Stop` takes about a tenth of a second longer.

This release carries the file under both names, `tookliberties` and `unasked`. Download the one you want with `SHA256SUMS` into one directory and run `shasum -a 256 --ignore-missing -c SHA256SUMS` before making it executable.

This is a beta review aid. It raises false alarms: [the numbers](https://github.com/rossbuckley/tookliberties/blob/v0.7.0/README.md#what-we-have-measured). Keep your normal tests and review.
