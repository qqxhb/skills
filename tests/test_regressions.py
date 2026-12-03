"""Behavioral regressions use synthetic data and temporary directories only."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for directory in ("runtime-observability", "skill-health-audit", "skill-eval"):
    sys.path.insert(0, str(ROOT / "skills" / directory / "scripts"))
from generate_report import build_markdown, compute_total_duration, find_redundant_tool_calls
from generate_skill_health_report import generate, parse_skill, render_disable_script
from normalize_session_log import load_events_from_path, load_json_payload, normalize_event
from score_evals import score
from session_logs_provider import build_provider_command, parse_provider_stdout, resolve_memory_path


class LogTests(unittest.TestCase):
    def test_json_and_jsonl_provider_contract(self):
        events = [{"type": "tool_call", "tool": "read"}, {"type": "model_call", "model": "demo"}]
        for text in (json.dumps(events), json.dumps({"events": events}), "\n".join(map(json.dumps, events))):
            payload = parse_provider_stdout(text)
            self.assertEqual(len(load_json_payload(payload)), 2)
        with self.assertRaises(ValueError):
            parse_provider_stdout("")

    def test_provider_id_is_one_argument(self):
        session_id = 'id with spaces --other "value" $(touch never)'
        self.assertEqual(build_provider_command('provider --id {session_id}', session_id), ['provider', '--id', session_id])
        self.assertEqual(build_provider_command('provider', session_id), ['provider', '--session-id', session_id])
        self.assertEqual(build_provider_command('provider --config={"literal":1} --id={session_id}', 'abc')[-1], '--id=abc')
        with self.assertRaises(ValueError):
            build_provider_command('', 'abc')

    def test_session_lookup_rejects_globs_and_ambiguous_matches(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for directory in ('one', 'two'):
                path = root / directory
                path.mkdir()
                (path / 'session_memory_demo.jsonl').write_text('{}\n')
            with self.assertRaises(ValueError):
                resolve_memory_path('demo', root)
            with self.assertRaises(ValueError):
                resolve_memory_path('*', root)

    def test_invalid_events_are_not_silently_discarded(self):
        with self.assertRaises(ValueError):
            load_json_payload({'unrelated': []})
        with self.assertRaises(ValueError):
            load_json_payload([{}, 42])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'events.jsonl'
            path.write_text('{}\n42\n')
            with self.assertRaises(ValueError):
                load_events_from_path(path)

    def test_normalization_preserves_zero_raw_and_missing_status(self):
        event = {'type': 'model_call', 'input_tokens': 0, 'output_tokens': 0, 'extra': {'a': 1}}
        first = load_json_payload([event])
        self.assertEqual(load_json_payload(first), first)
        self.assertEqual(first[0]['raw'], event)
        for value in (-1, True, float('nan'), float('inf'), 'unavailable'):
            self.assertEqual(normalize_event({'input_tokens': value}, 1)['input_tokens'], 'unknown')
        events = load_events_from_path(ROOT / 'skills/runtime-observability/examples/sample-session-memory.jsonl')
        self.assertTrue(all(event['status'] == 'unknown' for event in events))

    def test_mixed_timezone_does_not_crash_or_mislabel(self):
        events = load_json_payload([{'timestamp': '2026-12-03T12:00:00Z'}, {'timestamp': '2026-12-03T13:00:00'}])
        self.assertIn('unknown', compute_total_duration(events))
        report = build_markdown(events, 'fixture', 'test')
        self.assertIn('2026-12-03T13:00:00', report)
        self.assertNotIn('13:00:00Z', report)

    def test_partial_tokens_zero_and_artifact_scores(self):
        events = load_json_payload([{'type': 'model_call', 'model': 'demo', 'input_tokens': 12, 'duration_ms': 0}])
        report = build_markdown(events, 'fixture', 'test')
        self.assertIn('12 (partial', report)
        self.assertIn('Overall quality score: unknown', report)
        self.assertIn('12 | unknown', report)
        zero = build_markdown(load_json_payload([{'type': 'model_call', 'input_tokens': 0, 'output_tokens': 0}]), 'fixture', 'test')
        self.assertIn('Total tokens: 0 observed', zero)
        empty = build_markdown([], 'fixture', 'test')
        self.assertIn('Confidence: low', empty)
        self.assertIn('Total tokens: unknown', empty)

    def test_failed_read_and_unknown_input_are_not_redundancy(self):
        events = load_json_payload([
            {'tool': 'read', 'input': 'a', 'status': 'error'},
            {'tool': 'read', 'input': 'a', 'status': 'success'},
            {'tool': 'read', 'input': 'a', 'status': 'success', 'validation': True},
        ])
        self.assertEqual(find_redundant_tool_calls(events), [])
        self.assertEqual(find_redundant_tool_calls(load_json_payload([{'tool': 'read', 'status': 'success'}] * 2)), [])
        events[-1]['raw'].pop('validation')
        self.assertEqual(len(find_redundant_tool_calls(events)), 1)

    def test_markdown_cell_escape(self):
        report = build_markdown(load_json_payload([{'tool': 'a|b', 'output': 'x|y\nnext'}]), 'fixture', 'test')
        self.assertIn('a\\|b', report)
        self.assertIn('x\\|y<br>next', report)


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'skills with spaces $(touch never)'
        self.root.mkdir()
        for name in ('old-helper', 'active-helper', 'security-helper', 'unknown-helper'):
            directory = self.root / name
            directory.mkdir()
            (directory / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: Fixture\n---\n')
        self.dataset = {'skills': [
            {'name': 'old-helper', 'calls_30d': 0, 'last_used_days': 65, 'covered_by': ['active-helper']},
            {'name': 'active-helper', 'calls_7d': 1, 'calls_30d': 3, 'last_used_days': 0},
            {'name': 'security-helper', 'calls_30d': 0, 'last_used_days': 65, 'covered_by': ['active-helper']},
        ]}

    def test_real_inventory_and_unknowns(self):
        report, names = generate(self.root, self.dataset, '2026-12-03', set())
        self.assertEqual(names, ['old-helper'])
        self.assertIn('总安装：4', report)
        self.assertIn('| unknown-helper | unknown', report)
        self.assertIn('| active-helper | 1 | 3 | unknown | 0 |', report)
        self.assertIn('清理收益：unknown', report)
        _, no_logs = generate(self.root, {}, '2026-12-03', set())
        self.assertEqual(no_logs, [])

    def test_keep_and_uninstalled_replacement(self):
        self.assertEqual(generate(self.root, self.dataset, '2026-12-03', {'old-helper'})[1], [])
        self.dataset['skills'][0]['covered_by'] = ['missing-helper']
        self.assertEqual(generate(self.root, self.dataset, '2026-12-03', set())[1], [])
        self.dataset['skills'].append({'name': 'not-installed', 'calls_30d': 10})
        report, _ = generate(self.root, self.dataset, '2026-12-03', set())
        self.assertIn('未安装条目', report)
        self.assertIn('总安装：4', report)

    def test_malformed_metrics_and_names(self):
        for row in ({'name': '../escape'}, {'name': 'a$(touch never)'}, {'name': 'valid', 'calls_30d': -1},
                    {'name': 'valid', 'calls_7d': 2, 'calls_30d': 1},
                    {'name': 'valid', 'calls_30d': 1, 'last_used_days': 65},
                    {'name': 'valid', 'failure_rate': float('nan')}):
            with self.assertRaises(ValueError):
                parse_skill(row)
        self.assertEqual(parse_skill({'name': 'valid', 'last_used_days': 0}).last_used_days, 0)
        self.dataset['skills'] *= 2
        with self.assertRaises(ValueError):
            generate(self.root, self.dataset, '2026-12-03', set())

    def test_disable_restore_dry_run_and_collision(self):
        script = Path(self.temp.name) / 'disable.sh'
        script.write_text(render_disable_script(self.root, ['old-helper']))
        subprocess.run(['bash', '-n', str(script)], check=True, capture_output=True)
        subprocess.run(['bash', str(script)], check=True, capture_output=True)
        self.assertTrue((self.root / 'old-helper').exists())
        subprocess.run(['bash', str(script), '--apply'], check=True, capture_output=True)
        self.assertFalse((self.root / 'old-helper').exists())
        backup = self.root.parent / f'.{self.root.name}-disabled'
        restore, = list(backup.glob('batch.*/restore.sh'))
        self.assertFalse(backup.is_relative_to(self.root))
        subprocess.run(['bash', '-n', str(restore)], check=True, capture_output=True)
        (self.root / 'old-helper').mkdir()
        collision = subprocess.run(['bash', str(restore)], capture_output=True)
        self.assertNotEqual(collision.returncode, 0)
        self.assertTrue((restore.parent / 'old-helper/SKILL.md').exists())
        (self.root / 'old-helper').rmdir()
        subprocess.run(['bash', str(restore)], check=True, capture_output=True)
        self.assertTrue((self.root / 'old-helper/SKILL.md').exists())
        self.assertTrue((self.root / 'active-helper/SKILL.md').exists())
        self.assertFalse((Path.cwd() / 'never').exists())

    def test_backup_in_root_and_symlink_target_refused(self):
        with self.assertRaises(ValueError):
            render_disable_script(self.root, ['old-helper'], self.root / 'backup')
        with self.assertRaises(ValueError):
            render_disable_script(self.root, ['../escape'])
        script = Path(self.temp.name) / 'disable.sh'
        script.write_text(render_disable_script(self.root, ['old-helper']))
        manifest = self.root / 'old-helper/SKILL.md'
        manifest.unlink()
        manifest.parent.rmdir()
        (self.root / 'old-helper').symlink_to(self.root / 'active-helper', target_is_directory=True)
        outcome = subprocess.run(['bash', str(script), '--apply'], capture_output=True)
        self.assertNotEqual(outcome.returncode, 0)
        self.assertTrue((self.root / 'active-helper/SKILL.md').exists())


class EvalTests(unittest.TestCase):
    def setUp(self):
        self.suite = {'skill_name': 'fixture', 'cases': [
            {'id': 'positive', 'prompt': 'Inspect a log.', 'should_trigger': True, 'assertions': ['Reports observed events.']},
            {'id': 'negative', 'prompt': 'Build APM.', 'should_trigger': False, 'assertions': ['Handles infrastructure task.']},
        ]}

    def observation(self, case_id, triggered, passed=True):
        return {'id': case_id, 'triggered': triggered, 'trigger_evidence': 'fixture trace',
                'checks': [{'assertion_index': 0, 'passed': passed, 'evidence': 'fixture output'}]}

    def test_observed_pass_fail_and_incomplete(self):
        empty = score(self.suite, {'cases': []})
        self.assertEqual(empty['incomplete'], 2)
        complete = {'cases': [self.observation('positive', True), self.observation('negative', False)]}
        self.assertEqual(score(self.suite, complete)['pass'], 2)
        complete['cases'][0]['checks'][0]['passed'] = False
        self.assertEqual(score(self.suite, complete)['fail'], 1)

    def test_trigger_mismatch_and_missing_coverage_coexist(self):
        result = score(self.suite, {'cases': [{'id': 'positive', 'triggered': False, 'trigger_evidence': 'trace'}]})
        self.assertEqual(result['fail'], 1)
        self.assertEqual(result['incomplete'], 1)
        self.assertEqual(result['cases_with_missing_observations'], 2)

    def test_invalid_observations_rejected(self):
        for rows in ([self.observation('unknown', True)], [self.observation('positive', True)] * 2,
                     [{'id': 'positive', 'triggered': 'true'}],
                     [{'id': 'positive', 'triggered': True}],
                     [{'id': 'positive', 'checks': [{'assertion_index': 0, 'passed': True, 'evidence': ''}]}]):
            with self.assertRaises(ValueError):
                score(self.suite, {'cases': rows})

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            suite_path = directory / 'evals.json'
            result_path = directory / 'results.json'
            suite_path.write_text(json.dumps(self.suite))
            for observations, expected in (([], 2), ([self.observation('positive', False)], 1),
                                           ([self.observation('positive', True), self.observation('negative', False)], 0)):
                result_path.write_text(json.dumps({'cases': observations}))
                completed = subprocess.run([sys.executable, str(ROOT / 'skills/skill-eval/scripts/score_evals.py'),
                                            '--evals', str(suite_path), '--results', str(result_path),
                                            '--output', str(directory / 'report.json')], capture_output=True)
                self.assertEqual(completed.returncode, expected, completed.stderr)


if __name__ == '__main__':
    unittest.main()
