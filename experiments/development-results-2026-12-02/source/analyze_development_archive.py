"""Audit uploaded development evidence and export per-trial/cell CSV tables."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import statistics
import zipfile


def export_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def analyze(archive, output):
    output.mkdir(parents=True, exist_ok=True)
    completed, excluded, plans = [], [], {}
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        for name in names:
            if name.endswith('/plan.json'):
                plans[str(Path(name).parent)] = json.loads(z.read(name))
        seen = set()
        for name in sorted(n for n in names if n.endswith('/trial.json')):
            row = json.loads(z.read(name))
            directory = str(Path(name).parent)
            session = str(Path(directory).parent)
            if row['status'] != 'completed':
                excluded.append({'trial_id': row['trial_id'], 'status': row['status'],
                                 'session': session, 'returncode': row.get('returncode'),
                                 'wall_time_s': row.get('invocation_wall_time_s')})
                continue
            plan = plans[session]
            assert plan['split'] == row['split'] == 'development'
            assert plan['goals_verified'] and not plan['tracked_worktree_dirty']
            original = next(c for c in plan['trials'] if c['trial_id'] == row['trial_id'])
            for key in ('task', 'expected_goal', 'condition', 'configuration', 'repetition',
                        'step_budget', 'flags', 'environment'):
                assert row[key] == original[key], (name, key)
            assert row['trial_id'] not in seen, 'Duplicate completed trial'
            seen.add(row['trial_id'])
            log = z.read(directory+'/run.log').decode('utf-8', errors='replace')
            verdict = re.findall(r'^Task (Successful|Failed)\b[^\n]*', log, re.M)
            assert row['returncode'] == 0 and len(verdict) == 1
            assert (verdict[0] == 'Successful') is row['evaluator_success']
            action_paths = [n for n in names if n.startswith(directory+'/traces/') and n.endswith('/action.jsonl')]
            assert len(action_paths) == 1
            actions = [json.loads(line) for line in z.read(action_paths[0]).decode().splitlines() if line.strip()]
            summary = re.search(r'^'+re.escape(row['task'])+r'\s+\d+\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)',log,re.M)
            assert summary and float(summary[1]) == 1
            assert float(summary[2]) == float(row['evaluator_success'])
            assert float(summary[3]) == len(actions)
            events = []
            for n in names:
                if n.startswith(directory+'/traces/') and n.endswith('/perturbation.jsonl'):
                    events += [json.loads(line) for line in z.read(n).decode().splitlines() if line.strip()]
            terminal = actions[-1].get('arguments', {})
            claimed = terminal.get('action') == 'terminate' and terminal.get('status') == 'success'
            completed.append({
                'trial_id': row['trial_id'], 'task': row['task'], 'condition': row['condition'],
                'configuration': row['configuration'], 'repetition': row['repetition'],
                'step_budget': row['step_budget'], 'evaluator_success': row['evaluator_success'],
                'action_count_including_termination': len(actions),
                'benchmark_runtime_s': float(summary[4]),
                'invocation_wall_time_s': row['invocation_wall_time_s'],
                'assessment_calls': sum(e['event'] in ('state_assessment','progress_invalidation','assessment_error') for e in events),
                'assessment_errors': sum(e['event'] == 'assessment_error' for e in events),
                'invalidation_events': sum(e['event'] == 'progress_invalidation' for e in events),
                'invalidation_steps': ','.join(str(e['step']) for e in events if e['event']=='progress_invalidation'),
                'agent_claimed_success': claimed,
                'false_completion': claimed and not row['evaluator_success'],
                'first_five_actions_include_typing': any(a.get('arguments',{}).get('action')=='type' for a in actions[:5]),
                'model_request': row['flags']['model'], 'task_random_seed': row['flags']['task_random_seed'],
                'commit': plan['commit'], 'source_session': session,
            })
    assert len(completed) == 54
    keys = sorted({(r['task'], r['condition'], r['configuration']) for r in completed})
    cells=[]
    for task, condition, config in keys:
        cell=[r for r in completed if (r['task'],r['condition'],r['configuration']) == (task,condition,config)]
        assert sorted(r['repetition'] for r in cell)==[1,2,3]
        cells.append({'task':task,'condition':condition,'configuration':config,'trials':len(cell),
                      'successes':sum(r['evaluator_success'] for r in cell),
                      'success_rate':statistics.mean(r['evaluator_success'] for r in cell),
                      'mean_actions':statistics.mean(r['action_count_including_termination'] for r in cell),
                      'mean_benchmark_runtime_s':statistics.mean(r['benchmark_runtime_s'] for r in cell),
                      'mean_invocation_wall_time_s':statistics.mean(r['invocation_wall_time_s'] for r in cell),
                      'false_completions':sum(r['false_completion'] for r in cell),
                      'invalidation_events':sum(r['invalidation_events'] for r in cell)})
    export_csv(output/'trial_results.csv', completed)
    export_csv(output/'cell_summary.csv', cells)
    export_csv(output/'excluded_attempts.csv', excluded)
    audit={'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
           'completed_trials':54,'excluded_attempts':excluded,'validated_cells':len(cells),
           'all_evaluator_lines_match_metadata':True,'all_action_counts_match_benchmark_summary':True,
           'condition_counts':dict(Counter(r['condition'] for r in completed)),
           'model_requests':sorted({r['model_request'] for r in completed}),
           'task_random_seeds':sorted({r['task_random_seed'] for r in completed}),
           'commits':sorted({r['commit'] for r in completed}),
           'false_completions':sum(r['false_completion'] for r in completed),
           'assessment_calls':sum(r['assessment_calls'] for r in completed),
           'assessment_errors':sum(r['assessment_errors'] for r in completed),
           'caution':'Three fixed development instances repeated three times per condition/configuration. No held-out generalization or verified recovery-rate claim.'}
    (output/'validation_audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps(audit,indent=2))
    return completed,cells


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();analyze(a.archive,a.output)
