"""Offline checks for development-only planning and result classification."""

import copy
import importlib.util
from pathlib import Path
import unittest

import yaml

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location('run_development', HERE / 'run_development.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class DevelopmentPlanTest(unittest.TestCase):
    def setUp(self):
        self.manifest = yaml.safe_load((HERE / 'manifest.yaml').read_text())
        self.plan = runner.make_plan(self.manifest, Path('/temporary/development'))

    def test_complete_matched_matrix(self):
        self.assertEqual(len(self.plan), 54)
        self.assertEqual(len({c['trial_id'] for c in self.plan}), 54)
        for config in ('baseline', 'multimodal', 'perturbation_aware'):
            self.assertEqual(sum(c['configuration'] == config for c in self.plan), 18)
        for task in ('ContactsAddContact', 'ExpenseAddSingle', 'MarkorCreateNote'):
            for condition in ('clean', 'state_reset'):
                for config in ('baseline', 'multimodal', 'perturbation_aware'):
                    reps = [c['repetition'] for c in self.plan
                            if (c['task'], c['condition'], c['configuration']) == (task, condition, config)]
                    self.assertEqual(sorted(reps), [1, 2, 3])

    def test_development_instances_only(self):
        goals = {x['goal'] for x in self.manifest['splits']['development']['instances']}
        self.assertEqual({x['expected_goal'] for x in self.plan}, goals)
        for cell in self.plan:
            self.assertEqual(cell['split'], 'development')
            self.assertEqual(cell['flags']['task_random_seed'], 30)
            self.assertEqual(cell['flags']['n_task_combinations'], 1)
            self.assertEqual(cell['instance_index'], 0)

    def test_condition_specific_budgets_and_overrides(self):
        for cell in self.plan:
            default = self.manifest['budgets'][cell['task']]['default']
            override = cell['environment']['GUI_DIAGNOSTIC_MAX_STEPS']
            if cell['condition'] == 'clean':
                self.assertEqual(cell['step_budget'], default)
                self.assertIsNone(override)
                self.assertFalse(cell['flags']['mdp_state_reset_enable'])
            else:
                self.assertEqual(cell['step_budget'], 2 * default)
                self.assertEqual(override, str(2 * default))
                self.assertEqual(cell['flags']['mdp_state_reset_trigger_steps'], 5)
                self.assertTrue(cell['flags']['mdp_state_reset_enable'])

    def test_fixed_model_and_memory_modes(self):
        modes = {'baseline': 'baseline', 'multimodal': 'multimodal', 'perturbation_aware': 'perturbation'}
        for cell in self.plan:
            self.assertEqual(cell['flags']['model'], 'qwen3-vl-32b')
            self.assertEqual(cell['environment']['GUI_MEMORY_MODE'], modes[cell['configuration']])
            self.assertNotIn('api_key', cell['flags'])

    def test_configuration_order_rotates(self):
        first = [next(c for c in self.plan if c['task'] == 'ContactsAddContact'
                      and c['condition'] == 'clean' and c['repetition'] == rep)['configuration']
                 for rep in (1, 2, 3)]
        self.assertEqual(first, ['baseline', 'multimodal', 'perturbation_aware'])

    def test_held_out_plan_rejected(self):
        self.manifest['plan']['development_checks']['split'] = 'held_out'
        with self.assertRaises(ValueError):
            runner.make_plan(self.manifest, Path('/tmp/invalid'))

    def test_unsupported_instance_rejected(self):
        self.manifest['splits']['development']['instances'][0]['index'] = 1
        with self.assertRaises(ValueError):
            runner.make_plan(self.manifest, Path('/tmp/invalid'))

    def test_duplicate_instances_rejected(self):
        self.manifest['splits']['development']['instances'].append(
            copy.deepcopy(self.manifest['splits']['development']['instances'][0]))
        with self.assertRaises(ValueError):
            runner.make_plan(self.manifest, Path('/tmp/invalid'))


class EvaluatorEvidenceTest(unittest.TestCase):
    def test_explicit_success(self):
        self.assertEqual(runner.classify('Task Successful ✅; expected goal\n', 0), ('completed', True))

    def test_explicit_agent_failure(self):
        self.assertEqual(runner.classify('Task Failed ❌; expected goal\n', 0), ('completed', False))

    def test_missing_evaluator_line_is_not_failure_or_success(self):
        self.assertEqual(runner.classify('Planner says Task Successful.\n', 0), ('missing_evaluator_result', None))

    def test_crash_not_counted_as_clean_completion(self):
        self.assertEqual(runner.classify('Task Successful ✅; expected goal\nTraceback', 1), ('execution_error', None))

    def test_multiple_evaluator_lines_are_not_silently_pooled(self):
        self.assertEqual(runner.classify('Task Successful\nTask Failed\n', 0), ('ambiguous_evaluator_results', None))


if __name__ == '__main__':
    unittest.main()
