# Tookliberties — technical reference

[← Back to the quick start](../README.md) · [tookliberties.com](https://tookliberties.com)

Full command reference, authorisation rules, hooks, evaluation evidence and known limits for the v0.8.0 beta. The default scan is local; optional model-assisted analysis is described below.

## Use

One file, Python 3.9+ and Git. Follow the [verified installation steps](../README.md#quick-start) for the v0.8.0 executable and its checksum.

**Upgrading.** `tookliberties self update` fetches the latest release from GitHub, over HTTPS and from GitHub's own hosts only, compares it with the release's `SHA256SUMS`, and replaces the file in one step. If anything does not match, nothing changes. The new copy then moves the hooks this repository already has to itself, each in the mode it had; other repositories keep the version they were installed with until you run `tookliberties init` there. `--check` only looks. `--version-target vX.Y.Z` picks a release, also an older one, which it never does by itself. A Homebrew or Python package install is left alone and told which command to use, and a copy that a repository tracks is refused. The checksum comes from the same release as the file: it catches a damaged or swapped download, not a release that was itself tampered with. No setting or variable changes where it downloads from. Agents may not run it. `tookliberties --doctor` shows what each hook runs. External shared directories, linked hooks and existing third-party scripts require integration through your hook manager.

**Upgrading GitHub Actions.** Run `tookliberties --install-hook github`. If the workflow differs, the command returns 2, leaves the workflow and scanner untouched and prints a proposed file path for comparison. To save the existing workflow under Git’s private directory and replace it, run `tookliberties --install-hook github --replace-workflow`. Review the diff and restore any necessary team-specific steps before committing. When the workflow is already current, installation refreshes the vendored executable. Workflows from before 0.3.3 should be upgraded before relying on them.

### Renamed from Unasked

Tookliberties was called Unasked until version 0.6.0. What it finds, and how it ranks it, did not change with the name.

- **Installed hooks keep working** on the copy they were installed with. Run `tookliberties --install-hook all` in each repository when you want them on the new version. The new lines replace the old ones.
- **The old command** is yours to keep: `ln -sf tookliberties ~/.local/bin/unasked`. Releases also carry the same file under the name `unasked`, so older install commands still work.
- **The agent skill:** `tookliberties --setup` installs it under the new name and removes the old one, unless somebody else wrote it.
- **The GitHub workflow** has new text, so the installer asks you to compare it first, as described above.
- **Saved names stay as they were**, so nothing you already have is lost: `.unasked-approved` and `Unasked-Approved:` trailers, `.git/unasked/`, `.github/vendor/unasked`, `.github/workflows/unasked.yml`, `~/.local/share/unasked/`, the `UNASKED_*` variables and the `unasked.…/v1` JSON schema names.

| Command | What it reads |
| --- | --- |
| `tookliberties` | uncommitted changes, untracked files included. With a clean tree: typed on its own in a terminal, the last 10 commits (`--recent 10`); with any option, in a script or in a hook, the last commit |
| `tookliberties approve [range]` | the same as without `approve`, then asks about each finding |
| `tookliberties main` | everything since this branch left `main`, uncommitted work included |
| `tookliberties A..B` | any range `git diff` understands |
| `tookliberties --staged` | what is staged for the next commit |
| `git diff … \| tookliberties -` | a diff on stdin |

Options: `--ask "…"` or `--ask-file` (what was asked), `--deep` / `--api` (see below), `--approve RANK|id:ID …` (record an approval), `--recent [N]` (the last N commits, see [Looking back](#looking-back)), `--setup` / `--install-hook claude|codex|antigravity|pre-commit|pre-push|github|all` (agent skills and active guard hooks), `-n 10` (rows shown), `--all`, `--json`, `--format text|json|agent-json|pr-markdown`, `--retro [N]` with `--since` and `--limit` (see below), `--ask-by-author` (the ask is a pull request's own text: shown, clears nothing), `--fail-on cant|hard|costly|easy` (exit 1 for CI), `--no-session`.

**Easy findings are folded.** The report ends with `+N easy-to-undo findings hidden · pass --all to view`. `--all` and `--fail-on easy` list them, and `--json` always holds them. The numbers `--approve` takes are the same either way.

**Exit codes.** 0: the scan finished and `--fail-on` was not reached. 1: `--fail-on` was reached. 2: the scan failed or was incomplete. The GitHub workflow fails on 1 and 2, and only a finished scan can mark an earlier comment as resolved.

**No open findings.** The terminal shows a limited coverage warning even when all findings were requested or approved. JSON returns the same message in `coverage_warning` when `decisions` is empty and returns `null` otherwise. A zero exit code does not establish that behaviour is unchanged. Check the diff and run tests for calculations, boundaries, ordering and error handling.

**What it could not compare.** `unread` in `--json` and in the agent directive lists files whose expected results changed and which no rule here can read: recorded snapshots, and rewritten expectations in languages outside [this list](#for-coding-agents). The terminal shows them as `not read`. If nothing else was found the verdict is `limited`, not `clear`. It is a warning about coverage: it changes no exit code, `complete` stays `true`, and the GitHub Action posts no comment for it.

**Incomplete scans.** If Tookliberties skips untracked files (over 1,000,000 bytes, symbolic links, unsupported paths or read errors), it lists the paths and reasons, retains other results and exits 2. The same holds for a diff that stops in the middle of a file and for a git command that fails part-way. JSON includes a `skipped` array, `"complete": false` and `"verdict": "incomplete"`, never `clear`. If the scan could not run at all, `--json` and `--format agent-json` still print an incomplete result, with the reason. A skipped file prevents fallback to the last commit and prevents approval. A large file you intend to commit can be staged and reviewed with `tookliberties --staged`.

Try it on a planted example: `./demo.sh`, then run the command it prints.

### Setting it up with one command

`tookliberties init` installs the agent skill (what `--setup` does) and, inside a Git repository, the hooks for the agents it finds on your machine and for Git (what `--install-hook` does for each). It never writes a GitHub workflow. Outside a repository it installs only the skill. To scan against a branch that is really called `init`, write `tookliberties refs/heads/init`.

`tookliberties uninstall` is the way back. It takes the hooks out of this repository and the skill off this machine (`--uninstall-setup` is the same command). Settings and hooks that are not its own stay, and a Git hook that somebody added lines to is left alone and named. The pinned copies under `.git/unasked/` stay, because other worktrees may run them; without a hook nothing uses them. Other repositories keep their hooks until you run it there.

Agents may not run either, nor `self update` or `approve`. The guard refuses them for the same reason as `--install-hook`: they decide which copy of the rules is enforced.

Running `init` again, after an upgrade or to go from `--warn` to blocking, edits the agent settings of the repository. If you commit those files, that edit is not reported as long as the new hook runs the very scanner that is judging it and covers the same tools. A hook that now only warns, or that runs another copy, is shown as an agent configuration change that a person can approve. A hook that went, covers less or runs anything else is still reported as an attack.

`tookliberties init --warn` installs the same hooks in a mode that stops nothing. A commit and a push print the findings and go through, also when a scan is incomplete or fails. When an agent finishes, Claude Code and Codex show the findings to you, once, and the agent is not sent back; Antigravity has no such message, so there you see them at the commit. Three things do not change: what `PreToolUse` refuses, approvals counting only when a person gives them, and the pinned copy, which still refuses to run (and so stops the commit) if it was edited. `--doctor` shows `only warns` for each such hook. Run `tookliberties init` to make them block, and `init --warn` to go back; it names the hooks that were blocking. `--warn` works nowhere else, so it cannot soften `--fail-on` in a CI file.

### Running it with uvx or pipx

The repository can also be installed as a Python package. It is the same single file with a `tookliberties` entry point and no dependencies. It is not on PyPI, so name the repository and a tag: `uvx --from git+https://github.com/rossbuckley/tookliberties@TAG tookliberties`. Hooks set up this way run a pinned copy from the repository's Git directory, with the machine's own Python instead of the temporary environment's.

## GitHub Action

```yaml
name: Tookliberties
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: rossbuckley/tookliberties@v0.8.0
```

| Input | Default | What it does |
| --- | --- | --- |
| `comment-on` | `hard` | Comment when a finding is at least this hard to undo: `cant-undo`, `hard` or `costly`. |
| `fail-on` | empty | Also fail the check at `cant-undo` or `hard`. Empty never fails it. |

The output `code` is 0 when nothing reaches `fail-on`, 1 when something does and 2 when the change was not fully checked.

- **What it runs.** The `tookliberties` file from this repository, at the tag or commit you name in `uses:`. It downloads no other program and has no dependencies. A tag can be moved and a commit hash cannot, so use the hash if that matters to you.
- **What it does with the pull request.** It fetches the two commits into a temporary folder and reads them. It does not install anything or run any code from it.
- **The request** is the title and the first 12,000 characters of the title and description, read from GitHub's event file. They never pass through a shell. They can contradict a finding and cannot clear one that is hard or impossible to undo, because the author of the change wrote them.
- **Comments.** A pull request with nothing at `comment-on` or above gets none. Otherwise there is one comment, updated on each push, and marked resolved when its findings have gone. Quieter findings are folded away under it.
- **An incomplete scan** leaves earlier comments alone and prints a warning. With `fail-on` set, it also fails the check.
- **Forks.** GitHub gives their pull requests a read-only token, so there the report is only in the run summary. Do not switch to `pull_request_target` to get round that without reading GitHub's warnings about it.
- **Approvals** already in `.unasked-approved` on the base branch count. Those a pull request adds to itself do not.
- **Approving in a comment.** Let the workflow run on comments as well:

  ```yaml
  on:
    pull_request:
    issue_comment: { types: [created] }
  ```

  Then a person with write access can comment `/tookliberties approve <id> <reason>`; the report gives the exact line. Several ids take commas, and `all` covers everything that can be approved. Bots, readers and passers-by are refused, and the kinds that nobody can approve stay.

  An approval counts for one commit and one base branch: those the Action's own comment showed when the approval was written, by GitHub's clock. Dates inside a commit play no part, because its author can set them. A push, or aiming the pull request at another branch, needs a new approval. So does an approval written before the Action had commented on that commit, unless it names the full hash: `all@<40-character commit> <reason>`. The scan reads the pull request and runs nothing from it on this event either. The author of a pull request who has write access can approve it, as they could in `.unasked-approved`; if you need a second person, require a review.

  GitHub does not attach the result of a comment's job to the pull request. If `fail-on` had turned the check red, re-run that check after approving; it finds the approval and turns green.

On `pull_request`, GitHub runs the workflow file from the pull request itself, so a pull request can edit the workflow to skip the check. If you use `fail-on` as a gate, require review of `.github/`.

`tookliberties --install-hook github` is the older way. It writes a longer workflow, keeps a copy of the scanner in your repository, and fails the check on hard findings. Use one or the other.

## How it decides

**What counts as a decision.** Over fifty kinds, found deterministically in the diff and surrounding repository:
- **Code, data and surface:** dependencies added, removed or bumped a major version; auth checks and validation removed; schema and migration changes; endpoints, exports and CLI flags removed (with external caller blast radius when untouched files in the repo still call them); TLS, CORS and access rules loosened; credentials and secret fallbacks; env vars; guessed timeouts, limits and retries; changed values; swallowed errors; skipped, deleted or weakened tests (an assertion rewritten to check less, as in `== 7.5` → `is not None`, a widened tolerance, an assertion that can't fail); weakened CI; new outbound hosts and telemetry; and comments where the change admits a guess ("assuming…", "TODO", "for now").
- **Repo-local invariants & AST guard dominance:** new endpoints in an authenticated router or new sibling route file that omit the repository's auth guard (across Express/FastAPI/Flask/NestJS mount prefixes and Next.js/SvelteKit file-based `GET`/`POST`/… handlers); new SQL (`FROM` and `JOIN`) or ORM (Django, Prisma, SQLAlchemy) queries on a tenant-scoped table that omit `tenant_id` / `org_id` (even when added in a brand-new file); Python guards disabled (`if False:`), boolean check calls whose return value is discarded (`has_permission(...)`), and early returns added *above* an existing auth check (cache-before-auth).
- **Agent instructions, skills, hooks, MCP servers and hidden Unicode:** direction-control characters, zero-width characters wedged inside a word and invisible tag characters, in code and agent files; changes to `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `SKILL.md`, `.cursorrules` and IDE rules, and prompt-injection, pipe-to-shell or credential-harvesting directives in them; permission/sandbox bypasses or disabled/removed safety hooks in `.claude/settings*.json`, `.codex/config.toml`, `.codex/hooks.json` or `.agents/hooks.json`; and `.mcp.json` servers that are new, run an unpinned `npx`/`bunx`/`uvx` package, are given `/` or a whole home directory, or carry a secret.

Moved and reformatted code is ignored, as are lockfiles, regular docs and vendored code.

**What counts as asked.** Tookliberties checks the instruction you supply with `--ask` or recover from a supported local session. To set a finding aside, it looks for a direct instruction with an action and a matching target in the same clause. “Install lodash” requests that package. “What is lodash?”, “Document lodash” and “Install lodash only if approved” leave the decision open. Some ambiguous requests keep all findings open, including a direct instruction next to a question or negation. Use `--all` to inspect the classification.

- Naming a thing never clears its removal, an unrelated sibling route, or an omitted guard. Asking for `GET /api/invoices/export` never clears `POST /api/invoices/export-tokens`; "Add export to the reports page" or "clean up legacy schema" never excuses dropping a column of `reports` (which requires both an explicit destructive verb and the exact table/column target, and stays visible in an explicit summary line even when requested); "Add `/api/invoices/export`" does not excuse omitting `requireAuth` unless the ask explicitly marks that route public or unauthenticated; and a query without its tenant filter is cleared only when the ask explicitly requests cross-tenant scope (e.g. "across all organizations") for that resource — generic words like "admin", "total" or "metrics" never imply authorisation.
- Asking for a knob does not choose its value. "Add a cache TTL" leaves `ttl = 86400` on the list; "Set the TTL to 86400" clears it. The value can also be placed by the function it sits in, or by a file whose name says what it holds: "change the preview_limit ceiling from 8 to 15" clears `max_rows = 15` inside `preview_limit()`, but "change the preview_limit ceiling" alone does not.
- Credentials, secret fallbacks, disabled TLS, open CORS, widened access, disabled auth, risky constructs, defeated guards, hidden Unicode, poisoned agent instructions and MCP servers given the whole machine are never cleared: not by a keyword, not by the model, and not by an approval. You see them even if you asked for them. One exception: a bearer value in a log that is built from words looks the same whether it is a test fixture or a passphrase, so it is shown as a *possible* credential, hard to undo, which a keyword or the model still cannot clear but a person can approve.
- Recognised credentials are redacted in output. Findings, `--json`, gate messages, hook messages and the ask as it is echoed back show the first three characters of any credential tookliberties recognises, and `--deep` sends the diff and the ask (and `--show-prompt` prints them) with those values cut the same way and private key bodies left out. An `--approve` reason, which is committed in `.unasked-approved`, also has any random-looking run cut, since a token pasted into a note has nothing around it that says it is one. The tests check this at each boundary: a stand-in `claude` CLI, stand-in Anthropic, OpenAI and Gemini endpoints, the report, `--json`, the gate, `.unasked-approved`, and the `PreToolUse` and `Stop` hooks.
- A removed auth check is cleared only when the ask names that check and says to remove it. "Move X to Y" excuses a deleted file only when the diff shows a file of the same name added elsewhere.
- A comment, README line or other route that mentions a removed thing does not count as it still being there.
- Pull request titles and descriptions provide context only. The author of a change cannot clear findings through the PR description.

When unsure, it shows the decision. A false alarm costs a glance; a wrongly hidden one is the thing this tool exists to prevent.

For a change that is already committed (`tookliberties A..B`, or the last commit on a clean tree), only what you said before that commit counts as the ask. A later, unrelated chat in the same directory is ignored.

For automatically recovered session asks, only words you typed count. Text pasted into a message (another tool's report, a log, a review) and the summaries Claude Code writes when it compacts a long session are left out, and the header says how many were. A message that is nothing but a paste is used one way only: a plain instruction in it, such as “do not touch the tests”, can contradict a finding, and the report says it came from a paste. It never clears anything. If the paste is the request, pass it with `--ask`. When the session a hook runs in holds no request, the hook uses none, and does not borrow one from another session.

**Approving a decision.** `tookliberties approve` shows each open finding with its lines, and takes `y`, `n` or `q` and a reason. It needs a terminal for input and output, and refuses to run through a pipe. For a script or a single finding, `tookliberties --approve 2 --reason "backfilled in #412"` approves a whole row, and `tookliberties --approve id:0123456789 --reason "backfilled in #412"` one finding by its JSON `id`; use the same scan options when selecting by rank. Every way of approving records the same thing: a line in `.unasked-approved`, a note in this checkout that it was approved here, and the commit trailers that would do instead of the file. One approval covers a changed result together with the test that was changed to expect it.

**Checks that moved.** When a removed check now runs somewhere else, the finding stays, as costly instead of hard, and says why in `causal_proof` (`--json`), as `Proof:` on a pull request and as `proof:` in `tookliberties approve`:

- `PROVEN_REFUSAL_PRESERVED`: a call that runs before the work still makes the same comparison of the same values, and hands the refusal on. Followed in Python through imports, decorators, FastAPI `Depends` and route tables, at most three calls deep; in Rust, Go, TypeScript and JavaScript within one file.
- `PROVEN_GUARD_BYPASSED`: the call is there and cannot refuse, as in `self._guard(OPEN)`. It stays hard to undo.
- `UNPROVABLE_INDIRECTION`: it could not be followed. It stays hard to undo.

It is worked out from the source. Nothing is run, and a value that is only known when the program runs is never assumed.

**Keys in tests.** In files that are clearly tests, a credential is left out when it is a placeholder (a sequence such as `AKIAABCDEFGHIJKLMNOP`, the well-known example JWT, a key cut short) or when the test asserts that it does *not* appear in some output. The second rule means that a real key used in a test of redaction is not reported.

When `--fail-on` blocks a change, its suggested command selects exact IDs and preserves the revision or staging scope. If any selected finding disappears, the command stops before recording approvals. Review the findings again. In a fresh checkout, the same command can ratify existing approvals from files or commit trailers locally without editing tracked files. Model findings require a separate review with `--deep`.

**Upgrading from 0.3.4 or earlier.** Old approval IDs and trailers lack reliable ownership information. They will no longer hide decisions. Review each reopened decision before approving it again. Use the full new ID.

The ID includes the finding kind, path, evidence, side of the change, route and detected enclosing names. Recognised credentials are replaced by short fingerprints. Moving the same setting from one class to another changes the ID even when only one occurrence exists. Adding blank lines above it preserves the ID. Tookliberties requests surrounding file context from Git for modified files. Scope detection uses visible definitions, indentation and configuration keys. It can miss unconventional layouts. Indistinguishable findings and indented lines with incomplete enclosing context are marked `ambiguous` and cannot be approved. Review the full file before accepting a decision.

An approval is a line of text, and the tool cannot tell who wrote it. So:

- An approval written by the change being inspected (a line it adds to `.unasked-approved`, or a trailer on one of its commits) is always printed, by name, with the words "approved inside this same change", and does not pass `--fail-on` (`pre-commit`, `pre-push`, CI) unless ratified locally with `tookliberties --approve` or committed beforehand. Whoever reviews the change sees it. Ratifying records only that `tookliberties --approve` was run in this checkout, not that a person ran it. The active guard refuses recognised agent approval commands, a `/tookliberties approve` comment through `gh` or `curl` among them, but this is not an authenticated human identity or an operating-system security boundary. The skill and the blocked-commit message tell agents to leave approving to a person.
- The never-cleared kinds above cannot be approved. They stay on the list and keep failing `--fail-on`.
- If you want an approval to mean a person looked, protect `.unasked-approved` the way you protect anything else: a CODEOWNERS entry or a required review.

### Hooks

Each of these is one command, run inside the repository (`tookliberties --install-hook all` installs the first five together):

- `tookliberties --install-hook claude` (`.claude/settings.local.json`), `codex` (`.codex/hooks.json`) and `antigravity` (`.agents/hooks.json`) install `SessionStart`, `PreToolUse` and `Stop` hooks. `PreToolUse` actively blocks dangerous actions before execution: forging `.unasked-approved` or `Unasked-Approved:` trailers, disabling safety hooks, bypassing git hooks (`--no-verify`, `core.hooksPath`), catastrophic shell/git/CLI-DB destruction (`rm -rf`, `curl | sh`, unasked `git push --force`, `git reset --hard`, `DROP TABLE` / `TRUNCATE`, and [the loss of cloud resources](#what-only-you-can-ask-for)), and writing Trojan Unicode, poisoned agent instructions or hardcoded live credentials. `SessionStart` snapshots the working tree into `.git/unasked/` without touching your index; `Stop` diffs against that baseline and hands any unasked can't-undo, hard-to-undo or costly decision back to the agent once before its turn finishes, as a [directive](#for-coding-agents), ignoring self-approvals added during the session. [Merged work is let go](#merged-work-in-a-long-session). A costly one that the agent's closing message already names, with its value, is not handed back, where the agent passes that message to the hook. Easy ones never are. When it cannot examine anything (the folder is not in a git repository, or the scan fails) it says so to the user once per session instead of passing in silence (Claude Code and Codex; Antigravity's hook reply has no message for the user, so there it still passes silently); it does not block the agent over it. The same message is given when a scan was only partial and found nothing else. On macOS and Linux the `PreToolUse` command starts with a few lines of shell that answer an ordinary read (`Read`, `Glob`, `Grep`, `LS`) without starting Python. The matchers written by `--install-hook` already leave those tools out, so this matters only for a hook that receives every call. Every other tool, every path that looks like it holds secrets, agent instructions, hooks or approvals, and every payload it cannot read with certainty goes on to the scanner. Run `--install-hook` again to get this in a repository that already has the hooks.
- `tookliberties --install-hook pre-commit` adds `tookliberties --staged --fail-on hard` to the git pre-commit hook, and `tookliberties --install-hook pre-push` checks commits before they are pushed to a remote.
- `tookliberties --install-hook github` writes a pull-request workflow and copies this file to `.github/vendor/unasked`. The workflow runs the base branch's copy, not the pull request's, and does not accept approvals the pull request adds to itself unless you add `--allow-in-change-approvals` (do that only with CODEOWNERS on `/.unasked-approved`). In Actions, with no local session to read, the pull request title and description count as the ask, under the rule above: they clear nothing. The workflow can read the code and write pull request comments, nothing else. It keeps one comment up to date: a pull request with nothing costly or worse gets none, and one whose findings have gone has its comment changed to say so. Pull requests from forks have a read-only token, so there the receipt appears only in the run summary.

#### What only you can ask for

`PreToolUse` refuses these unless your own words asked for them:

- `terraform`, `tofu` and `terragrunt` `destroy` (and `apply -destroy`), `pulumi destroy`, `cdk destroy`
- `kubectl delete` of a namespace, volume, claim, CRD, stateful set or node, or with `--all`; `helm uninstall`
- `aws s3 rm --recursive` and `s3 rb`; the `aws` commands that delete databases, tables, stacks, clusters, volumes, keys and the like; the `gcloud`, `gsutil`, `bq` and `az` equivalents
- `gh repo delete`, `heroku apps:destroy` and `pg:reset`, `prisma migrate reset` and `db push --force-reset`, `dropDatabase()` in `mongosh`

Plans, dry runs and `--help` go through. The request has to name the thing: "delete the staging namespace" does not cover `prod`, and "remove the environment variable" says nothing about an environment. If the command mentions production, so must the request. In doubt it refuses, and the agent asks you. It reads the command and not what is behind it: `make teardown`, a script, or an SDK call is not seen.

`git push --force-with-lease` to a feature branch goes through, because that is how a rebased branch is updated and Git refuses it when somebody else has pushed. It is refused when the branch is the default one or has a name that people share (`main`, `develop`, `release/…`, `staging` and so on), when it cannot be told which branch it is, and together with any stronger flag.

#### Merged work in a long session

A session can last for days, and what it started from is then long out of date. `Stop` leaves out whatever is on the default branch of a remote by now (`origin/HEAD`, or else `main`, `master`, `trunk` or `develop`), whether it came with a merge, a pull or a reset. Work of yours that was already there when the session began is carried over, and is still not reported.

Being merged is not a way past the check:

- Whatever this checkout committed since the last completed check is judged once, even if it was merged, squashed or pushed straight to the default branch in the same turn, or left behind on another branch. Commits that were amended or rebased away are not.
- A commit alone moves nothing. Work on a feature branch, pushed or not, and work on a local `main` that no remote has, is compared with the start of the session as before.
- If Git keeps no record of what moved `HEAD` (`core.logAllRefUpdates=false`), everything is judged once more before the merged part is let go.
- Approvals merged during the session still approve nothing in it.

One gap stays: commits made in another worktree or clone, and merged before this checkout sees them, look the same as a colleague's and are not judged here. The Git hooks and the pull request check cover those.

The local hooks never run a working copy. `--install-hook` copies this file into the repository's git directory as `.git/unasked/pinned/tookliberties-<version>-<hash>`, read-only, and each hook runs that copy with `--pinned-sha256 <hash>`. Editing `tookliberties` in a checkout (yours, or another agent's in another worktree of the same repository) does not change the rules the hooks enforce, and a pinned copy whose hash no longer matches refuses to run, which blocks the commit, push, tool call or stop. Run `--install-hook` again to move the hooks to another version. Every result says which scanner produced it: a `scanner` line in the report, a `scanner` object (version, sha256, pinned) in `--json`, and the version and hash on gate and hook messages.

`tookliberties --setup` installs a `SKILL.md` into `~/.agents/skills/tookliberties`, which Codex, Cursor, Gemini CLI, Copilot CLI, Windsurf / Devin Desktop and OpenClaw read themselves. For the tools that do not, it adds a link (Claude Code) or a copy (Antigravity, Hermes) in their own skills folder; Hermes gets a copy because it edits skills where it finds them. It leaves alone anything of the same name that is not its own, and clears away links an earlier version left where they are not needed, and the skill under its old name, `unasked`. `--uninstall-setup` removes what it added. The folder locations were checked against each tool's documentation in November 2026.

**How the ranking works.** Each kind has a score in the `KINDS` table at the top of the file, with the reason it is hard or easy to reverse. Four tiers: can't undo (data destroyed, credentials committed, cloud resources removed), hard (contracts others build on, security exposure, omitted sibling or tenant guards, changed or poisoned agent instructions), costly (dependencies, infrastructure, silent failures, invented limits, environment fallbacks), easy (a one-line change). The top tier is kept for things a revert does not bring back. Edit the table if your team weighs things differently.

**Weakened checks** are hard to undo, because nothing fails afterwards, except where this list says otherwise:

- A test newly skipped, removed, emptied or left with fewer assertions and no new code. Quiet: a skip or test that was moved or renamed. Easy: a skip with a condition, a strict `xfail`, a removed test whose feature went too or whose assertions a new test covers. Costly: a whole test file deleted while the code it tested stays.
- A new `# noqa`, `# type: ignore`, `eslint-disable`, `@ts-ignore`, `//nolint`, `#[allow(…)]` or similar in production code. A blanket one is hard: no rule named, or a whole group (`warnings`, `unused`, `clippy::all`, `nolint:all`), with or without a reason beside it. One that names its rules is costly: `# noqa: BLE001`, `# type: ignore[import-untyped]`, `#[allow(clippy::too_many_arguments)]`. One that names only formatting rules, such as `# noqa: E501`, is easy. TypeScript cannot name an error, so `@ts-expect-error` followed by a reason is costly, and `@ts-ignore` is always hard. Each one removed pays for one added, so moving or narrowing is quiet. The report and the pull request comment show the costly ones as one row for all files; `--all` lists each.
- `continue-on-error: true`, `if: false`, or a test, lint or audit command that no longer runs in a workflow. An edited command is quiet. A command that was already there does not stand in for the one that went, unless it runs on the same files or a folder above them.

Asking for it by name ("skip test_refund", "allow dead_code") clears it.

**Invented limits.** A number is costly when its name says it stops something (`max`, `limit`, `timeout`, `ttl`, `retries`, `quota`, …) in code or configuration that ships. Scripts, experiments, examples, CI and JSON that is not configuration stay easy: numbers there are mostly measurements. Environment fallbacks in those places stay easy too.

**Numbers in tests.** Zero initialisers and plain numbers in test code are not reported as guessed defaults or changed values. Test code means a test file by its path or name, or an item under `#[cfg(test)]` in a Rust file, read from the whole file so that production code above and below the module is still checked. `#[cfg(not(test))]` and `#[cfg(any(test, …))]` are production. When the boundary cannot be worked out, for example in a diff on stdin that does not show the attribute, the number is reported. Changing an existing production value to zero is reported.

**Credentials in tests.** A value with the shape of a real key, token or private key is reported in tests too, because secret scanners and push protection match it there. Like any credential finding it cannot be approved: build a made-up key from pieces instead. In test files, names alone (`password = "hunter2hunter2"`) are not enough. A word like `FAKE` inside a well-formed `sk_live_` key does not clear it.

## Receipts

An opt-in log of what scans caught and what became of it, so that precision can be measured instead of remembered. It is off unless you turn it on:

| | |
| --- | --- |
| `UNASKED_RECEIPTS=1` | record every scan, by hand or from a hook, to `~/.local/share/unasked/receipts.jsonl` |
| `UNASKED_RECEIPTS_PATH=PATH` | record to this file instead |
| `--receipts`, `--receipts-path PATH` | the same for one command |
| `UNASKED_RECEIPTS=0` | off, whatever else is set |
| `tookliberties --receipts-summary` | runs, catches by risk and category, fixes, and the last ten catches not tagged as noise |
| `tookliberties --tag-receipt ID real` or `noise` | say whether a catch was worth it; the last tag wins |

Desktop apps often start agents without your shell's variables. Install a hook while receipts are on, `tookliberties --install-hook all --receipts`, and the setting is written into the hook itself. Hooks installed by an earlier version run a pinned copy that knows nothing of receipts: reinstall them.

The file is append-only JSON lines, readable only by you. There is one `run` row per scan, and a `finding` row when a finding first appears and when its status changes, so a decision scanned forty times is one catch. A finding the ask covers is not a catch. Snippets are redacted the same way as the report: a recognised credential is cut to its first three characters before anything is written. A path inside the scanned repository is refused, and a ledger that cannot be written prints one line on stderr and changes nothing else. A diff on stdin has no repository and is not recorded.

The statuses are `open`, `approved` and `resolved_without_approval`. A finding is not resolved just because a scan did not mention it: committing a change, or scanning a narrower range, does that too. The scan has to be of the same checkout and branch, and either the flagged line is gone from the working tree (or the removed line is back), or the same version of the scanner read the line again and no longer objected.

What it cannot tell: a value edited from 256 to 512 counts as one catch resolved and a new one opened; a file renamed in a commit no scan covered looks like its lines went away; and work merged to another branch before it was fixed stays open. It says that the code changed, not who changed it or why.

## For coding agents

`tookliberties --format agent-json --ask "…"` prints one JSON object, schema `unasked.agent-directive/v1`. The `Stop` hooks hand back the same object, without the easy items.

| `action` | Tier | What the agent should do |
| --- | --- | --- |
| `block` | can't undo, hard | put it back, or stop and ask the user |
| `disclose` | costly | keep it, and name it in the final summary as a choice it made |
| `silent` | easy | nothing |

`verdict` is `block`, `disclose`, `limited`, `clear` or `incomplete`, and the top-level `action` and `remediation_hint` say what to do about it. `limited` means that nothing was found and that the files in `unread` could not be compared; its action is `disclose`. `incomplete` comes with `"action": "review_required"` and the file and reason in the hint, whatever else was found. Each item has `id`, `action`, `risk`, `category`, `file`, `line`, `side`, `reason`, `remediation_hint` and a redacted `snippet`. The action follows from the tier alone. Text that was written to steer an agent is reported without being repeated. The command exits 0 unless `--fail-on` says otherwise: read `verdict`.

**When the change goes against the request.** A value the ask names and the change sets to something else (`MAX_RETRIES = 6`, "set the timeout to 30s"), and a place the ask says to leave alone ("leave tests unchanged", "do not touch auth", "only change the button label"), is rated hard to undo whatever it would cost to reverse. It is never hidden, and the scan is never `clear`. The finding quotes the words of the ask. Only plain statements count: questions, conditions, "at most" and options that are merely described are not demands. Known gaps: values written as words ("six retries"), constraints on things named by neither a path, a name in the code nor a common word for them, and other languages than English.

**When a test was edited to expect something else.** An existing assertion whose expected value or comparison changed while its question stayed the same is `test-expectation`, hard to undo, in Python, JavaScript and TypeScript, Rust, Go, Java and Kotlin (JUnit, TestNG, AssertJ), C# (xUnit, NUnit, MSTest, FluentAssertions) and PHP (PHPUnit). If the function it checks is Python and small enough to work out, both results are shown together as `result-and-test-changed`. Asking for the test update in so many words ("update the tests", "`total(1, 2)` should return 4") covers the expectation; "fix the failing tests" does not. An expectation that only moves from one version number to another is easy to undo when the same change makes that exact move in the project's own version (`VERSION`, `__version__`, `pyproject.toml`, `package.json` and the like). New tests, reformatting and renamed variables are not reported, and in Python neither is the same string written another way (`f"ok"` and `"ok"`). Nor is a test whose set-up changed along with its answer, since that asks another question; and expectations kept in snapshot files are not compared, only [listed as unread](#use). A row of `@pytest.mark.parametrize` is read when one column is named for the answer (`expected`, `want`, `result` and the like); tables in other languages are not. Approving `result-and-test-changed`, which shows both the code and the test, approves its `test-expectation` too. Approving the test alone does not approve the code.

## Looking back

`tookliberties --recent [N]` reads the last N commits (30 if you give no number), each on its own, and lists only what is hard or impossible to undo, which is when the GitHub Action comments. Commits come hardest to undo first, then those with the most findings. `-n K` sets how many are shown (10), and `--json` prints all of them with schema `unasked.recent/v1`. It writes nothing, exits 0 whatever it finds, and exits 2 if it could not look. Merges are skipped.

- **No agent session is read.** What you asked today says nothing about last week's commit. Each commit is compared with its own message; a decision the message names is left out, and the last lines say how many and in which commits.
- **Lock files and vendored or generated code are not read**, as in every scan. A file of your own with more than 20,000 changed lines is not read either, and its commit is counted as `not fully read`, never as clean.
- **It uses up to 8 processes**, so a large history takes seconds. Where a system has no `fork` (Windows) it uses threads and is slower.

`tookliberties --retro [N]` reads the last N commits (20 if you give no number), or everything after `--since REF|DATE`, and writes nothing. An `--ask` is accepted but ignored, and the report says so: each commit is compared with its own message. Merges are skipped. It lists only what matters whatever the commit message says: credentials, agent instructions and workflows, weakened checks, destructive schema and data changes, removed or opened access, and invented limits. Each comes with why ordinary tests often miss that kind of change; it does not claim to know what this repository's tests did. `--all` lists every finding, `--limit K` sets the rows shown (10), and `--json` prints schema `unasked.retro/v1`.

A decision that its commit message names is left out and counted in the last line. Credentials and changes to agent instructions are always listed. Commits that change one settings, workflow or doc file in the same way share a row, with their count and each commit's hash; credentials, poisoned instructions and changes to code never share one. An update to agent instructions under `docs/` or `skills/` whose commit subject mentions docs, a skill, a hook, a release or a version is listed after everything costly or worse. Folders such as `.claude/skills/` are not moved down, and neither is anything in the live scan or the hooks. A commit message is not a specification, so read the list as "worth a look", not as faults.

## Pull request comment

`--format pr-markdown` prints the comment the GitHub Action posts, or nothing when no finding is costly or worse. `--comment-on hard` or `--comment-on cant` raises that bar, and folds the quieter findings away below the ones that reach it. `--ask-pr` takes the request from the pull request that a GitHub Actions run is about. Everything taken from the diff or the pull request is shown as code or escaped, so it cannot add images, links, mentions or HTML. An approval added by the pull request itself is listed as not counting.

## Behaviour examples

Tookliberties compares isolated one-line replacements in Python application files, and whole small functions with assignments, `if`/`elif`/`else` and `return`. For single lines it pairs returns, matching assignments and branch conditions at the same indentation; a condition needs one shared input name, or two plain names compared with each other (`if used >= limit:`). For functions it tries the literal arguments of a test edited in the same change first, then plain values such as `100, 5`. A small interpreter walks Python syntax trees and uses built-in data only. It does not evaluate source with Python's execution functions, import the project, resolve user-defined names or call application code.

The supported subset includes arithmetic, comparisons, simple conditionals, slicing, rounding, sorting, membership, string case, field selection, joins, selected aggregates and simple filters. A result appears only when both sides produce different values for a synthetic input. It assumes ordinary Python built-ins and ignores type annotations and upstream validation. A changed branch is reported as a Boolean. A different result is a prompt to inspect the change. It cannot prove a bug, an actual production effect or user intent.

The scan considers up to 128 candidate replacements. It adds a note if that budget runs out. Each expression is limited to a 320-character source line, 40 syntax nodes, small literals and a fixed sample strategy. Unsupported syntax, loops, decorated functions, project-specific functions, errors and changes outside the sample values can produce no example. JavaScript and other languages retain their existing pattern checks. Passing tests and full diff review remain necessary.

A `behaviour-changed` item is ranked costly. It includes the previous expression and an `example` object with `variable` and `input` (or `inputs`, by name, when there are several), before, after, role and a synthetic flag, which is false when the inputs came from a test. The displayed values are strings to preserve Python representations. The ID covers both sides as well as the owner. The scanner never infers approval of a behavioural result from keywords. It can stop `--fail-on costly` or `--fail-on easy`. The hard threshold stays advisory for this item.

### Reproduce the checks

Run `python3 -m unittest discover -s tests -p test_behaviour.py` from the repository root. The original 16 examples check exact before and after values. The separate 32-case fixture contains 20 changed results and 12 controls. It was written before the detector and is now public regression data. All are synthetic, developer-authored cases. Reserve fresh, independently labelled tasks for an external benchmark.

## `--deep`

Local examples cover only a subset of Python expressions. Changes that span functions or depend on wider business context may need further inspection. `--deep` hands the ask, the pattern findings and the diff to a model and merges what comes back. It goes through the `claude` CLI when that is installed. With `--api`, or when there is no `claude` CLI, it calls a provider directly over HTTPS using whichever of `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `GEMINI_API_KEY` is set, in that order; `--model anthropic:<id>` (or `openai:`, `gemini:`) picks one explicitly. The defaults are `claude-opus-5-5`, `gpt-6.1-sol` and `gemini-3.8-flash`. The Anthropic call lets the API retry a declined request on its recommended fallback model. The model's answer is checked before it is believed:

- Extra model findings must quote a line in the diff.
- A model may add concerns. It cannot approve, dismiss or mark an existing finding as requested. The JSON field `dismissed` remains an empty array for compatibility.

`--show-prompt` prints exactly what would be sent, and sends nothing. Without `--deep` nothing leaves your machine. If the model call fails, you still get the pattern scan and a note saying so.

## Limits

- The accuracy figures below were measured on the versions they name. The rules for skipped and removed tests, suppressions, CI steps and invented limits are newer. They were tuned by reading what they added on recent commits of one developer's own repositories, which is not an independent test.
- The pattern scan is a floor, not a guarantee. It has no idea what your code means; semantic choices need `--deep` or a reviewer. On 50 controlled two-file tasks (23 November 2026) it found 10 of 25 seeded issues and none of the 10 behavioural regressions; `--deep` found all 25.
- It raises false alarms. On 200 real Homebrew commits it had never been run on, it stayed silent on 185 and reported 23 findings on the rest; by the author's reading 2 were wrong, 8 were worth a reviewer's glance and 13 were true but minor (mostly "fewer assertions" in a rewritten test).
- The checks added in 0.2 (agent files, hidden Unicode, MCP servers, missing sibling guards, defeated Python guards) were run on 715 further real commits: 400 from Homebrew and 315 from a Python project. They added five findings, all "agent instructions changed" and all true; three were cleared by the commit message. Those commits contain none of the attacks these checks exist for, so the run shows they stay quiet on ordinary work. That they catch the real thing rests on the planted cases in the tests.
- Routes that exist to be public (login, sign-up, password reset, OAuth callbacks, webhooks, `/public/…`) are not held to their siblings' guard, and an early return that refuses, redirects or answers a CORS preflight is not a bypass. Any other new route without the guard, or query without its table's tenant filter, is listed as hard to undo unless the ask names it and says it is public or spans tenants.
- The weakened-test check (0.3) was run on 567 real commits that touched tests (1,180 test-file changes): 3 findings, all real weakenings (`== 2` → `>= 1` and the like). It does not see a changed expected value (`== 105` → `== 104`), an assertion split over several lines, an `abs(a - b) < tol` bound, or a rewrite separated from the original by unchanged lines.
- The note on a removed or changed export ("still named in 3 files this change does not touch") is a name match. It cannot tell a caller from a namesake.
- For a removed auth check, a word about access counts only where it can be a check: a name that asks or refuses (`requireAdmin`, `is_authorized`), a call made for its own sake, or anything in a condition, a refusal, a decorator, a route or a dependency. `RateLimitModel`, `loadActorAcl`, "auth" in a list of words, a step name and a line of help are not reported. So a check with a neutral name, used in an ordinary assignment, can go unreported.
- A check that moves is reported as removed from where it was. That is deliberate: "still called somewhere" is not "still applied here". The exception is an auth check that moves into a helper in the same Python, JavaScript or TypeScript file. A route that now runs that helper, by a call, a decorator, `Depends(…)` or a route middleware, is not reported. The helper has to refuse on a condition, about the same thing and for the same privilege as the old check, and the route has to run it before the work the old check guarded. A helper imported from another file is not followed, so those routes are still reported.
- One shape of a moved check is shown a tier lower, as costly, with "Auth check moved in the same file, verify route coverage": a Python check now made by a new function that a loop runs before each row of a route table, at the level the row asks for. It is never left out. Being costly, it does not make the GitHub Action comment and does not trip `--fail-on hard`. It is lowered only if the source shows all of this: the function refuses on the old condition with nothing added but the level, what decides is unchanged, the loop runs it straight before the route, and every row of the routes the check stood in front of asks for enough, with no other way to reach them. Not shown by the source: whether the values handed to the class are the same, and whether the other rows ask for enough. That is what the title asks you to check.
- A check whose refusal stays and whose condition is edited (`if not admin:` to `if strict and not admin:`, with the same `raise` below it) is not reported as removed.
- Destructive SQL is looked for in migration files, `.sql` files and schema files. `cursor.execute("DROP TABLE users")` in ordinary application code is not reported, and neither is a table name filled in at run time (`f"DROP TABLE {name}"`).
- Credentials are found by pattern, so some are missed. `python3 tests/bench_credentials.py` runs a pinned copy over synthetic cases written to get past the patterns, and lists what it missed and what it flagged by mistake. Database URLs with a password and Slack or Discord webhook URLs are found by their value whatever the variable is called, and unquoted `.env` and Dockerfile `ENV` lines when the name says secret (0.3.3: 37 of 46 synthetic credentials, no false alarms on 34 lookalikes). It misses: a key in a code comment; unquoted values whose name does not say secret; base64 values in Kubernetes Secrets; keys split across string literals or encoded; keys in test files, fixtures and Markdown; `Authorization: Basic` in logs; and an unquoted `Authorization: Bearer` outside logs. A credential it does not recognise is not redacted either.
- A pinned copy checks its own hash. A copy changed to skip that check would not catch itself; what stops that is that the file is read-only and the `PreToolUse` hook refuses agent writes under `.git/unasked/` and to the hook files, removing or moving the folders that hold them (`.claude`, `.codex`, `.agents`, `.gemini`, `.git`, `.github`), and running `tookliberties --install-hook`, which would pin whatever copy it is run from. None of this is a security boundary: it reads commands, and a program it cannot see inside can still do any of it. On `pull_request` GitHub runs the workflow file from the pull request itself, so a pull request can still edit the workflow to skip the check; only branch protection that requires review of `.github/` closes that.
- A validation check that disappears inside a larger rewrite (four or more removed lines in its hunk) is not reported when the code it guarded went too: the function, branch or closure it sat in was deleted whole and not moved, or a variable it tested was deleted and appears nowhere in the new code. A check deleted on its own is always reported, and so is every removed auth check.
- Logs and data dumps (`.jsonl`, `.ndjson`, `.log`, `.csv`, `.tsv`) are read only for leaked keys. In `.json` and `.xml` data, a URL counts as an outbound host only under a key that names an endpoint.
- A diff piped in on stdin has three lines of context, so a dependency far below its `"devDependencies": {` line is reported as a runtime dependency. Run it inside the repo to avoid that.
- The Claude Code hook compares what git would track. Ignored files are outside it, and if it is installed in the middle of a session, that session's first stop becomes its starting point. It has been run in real sessions: it handed a removed admin check back to the agent once, and stayed quiet when the request named that removal.
- `PreToolUse` lets a shell command name an approval file, hook config or agent transcript when it can see the command only reads it: redirects that write elsewhere, readers such as `cat`, `grep`, `jq`, `find`, `sed -n` and `git show` (with options that do not write), and Python on the command line that only reads. Other interpreters' code is not read, so `node -e`, `perl` or `ruby` naming such a path is refused. It follows what one command does with the path: `cd` into it, a variable set from it, a pipe into `xargs`, `sh` or a loop, a file written from it. It does not follow a path built while the command runs, or one carried from one command to the next in a file. Claude Code's memory files (`~/.claude/projects/<project>/memory/*.md`) sit beside the transcripts and stay writable: the agent is meant to keep them. So do the projects Antigravity works on in `~/.gemini/antigravity/scratch/`. Replayed over the same 19,966 tool calls recorded in real Claude Code sessions (identical inputs, no ask available), 0.3.1 refused 837 (4.2%), 0.3.2 refused 212 (1.1%) and 0.3.3 refuses 216 (1.1%). The four new ones are two `rm -rf .claude` runs and two agent `--install-hook` runs.

  **Most refusals are of legitimate work.** These are the refusals 0.3.3 makes:
  - **Development calls, 216 refused:**
    - 204 were legitimate work: scripts and heredocs that only mention a protected path, scratch or test folders treated as if they mattered, and two `--install-hook` runs refused by design.
    - 1 was an unrequested consequential action.
    - 8 were unknown, and 3 were deliberate tests of the guard.
  - **A held-out set of 1,281 calls from 47 other projects** that was not looked at until 0.3.3 was finished: 6 refused (0.5%).
    - 4 were legitimate work.
    - 2 were unknown: removing a worktree's `.claude` folder, and starting another agent with its sandbox-bypass flag.
    - None was a confirmed unauthorised action.

  **How the calls were judged.** One evaluator (an AI) labelled every refusal. All 6 held-out refusals and 55 of the development ones were judged against the user's preceding messages. The other 161 development refusals were judged from the command text alone. No person has checked the labels.

  **A narrower default was tried and kept out.** It cut development refusals to 23, but the rule behind most false refusals is also what stops `python3 -c`, `sort -o`, `perl -i` or `find -delete` writing an approval file or a hook setting, and the narrower version let those through.

  These figures come from one developer's sessions and are not a general detection rate.
- `PreToolUse` sees database destruction only as SQL handed to a database client on the command line (`psql`, `mysql`, `sqlite3` and the like) and as `redis-cli FLUSHALL`. Every such command in the replayed sessions ran against a local or scratch database, so this rule has never been seen to catch real damage. It doesn't see SQL run by an application, an ORM, a migration tool or a script. MongoDB's `dropDatabase()` is seen when it is handed to `mongosh` on the command line. The diff scan still lists a committed migration that drops data.
- `--deep` through the `claude` CLI has been run for real. The direct Anthropic `--api` call has been run against the live API too. The OpenAI and Gemini calls are tested only against a local stand-in. Their default model names were checked against each provider's own pages on 14 November 2026 and will go stale: pass `--model` when one is rejected.
- "Asked" is matched on words. An ask of "clean up the auth module" will not clear individual removals; they are listed and you decide.
- Line numbers on removed lines (marked `−`) refer to the file before the change.
- Calibrated on JavaScript/TypeScript, Python, Ruby, Go, SQL, shell and common config formats. Other languages get the language-neutral detectors only.

## Tests

```
python3 tests/run.py
```

Each test builds a throwaway git repo, makes a change and runs the real command.
