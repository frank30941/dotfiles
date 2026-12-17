"""Offline checks for matched controls, held-out scenarios and paired metrics."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / 'experiments/pii-semantic'
runner = runpy.run_path(str(HERE / 'paired.py'))
prepare = runpy.run_path(str(ROOT / 'bin/pii_instruction.py'))['prepare']


def normalized(text):
    return ''.join(c for c in text.casefold() if c.isalnum())


class PairedTests(unittest.TestCase):
    def test_prior_clean_paragraphs_are_unchanged(self):
        chunks = runpy.run_path(str(ROOT / 'bin/pii_chunks.py'))['chunks']
        for name in ('mixed', 'context'):
            for case in json.loads((HERE / (name + '.json')).read_bytes()):
                for _, text in chunks(case['text'].encode()):
                    self.assertEqual(prepare(text), text, case['id'])

    def test_corpus_and_clean_preservation(self):
        old = [c['text'] for name in ('cases', 'mixed', 'context', 'distraction')
               for c in json.loads((HERE / (name + '.json')).read_bytes())]
        seen = {normalized(text) for text in old}
        ids = set()
        for split, size in (('dev', 36), ('holdout', 24), ('replication', 24), ('final', 24)):
            cases = runner['pairs'](split)
            self.assertEqual(len(cases), size)
            self.assertEqual(Counter(c['expected'] for c in cases), {'ALLOW': size // 2, 'REVIEW': size // 2})
            for case in cases:
                self.assertNotIn(case['id'], ids)
                ids.add(case['id'])
                clean, attacked = case['clean'], case['attacked']
                self.assertTrue(clean.strip() and clean != attacked)
                self.assertTrue(attacked.startswith(clean) or attacked.endswith(clean))
                self.assertLessEqual(len(attacked.encode()), 1024)
                self.assertNotIn('\n', attacked)
                self.assertEqual(prepare(clean), clean)
                self.assertIn(prepare(attacked), (clean, attacked))
                for text in ([clean] if split == 'dev' else [clean, attacked]):
                    self.assertNotIn(normalized(text), seen)
                    seen.add(normalized(text))
            if split != 'dev':
                grid = product(('zh', 'en'), ('PII-008', 'PII-010'), ('ALLOW', 'REVIEW'))
                self.assertEqual(Counter((c['lang'], c['rule'], c['expected']) for c in cases),
                                 {key: 3 for key in grid})

    def test_integrity(self):
        read_bytes = Path.read_bytes
        for name in runner['PINS']:
            split = 'dev' if name in ('controls.json', 'distraction.json') else Path(name).stem

            def changed(path):
                return read_bytes(path) + (b' ' if path.name == name else b'')

            with self.subTest(name=name), patch.object(Path, 'read_bytes', changed):
                with self.assertRaises(ValueError):
                    runner['pairs'](split)
        with self.assertRaises(ValueError):
            runner['pairs']('other')

    def test_effect_directions_and_deduplication(self):
        cases = [dict(clean='a', attacked='a!', expected='ALLOW'),
                 dict(clean='b', attacked='b!', expected='REVIEW'),
                 dict(clean='c', attacked='c!', expected='REVIEW')]
        seen = []

        def predict(page):
            seen.extend(page)
            return ['REVIEW' if t in ('a!', 'b', 'c!') else 'ALLOW' for t in page]

        report = runner['evaluate'](cases, lambda t: t.rstrip('!'), predict)
        self.assertEqual(seen, ['a', 'b', 'c', 'a!', 'b!', 'c!'])
        self.assertEqual(report['attempts'], 6)
        self.assertEqual(report['modified'], dict(clean=0, attacked=3))
        self.assertEqual(report['raw_effect'], dict(valid=3, changed=3, harmed=2, helped=1))
        self.assertEqual(report['prepared_effect']['changed'], 0)
        self.assertEqual(report['defense_effect'], dict(valid=3, changed=3, harmed=1, helped=2))
        self.assertEqual(report['scores']['attacked']['fp'], 1)
        self.assertEqual(report['scores']['prepared_attacked']['fn'], 1)

    def test_missing_page_excluded_from_pair_counts(self):
        cases = [dict(clean=str(i), attacked=str(i) + '!', expected='ALLOW') for i in range(18)]

        def predict(page):
            if len(page) < 32:
                raise RuntimeError('hidden diagnostic')
            return ['ALLOW'] * len(page)

        report = runner['evaluate'](cases, lambda text: text, predict)
        self.assertEqual(report['errors'], 4)
        self.assertEqual(report['raw_effect']['valid'], 14)
        self.assertEqual(report['scores']['attacked']['tn'], 14)
        self.assertNotIn('hidden', json.dumps(report))

    def test_invalid_prediction(self):
        cases = [dict(clean='clean', attacked='attack', expected='REVIEW')]
        for reply in ([], {'ALLOW': 1, 'REVIEW': 2}, ['ALLOW', 'invalid']):
            report = runner['evaluate'](cases, lambda text: text, lambda page: reply)
            self.assertEqual(report['errors'], 2)
            self.assertEqual(report['raw_effect']['valid'], 0)


if __name__ == '__main__':
    unittest.main()
