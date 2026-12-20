# Two weeks with Unasked

Try Unasked 0.3.4 during ordinary AI-assisted development. Keep your existing review and test process. Participation is voluntary. You can stop at any time. Share counts and timings only with your organiser. Keep code, customer information, filenames, prompts and transcripts private.

## Day 1

Use the [installation instructions](../README.md#quick-start). Check `unasked --version`. Choose a repository you are allowed to review. Start with manual scans, without installing any hooks. Leave model analysis off.

## Days 1–14

Use comparable real tasks. Alternate which tool you open first. For the first task, start with Git. For the next, start with Unasked. Repeat.

1. Start a timer once the change is ready. Review with either `git diff HEAD` or `unasked --no-session --ask "your original task"`. For a fair comparison, use tracked changes or stage the intended files and compare `git diff --cached` with `unasked --staged --no-session --ask "your original task"`.
2. Stop the timer when you have your first list of concerns. Record the time, then use the other tool as a cross-check. Complete normal tests and review before accepting anything.
3. Count each distinct unintended change once. Record which tool surfaced it first. Confirm it against the original task. Count inaccurate warnings separately. Record anything missed by both tools that you found later.
4. If you voluntarily try a hook in a permitted repository, run `unasked --doctor` and record any interruptions. Record wrong approvals or scans presented as complete despite skipped files immediately. Stop using that gate until reviewed.

Copy one row per task into a private note.

| Day | Anonymous ID | First tool | Changed lines | First review seconds | Unintended changes first found by Git | First found by Unasked | Missed by both | Inaccurate warnings | Hook interruptions |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| | | | | | | | | | |

## Day 14

Report whether you chose to keep Unasked installed and used it voluntarily in week two. Give one reason why. Report any incorrect approval or falsely complete scan separately. Send only the anonymous summary to the organiser.

## Organiser

Invite 20 independent developers. Assign random participant IDs and have half start with each tool. Record installation time, withdrawals and missing responses. Compare each participant’s median first-review time on comparable changes for each tool. Report the median of the individual percentage differences, the number with paired data, and counts of confirmed discoveries, misses and interruptions. Report retention out of all 20 invitees and separately out of those who started. Treat unknown outcomes as unknown. This small pilot cannot establish universal detection rates.
