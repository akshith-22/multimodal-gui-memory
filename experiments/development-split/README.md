# Manifest development comparison

Owner: Sai Sri Laxmi Ryakam. This addition turns the existing development
split into an explicit runnable comparison. It does not change held-out task
instances or claim that Android trials have completed.

## Experiment matrix

| Dimension | Setting |
|---|---|
| Tasks | ContactsAddContact, ExpenseAddSingle, MarkorCreateNote |
| Task random seed | 30 |
| Instance | Index 0; one combination per invocation |
| Configurations | Baseline, multimodal, perturbation-aware |
| Conditions | Clean; app reset after five actions, returning Home |
| Repetitions | 3 per task, condition, configuration |
| Total | 3 × 2 × 3 × 3 = 54 planned episodes |
| Model | qwen3-vl-32b, as specified in the manifest |

| Task | Clean budget | Reset budget |
|---|---:|---:|
| ContactsAddContact | 12 | 24 |
| ExpenseAddSingle | 12 | 24 |
| MarkorCreateNote | 16 | 32 |

Configurations are matched within each condition. Clean and reset differ in
both disruption and budget by manifest design, so they must be reported
separately. Clean-to-reset differences cannot be attributed solely to the
perturbation. This comparison uses existing implementations, not a newly
implemented selective-invalidation variant.

## Run from the repository root

Use the project's installed virtual environment and provisioned emulator.
The AndroidWorld apps must already be installed. Supply your own ASU_API_KEY
in the environment; do not put it in a committed script.

First generate a plan without model or emulator calls:

```bash
python eval/run_development.py
```

After committing tracked changes, execute the development split:

```bash
python eval/run_development.py --execute
```

The runner discovers ADB from PATH or common SDK locations; use `--adb-path`
if necessary. Default device is `emulator-5554`, console port 5554, gRPC port
8554. The manifest expects a 1080x2400 screen with density 420; mismatches
stop execution instead of silently changing the setup. Backend API failures
remain visible in the episode log; provisioning a model is outside this runner.

For a smaller development comparison, select only named configurations:

```bash
python eval/run_development.py --execute --configurations baseline perturbation_aware
```

That subset schedules 36 episodes. Do not describe it as a comparison with a
revised state-aware implementation: it uses the current perturbation mode.

## What the runner records and checks

To continue after Contacts has already completed, first resolve the app-setup
error and then run only the remaining tasks in a new session:

```bash
python eval/run_development.py --execute --tasks ExpenseAddSingle MarkorCreateNote
```

This schedules 36 episodes. Retain the original session, including its failed
initialization attempt. Combine the 18 completed Contacts results with these
36 results only when model, agent/memory source, seeds, budgets, and task
settings match; record the package-provisioning and tooling change separately.
The new preflight checks required app packages before launching model requests.
This is task-subset continuation, not automatic resumption or overwriting.

- Writes a unique session under `runs/`, with the source commit, dirty-tree
  status, manifest snapshot/hash, expected goals, conditions, budgets, and
  trial order. It refuses to overwrite a nonempty session directory.
- On execution, checks dependencies, emulator connectivity, screen/density,
  gRPC availability, and API-key presence. It verifies only development task
  goals and default budgets against the task generator before launching trials.
- Runs one task instance per process. AndroidWorld performs normal task
  initialization/teardown; this script does not bypass the task evaluator.
  It restores and checks normal font scale before every trial.
- Sets the manifest memory mode/top-k and reset budget. It removes inherited
  diagnostic budget overrides for clean runs and optional extra prompt text.
- Rotates configuration order across repetitions. Keeps command-line API-key
  values out of saved plans and redacts the configured key from captured logs.
- Records per-trial logs and metadata, raw result/trajectory directories,
  invocation wall time, return code, and explicit evaluator success/failure.
  Invocation wall time includes process startup; it is not model-only latency.
- Stops on execution errors or missing/ambiguous evaluator evidence. Failed
  tasks with a valid evaluator failure remain agent failures and do not stop
  the batch. Retain error attempts; investigate and rerun separately rather
  than silently counting them as task failures or successes.

The runner does not automatically calculate recovery rate, subgoal retention,
or field accuracy. These require labeled transition evidence. Use the saved
`perturbation.jsonl`, screenshots, actions, and evaluator outputs to build
those annotations. It also does not guarantee emulator reset correctness
merely because a process exited; inspect the task setup and teardown logs.

## Validation and execution status

Offline tests validate the 54-cell matrix, exact development-only selection,
condition-specific budgets, configuration order, and evaluator-result parsing:

```bash
python -m unittest discover -s eval -p 'test_run_development.py' -v
```

In the assistant workspace, plan generation is supported, but live execution
is blocked: no ASU_API_KEY, ADB/emulator, Android environment package, or
absl installation is available. Thus **zero live development episodes have
been executed here**. The plan file is not a results table. The full
development goal-generator check also requires the installed AndroidWorld
dependencies and has not been completed in this workspace.

Do not merge these development episodes with the historical baseline,
scripted component experiments, or held-out evaluation. The held-out plan
remains draft and its frozen commit is unchanged.
