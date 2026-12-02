# Add reproducible development evaluation and failure analysis

This contribution automates and documents a development comparison of the existing baseline, multimodal, and perturbation-aware agents. It adds the 54-trial runner, app preflight and task-subset continuation, result validation, figures, and analysis of completed trials.

## Results

- 54 completed trials: three fixed development tasks × two conditions × three configurations × three repetitions.
- Scheduled-reset success: baseline 2/9, multimodal 2/9, state-aware 8/9.
- Clean success: baseline 5/9, multimodal 6/9, state-aware 3/9.
- One missing-app initialization attempt excluded and documented separately.
- 21 evaluator-failed trials ended with a model-declared success action.

## Evidence and limits

All 54 verdicts and action counts were checked against the saved terminal evidence. Report clean/reset separately because budgets differ. The study uses three repeated development instances, not held-out tasks. Fixed-step reset success is not a verified lost-progress recovery rate. Two user-side source commits were recorded; full source diffs were not supplied with the evidence. The evaluation does not introduce a new memory algorithm.

## Validation

The runner checks development goals and budgets before execution. Archive analysis confirms 18 complete cells, three repetitions each, evaluator-line consistency, and action-count consistency. All generated figures are based on the supplied completed trials; raw screenshots and credentials are not included in this package.
