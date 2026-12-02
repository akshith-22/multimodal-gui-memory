"""Plan or execute only the manifest's development comparison.

Default: write a plan without starting Android or calling the model.
Execution requires --execute, the installed project environment, a provisioned
emulator, and ASU_API_KEY. No held-out tasks are launched by this script.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import time

import yaml

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'eval/manifest.yaml'
ANDROID_WORLD = ROOT / 'MobileAgent/Mobile-Agent-v3/android_world_v3'
RUNNER = ROOT / 'AndroidReality/perturbation/run_ma3.py'
TASK_PACKAGES = {
    'ContactsAddContact': 'com.google.android.contacts',
    'ExpenseAddSingle': 'com.arduia.expense',
    'MarkorCreateNote': 'net.gsantner.markor',
}
# Keep the credential out of command-line arguments and saved plans. Inject it
# only into the child interpreter's sys.argv immediately before runner startup.
BOOTSTRAP = ('import os,runpy,sys; script=sys.argv[1]; '
             'sys.argv=[script,*sys.argv[2:],"--api_key="+os.environ["ASU_API_KEY"]]; '
             'runpy.run_path(script,run_name="__main__")')


def make_plan(manifest, session):
    check = manifest['plan']['development_checks']
    if check['split'] != 'development':
        raise ValueError('This runner accepts only the development split.')
    split = manifest['splits']['development']
    if split['n_task_combinations'] != 1:
        raise ValueError('One-instance invocations require n_task_combinations=1.')
    reps = manifest['repetitions_per_cell']
    if type(reps) is not int or reps < 1:
        raise ValueError('repetitions_per_cell must be a positive integer.')
    fixed = manifest['fixed_settings']
    cells = []
    for instance in split['instances']:
        if instance['index'] != 0:
            raise ValueError('Only task instance index 0 is supported.')
        for condition in check['conditions']:
            settings = manifest['conditions'][condition]
            budget = manifest['budgets'][instance['task']][settings['step_budget']]
            # Keep repetitions matched, rotating configuration order to limit
            # confounding from always evaluating one system first.
            configs = check['configurations']
            for rep in range(1, reps + 1):
                shift = (rep - 1) % len(configs)
                for config in configs[shift:] + configs[:shift]:
                    mode = manifest['configurations'][config].get('GUI_MEMORY_MODE')
                    if mode not in ('baseline', 'multimodal', 'perturbation', 'text'):
                        raise ValueError(f'{config}: no runnable GUI_MEMORY_MODE.')
                    trial_id = f"{instance['task']}-{condition}-{config}-r{rep}"
                    directory = session / trial_id
                    flags = {
                        'suite_family': fixed['suite_family'],
                        'agent_name': fixed['agent_name'],
                        'model': fixed['model'], 'base_url': fixed['base_url'],
                        'guiowl_coordinate_format': fixed['guiowl_coordinate_format'],
                        'guiowl_temperature': fixed['guiowl_temperature'],
                        'tasks': instance['task'],
                        'task_random_seed': split['task_random_seed'],
                        'n_task_combinations': 1,
                        **settings['flags'],
                        'output_path': str(directory / 'results'),
                        'traj_output_path': str(directory / 'traces'),
                    }
                    cells.append({
                        'trial_id': trial_id, 'split': 'development',
                        'task': instance['task'], 'instance_index': 0,
                        'expected_goal': instance['goal'],
                        'condition': condition, 'configuration': config,
                        'repetition': rep, 'step_budget': budget,
                        'budget_name': settings['step_budget'],
                        'environment': {'GUI_MEMORY_MODE': mode,
                                        'GUI_MEMORY_TOP_K': str(fixed['GUI_MEMORY_TOP_K']),
                                        'GUI_DIAGNOSTIC_MAX_STEPS':
                                            str(budget) if settings['step_budget'] != 'default' else None},
                        'flags': flags,
                    })
    ids = [c['trial_id'] for c in cells]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate trial IDs; check development instances/configurations.')
    return cells


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def adb_command(adb, device, *args):
    return subprocess.check_output([adb, '-s', device, *args], text=True, timeout=30).strip()


def find_adb():
    candidates = [shutil.which('adb')]
    for key in ('ANDROID_HOME', 'ANDROID_SDK_ROOT'):
        if os.environ.get(key):
            candidates.append(str(Path(os.environ[key]) / 'platform-tools/adb'))
    candidates += [str(Path.home() / 'Library/Android/sdk/platform-tools/adb')]
    if os.environ.get('LOCALAPPDATA'):
        candidates.append(str(Path(os.environ['LOCALAPPDATA']) / 'Android/Sdk/platform-tools/adb.exe'))
    return next((p for p in candidates if p and Path(p).is_file()), None)


def preflight(manifest, adb, device, grpc_port, tasks=()):
    issues = []
    if not os.environ.get('ASU_API_KEY'):
        issues.append('ASU_API_KEY is not configured.')
    for dependency in ('absl', 'android_env', 'PIL'):
        if importlib.util.find_spec(dependency) is None:
            issues.append(f'Missing Python dependency: {dependency}.')
    if not adb:
        issues.append('ADB was not found. Install the Android SDK or pass --adb-path.')
    else:
        try:
            if adb_command(adb, device, 'get-state') != 'device':
                issues.append(f'{device} is not ready.')
            abi = adb_command(adb, device, 'shell', 'getprop', 'ro.product.cpu.abi')
            screen = adb_command(adb, device, 'shell', 'wm', 'size')
            density = adb_command(adb, device, 'shell', 'wm', 'density')
            wanted = manifest['fixed_settings']['emulator']
            dimensions = re.findall(r'(\d+x\d+)', screen)
            densities = re.findall(r'(\d+)', density)
            if not dimensions or dimensions[-1] != wanted['screen']:
                issues.append(f"Screen mismatch: {screen}; expected {wanted['screen']}.")
            if not densities or int(densities[-1]) != wanted['density']:
                issues.append(f"Density mismatch: {density}; expected {wanted['density']}.")
            for task in sorted(set(tasks)):
                package = TASK_PACKAGES.get(task)
                if package and not adb_command(adb, device, 'shell', 'pm', 'path', package).startswith('package:'):
                    issues.append(f'Missing app for {task}: {package}. Install the benchmark APK before running.')
        except (subprocess.SubprocessError, OSError) as exc:
            issues.append(f'ADB check failed: {type(exc).__name__}.')
            abi, screen, density = None, None, None
    try:
        with socket.create_connection(('127.0.0.1', grpc_port), timeout=2):
            pass
    except OSError:
        issues.append(f'Emulator gRPC port {grpc_port} is not reachable locally.')
    return {'ready': not issues, 'issues': issues,
            'host': platform.platform(),
            'emulator_abi': locals().get('abi'),
            'screen': locals().get('screen'), 'density': locals().get('density')}


def classify(log, returncode):
    verdicts = re.findall(r'^Task (Successful|Failed)\b[^\n]*', log, flags=re.MULTILINE)
    if returncode != 0:
        return 'execution_error', None
    if not verdicts:
        return 'missing_evaluator_result', None
    if len(verdicts) != 1:
        return 'ambiguous_evaluator_results', None
    return 'completed', verdicts[0] == 'Successful'


def select_tasks(plan, requested):
    if not requested:
        return plan
    unknown = set(requested) - {c['task'] for c in plan}
    if unknown:
        raise ValueError(f'Unknown development tasks: {sorted(unknown)}')
    return [cell for cell in plan if cell['task'] in requested]


def run_trial(cell, args, manifest, env):
    directory = Path(cell['flags']['output_path']).parent
    directory.mkdir(parents=True, exist_ok=False)
    (directory / 'results').mkdir()
    (directory / 'traces').mkdir()
    trial_env = env.copy()
    for key, value in cell['environment'].items():
        if value is None:
            trial_env.pop(key, None)
        else:
            trial_env[key] = value
    # Do not inherit optional extra prompt text from unrelated pilot runs.
    trial_env.pop('ADD_INFO', None)
    trial_env.pop('ADD_GENERAL_ADD_INFO', None)
    adb_command(args.adb_path, args.device, 'shell', 'settings', 'put', 'system',
                'font_scale', str(manifest['fixed_settings']['font_scale_before_each_run']))
    font = adb_command(args.adb_path, args.device, 'shell', 'settings', 'get', 'system', 'font_scale')
    if float(font) != float(manifest['fixed_settings']['font_scale_before_each_run']):
        raise RuntimeError('Font scale reset did not take effect.')
    flags = {**cell['flags'], 'adb_path': args.adb_path,
             'console_port': args.console_port, 'grpc_port': args.grpc_port}
    cmd = [sys.executable, '-u', '-c', BOOTSTRAP, str(RUNNER)]
    cmd += [f'--{k}={str(v).lower() if type(v) is bool else v}' for k, v in flags.items()]
    started = time.monotonic()
    metadata = {**cell, 'status': 'started',
                'started_at_utc': datetime.now(timezone.utc).isoformat()}
    write_json(directory / 'trial.json', metadata)
    secret = trial_env['ASU_API_KEY']
    # Preserve interruption evidence and never store a literal credential.
    with (directory / 'run.log').open('w', encoding='utf-8') as stream:
        with subprocess.Popen(cmd, cwd=RUNNER.parent, env=trial_env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding='utf-8', errors='replace') as proc:
            try:
                for line in proc.stdout:
                    stream.write(line.replace(secret, '[REDACTED]'))
                    stream.flush()
                returncode = proc.wait()
            except BaseException:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                metadata['status'] = 'interrupted'
                write_json(directory / 'trial.json', metadata)
                raise
    log = (directory / 'run.log').read_text(encoding='utf-8')
    status, success = classify(log, returncode)
    metadata.update(status=status, evaluator_success=success,
                    returncode=returncode, invocation_wall_time_s=round(time.monotonic()-started, 3))
    write_json(directory / 'trial.json', metadata)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--configurations', nargs='+', help='Optional subset of development configurations.')
    parser.add_argument('--tasks', nargs='+', help='Optional subset of development tasks; use a new session to retain earlier results.')
    parser.add_argument('--adb-path', default=find_adb())
    parser.add_argument('--console-port', type=int, default=5554)
    parser.add_argument('--grpc-port', type=int, default=8554)
    parser.add_argument('--device', default='emulator-5554')
    args = parser.parse_args()
    if args.device != f'emulator-{args.console_port}':
        parser.error('--device must match --console-port.')
    manifest_bytes = MANIFEST.read_bytes()
    manifest = yaml.safe_load(manifest_bytes)
    session = (args.output or ROOT / 'runs' / (
        'development-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))).resolve()
    if session.exists() and any(session.iterdir()):
        parser.error('Output directory must be empty; prior attempts must not be overwritten.')
    session.mkdir(parents=True, exist_ok=True)
    plan = make_plan(manifest, session)
    if args.configurations:
        unknown = set(args.configurations) - set(manifest['plan']['development_checks']['configurations'])
        if unknown:
            parser.error(f'Unknown development configurations: {sorted(unknown)}')
        plan = [c for c in plan if c['configuration'] in args.configurations]
    try:
        plan = select_tasks(plan, args.tasks)
    except ValueError as exc:
        parser.error(str(exc))
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=ROOT, text=True))
    write_json(session / 'plan.json', {
        'split': 'development', 'planned_episodes': len(plan),
        'commit': commit, 'tracked_worktree_dirty': dirty,
        'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'goals_verified': False, 'trials': plan})
    (session / 'manifest.yaml').write_bytes(manifest_bytes)
    print(f'Development plan: {len(plan)} episodes; {session}', flush=True)
    if not args.execute:
        print('Plan only: no model requests or Android tasks were executed.')
        return 0
    checks = preflight(manifest, args.adb_path, args.device, args.grpc_port,
                       tasks=[cell['task'] for cell in plan])
    if dirty:
        checks['issues'].append('Tracked working tree is dirty; commit changes before matched runs.')
        checks['ready'] = False
    write_json(session / 'preflight.json', checks)
    if not checks['ready']:
        print('Execution blocked:\n- ' + '\n- '.join(checks['issues']), file=sys.stderr)
        return 2
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ANDROID_WORLD) + os.pathsep + env.get('PYTHONPATH', '')
    env['PYTHONUTF8'] = '1'
    # Check only development goals and budgets, without constructing held-out tasks.
    verification = subprocess.run([sys.executable, str(ROOT / 'eval/verify_manifest.py'),
                                   '--split', 'development'], env=env, cwd=ROOT,
                                  capture_output=True, text=True)
    (session / 'goal_verification.txt').write_text(
        (verification.stdout + verification.stderr).replace(env['ASU_API_KEY'], '[REDACTED]'), encoding='utf-8')
    if verification.returncode:
        print('Development goal verification failed; inspect goal_verification.txt.', file=sys.stderr)
        return 2
    saved = json.loads((session / 'plan.json').read_text())
    saved['goals_verified'] = True
    write_json(session / 'plan.json', saved)
    outcomes = []
    for index, cell in enumerate(plan, 1):
        print(f"[{index}/{len(plan)}] {cell['trial_id']}", flush=True)
        result = run_trial(cell, args, manifest, env)
        outcomes.append(result)
        write_json(session / 'summary.json', {
            'split': 'development', 'planned_episodes': len(plan),
            'recorded_episodes': len(outcomes), 'trials': outcomes})
        if result['status'] != 'completed':
            print('Stopped after an execution/evidence error; retain the attempt and inspect its log.', file=sys.stderr)
            return 2
    print('Development execution finished. Report clean and reset separately.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
