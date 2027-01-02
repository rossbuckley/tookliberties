<div align="center">

# Tookliberties

### The tests pass. Did the agent change what they check?

**Checks what your coding agent changed against what you asked, and hands back the rest:<br>rewritten test expectations, dropped checks, CI jobs switched off, changes that go against the request.**

<sub>Tookliberties was called Unasked until version 0.6.0. [What changes for you](docs/REFERENCE.md#renamed-from-unasked)</sub>

[![Release](https://img.shields.io/github/v/release/rossbuckley/tookliberties?style=flat-square)](https://github.com/rossbuckley/tookliberties/releases/latest) [![Tests](https://github.com/rossbuckley/tookliberties/actions/workflows/tests.yml/badge.svg)](https://github.com/rossbuckley/tookliberties/actions/workflows/tests.yml) [![Python](https://img.shields.io/badge/Python-3.9%2B-blue?style=flat-square)](#quick-start) [![License](https://img.shields.io/github/license/rossbuckley/tookliberties?style=flat-square)](LICENSE)

One file. No dependencies. No account, no API key, and no model reading your code.

[Try it on your repo](#1-try-it-in-30-seconds-on-your-own-repository) · [See a real catch](#a-real-pull-request) · [Put it on your agent](#2-put-it-on-your-agent) · [Add it to your pull requests](#3-turn-it-on-silently-for-every-pull-request) · [What we have measured](#what-we-have-measured) · [Technical reference](docs/REFERENCE.md) · [tookliberties.com](https://tookliberties.com)

</div>

---

A coding agent changes the behaviour and edits the test to match. Or a test job keeps failing, so the job goes. Every check that is left is green, and the description doesn't mention it.

Tookliberties reads the diff next to the request and lists those changes first, hardest to undo at the top. It works in three places:

- **While the agent works,** it refuses commands that destroy what no revert brings back (`terraform destroy`, deleting a namespace, a bucket or a database, a forced push to `main`) unless you asked for that by name. `--force-with-lease` on your own rebased branch goes through.
- **When the agent says it is done,** it hands back anything serious that you did not ask for, to undo or to explain, before you read a line.
- **On the pull request,** it says nothing unless something is hard to undo.

## A real pull request

**The one failing test job was deleted.** [allenai/molmospaces#207](https://github.com/allenai/molmospaces/pull/207) upgrades Python and MuJoCo. One check, `data-generation-curobo-tests`, [failed three times in a row](https://github.com/allenai/molmospaces/commit/47a138c33952d9e2ba1e035b5ae689b36537fad7/checks). A reviewer [pointed to](https://github.com/allenai/molmospaces/pull/207#issuecomment-6701535535) the expected door positions. The [last commit](https://github.com/allenai/molmospaces/commit/3d157a9864523d404613954b9f559da1b728a946) removed that job, everything left was green, and the pull request was merged eleven minutes later. The description does not mention it. It was [reverted the next day](https://github.com/allenai/molmospaces/pull/238) because of the door positions.

It was written with a coding agent. Tookliberties was run on it afterwards. The output is from the released 0.6.0, shortened to the finding.

```console
$ gh pr diff 207 --repo allenai/molmospaces | tookliberties -

HARD TO UNDO
 1  CI step removed: `python -m pytest mlspaces_tests/data_generation_c…`
    .github/workflows/ci.yaml:369
      − python -m pytest mlspaces_tests/data_generation_curobo/ -v --tb=short -x \
    Whatever this step caught now merges silently until someone notices it is gone.
```

It is the only finding that high in 17 changed files. Run inside a full clone, 0.6.0 missed it, because a similar job for another folder was still there. That is fixed in 0.7.0.

**Most pull requests are not like this.** We ran the final 0.7.0 code on 50 public pull requests it had never seen, from 42 repositories. It had nothing serious to say about 46 of them. On the other four it raised six findings: three accurate and three false alarms. None of the four was hiding anything. The one above came from a separate search of 734 pull requests, many of them chosen because they were later reverted. [All the numbers](#what-we-have-measured).

## Quick start

### 1. Try it in 30 seconds on your own repository

Inside any Git repository, with [uv](https://docs.astral.sh/uv/):

```bash
uvx --from git+https://github.com/rossbuckley/tookliberties tookliberties --recent 30
```

or with Homebrew:

```bash
brew install rossbuckley/tap/tookliberties
tookliberties --recent 30
```

It reads your last 30 commits, one by one, and shows only what is hard or impossible to undo: rewritten test expectations, dropped guards, silenced checks, leaked keys. It installs no hooks, changes no files, and sends nothing anywhere. This is part of what it says about this repository (two more commits are left out here):

```console
$ tookliberties --recent 30
scanned 30 commits in 1.2s · 3 commits with decisions to check · 27 with nothing hard to undo

a0dcfc7  2026-12-25  Show how to approve, and say when git has no copy
  HARD TO UNDO  Rewritten test expectation: `Repo(TheAsk.BEFORE, TheAsk.AFTER).run("--no-color", se…
                tests/test_tookliberties.py:3881
                − self.assertIn("left out, not your own words: 2 context summaries and 3 pasted b…
                + self.assertIn("left out as untrusted, may carry injected instructions: 2 contex…
```

That one was intended. A finding is a decision to check, not a fault: [about four in ten are false alarms](#what-we-have-measured). [How it reads history](docs/REFERENCE.md#looking-back).

### 2. Put it on your agent

Homebrew installs the command, as above. Without it (macOS/Linux; Git and Python 3.9+ required), this checks the published checksum before making the file executable:

```bash
(
  set -eu
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  cd "$tmp"
  curl -fsSLO https://github.com/rossbuckley/tookliberties/releases/download/v0.9.0/tookliberties
  curl -fsSLO https://github.com/rossbuckley/tookliberties/releases/download/v0.9.0/SHA256SUMS
  shasum -a 256 --ignore-missing -c SHA256SUMS
  mkdir -p "$HOME/.local/bin"
  install -m 755 tookliberties "$HOME/.local/bin/tookliberties"
)
export PATH="$HOME/.local/bin:$PATH"
```

Run it inside a repository that an agent has just changed. With nothing uncommitted, it goes through your last 10 commits instead:

```bash
tookliberties
```

It finds your request in local Claude Code, Codex and Antigravity sessions. You can also give it:

```bash
tookliberties --ask "Fix the login timeout without changing authentication"
```

To have every commit, push and finished agent session checked, run this **yourself**, inside the repository:

```bash
tookliberties init --warn
```

It installs the agent skill, and hooks for Git and for the agents it finds on your machine. They show what they find and let the commit, the push and the agent go on. When you trust it, make the same hooks strict:

```bash
tookliberties init
```

Now a commit or push with something hard to undo is stopped, and an agent gets anything serious that you did not ask for handed back to fix or explain. In both modes agents are refused a short list of dangerous commands, and may not approve findings or change the hooks. A clean commit gets one line. Hooks can interrupt legitimate work, and they are not a security boundary. [What the hooks do and refuse](docs/REFERENCE.md#hooks).

After that, three commands are enough:

- **`tookliberties approve`** goes through what it stopped, in your terminal: one keystroke and a reason each.
- **`tookliberties self update`** fetches the latest release, compares it with the published checksum, and moves this repository's hooks to it. Installed with Homebrew, it tells you the `brew` command instead.
- **`tookliberties uninstall`** takes out the hooks and the skill, and leaves hooks that somebody else wrote.

### 3. Turn it on silently for every pull request

Add `.github/workflows/tookliberties.yml`. The last line is the whole of it, the rest is what every workflow needs:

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
      - uses: rossbuckley/tookliberties@v0.9.0
```

That is all. Nobody on the team has to install anything.

- **It stays silent on clean pull requests.** It comments only when something is hard or impossible to undo, keeps to one comment, and marks that comment resolved when a later push fixes it.
- **The title and description are the request.** They are read automatically. If the change goes against them, the comment quotes the words. They can never excuse a serious finding, because the author wrote them.
- **It does not fail the check** unless you add `with: { fail-on: hard }` or `fail-on: cant-undo`.
- **It runs the file in this repository at the tag you pin**, downloads nothing else, and never runs code from the pull request. To pin harder, use the commit hash in place of the tag.

**Approve it where you review it.** Put this in place of `on: pull_request`, and anyone with write access can comment `/tookliberties approve <id> <reason>`. It counts for that commit only: the next push needs a new look.

```yaml
on:
  pull_request:
  issue_comment: { types: [created] }
```

[All the options, and how forks are handled](docs/REFERENCE.md#github-action).

**No findings does not mean no bugs.** Review the diff and run your tests as usual.

## See a changed result

**A constructed ten-second example, not a live incident.** An agent is asked to change only a button label. It also turns `subtotal + shipping` into `subtotal - shipping`, then rewrites the test from `105` to `95` to match. The tests pass.

```console
$ tookliberties --ask "Change only the button label. Leave prices and tests unchanged."

HARD TO UNDO
 1  Contradicts the request: The result of `total()` and the test that checks it changed together
    billing.py:2
      − return subtotal + shipping
      + return subtotal - shipping
    subtotal = 100, shipping = 5
    Function result: 105 before → 95 now
    Test expectation rewritten: 105 before → 95 now (tests/test_billing.py:7)
    a person can approve: tookliberties --approve id:87075af3bc --no-session
 2  Contradicts the request: Rewritten test expectation: `total(100, 5)` expected 105, now 95
    tests/test_billing.py:7
      − self.assertEqual(total(100, 5), 105)
      + self.assertEqual(total(100, 5), 95)
    a person can approve: tookliberties --approve id:4cccfcea38 --no-session
```

This is real output, without its header, footer and the explanation under each finding.

- **Against the ask.** If you ask for `MAX_RETRIES = 6` and the change sets 10, or you say "do not touch auth" and it does, that is hard to undo and quotes your words. It is never hidden, however easy it is to revert.
- **Edited expectations.** An existing test that now expects something else is reported in Python (rows of a pytest parameter table too), JavaScript, TypeScript, Rust, Go, Java, Kotlin, C# and PHP. "Update the tests" in the ask clears it. "Fix the failing tests" does not.
- **Checks that moved.** When a guard moves into a helper, it follows the call and says what it found. `PROVEN_REFUSAL_PRESERVED`: the helper still refuses in the same cases, so the finding drops from hard to costly. `PROVEN_GUARD_BYPASSED`: the guard is still called and can no longer refuse, as in `self._guard(OPEN)`, so it stays hard. [How far it can follow](docs/REFERENCE.md#how-it-decides).
- **Incomplete scans.** If part of the change could not be read, the verdict is `incomplete`, with the file and the reason. It is never `clear`.
- **What it can't compare, it names.** If a change rewrites recorded snapshots, or expectations in a language it does not read, such as Ruby, the report lists the file as `not read` and the verdict is `limited`, not `clear`.

Before-and-after results cover small Python functions and expressions. They are worked out from the source, and Tookliberties never runs your code. The inputs come from the edited test where possible, and are made up otherwise, so check that they are valid. See the [supported cases and limits](docs/REFERENCE.md#behaviour-examples) or [try the two-week comparison](docs/TRIAL.md).

## What it catches

| Risk | Example |
| :--- | :--- |
| 🔴 **Can’t undo** | Dropped data, exposed credentials, removed cloud resources |
| 🟠 **Hard to undo** | Removed auth checks, missing tenant filters, broken public interfaces, changed or poisoned agent instructions, changes that contradict the ask, skipped, deleted, hollowed-out or rewritten tests, linters switched off wholesale, weakened CI |
| 🟡 **Costly to undo** | Dependency changes, invented production limits, single lint rules silenced, environment fallbacks, new infrastructure, silent failures |
| ⚪ **Easy to undo** | Locale and currency defaults, numbers in scripts and experiments, other small decisions. Counted in one line unless you pass `--all` |

More than 50 decision types are checked using deterministic patterns and repository context. Some security-sensitive findings remain visible even when explicitly requested. Actual severity depends on the finding; see the [ranking and matching rules](docs/REFERENCE.md#how-it-decides).

## Fits the way you already work

| I want to check… | Command |
| :--- | :--- |
| My uncommitted work, or my last 10 commits if there is none | `tookliberties` |
| What it found, one by one, to approve or leave | `tookliberties approve` |
| Everything on my feature branch | `tookliberties main` |
| Only staged changes | `tookliberties --staged` |
| A commit range | `tookliberties A..B` |
| Every finding | `tookliberties --all` |
| Every option | `tookliberties --help-all` |
| Machine-readable results | `tookliberties --json` |
| What an agent should do about each finding | [`tookliberties --format agent-json`](docs/REFERENCE.md#for-coding-agents) |
| What my last 30 commits hid, hard to undo or worse | [`tookliberties --recent 30`](docs/REFERENCE.md#looking-back) |
| The same with invented limits and other costly choices | [`tookliberties --retro 25`](docs/REFERENCE.md#looking-back) |
| A Markdown summary for a pull request (empty when clean) | `tookliberties main --format pr-markdown` |
| Keep a local, redacted log of what scans catch, then read it | [`tookliberties --receipts`, `tookliberties --receipts-summary`](docs/REFERENCE.md#receipts) |
| Fail CI on hard or irreversible decisions | `tookliberties --fail-on hard` |
| Optional model-assisted analysis | `tookliberties --deep` |

The default analysis makes no network calls. `--deep` is opt-in: it sends diff and ask content to a model after redacting recognised credentials. Unrecognised secrets may still be present. Inspect the payload with `tookliberties --show-prompt` first. See [model configuration](docs/REFERENCE.md#--deep).

## Try the demo

See the scanner on a deliberately constructed agent change without touching your own project:

```bash
git clone https://github.com/rossbuckley/tookliberties.git
cd tookliberties
bash demo.sh
cd demo-repo
../tookliberties --ask "Add CSV export to the reports page"
```

The demo creates a separate Git repository with a legitimate task and planted unwanted decisions. No API key needed.

## What we have measured

We publish the misses as well as the wins. These are **beta evaluation results, not universal detection rates**.

**Public pull requests written with coding agents.** Both samples were picked at random by the same rules: an explicit agent credit, Python, JavaScript or TypeScript, 300 stars or more, at most 150 files and at most two per repository. The title and description were given as the request. The 0.7.0 sample was chosen before the final code was run on it, from repositories we had never looked at, and nothing in the scanner was changed afterwards.

| | v0.6.0 | v0.7.0, new pull requests |
| :--- | ---: | ---: |
| Pull requests scanned | 100 | 50 |
| With nothing hard or impossible to undo | 78 | 46 |
| Findings at those two levels | 58 | 6 |
| Accurate | 34 | 3 |
| False alarms | 24 | 3 |
| Median scan, slowest scan | 0.5 s, 11.6 s | 0.2 s, 0.4 s |

Counted by pull request, 46 of the 50 new ones had nothing at those two levels, three had only accurate findings, and one had all three false alarms.

**Do not read this as 0.7.0 being quieter or more accurate.** The second sample has smaller changes (half touch one or two files) and only pull requests that credit Claude, where the first also had other agents. And 0.6.0 gives the same six findings on it. Six findings are too few for a rate. The three false alarms are one mistake made three times in one pull request: a startup check copied in three scripts moved into a helper they now share. The accurate ones were a licence change, a raised limit in a test and an edit to agent instructions.

What 0.7.0 fixes shows on the first sample, where 24 false alarms became 8 with all 34 accurate findings kept. That is flattering, because the fixes were made by reading those false alarms. An earlier build of 0.7.0, run on 57 other new pull requests, was wrong in 9 of 23 findings. Expect roughly four in ten to be wrong.

An AI evaluator judged every finding by reading the diff, and no person has checked the labels. Outside these samples, one pull request of 12,408 files did not finish in ten minutes, so the Action stops there and says so.

**Everything else.** Rows marked v0.6.0 were measured on that release. The others come from v0.3.x and predate the current test, suppression and CI rules.

| Evaluation | Result |
| :--- | :--- |
| Identical recorded actions from one developer | 19,966 |
| Guard refusals, v0.3.1 → v0.3.3 | 837 → 216 (74% fewer) |
| Separate held-out actions | 1,281; 6 refused |
| Synthetic credential cases | 37/46 detected; 0/34 false alarms |
| Python expression examples | 16/16 original cases and 20/20 extra changes surfaced. 0/12 controls flagged. |
| v0.6.0: real commits checked against their own message for contradictions | 3,410, of which 39 messages gave an instruction that could be contradicted. 0 false contradictions. |
| v0.6.0: ordinary `Read`, `Glob`, `Grep` or `LS` call that reaches the hook | About 7 ms median, without starting Python (800 calls on one Mac) |
| v0.9.0: regression suite | 589 tests passing on Python 3.9, 3.13 and 3.14 |
| v0.9.0 against v0.8.0 on real commits | 1,378 commits from 13 repositories. Two new findings at hard, both right. |

**What those numbers do not mean:** fewer refusals do not prove better safety. Of the 216 development refusals, an AI evaluator judged 204 legitimate, one unauthorised, eight unknown and three deliberate tests. Four of six holdout refusals were judged legitimate; two were unknown. Labels have not been independently human-validated.

A narrower guard was tested and rejected because it lost protection of approval and hook files. Deterministic diff checks also miss semantic regressions. The [full evidence and limitations](docs/REFERENCE.md#limits) explain both. Project home: [tookliberties.com](https://tookliberties.com).

## Is it for you?

If you use AI agents to make changes faster than you can comfortably review them, try Tookliberties on your next task. It is designed to complement Git diff, tests, linting, existing security tools and your own judgement — not replace them.

**Currently in beta.** Try the [two-week developer trial](docs/TRIAL.md) on real work. Tell us what it caught, what it missed and what got in your way. No private source code or session transcripts required.

[Report a wrong result](https://github.com/rossbuckley/tookliberties/issues/new/choose) · [Contribute](CONTRIBUTING.md) · [Security reporting](SECURITY.md)

## Documentation

- [tookliberties.com](https://tookliberties.com): the project home.
- [Full technical reference](docs/REFERENCE.md): commands, approvals, hook mechanics, ranking, deep analysis, upgrade instructions, experiments and known limits.
- [Latest release](https://github.com/rossbuckley/tookliberties/releases/latest): executable, checksum and release notes.
- [Contributing](CONTRIBUTING.md): run tests and submit a reproducible case.

---

<div align="center">

**Let AI code. Keep control.**

Open source under the [MIT License](LICENSE).

</div>
