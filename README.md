# unasked

Run one command on a change and get the short list of decisions nobody asked for, ranked by how hard each is to undo.

An agent hands back 2,000 changed lines. Buried in them are choices nobody made on purpose: a new dependency, a removed check, a guessed default. `unasked` reads the diff, compares it with what you asked for, and lists what is left over.

```
$ unasked --ask "Add CSV export to the reports page"

unasked  20 decisions nobody asked for, hardest to undo first

CAN'T UNDO
 1  Drops column reports.legacy_format              migrations/0007_export_audit.sql:7
      + ALTER TABLE reports DROP COLUMN legacy_format;
    Once this runs the data is gone; reverting the code does not bring it back.

HARD TO UNDO
 2  Removed auth check: `requireAdmin`                        src/routes/reports.js:18
      − router.delete('/api/reports/:id', requireAdmin, async (req, res) => {
    While this is live, requests the check used to stop get through; a revert cannot undo what they did.
 ...
+ 8 more, easier to undo: guessed defaults (3), values changed (1), ... · --all shows them
```

## Use

One file, Python 3.9+, no dependencies. Put `unasked` on your PATH.

| Command | What it reads |
| --- | --- |
| `unasked` | uncommitted changes, untracked files included (the last commit if the tree is clean) |
| `unasked main` | everything since this branch left `main`, uncommitted work included |
| `unasked A..B` | any range `git diff` understands |
| `unasked --staged` | what is staged for the next commit |
| `git diff … \| unasked -` | a diff on stdin |

Options: `--ask "…"` or `--ask-file` (what was asked), `--deep` / `--api` (see below), `--approve RANK …` (record an approval), `--setup` / `--install-hook claude|pre-commit|github` (agent skills and hooks), `-n 10` (rows shown), `--all`, `--json`, `--fail-on cant|hard|costly|easy` (exit 1 for CI), `--no-session`.

Try it on a planted example: `./demo.sh`, then run the command it prints.

## How it decides

**What counts as a decision.** Over fifty kinds, found deterministically in the diff and surrounding repository:
- **Code, data and surface:** dependencies added, removed or bumped a major version; auth checks and validation removed; schema and migration changes; endpoints, exports and CLI flags removed (with external caller blast radius when untouched files in the repo still call them); TLS, CORS and access rules loosened; credentials and secret fallbacks; env vars; guessed timeouts, limits and retries; changed values; swallowed errors; skipped or deleted tests; weakened CI; new outbound hosts and telemetry; and comments where the change admits a guess ("assuming…", "TODO", "for now").
- **Repo-local invariants & AST guard dominance:** new endpoints in an authenticated router that omit the sibling routes' auth guard; new SQL queries on a tenant-scoped table that omit `tenant_id` / `org_id`; Python guards disabled (`if False:`), boolean check calls whose return value is discarded (`has_permission(...)`), and early returns added *above* an existing auth check (cache-before-auth).
- **Agent instructions, skills, MCP servers and hidden Unicode:** direction-control characters, zero-width characters wedged inside a word and invisible tag characters, in code and agent files; changes to `CLAUDE.md`, `AGENTS.md`, `SKILL.md`, `.cursorrules` and IDE rules, and prompt-injection, pipe-to-shell or credential-harvesting directives in them; permission or sandbox bypasses in `.claude/settings.json` or `.codex/config.toml`; and `.mcp.json` servers that are new, run an unpinned `npx`/`bunx`/`uvx` package, are given `/` or a whole home directory, or carry a secret.

Moved and reformatted code is ignored, as are lockfiles, regular docs and vendored code.

**What counts as asked.** The ask comes from `--ask`, from your own messages in the latest Claude Code or Codex session for the directory, or from the pull request title and description in GitHub Actions (the header says which, and quotes it). A decision is dropped only when the ask names it. Six rules keep that from hiding things:

