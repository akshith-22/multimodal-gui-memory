# Contacts trial results

The 18 AndroidWorld `ContactsAddContact` development episodes use three
repetitions of each memory mode under clean execution and app reset on Windows
11. The held-out evaluation in `eval/manifest.yaml` was not run: the manifest
was `draft` with `frozen_commit: null`. The earlier clean/small-font pilot used
a different code version and is excluded.

## Configuration and provenance

| Setting | Value |
| --- | --- |
| Source commit | `1f85c73e5fbf6508397309c76a6afe2c89fe0cbf` (local checkout of `main`) |
| Local run-only changes | The trial machine used Windows compatibility edits to discover SDK `adb.exe`, read the ASU key from `env:ASU_API_KEY`, and use UI Automator accessibility observations. It also used a Windows temporary-APK fix in the installed `android_env` package. These changes are **not** included as source edits in this evidence branch; see exact file hashes below. |
| Host and device | Windows 11 Home build 26300; Android Emulator 37.3.10; Android 13/API 33 x86_64 `AndroidWorldAvd`, 1080 × 2400, density 420; font scale 1.0 after the batch |
| Task instance | Seed 30, combination 0: create Hugo Pereira with phone number `+13920741751` |
| Agent and model | Bundled Mobile-Agent-v3 GUIOwl implementation; ASU SOL `qwen3-vl-32b`, OpenAI-compatible endpoint; `qwen-vl` coordinate format; temperature 0.0 |
| Memory modes | `baseline`, `multimodal`, and `perturbation`; `GUI_MEMORY_TOP_K=2` |
| Clean condition | No perturbation; 12-step budget; three repetitions per mode |
| Reset condition | App reset and return Home after five ordinary actions; 24-step budget; three repetitions per mode |

The [trial matrix](trials.csv) includes every run ID, evaluator outcome, step
count, runtime, and links to the copied [logs](logs/), [action traces](actions/),
and exact command [metadata](metadata/). Success means the AndroidWorld
evaluator printed `Task Successful`; the agent's own completion statement does
not determine success. All 18 episodes finished and emitted one evaluator
result. Setup errors are listed separately below.

The local Windows-patched `run_ma3.py` had SHA-256
`88E32528842D063AAEA3FCB981A6E32B31A5AADC204D028C39C43FC0C8C2C640`;
`android_world_controller.py` had SHA-256
`CFCE2824938E1661C469B156C13BADE29D021CB95669405A7311FB1CF3491521`;
and installed `android_env` 1.2.3 `adb_call_parser.py` had SHA-256
`B3F0AE04D3F1D9376F1686A9579E6D2ED5D49DCE93F5DBB0100B8B840636C840`.
The agent's memory implementation was not edited for these Windows runs.

## Results

| Condition | Baseline | Multimodal memory | Perturbation-aware memory |
| --- | ---: | ---: | ---: |
| Clean, 12 steps | 3/3; mean 187.7 s | 2/3; mean 222.9 s | 2/3; mean 327.5 s |
| App reset, 24 steps | 0/3; mean 299.2 s | 0/3; mean 464.9 s | **3/3; mean 410.9 s** |

The mean runtime is the arithmetic mean of `total_runtime_s` across the three
episodes in that cell, including failed episodes. Perturbation-aware memory
recovered after reset in all three runs, with longer runtime than baseline.
It did not improve clean-condition success in this sample. These results cover
one task instance and do not establish performance on other tasks or held-out
seeds.

## Failure trace and recovery example

The first reset repetition gives a direct comparison across modes:

1. **Reset:** the baseline [screenshot after action five](screenshots/reset-r1-baseline-home.png)
   and perturbation-aware [screenshot after action five](screenshots/reset-r1-perturbation-home.png)
   show Android Home. The contact form progress before the reset was no longer
   present.
2. **Baseline failure:** the [baseline actions](actions/reset-r1-baseline.jsonl)
   reentered Contacts, typed `Pereira` and the phone number, and saved. The
   [resulting list](screenshots/reset-r1-baseline-wrong-name.png) shows a contact
   named only **Pereira**, with no `Hugo` visible. The agent then declared
   success, but the [evaluator log](logs/reset-r1-baseline.txt) marked the task
   failed at step 15. The saved contact omitted the first name despite the
   agent's success claim.
3. **Multimodal failure:** the [multimodal actions](actions/reset-r1-multimodal.jsonl)
   reopened the form and entered `Hugo Pereira`, but repeatedly clicked around
   the phone field. The [last screenshot](screenshots/reset-r1-multimodal-empty-phone.png)
   still shows an **empty phone field**; no post-reset phone-number typing action
   appears in the trace. It exhausted 24 steps and the [evaluator](logs/reset-r1-multimodal.txt)
   marked failure.
4. **Perturbation-aware recovery:** the [perturbation-aware actions](actions/reset-r1-perturbation.jsonl)
   returned through the app drawer, reopened Contacts, reentered the first name,
   last name, and phone number, then saved. The [contact detail screenshot](screenshots/reset-r1-perturbation-correct-contact.png)
   shows **Hugo Pereira** and **+1 392-074-1751**. AndroidWorld [verified success](logs/reset-r1-perturbation.txt)
   at step 16. The other two reset repetitions also succeeded in this mode.

There were two clean-condition failures as well. In `clean-r2-multimodal`, the
[form before Save](screenshots/clean-r2-multimodal-before-save.png) displayed the
requested fields, but the agent used its twelfth action to tap Save and the
[evaluator](logs/clean-r2-multimodal.txt) still failed the episode. The trace
does not by itself prove whether the save persisted before evaluation. In
`clean-r3-perturbation`, the [contact list](screenshots/clean-r3-perturbation-listed-name.png)
showed `Hugo Pereira` after Save, but it did not display the phone number and
the [evaluator](logs/clean-r3-perturbation.txt) failed. The screenshots alone
cannot establish the saved phone field in that run.

## Limits

Two setup attempts were excluded from the 18 completed episodes: one gRPC
authentication failure before model execution and one HTTP 401 due to an
invalid key input. Neither is counted as an agent failure. The trial logs,
metadata, and action traces contain no ASU key.

These runs repeat one development contact goal on one emulator. The clean and
reset conditions have different step budgets and are reported separately.
The screenshots document visible states; the evaluator determines whether the
saved Contacts data met the task. The installed `android_env` Windows fix and
local run-only compatibility edits should be accounted for in any exact rerun.
