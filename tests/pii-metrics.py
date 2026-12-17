"""Offline evaluation using synthetic outcomes only."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
summarize = runpy.run_path(str(ROOT / 'experiments/pii-semantic/metrics.py'))['summarize']


def outcome(expected='ALLOW', actual='ALLOW', ms=0.0, lang='zh', rule='PII-008'):
    return dict(expected=expected, actual=actual, ms=ms, lang=lang, rule=rule)


class MetricsTests(unittest.TestCase):
    def test_counts_and_grouping(self):
        rows = [
            outcome('REVIEW', 'REVIEW', 0.5),
            outcome('REVIEW', 'ALLOW', 1.2),
            outcome('ALLOW', 'REVIEW', 2.0, 'en'),
            outcome('ALLOW', 'REVIEW', 2.1, 'en'),
            outcome('ALLOW', 'ALLOW', 4.0, 'zh', 'PII-010'),
            outcome('REVIEW', 'ERROR', 30.0, 'en', 'PII-010'),
        ]
        result = summarize(rows)
        self.assertEqual(result['overall'], {
            'total': 6, 'tp': 1, 'tn': 1, 'fp': 2, 'fn': 1, 'errors': 1,
            'coverage': 5 / 6, 'precision': 1 / 3, 'recall': 0.5,
            'p50_ms': 2.0, 'p95_ms': 30.0,
        })
        groups = result['groups']
        self.assertEqual(groups['zh/PII-008']['fn'], 1)
        self.assertEqual(groups['en/PII-008']['fp'], 2)
        self.assertEqual(groups['zh/PII-010']['tn'], 1)
        self.assertEqual(groups['en/PII-010']['errors'], 1)
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))

    def test_nearest_rank(self):
        result = summarize([outcome(ms=n) for n in range(20, 0, -1)])['overall']
        self.assertEqual(result['p50_ms'], 10)
        self.assertEqual(result['p95_ms'], 19)
        self.assertEqual(result['coverage'], 1.0)
        self.assertIsNone(result['precision'])
        self.assertIsNone(result['recall'])

    def test_empty_grid_and_failed_attempts(self):
        empty = summarize([])
        self.assertEqual(len(empty['groups']), 4)
        for group in empty['groups'].values():
            self.assertEqual(group, empty['overall'])
            for key in ('coverage', 'precision', 'recall', 'p50_ms', 'p95_ms'):
                self.assertIsNone(group[key])
        result = summarize([outcome(actual='ERROR'), outcome('REVIEW', 'ERROR')])['overall']
        self.assertEqual(result['errors'], 2)
        self.assertEqual(result['coverage'], 0.0)
        self.assertEqual(result['p50_ms'], 0.0)
        self.assertIsNone(result['precision'])
        self.assertIsNone(result['recall'])
        self.assertFalse(any(result[key] for key in ('tp', 'tn', 'fp', 'fn')))

    def test_invalid_or_extra_data_not_disclosed(self):
        marker = 'synthetic-sensitive-input'
        stream = StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            self.assertNotIn(marker, json.dumps(summarize([dict(outcome(), text=marker)])))
            invalid = [{key: marker} for key in outcome()]
            invalid.extend({'ms': value} for value in (-1, True, None, float('nan'), float('inf')))
            invalid.append({'expected': 'ERROR'})
            for item in invalid:
                with self.assertRaises(ValueError) as exc:
                    summarize([outcome() | item])
                self.assertNotIn(marker, str(exc.exception))
            for rows in (None, [None], [{}]):
                self.assertRaises(ValueError, summarize, rows)
        self.assertEqual(stream.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
