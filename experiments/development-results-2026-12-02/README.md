# Development evaluation results

## Main finding

State-aware memory had the highest task success under the scheduled-reset condition (8/9), but lower clean-task success (3/9) than baseline (5/9) or ordinary multimodal memory (6/9). It also used more invocation time. This is an observed development-set trade-off, not proof of general superiority or a verified recovery rate.

## Audited experiment

The uploaded archive contains 54 completed trials, covering three fixed development instances, three configurations, two conditions, and three repetitions. One additional Expense initialization attempt failed because the app was not installed; it is excluded from agent outcomes and retained in excluded_attempts.csv. All 54 trial metadata verdicts match explicit benchmark evaluator lines. Each action count also matches the benchmark summary.

The model request is qwen3-vl-32b and the task random seed is 30 throughout. Both saved plans report goal verification and clean tracked worktrees. Contacts and the remaining tasks were run under different commits: c9a2b04410114d39840ed7e929f9f650fb1fd474 and 0f018b5cf1bf0aa347e2e0fb59a9f07cbfa8cda5. The workflow indicates a runner/app-provisioning fix; full source snapshots or diffs were not included, so exact agent-code equivalence cannot be independently certified from this archive alone.

## Task success

Each cell contains successes out of three repetitions of one fixed task instance.

| Task | Condition | Baseline | Multimodal | State-aware |
|---|---|---:|---:|---:|
| Contacts | Clean | 3/3 | 3/3 | 3/3 |
| Contacts | Scheduled reset | 2/3 | 0/3 | 3/3 |
| Expense | Clean | 0/3 | 1/3 | 0/3 |
| Expense | Scheduled reset | 0/3 | 1/3 | 3/3 |
| Markor | Clean | 2/3 | 2/3 | 0/3 |
| Markor | Scheduled reset | 0/3 | 1/3 | 2/3 |

| Condition | Baseline | Multimodal | State-aware |
|---|---:|---:|---:|
| Clean | 5/9 (55.6%) | 6/9 (66.7%) | 3/9 (33.3%) |
| Scheduled reset | 2/9 (22.2%) | 2/9 (22.2%) | 8/9 (88.9%) |

Clean and reset are kept separate. Reset budgets are doubled by manifest design (Contacts/Expense 12 versus 24; Markor 16 versus 32), so clean-to-reset changes combine a disruption with a budget change. Comparisons between configurations within a condition use the same nominal budget.

## Runtime and action counts

| Condition | Configuration | Mean invocation time s | Mean benchmark time s | Mean actions |
|---|---|---:|---:|---:|
| Clean | Baseline | 141.5 | 116.3 | 10.56 |
| Clean | Multimodal | 150.3 | 126.5 | 9.89 |
| Clean | State-aware | 219.5 | 193.4 | 9.89 |
| Scheduled reset | Baseline | 202.9 | 177.9 | 16.11 |
| Scheduled reset | Multimodal | 202.5 | 200.4 | 13.78 |
| Scheduled reset | State-aware | 287.3 | 262.6 | 14.00 |

Invocation time includes process startup; benchmark time is parsed separately from the evaluator summary. Actions include the terminal action. Means include both successful and failed evaluated trials. Faster failures are not evidence of greater efficiency. State-aware traces contain 215 assessment invocations and no logged assessment errors. These are call counts, not token usage or measured API cost.

## Trace findings

1. **Completion verification is a major weakness.** In 21 of the 28 evaluator-failed trials, the last action was terminate with status success. A model declaration cannot replace the benchmark evaluator.

2. **A candidate Save-related false invalidation remains.** Contacts clean state-aware repetition 2 invalidated at observation step 10 after the preceding Save action. The assessor described the contact in the list and requested verification. The trial ultimately succeeded in 12 actions. This is a candidate false alarm based on the action/assessment trace, not an independently screenshot-labeled false-positive measurement.

3. **Markor exposes premature completion.** All three clean state-aware trials failed and declared terminal success after seven actions. In repetition 1, the assessor asked to confirm saving at step 6, but the next recorded action terminated successfully. A successful baseline example instead included another click before termination. Missing persistence/final verification is a plausible explanation; no screenshots or final filesystem state were supplied to prove the exact cause.

4. **Do not equate scheduled-reset success with recovery of lost progress.** Contacts reset state-aware repetition 2 used Home for its first five actions, then completed without an invalidation event. Expense reset state-aware repetition 3 had no typing in its first five actions and its sole invalidation was at step 2. Markor reset state-aware repetition 2 also had no typing in the first five actions. The wrapper resets whichever app is foreground at the trigger; the supplied artifacts do not expose reset-package metadata. Therefore not all runs demonstrate restoration of unsaved task data.

5. **Initial UI may differ across trials.** Some assessor records describe a keyboard, launcher, or search interface before task-app entry. Their content is a model judgment rather than independently inspected visual evidence. Use this as a reset-state consistency concern for follow-up work.

## What can be claimed in the presentation

“I executed and audited a 54-trial development comparison across three Android tasks. State-aware memory achieved 8/9 successes under scheduled reset, compared with 2/9 for each comparator, but its clean success was only 3/9. I also identified 21 false-completion declarations and a limitation in the reset protocol: fixed-step resets can occur before useful task progress. These findings motivate stronger final-state verification and progress-aware perturbation timing.”

## Limits and next experiments

- Three repetitions per task/configuration/condition; only three unique task instances. These are development results, not held-out evidence or independent samples from 54 distinct tasks. No significance claim is made.
- Compare final-state verification on development cases, then freeze the revised implementation before held-out evaluation.
- Verify task-app entry and actual unsaved progress before an interruption; log reset package, action count, and before/after observations. This would be a new condition and must not be silently pooled with this fixed-step condition.
- Label genuine progress loss, assessor decisions, and correct subgoal resumption independently before reporting detection accuracy, recovery rate, or goal retention.
- Preserve clean-task results and overhead alongside reset success. No new memory algorithm was implemented by this evaluation.

## Files

- data/trial_results.csv: 54 per-trial rows.
- data/cell_summary.csv: 18 matched cells.
- data/excluded_attempts.csv: one initialization error.
- data/validation_audit.json: archive hash, provenance, and cross-checks.
- figures/: exportable PNG and PDF figures.
- evidence/selected_traces.json: relevant action and assessment excerpts.
- source/: plotting and archive-analysis scripts.
