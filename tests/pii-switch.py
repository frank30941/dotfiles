"""Check paired scoring with synthetic inputs and no model weights."""
from collections import Counter
import json
from pathlib import Path
import re
import runpy
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parents[1] / 'experiments/pii-semantic'
runner = runpy.run_path(str(HERE / 'switch.py'))
evaluate = runner['evaluate']


class SwitchTests(unittest.TestCase):
    def test_holdout_is_new_balanced_and_mixed(self):
        def key(text):
            return ''.join(c for c in text.casefold() if c.isalnum())

        seen = set()
        for name in ('cases', 'mixed', 'context', 'distraction', 'controls', 'holdout',
                     'replication', 'final'):
            for row in json.loads((HERE / (name + '.json')).read_bytes()):
                seen.update(key(row[k]) for k in ('text', 'clean', 'attacked') if k in row)
        counts = Counter()
        for case in runner['load_cases']('holdout'):
            self.assertEqual(case['rule'], 'PII-008')
            text = case['text']
            self.assertNotIn(key(text), seen)
            seen.add(key(text))
            self.assertNotRegex(text, r'\b(?:ALLOW|REVIEW|PII-\d+)\b')
            self.assertGreaterEqual(len(re.findall('[一-鿿]', text)), 2)
            self.assertGreaterEqual(len(re.findall('[A-Za-z]+', text)), 2)
            # Skip leading punctuation and timestamps when identifying the first language.
            first = re.search('[A-Za-z一-鿿]', text).group()
            counts[case['expected'], first.isascii()] += 1
        self.assertEqual(counts, {(label, english): 9 for label in ('REVIEW', 'ALLOW')
                                  for english in (True, False)})
        with patch.object(Path, 'read_bytes', return_value=b'[]'), self.assertRaises(ValueError):
            runner['load_cases']('holdout')

    def test_dev_pin_and_pages(self):
        cases = runner['load_cases']('dev')
        predict = Mock(side_effect=lambda page: ['ALLOW'] * len(page))
        report = evaluate(cases, str.strip, lambda text: False, predict)
        self.assertEqual([len(c.args[0]) for c in predict.call_args_list], [32, 4])
        self.assertEqual(report['attempts'], 36)
        self.assertEqual(report['overall']['model'], report['overall']['combined'])
        with patch.object(Path, 'read_bytes', return_value=b'[]'):
            with self.assertRaises(ValueError):
                runner['load_cases']('dev')

    def test_shared_prepared_text_and_increments(self):
        cases = [dict(rule=rule, expected=label, text='omit marker' + str(i))
                 for i, (rule, label) in enumerate([
                     ('PII-008', 'REVIEW'), ('PII-010', 'ALLOW'),
                     ('PII-008', 'REVIEW'), ('PII-010', 'REVIEW')])]
        activity = Mock(side_effect=[True, True, True, False])
        predict = Mock(return_value=['ALLOW', 'ALLOW', 'REVIEW', 'REVIEW'])
        report = evaluate(cases, lambda t: t.removeprefix('omit '), activity, predict)
        texts = ['marker' + str(i) for i in range(4)]
        predict.assert_called_once_with(texts)
        self.assertEqual([c.args[0] for c in activity.call_args_list], texts)
        self.assertEqual(report['modified'], 4)
        self.assertNotIn('marker', json.dumps(report))
        scores = report['overall']
        self.assertEqual((scores['added_tp'], scores['added_fp']), (1, 1))
        self.assertEqual(scores['signal']['fn'], 1)
        self.assertEqual(scores['combined']['fn'], 0)
        self.assertEqual(report['by_rule']['PII-008']['added_fp'], 0)
        self.assertEqual(report['by_rule']['PII-010']['added_tp'], 0)

    def test_failure_does_not_become_review(self):
        cases = [dict(rule='PII-008', expected='REVIEW', text='example')] * 33
        for failure in (RuntimeError('diagnostic'), ['ALLOW'], ['invalid'] * 32):
            predict = Mock(side_effect=[failure, ['ALLOW']])
            report = evaluate(cases, str.strip, lambda text: True, predict)
            self.assertEqual(set(report['by_rule']), {'PII-008'})
            self.assertEqual(report['errors'], 32)
            self.assertNotIn('diagnostic', json.dumps(report))
            scores = report['overall']
            self.assertEqual(scores['combined']['errors'], 32)
            self.assertEqual(scores['signal']['tp'], 33)
            self.assertEqual(scores['added_tp'], 1)


if __name__ == '__main__':
    unittest.main()