- Naming a thing never clears its removal or an omitted guard. "Add export to the reports page" does not excuse dropping a column of `reports`, and "Add `/api/invoices/export`" does not excuse omitting `requireAuth`. The ask has to say remove, drop, without, or similar; for a route left unguarded, that it is public; for a query without its tenant filter, that it spans tenants ("total", "across", "admin").
- Asking for a knob does not choose its value. "Add a cache TTL" leaves `ttl = 86400` on the list; "a TTL of 86400" clears it.
- Credentials, secret fallbacks, disabled TLS, open CORS, widened access, disabled auth, risky constructs, defeated guards, hidden Unicode, poisoned agent instructions and MCP servers given the whole machine are never cleared: not by a keyword, not by the model, and not by an approval. You see them even if you asked for them.
- A removed auth check is cleared only when the ask names that check and says to remove it. "Move X to Y" excuses a deleted file only when the diff shows a file of the same name added elsewhere.
- A comment, README line or other route that mentions a removed thing does not count as it still being there.
- A pull request description is written by whoever made the change, so as an ask it clears only costly and easy decisions. Anything in the top two tiers stays listed until it is fixed or approved.

When unsure, it shows the decision. A false alarm costs a glance; a wrongly hidden one is the thing this tool exists to prevent.

For a change that is already committed (`unasked A..B`, or the last commit on a clean tree), only what you said before that commit counts as the ask. A later, unrelated chat in the same directory is ignored.

**Approving a decision.** When a listed decision is intended, `unasked --approve 2 --reason "backfilled in #412"` records its id in `.unasked-approved`, or you can put the `Unasked-Approved: <id>` trailer it prints in a commit message. An approved decision stops counting towards `--fail-on` and moves to its own section.

An approval is a line of text, and the tool cannot tell who wrote it. So:

- An approval written by the change being inspected (a line it adds to `.unasked-approved`, or a trailer on one of its commits) is always printed, by name, with the words "approved inside this same change". Whoever reviews the change sees it.
- The never-cleared kinds above cannot be approved. They stay on the list and keep failing `--fail-on`.
- If you want an approval to mean a person looked, protect `.unasked-approved` the way you protect anything else: a CODEOWNERS entry or a required review.

**Hooks.** Each of these is one command, run inside the repository:

- `unasked --install-hook claude` adds Claude Code `SessionStart` and `Stop` hooks. The first records what the working tree looked like; the second compares against it and hands any unasked can't-undo or hard-to-undo decision back to the agent before its turn ends. Only what changed during the session counts, whether or not the agent committed it, and each decision is raised once. Approvals count only if they were already there when the session began. Snapshots live in `.git/unasked/` and never touch your index.
- `unasked --install-hook pre-commit` adds `unasked --staged --fail-on hard` to the git pre-commit hook, so a commit is judged on what is in it.
- `unasked --install-hook github` writes a pull-request workflow and copies this file to `.github/vendor/unasked` for it to run. In Actions, with no local session to read, the pull request title and description count as the ask, under the rule above: they clear nothing in the top two tiers.

`unasked --setup` installs a `SKILL.md` into `~/.agents/skills/unasked`, which Codex, Cursor, Gemini CLI, Copilot CLI, Windsurf / Devin Desktop and OpenClaw read themselves. For the tools that do not, it adds a link (Claude Code) or a copy (Antigravity, Hermes) in their own skills folder; Hermes gets a copy because it edits skills where it finds them. It leaves alone anything of the same name that is not its own, and clears away links an earlier version left where they are not needed. `--uninstall-setup` removes what it added. The folder locations were checked against each tool's documentation in November 2026.

**How the ranking works.** Each kind has a score in the `KINDS` table at the top of the file, with the reason it is hard or easy to reverse. Four tiers: can't undo (data destroyed, credentials committed, cloud resources removed), hard (contracts others build on, security exposure, omitted sibling or tenant guards, poisoned agent instructions), costly (dependencies, infrastructure, silent failures), easy (a one-line change). The top tier is kept for things a revert does not bring back. Edit the table if your team weighs things differently.

