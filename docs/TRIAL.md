# Would you keep Tookliberties?

A two-week trial of Tookliberties 0.7.0 on ordinary AI-assisted changes. Participation is voluntary. Stop at any time. Keep your source, prompts, transcripts, paths and customer information private. Return only anonymous totals to the organiser. There is no telemetry.

## Invitation for the organiser to send

> Would you try Tookliberties during two weeks of normal AI-assisted development? It scans a Git diff locally and highlights decisions to check. I want to know what it misses, where it wastes your time and whether you would choose to keep it. You will compare it with your usual Git review and send back counts and timings only. Please use only a repository you have permission to review. You can withdraw at any time.

## Day 1

Time [installation](../README.md#quick-start) and confirm `tookliberties --version` reports 0.7.0. Start with manual scans. Leave hooks and model analysis off. Don't change your testing or merge policy. Check only files you intend to stage.

## Week one

The organiser assigns an anonymous ID and starting tool. Alternate which tool comes first on comparable tasks. Aim for at least two tasks starting with each tool, with similar change size, language and risk.

1. Stage the intended changes. Record the original task privately. Start the timer when the change is ready.
2. **Git first** — use your usual Git workflow, including `git diff --cached`, file summaries and search. **Tookliberties first** — start with `tookliberties --staged --no-session --all` and then review the full Git diff. You may provide the original task via `--ask-file` from a private, untracked file outside the repository. Avoid putting sensitive prompts in shell history.
3. Write down your initial concerns and time to first concern. Stop the review timer when you would normally be ready to decide. Keep test execution time separate. Record full review seconds, including time spent checking warnings.
4. For Git-first tasks, now cross-check with Tookliberties. Count a discovery only if Git review missed a distinct change and you confirm it was unintended against the original request. Keep Git-first and Tookliberties-first misses separate. Confirm with a second reviewer where possible without identifying the tool that raised it. Record discoveries from tests, other people or later work that both missed.
5. Keep a tally of misleading warnings and interruptions. Report any wrong approval, wrongful suppression or falsely complete scan immediately. Stop relying on that gate.

An example uses made-up inputs. Verify the input is possible for your application. Count a misleading example as an inaccurate warning. Do not count an unsupported expression as a successful check.

## Week two

Use Tookliberties only if you choose to. Record whether you used it voluntarily and kept it installed. Would you recommend it to a colleague? Give one reason, without source details. No usage reminders during this week.

## Anonymous return

Send a single row using [the CSV header](trial-summary.csv). Enter seconds for installation and the median full review seconds for each starting tool. Use the following fields.

- `id` is the anonymous code supplied by the organiser. `status` is started, complete, withdrew or unknown.
- `git_n` and `tookliberties_n` count comparable tasks for each starting tool. `git_misses` and `tookliberties_misses` count confirmed unintended changes missed by the corresponding first review.
- `discoveries` counts confirmed Tookliberties discoveries on Git-first tasks. Record each change once.
- `warnings`, `wrong_warnings`, `interruptions`, `wrong_clearances` and `missed_by_both` are counts. Include bad approvals and exclusions in wrong clearances.
- `kept`, `voluntary` and `recommend` take yes, no or unknown. Leave unmeasured numeric fields blank.

## Organiser protocol

Assign 20 independent invitees random IDs. Randomly allocate ten to start with each tool. Keep the contact list separate. Log withdrawals, installation time and missing responses. Never commit completed forms or contact details. The invitation and blank header may be shared.

Set the thresholds before collecting feedback. Count retention only when both kept and voluntary are yes. Use all 20 invitees as the denominator. Report unknowns separately. Target 15 retained, 10 reporting a confirmed discovery and 15 willing to recommend. For at least 15 paired respondents with two comparable tasks per tool, compute each person's percentage time saved as 100 × (Git median − Tookliberties median) / Git median. Target a median saving of at least 30% without increasing confirmed misses per task. Report the number of warnings, fraction judged accurate, interruptions and unmatched tasks. Any wrong clearance stops rollout pending investigation.

Treat incomplete evidence as unresolved. This pilot can identify practical problems and measure voluntary use. It cannot establish universal detection rates or guarantee safety.
