<div align="center">

# Tookliberties

### Your AI changed the code. Did it change the deal?

**See the decisions your coding agent made that you never asked for.**

<sub>Tookliberties was called Unasked until version 0.6.0. [What changes for you](docs/REFERENCE.md#renamed-from-unasked)</sub>

[![Release](https://img.shields.io/github/v/release/rossbuckley/tookliberties?style=flat-square)](https://github.com/rossbuckley/tookliberties/releases/latest) [![Tests](https://github.com/rossbuckley/tookliberties/actions/workflows/tests.yml/badge.svg)](https://github.com/rossbuckley/tookliberties/actions/workflows/tests.yml) [![Python](https://img.shields.io/badge/Python-3.9%2B-blue?style=flat-square)](#quick-start) [![License](https://img.shields.io/github/license/rossbuckley/tookliberties?style=flat-square)](LICENSE)

One file. Zero third-party dependencies. No account or API key for the core scan.

[Quick start](#quick-start) · [Try the demo](#try-the-demo) · [Agent integrations](#let-it-watch-your-agent) · [Evidence](#what-we-have-measured) · [Technical reference](docs/REFERENCE.md) · [tookliberties.com](https://tookliberties.com)

</div>

---

You ask your agent to add CSV export. It returns 2,000 changed lines. The tests pass.

**Git tells you what changed. Tookliberties helps you see which decisions deserve your attention.**

No wall of style suggestions. No need to ask another model to read the whole diff. Start with the changes that are hardest to reverse.

## Quick start

**1. Install** (macOS/Linux; Git and Python 3.9+ required).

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

The example pins the current beta release and checks its published checksum before making it executable. Alternatively, get the file from [Releases](https://github.com/rossbuckley/tookliberties/releases/latest). Add the PATH line to your shell profile if needed. For something shorter to type, `ln -s tookliberties ~/.local/bin/tookl` makes `tookl` run the same file.

**2. Run it** inside a Git repository with agent-generated changes.

```bash
tookliberties
```

Tookliberties can recover the ask from supported local agent sessions. Or provide the original task explicitly:

```bash
tookliberties --ask "Fix the login timeout without changing authentication"
```

The scanner looks for explicit instructions. “Install lodash” requests that package. “Explain lodash” leaves the decision open. Use `--all` to see requested and previously approved items.

**No open findings?** Calculations, boundary conditions and other behaviour can still change. Review the full diff and run tests.

> [!IMPORTANT]
> From 0.3.5, approvals include the surrounding code. Decisions approved with 0.3.4 or earlier need a fresh review. See [how approval IDs work](docs/REFERENCE.md#how-it-decides).

## See a changed result

**A constructed example, not a live incident.** An agent is asked to change only a button label. It also turns `subtotal + shipping` into `subtotal - shipping`, then rewrites the test from `105` to `95` to match. The tests pass. Tookliberties catches both changes:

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

This is real output from 0.6.0, without its header, footer and the explanation under each finding.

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

## Let it watch your agent

Start with the manual scan above. If you want automatic checks, install the hook for your agent **yourself**, inside the repository:

| Agent | Command |
| :--- | :--- |
| Claude Code | `tookliberties --install-hook claude` |
| Codex | `tookliberties --install-hook codex` |
| Antigravity | `tookliberties --install-hook antigravity` |

```text
Session starts  →  Snapshot current work
Agent acts      →  Check recognised dangerous operations
Agent finishes  →  Review changes against the baseline
```

The hooks run a pinned scanner with an integrity check. They can stop recognised high-risk actions. At the end of a turn, can't-undo and hard-to-undo findings are handed back to be fixed or asked about, and costly ones only have to be named in the agent's summary. They do not replace sandboxing or human review.

You can also install agent skills with `tookliberties --setup`, or add Git gates:

```bash
tookliberties --install-hook pre-commit
tookliberties --install-hook pre-push
tookliberties --install-hook github
```

Run `tookliberties --doctor` after installation. If a GitHub workflow already differs, [compare it before upgrading](docs/REFERENCE.md#use).

> [!IMPORTANT]
> Active guarding is optional and can interrupt legitimate work. Try the manual scan first. Hooks are not a security boundary. The GitHub workflow must itself be protected through required review; the tool cannot enforce that for you.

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

We publish the misses as well as the wins. The following are **beta evaluation results, not universal detection rates**. Rows marked v0.6.0 were measured on this release. The others come from v0.3.x and predate the current test, suppression and CI rules.

| Evaluation | Result |
| :--- | :--- |
| Identical recorded actions from one developer | 19,966 |
| Guard refusals, v0.3.1 → v0.3.3 | 837 → 216 (74% fewer) |
| Separate held-out actions | 1,281; 6 refused |
| Synthetic credential cases | 37/46 detected; 0/34 false alarms |
| Python expression examples | 16/16 original cases and 20/20 extra changes surfaced. 0/12 controls flagged. |
| v0.6.0: real commits checked against their own message for contradictions | 3,410, of which 39 messages gave an instruction that could be contradicted. 0 false contradictions. |
| v0.6.0: ordinary `Read`, `Glob`, `Grep` or `LS` call that reaches the hook | About 7 ms median, without starting Python (800 calls on one Mac) |
| v0.6.0: regression suite | 401 tests passing on Python 3.9 and 3.14 |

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