## `--deep`

Patterns cannot see that totals are now rounded to two decimals, or that pagination order quietly changed. `--deep` hands the ask, the pattern findings and the diff to a model and merges what comes back. It goes through the `claude` CLI when that is installed. With `--api`, or when there is no `claude` CLI, it calls a provider directly over HTTPS using whichever of `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `GEMINI_API_KEY` is set, in that order; `--model anthropic:<id>` (or `openai:`, `gemini:`) picks one explicitly. The defaults are `claude-opus-5-5`, `gpt-6.1-sol` and `gemini-3.8-flash`. The Anthropic call lets the API retry a declined request on its recommended fallback model. The model's answer is checked before it is believed:

- every finding must quote a line that is really in the diff, or it is dropped;
- "this was asked for" must quote words that are really in the ask, and those words pass the same rules as above: a removal needs words that ask for removal, a chosen knob needs its value in the quote, and the security kinds are never cleared;
- the model cannot dismiss anything in the top two tiers.

`--show-prompt` prints exactly what would be sent, and sends nothing. Without `--deep` nothing leaves your machine. If the model call fails, you still get the pattern scan and a note saying so.

## Limits

- The pattern scan is a floor, not a guarantee. It has no idea what your code means; semantic choices need `--deep` or a reviewer.
- It raises false alarms. On 200 real Homebrew commits it had never been run on, it stayed silent on 185 and reported 23 findings on the rest; by the author's reading 2 were wrong, 8 were worth a reviewer's glance and 13 were true but minor (mostly "fewer assertions" in a rewritten test).
- The checks added in 0.2 (agent files, hidden Unicode, MCP servers, missing sibling guards, defeated Python guards) were run on 715 further real commits: 400 from Homebrew and 315 from a Python project. They added five findings, all "agent instructions changed" and all true; three were cleared by the commit message. Those commits contain none of the attacks these checks exist for, so the run shows they stay quiet on ordinary work. That they catch the real thing rests on the planted cases in the tests.
- Routes that exist to be public (login, sign-up, password reset, OAuth callbacks, webhooks, `/public/…`) are not held to their siblings' guard, and an early return that refuses, redirects or answers a CORS preflight is not a bypass. Any other new route without the guard, or query without its table's tenant filter, is listed as hard to undo unless the ask names it and says it is public or spans tenants.
- The note on a removed or changed export ("still named in 3 files this change does not touch") is a name match. It cannot tell a caller from a namesake.
- A check that moves is reported as removed from where it was. That is deliberate: "still called somewhere" is not "still applied here".
- Logs and data dumps (`.jsonl`, `.ndjson`, `.log`, `.csv`, `.tsv`) are read only for leaked keys. In `.json` and `.xml` data, a URL counts as an outbound host only under a key that names an endpoint.
- A diff piped in on stdin has three lines of context, so a dependency far below its `"devDependencies": {` line is reported as a runtime dependency. Run it inside the repo to avoid that.
- The Claude Code hook compares what git would track. Ignored files are outside it, and if it is installed in the middle of a session, that session's first stop becomes its starting point. It has been run in real sessions: it handed a removed admin check back to the agent once, and stayed quiet when the request named that removal.
- `--deep` through the `claude` CLI has been run for real. The direct Anthropic `--api` call has been run against the live API too. The OpenAI and Gemini calls are tested only against a local stand-in. Their default model names were checked against each provider's own pages on 14 November 2026 and will go stale: pass `--model` when one is rejected.
- "Asked" is matched on words. An ask of "clean up the auth module" will not clear individual removals; they are listed and you decide.
- Line numbers on removed lines (marked `−`) refer to the file before the change.
- Calibrated on JavaScript/TypeScript, Python, Ruby, Go, SQL, shell and common config formats. Other languages get the language-neutral detectors only.

## Tests

```
python3 -m unittest discover -s tests
```

Each test builds a throwaway git repo, makes a change and runs the real command.
