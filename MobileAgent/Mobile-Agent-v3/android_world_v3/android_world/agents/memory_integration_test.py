"""Regression checks for the project's GUI memory integration."""

import ast
import json
import shutil
import unittest
from pathlib import Path
from uuid import uuid4

from PIL import Image

from android_world.agents.perturbation_memory import PerturbationMemory


def _assessment(invalidate_progress=False):
  return json.dumps({
      'invalidate_progress': invalidate_progress,
      'evidence': 'The screen shows the current state.',
      'current_state': 'Contacts form is visible.',
      'next_check': 'Check the required fields.',
  })


class FakeObserver:
  def __init__(self, responses=()):
    self.responses = list(responses)

  def predict_mm(self, *_args, **_kwargs):
    response = self.responses.pop(0) if self.responses else _assessment()
    return response, None, None


class MemoryIntegrationTest(unittest.TestCase):
  def setUp(self):
    workspace = Path(__file__).resolve().parents[5]
    self.temp_dir = workspace / f'.memory-integration-test-{uuid4().hex}'
    self.temp_dir.mkdir()
    self.addCleanup(shutil.rmtree, self.temp_dir)

  def _image(self, color):
    return Image.new('RGB', (4, 4), color)

  def test_episode_reset_clears_memory_and_starts_new_storage(self):
    observer = FakeObserver([_assessment(), _assessment()])
    memory = PerturbationMemory(str(self.temp_dir), observer)
    first_episode_id = memory.episode_id

    memory.observe('Create contact', 0, self._image('white'), 'New contact')
    memory.record_action({'action': 'type'}, 'Entered the name')
    first_directory = memory.directory

    memory.reset()

    self.assertNotEqual(memory.episode_id, first_episode_id)
    self.assertEqual(memory.records, [])
    self.assertIsNone(memory.directory)
    self.assertIsNone(memory.previous)
    self.assertIsNone(memory.assessment)
    self.assertEqual(memory.history_start, 0)

    memory.observe('Create another contact', 0, self._image('black'), 'New contact')
    memory.record_action({'action': 'type'}, 'Entered another name')

    self.assertNotEqual(memory.directory, first_directory)
    self.assertTrue(first_directory.joinpath('memory.jsonl').exists())
    self.assertTrue(memory.directory.joinpath('memory.jsonl').exists())

  def test_invalidation_excludes_older_records_from_retrieval(self):
    observer = FakeObserver([_assessment(), _assessment(invalidate_progress=True)])
    memory = PerturbationMemory(str(self.temp_dir), observer)

    memory.observe('Create contact', 0, self._image('white'), 'Contact form')
    memory.record_action({'action': 'type'}, 'Entered information before reset')
    memory.observe('Create contact', 1, self._image('black'), 'Android Home')
    memory.record_action({'action': 'open_app'}, 'Opened Contacts after reset')

    _, record_ids = memory.retrieve('Create contact', 'Contacts')

    self.assertEqual(memory.history_start, 1)
    self.assertEqual(record_ids, [1])
    self.assertEqual([record['id'] for record in memory.records], [0, 1])

  def test_malformed_assessment_keeps_history_retrievable(self):
    observer = FakeObserver([_assessment(), '{not valid json'])
    memory = PerturbationMemory(str(self.temp_dir), observer)

    memory.observe('Create contact', 0, self._image('white'), 'Contact form')
    memory.record_action({'action': 'type'}, 'Entered the name')
    memory.observe('Create contact', 1, self._image('black'), 'Contact form')

    _, record_ids = memory.retrieve('Create contact', 'Contact form')

    self.assertEqual(memory.history_start, 0)
    self.assertIsNone(memory.assessment)
    self.assertEqual(record_ids, [0])
    events = [
        json.loads(line)
        for line in memory.directory.joinpath('perturbation.jsonl').read_text(
            encoding='utf-8'
        ).splitlines()
    ]
    self.assertTrue(any(event['event'] == 'assessment_error' for event in events))

  def test_gui_agent_routes_actions_through_environment(self):
    source_path = Path(__file__).with_name('gui_owl.py')
    module = ast.parse(source_path.read_text(encoding='utf-8'))
    gui_owl = next(
        node for node in module.body
        if isinstance(node, ast.ClassDef) and node.name == 'GUIOwl'
    )
    step = next(
        node for node in gui_owl.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == 'step'
    )
    environment_calls = [
        node for node in ast.walk(step)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == 'execute_action'
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == 'env'
        and isinstance(node.func.value.value, ast.Name)
        and node.func.value.value.id == 'self'
    ]

    self.assertEqual(len(environment_calls), 1)


if __name__ == '__main__':
  unittest.main()
