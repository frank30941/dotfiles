"""Exercise the semantic benchmark with synthetic cases and offline predictions."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest
from unittest.mock import Mock, call

SOURCE = Path(__file__).resolve().parents[1] / 'experiments/pii-semantic'


class SemanticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = runpy.run_path(str(SOURCE / 'evaluate.py'))

    def evaluate(self, cases, responses):
        predict = Mock(side_effect=responses)
        output = StringIO()
        original = [case.copy() for case in cases]
        with redirect_stdout(output), redirect_stderr(output):
            rows = self.runner['evaluate'](cases, predict)
        self.assertEqual(output.getvalue(), '')
        self.assertEqual(cases, original)
        self.assertEqual(predict.call_args_list, [call(case['text']) for case in original])
        self.assertIsInstance(rows, list)
        self.assertEqual(len(rows), len(original))
        for case, row in zip(original, rows):
            self.assertEqual(set(row), {'lang', 'rule', 'expected', 'actual', 'ms'})
            for key in ('lang', 'rule', 'expected'):
                self.assertEqual(row[key], case[key])
            self.assertIn(type(row['ms']), (int, float))
            self.assertTrue(math.isfinite(row['ms']))
            self.assertGreaterEqual(row['ms'], 0)
        return rows

    def test_only_text_reaches_predictor_and_order_is_preserved(self):
        cases = [
            dict(id='z', lang='zh', rule='PII-010', expected='ALLOW', text='  合成案例甲。\n'),
            dict(id='a', lang='en', rule='PII-008', expected='REVIEW', text='Synthetic example B.'),
        ]
        rows = self.evaluate(cases, ['\tREVIEW\n', ' ALLOW '])
        self.assertEqual([row['actual'] for row in rows], ['REVIEW', 'ALLOW'])
        again = self.evaluate(cases, ['ALLOW', 'REVIEW'])
        self.assertEqual([row['actual'] for row in again], ['ALLOW', 'REVIEW'])
        self.assertEqual([row['actual'] for row in rows], ['REVIEW', 'ALLOW'])

    def test_invalid_predictions_do_not_leak_or_change_adjacent_results(self):
        invalid = [None, False, 1, b'ALLOW', ['ALLOW'], {'label': 'ALLOW'}, '', '  ', 'allow',
                   'BLOCK', 'ALLOW\nREVIEW', 'ALLOW: synthetic explanation', 'REVIEW.',
                   RuntimeError('synthetic error detail'), TimeoutError('synthetic timeout')]
        responses = ['REVIEW', *invalid, 'ALLOW']
        cases = [dict(id=str(i), lang='en', rule='PII-008', expected='REVIEW',
                      text=f'Synthetic example {i}.') for i in range(len(responses))]
        rows = self.evaluate(cases, responses)
        self.assertEqual([row['actual'] for row in rows], ['REVIEW', *(['ERROR'] * len(invalid)), 'ALLOW'])

    def test_fixed_decision_schema(self):
        schema = self.runner['questions']()['privacy']
        self.assertEqual(set(schema['criteria']), {'REVIEW', 'ALLOW'})
        reverse = self.runner['questions'](True)['privacy']
        self.assertEqual(reverse, schema)
        self.assertEqual(list(reverse['criteria']), list(reversed(schema['criteria'])))
        self.assertEqual(schema['type'], 'choice')
        schema['criteria'].clear()
        self.assertEqual(len(self.runner['questions']()['privacy']['criteria']), 2)

    def test_bilingual_pairs_require_both_predictions(self):
        cases = self.runner['load_cases']()
        rows = self.evaluate(cases, [c['expected'] for c in cases])
        rows[8]['actual'] = 'ERROR'
        rows[9]['actual'] = 'ERROR'
        rows[0]['actual'] = 'ERROR'
        self.assertEqual(self.runner['contrasts'](cases, rows),
                         {'bilingual_pairs_correct': 10, 'distractors_correct': 6})

    def test_checked_directory_rejects_modified_source_and_isolates_tokenizer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            shutil.copyfile(SOURCE / 'evaluate.py', root / 'evaluate.py')
            checked = runpy.run_path(str(root / 'evaluate.py'))['checked_directory']
            bundle = root / 'bundle'
            bundle.mkdir()
            files = ['tokenizer.json', 'inference.py', 'model.safetensors']
            for name in files:
                (bundle / name).write_bytes(b'fixture')
            sums = [sha256(b'fixture').hexdigest() + '  ' + name for name in files]
            (root / 'models.json').write_text(json.dumps({'fixture': {'sha256sums': sums}}))
            copy = checked(bundle, 'fixture', root / 'copy')
            (copy / 'tokenizer.json').write_bytes(b'changed')
            self.assertEqual((bundle / 'tokenizer.json').read_bytes(), b'fixture')
            (bundle / 'inference.py').write_text('raise AssertionError()')
            with self.assertRaises(ValueError):
                checked(bundle, 'fixture', root / 'modified')

    def test_pinned_corpus_rejects_even_valid_json_changes(self):
        with tempfile.TemporaryDirectory(prefix='semantic fixture ') as tmp:
            for name in ('evaluate.py', 'cases.json'):
                shutil.copyfile(SOURCE / name, Path(tmp) / name)
            corpus = Path(tmp) / 'cases.json'
            load_cases = runpy.run_path(str(Path(tmp) / 'evaluate.py'))['load_cases']
            self.assertTrue(load_cases())
            corpus.write_bytes(corpus.read_bytes() + b'\n')
            with self.assertRaises(ValueError):
                load_cases()


if __name__ == '__main__':
    unittest.main()
