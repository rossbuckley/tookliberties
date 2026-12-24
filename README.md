<div align="center">

# Tookliberties

### The tests pass. Did the agent change what they check?

**Finds the things an AI-written pull request changed that nobody asked for:<br>rewritten test expectations, dropped checks, CI jobs switched off, changes that go against the request.**

<sub>Tookliberties was called Unasked until version 0.6.0. [What changes for you](docs/REFERENCE.md#renamed-from-unasked)</sub>

[![Release](https://img.shields.io/github/v/release/rossbuckley/tookliberties?style=flat-square)](https://github.com/rossbuckley/tookliberties/releases/latest) [![Tests](https://github.com/rossbuckley/tookliberties/actions/workflows/tests.yml/badge.svg)](https://github.com/rossbuckley/tookliberties/actions/workflows/tests.yml) [![Python](https://img.shields.io/badge/Python-3.9%2B-blue?style=flat-square)](#quick-start) [![License](https://img.shields.io/github/license/rossbuckley/tookliberties?style=flat-square)](LICENSE)

One file. No dependencies. No account, no API key, and no model reading your code.

[See real catches](#three-real-pull-requests) · [Add it to your pull requests](#1-on-pull-requests) · [Run it locally](#2-on-your-machine) · [What we have measured](#what-we-have-measured) · [Technical reference](docs/REFERENCE.md) · [tookliberties.com](https://tookliberties.com)

</div>

---

A coding agent changes the behaviour and edits the test to match. Or a test job keeps failing, so the job goes. Every check that is left is green, and the description doesn't mention it.

Tookliberties reads the diff next to the request and lists those changes first, hardest to undo at the top. On a pull request with none, it stays silent.

## Three real pull requests

All three are public, were written with a coding agent, and were merged with no check failing. Tookliberties was run on them afterwards. The output is from the released 0.6.0, shortened to the finding.

**1. The one failing test job was deleted.** [allenai/molmospaces#207](https://github.com/allenai/molmospaces/pull/207) upgrades Python and MuJoCo. One check, `data-generation-curobo-tests`, [failed three times in a row](https://github.com/allenai/molmospaces/commit/47a138c33952d9e2ba1e035b5ae689b36537fad7/checks). A reviewer [pointed to](https://github.com/allenai/molmospaces/pull/207#issuecomment-6701535535) the expected door positions. The [last commit](https://github.com/allenai/molmospaces/commit/3d157a9864523d404613954b9f559da1b728a946) removed that job, everything left was green, and the pull request was merged eleven minutes later. The description does not mention it. It was [reverted the next day](https://github.com/allenai/molmospaces/pull/238) because of the door positions.

```console
$ gh pr diff 207 --repo allenai/molmospaces | tookliberties -

HARD TO UNDO
 1  CI step removed: `python -m pytest mlspaces_tests/data_generation_c…`
    .github/workflows/ci.yaml:369
      − python -m pytest mlspaces_tests/data_generation_curobo/ -v --tb=short -x \
    Whatever this step caught now merges silently until someone notices it is gone.
```

It is the only finding that high in 17 changed files. Run inside a full clone, 0.6.0 missed it, because a similar job for another folder was still there. That is fixed in 0.7.0.

**2. A test was deleted along with the behaviour it covered.** [rome-os/rome#2461](https://github.com/rome-os/rome/pull/2461) stops looking actions up by their short name. It says so openly. It was [reverted](https://github.com/rome-os/rome/pull/2683) after an installed app that still used a short name [restarted one instance 1,115 times in 18 hours](https://github.com/rome-os/rome/issues/2677). The deleted test covered short names in saved routines, not that app's exact call.

```console
 1  Removed test: saves the action's full ID when asked by its bare name
    rome_apps/system/src/actions/create-routine/create-routine.test.ts:97
```

**3. An end-to-end test job was switched off.** [vercel/workflow#1338](https://github.com/vercel/workflow/pull/1338) changes 73 files. Its description is a link and three issue numbers. It was a deliberate choice, made in a review thread, but the description does not say so, and the job was [still off](https://github.com/vercel/workflow/blob/main/.github/workflows/e2e-community-world.yml) on 24 December 2026. It had already been allowed to fail. This was the third of six findings at this level.

```console
 3  CI failure made non-blocking: `if: false`           .github/workflows/e2e-community-world.yml:50
```

**Most pull requests are not like this.** We ran 0.6.0 on 100 recent public pull requests written with coding agents, from 82 repositories. It had nothing serious to say about 78 of them. On the other 22 it raised 58 findings at the top two levels: 34 accurate and 24 false alarms. The 34 were ordinary changes that a reviewer should see, and none was hiding anything. The three above came from a separate search of 734 pull requests, many of them chosen because they were later reverted. [All the numbers](#what-we-have-measured).

## Quick start

### 1. On pull requests

Add `.github/workflows/tookliberties.yml`:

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
      - uses: rossbuckley/tookliberties@v0.7.0
```

That is all. Nobody on the team has to install anything.

- **It stays silent on clean pull requests.** It comments only when something is hard or impossible to undo, keeps to one comment, and marks that comment resolved when a later push fixes it.
- **The title and description are the request.** They are read automatically. If the change goes against them, the comment quotes the words. They can never excuse a serious finding, because the author wrote them.
- **It does not fail the check** unless you add `with: { fail-on: hard }` or `fail-on: cant-undo`.
- **It runs the file in this repository at the tag you pin**, downloads nothing else, and never runs code from the pull request. To pin harder, use the commit hash in place of the tag.

[All the options, and how forks are handled](docs/REFERENCE.md#github-action).

### 2. On your machine

Install (macOS/Linux; Git and Python 3.9+ required). This checks the published checksum before making the file executable.

```bash
(
  set -eu
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  cd "$tmp"
  curl -fsSLO https://github.com/rossbuckley/tookliberties/releases/download/v0.6.0/tookliberties
  curl -fsSLO https://github.com/rossbuckley/tookliberties/releases/download/v0.6.0/SHA256SUMS
  shasum -a 256 --ignore-missing -c SHA256SUMS
  mkdir -p "$HOME/.local/bin"
  install -m 755 tookliberties "$HOME/.local/bin/tookliberties"
)
export PATH="$HOME/.local/bin:$PATH"
```

Then run it inside a repository that an agent has just changed:

```bash
tookliberties
```

It finds your request in local Claude Code, Codex and Antigravity sessions. You can also give it:

```bash
tookliberties --ask "Fix the login timeout without changing authentication"
```

To have your agent checked as it works, run this **yourself**, inside the repository:

```bash
tookliberties init
```

It installs the agent skill, and hooks for Git and for the agents it finds on your machine. When the agent finishes, anything serious that you did not ask for is handed back to be fixed or explained. Hooks can interrupt legitimate work and are not a security boundary: try the plain scan first. [What the hooks do and refuse](docs/REFERENCE.md#hooks).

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
 2  Contradicts the request: Rewritten test expectation: `total(100, 5)` expected 105, now 95
    tests/test_billing.py:7
      − self.assertEqual(total(100, 5), 105)
      + self.assertEqual(total(100, 5), 95)
```

This is real output, without its header, footer and the explanation under each finding.

- **Against the ask.** If you ask for `MAX_RETRIES = 6` and the change sets 10, or you say "do not touch auth" and it does, that is hard to undo and quotes your words. It is never hidden, however easy it is to revert.
- **Edited expectations.** An existing test that now expects something else is reported in Python, JavaScript, TypeScript, Rust and Go. "Update the tests" in the ask clears it. "Fix the failing tests" does not.
- **Incomplete scans.** If part of the change could not be read, the verdict is `incomplete`, with the file and the reason. It is never `clear`.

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
| My working tree (or last commit if clean) | `tookliberties` |
| Everything on my feature branch | `tookliberties main` |
| Only staged changes | `tookliberties --staged` |
| A commit range | `tookliberties A..B` |
| Every finding | `tookliberties --all` |
| Machine-readable results | `tookliberties --json` |
| What an agent should do about each finding | [`tookliberties --format agent-json`](docs/REFERENCE.md#for-coding-agents) |
| What already slipped into recent history | [`tookliberties --retro 25`](docs/REFERENCE.md#looking-back) |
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

**Public pull requests written with coding agents.** Both samples were drawn at random by the same rules: an explicit agent credit, Python, JavaScript or TypeScript, 300 stars or more, at most 150 files and at most two per repository. The title and description were given as the request.

| | v0.6.0 | v0.7.0, same pull requests | v0.7.0, new pull requests |
| :--- | ---: | ---: | ---: |
| Pull requests scanned | 100 | 100 | 57 |
| With nothing hard or impossible to undo | 78 | 79 | 44 |
| Findings at those two levels | 58 | 42 | 23 |
| Accurate | 34 | 34 | 14 |
| False alarms | 24 | 8 | 9 |
| Median scan, slowest scan | 0.5 s, 11.6 s | not timed | 0.7 s, 26.6 s |

The middle column is flattering: the fixes were made by reading those false alarms. The last column is the fair one. **About four findings in ten were wrong on code we had not tuned for**, the same share as 0.6.0 had on the first sample. Reading them led to more fixes, which are not counted here. In 0.6.0, 15 of the 24 false alarms were made-up keys in tests. An AI evaluator judged every finding by reading the diff, and no person has checked the labels. Outside these samples, one pull request of 12,408 files did not finish in ten minutes, so the Action stops there and says so.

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
| v0.7.0: regression suite | 474 tests passing on Python 3.9 and 3.14 |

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
