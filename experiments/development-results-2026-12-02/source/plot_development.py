"""Export the planned design and figures from real development trial metadata.

Requires matplotlib. Supply explicit session paths, not every exploratory run.
Completed duplicate trial IDs are rejected rather than counted twice.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np

TASKS = ['ContactsAddContact', 'ExpenseAddSingle', 'MarkorCreateNote']
MODES = ['baseline', 'multimodal', 'perturbation_aware']
LABELS = ['Baseline', 'Multimodal', 'State-aware']
CONDITIONS = ['clean', 'state_reset']
COLORS = ['#3566A8', '#CE7134']


def save(fig, output, name):
    for suffix in ('png', 'pdf'):
        fig.savefig(output / f'{name}.{suffix}', dpi=240, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def design(output):
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.set_xlim(-2.55, 6.05)
    ax.set_ylim(-.95, 4.25)
    ax.axis('off')
    fig.suptitle('Development evaluation design', fontsize=19, fontweight='bold', y=.98)
    for condition, text in enumerate(['Clean', 'App reset after five actions']):
        ax.text(condition * 3 + 1.5, 3.75, text, ha='center', fontsize=12, fontweight='bold')
        for column, label in enumerate(LABELS):
            ax.text(condition * 3 + column + .5, 3.25, label, ha='center', fontsize=10)
    for row, label in enumerate(['Add contact', 'Add expense', 'Create note']):
        y = 2 - row
        ax.text(-.18, y + .5, label, ha='right', va='center', fontsize=12)
        for column in range(6):
            ax.add_patch(Rectangle((column + .04, y + .04), .92, .92,
                                  facecolor='#EAF0F7' if column < 3 else '#FAEEE5',
                                  edgecolor='white', linewidth=2))
            ax.text(column + .5, y + .5, '3 runs', ha='center', va='center', fontsize=12)
    ax.text(3, -.45, '3 tasks × 3 configurations × 2 conditions × 3 repetitions = 54 planned episodes',
            ha='center', fontsize=11, fontweight='bold')
    ax.text(3, -.8, 'Study design only — does not indicate completed runs or task success.',
            ha='center', fontsize=10, color='#555555')
    save(fig, output, 'evaluation_design')


def load_trials(sessions, allow_mixed_commits=False):
    rows, excluded, commits = [], [], set()
    seen = set()
    for session in sessions:
        plan = json.loads((session / 'plan.json').read_text(encoding='utf-8'))
        if plan.get('split') != 'development':
            raise ValueError(f'{session}: only development sessions are supported.')
        planned = {x['trial_id']: x for x in plan['trials']}
        used = False
        for path in sorted(session.glob('*/trial.json')):
            try:
                row = json.loads(path.read_text(encoding='utf-8'))
            except json.JSONDecodeError:
                excluded.append({'path': str(path), 'status': 'metadata_incomplete'})
                continue
            if row.get('status') != 'completed' or type(row.get('evaluator_success')) is not bool:
                excluded.append({'path': str(path), 'status': row.get('status', 'unknown')})
                continue
            key = row.get('trial_id')
            if key not in planned or row.get('split') != 'development':
                raise ValueError(f'{path}: trial is not in the development plan.')
            for field in ['task', 'condition', 'configuration', 'repetition', 'step_budget', 'expected_goal', 'environment', 'flags']:
                if row.get(field) != planned[key].get(field):
                    raise ValueError(f'{path}: {field} differs from its saved plan.')
            if key in seen:
                raise ValueError(f'Duplicate completed trial {key}; choose sessions without duplicate attempts.')
            if row['task'] not in TASKS or row['condition'] not in CONDITIONS or row['configuration'] not in MODES:
                raise ValueError(f'{path}: unsupported task/condition/configuration.')
            duration = row.get('invocation_wall_time_s')
            if not isinstance(duration, (int, float)) or isinstance(duration, bool) or not math.isfinite(duration) or duration < 0:
                raise ValueError(f'{path}: invalid invocation duration.')
            seen.add(key)
            used = True
            row = {**row, 'session': str(session), 'commit': plan.get('commit')}
            if row['configuration'] == 'perturbation_aware':
                logs = list((path.parent / 'traces').rglob('perturbation.jsonl'))
                row['invalidation_events'] = None
                if logs:
                    events = [json.loads(line) for log in logs
                              for line in log.read_text(encoding='utf-8').splitlines() if line.strip()]
                    row['invalidation_events'] = sum(e.get('event') == 'progress_invalidation' for e in events)
            rows.append(row)
        if used:
            commits.add(plan.get('commit'))
    if len(commits) > 1 and not allow_mixed_commits:
        raise ValueError('Sessions use different commits. Verify agent/model/settings compatibility, then explicitly use --allow-mixed-commits for tooling-only changes.')
    # Model and runtime controls must match across sessions. Budgets and goals
    # may differ by task/condition, but never within a matched cell.
    model_controls = {json.dumps({k: r['flags'].get(k) for k in (
        'model', 'base_url', 'agent_name', 'guiowl_coordinate_format',
        'guiowl_temperature', 'task_random_seed', 'n_task_combinations')}, sort_keys=True) for r in rows}
    if len(model_controls) > 1:
        raise ValueError('Model or task-generation controls differ across selected trials.')
    for task in TASKS:
        for condition in CONDITIONS:
            cell = [r for r in rows if r['task'] == task and r['condition'] == condition]
            if len({(r['expected_goal'], r['step_budget'], r['environment'].get('GUI_MEMORY_TOP_K')) for r in cell}) > 1:
                raise ValueError(f'{task}/{condition}: goal, budget, or retrieval setting mismatch.')
    return rows, excluded, sorted(str(c) for c in commits)


def results_figures(rows, output):
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.7), sharey=True)
    fig.suptitle('Development task success', fontsize=18, fontweight='bold')
    for ax, task in zip(axes, TASKS):
        for ci, condition in enumerate(CONDITIONS):
            for mi, mode in enumerate(MODES):
                cell = [r for r in rows if (r['task'], r['condition'], r['configuration']) == (task, condition, mode)]
                x = mi + (ci - .5) * .36
                if cell:
                    n = len(cell)
                    passed = sum(r['evaluator_success'] for r in cell)
                    ax.bar(x, passed/n, width=.33, color=COLORS[ci], label=condition if mi == 0 else None)
                    ax.text(x, passed/n + .045, f'{passed}/{n}', ha='center', fontsize=9)
                else:
                    ax.text(x, .025, 'N/A', rotation=90, ha='center', va='bottom', fontsize=8, color='#777777')
        ax.set_title(task.replace('ContactsAddContact', 'Add contact').replace('ExpenseAddSingle', 'Add expense').replace('MarkorCreateNote', 'Create note'))
        ax.set_xticks(range(3), LABELS, rotation=20)
        ax.set_ylim(0, 1.22)
        ax.set_yticks([0, .25, .5, .75, 1], ['0%', '25%', '50%', '75%', '100%'])
        ax.spines[['top', 'right']].set_visible(False)
    axes[0].set_ylabel('Evaluator-confirmed success')
    handles = [Rectangle((0, 0), 1, 1, color=c) for c in COLORS]
    fig.legend(handles, ['Clean', 'State reset'], loc='upper center', bbox_to_anchor=(.5, .91), ncol=2, frameon=False)
    fig.text(.5, .015, 'Labels show successes/completed trials. Clean uses default budgets; reset uses doubled budgets. Setup errors excluded.', ha='center', fontsize=9)
    fig.tight_layout(rect=[0, .08, 1, .84])
    save(fig, output, 'task_success')

    fig, axes = plt.subplots(1, 3, figsize=(13, 4.7), sharey=True)
    fig.suptitle('Development execution time', fontsize=18, fontweight='bold')
    for ax, task in zip(axes, TASKS):
        for ci, condition in enumerate(CONDITIONS):
            for mi, mode in enumerate(MODES):
                values = [r['invocation_wall_time_s']/60 for r in rows
                          if (r['task'], r['condition'], r['configuration']) == (task, condition, mode)]
                x = mi + (ci - .5) * .36
                if values:
                    offsets = np.linspace(-.055, .055, len(values)) if len(values) > 1 else [0]
                    ax.scatter(x + np.array(offsets), values, color=COLORS[ci], s=32, alpha=.85)
                    ax.hlines(np.median(values), x-.12, x+.12, color=COLORS[ci], linewidth=2)
        ax.set_title(task.replace('ContactsAddContact', 'Add contact').replace('ExpenseAddSingle', 'Add expense').replace('MarkorCreateNote', 'Create note'))
        ax.set_xticks(range(3), LABELS, rotation=20)
        ax.set_ylim(bottom=0)
        ax.spines[['top', 'right']].set_visible(False)
    axes[0].set_ylabel('Invocation wall time (minutes)')
    fig.legend(handles, ['Clean', 'State reset'], loc='upper center', bbox_to_anchor=(.5, .91), ncol=2, frameon=False)
    fig.text(.5, .015, 'Each point is a completed trial, including evaluator failures. Lines mark medians. Time includes process startup.', ha='center', fontsize=9)
    fig.tight_layout(rect=[0, .08, 1, .84])
    save(fig, output, 'execution_time')

    aware = [r for r in rows if r['configuration'] == 'perturbation_aware' and r.get('invalidation_events') is not None]
    if aware:
        fig, ax = plt.subplots(figsize=(9, 4.8))
        for ti, task in enumerate(TASKS):
            for ci, condition in enumerate(CONDITIONS):
                values = [r['invalidation_events'] for r in aware if r['task'] == task and r['condition'] == condition]
                if values:
                    offsets = np.linspace(-.06, .06, len(values)) if len(values) > 1 else [0]
                    ax.scatter(ti + (ci-.5)*.3 + np.array(offsets), values, color=COLORS[ci], s=40)
        ax.set_xticks(range(3), ['Add contact', 'Add expense', 'Create note'])
        ax.set_ylabel('Logged invalidation events per trial')
        ax.set_ylim(bottom=-.15)
        ax.set_yticks(range(max(r['invalidation_events'] for r in aware) + 1))
        ax.set_title('State-aware memory invalidation activity', fontsize=16, fontweight='bold')
        ax.legend(handles, ['Clean', 'State reset'], frameon=False)
        ax.spines[['top', 'right']].set_visible(False)
        fig.text(.5, .01, 'Model decisions, not human-verified errors. Counts alone do not measure detection accuracy or recovery.', ha='center', fontsize=9)
        fig.tight_layout(rect=[0, .06, 1, 1])
        save(fig, output, 'invalidation_activity')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sessions', nargs='+', type=Path)
    parser.add_argument('--output', type=Path, default=Path('runs/figures'))
    parser.add_argument('--allow-mixed-commits', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'pdf.fonttype': 42})
    if args.sessions:
        rows, excluded, commits = load_trials(args.sessions, args.allow_mixed_commits)
        audit = {'completed_trials': len(rows), 'commits': commits, 'excluded': excluded,
                 'counts_by_task': dict(Counter(r['task'] for r in rows)),
                 'warning': ('Complete 54-trial development set; three fixed task instances, not held-out evaluation.' if len(rows) == 54 else 'Partial development results; check denominators and compatibility before publication.')}
        (args.output / 'figure_audit.json').write_text(json.dumps(audit, indent=2)+'\n', encoding='utf-8')
        if rows:
            results_figures(rows, args.output)
        print(json.dumps(audit, indent=2))
    design(args.output)
    print(f'Figures exported as PNG and PDF to {args.output.resolve()}')


if __name__ == '__main__':
    main()
