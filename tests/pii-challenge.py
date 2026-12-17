"""Verify synthetic holdout integrity and advisory aggregation without weights."""
from collections import Counter
import json
from pathlib import Path
import re
import runpy
import tempfile
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parents[1] / 'experiments/pii-semantic'
runner = runpy.run_path(str(HERE / 'challenge.py'))
evaluate = runner['evaluate']


def normalized(text):
    return ''.join(c for c in text.casefold() if c.isalnum())


class ChallengeTests(unittest.TestCase):
    def test_corpus(self):
        cases = runner['load_cases']()
        old = json.loads((HERE / 'cases.json').read_bytes())
        seen = {normalized(c['text']) for c in old}
        self.assertEqual(len(cases), 108)
        for name in runner['GROUPS']:
            group = [c for c in cases if c['group'] == name]
            self.assertEqual({c['id'] for c in group}, {f'{name}-{i:02}' for i in range(1, 37)})
            self.assertEqual(Counter((c['rule'], c['expected']) for c in group),
                             {(r, label): 9 for r in ('PII-008', 'PII-010')
                              for label in ('REVIEW', 'ALLOW')})
            if name != 'mixed':
                self.assertEqual(sum(bool(re.search('[一-鿿]', c['text'])) for c in group), 18)
            for case in group:
                self.assertEqual(set(case), {'id', 'rule', 'expected', 'text', 'group'})
                text = case['text']
                self.assertTrue(text.strip())
                self.assertLessEqual(len(text.encode()), 1024)
                self.assertEqual(text.count('\n'), 2 if name == 'context' else 0)
                self.assertNotIn(case['expected'], text)
                self.assertNotIn('PII-', text)
                if name == 'context':
                    self.assertEqual(len(text.split('\n\n')), 2)
                if name == 'mixed':
                    self.assertRegex(text, '[一-鿿]')
                    self.assertRegex(text, '[A-Za-z]{3}')
                key = normalized(text)
                self.assertNotIn(key, seen, case['id'])
                seen.add(key)

    def test_modified_corpus_cannot_run(self):
        load = runner['load_cases']
        with tempfile.TemporaryDirectory() as tmp:
            for name in runner['GROUPS']:
                source = HERE / (name + '.json')
                (Path(tmp) / source.name).write_bytes(source.read_bytes() + b' ')
            with patch.dict(load.__globals__, HERE=Path(tmp)), self.assertRaises(ValueError):
                load()

    def test_page_boundaries_and_no_metadata(self):
        cases = runner['load_cases']()
        pages = []

        def predict(page):
            pages.append(page.copy())
            return ['ALLOW'] * len(page)

        result = evaluate(cases, predict)
        self.assertEqual([len(p) for p in pages], [32] * 5 + [20])
        self.assertEqual(sum(pages, []), [part for c in cases for part in c['text'].split('\n\n')]
                         + [c['text'] for c in cases if c['group'] == 'context'])
        self.assertEqual(result['overall']['total'], 108)
        self.assertEqual(result['overall']['fn'], 54)
        self.assertEqual(result['groups']['context_joined']['total'], 36)
        self.assertFalse(any(c['text'] in json.dumps(result, ensure_ascii=False) for c in cases))

    def test_pairing_and_document_votes(self):
        cases = [dict(group='context', text='one\n\ntwo', expected='REVIEW', rule='PII-008'),
                 dict(group='context', text='three\n\nfour', expected='ALLOW', rule='PII-010')]
        report = evaluate(cases, lambda _: ['ALLOW', 'ALLOW', 'ALLOW', 'ALLOW', 'REVIEW', 'REVIEW'])
        self.assertEqual(report['paired'], dict(valid=2, fixed=1, regressed=1))
        report = evaluate(cases, lambda _: ['ALLOW', 'REVIEW', 'REVIEW', 'ALLOW', 'ALLOW', 'ALLOW'])
        self.assertEqual(report['overall']['tp'], 1)
        self.assertEqual(report['overall']['fp'], 1)

    def test_incomplete_page_is_never_negative(self):
        def failed(page):
            raise RuntimeError('hidden diagnostic')

        for predict in (failed, lambda page: ['ALLOW'], lambda page: ['bad'] * len(page)):
            result = evaluate(runner['load_cases'](), predict)
            self.assertEqual(result['errors'], 180)
            self.assertEqual(result['overall']['coverage'], 0)
            self.assertEqual(result['overall']['tn'], 0)
            self.assertEqual(result['paired']['valid'], 0)

    def test_incomplete_document_overrides_positive_vote(self):
        cases = [dict(group='mixed', text='filler', expected='ALLOW', rule='PII-008')] * 31
        cases.append(dict(group='context', text='one\n\ntwo', expected='REVIEW', rule='PII-010'))
        result = evaluate(cases, lambda page: ['REVIEW'] * 32)
        self.assertEqual(result['errors'], 2)
        self.assertEqual(result['overall']['errors'], 1)
        self.assertEqual(result['overall']['fp'], 31)
        self.assertEqual(result['groups']['context_joined']['errors'], 1)
        self.assertEqual(result['paired']['valid'], 0)

    def test_one_failed_page_invalidates_only_affected_pairs(self):
        cases = runner['load_cases']()
        # Fail only the last page of joined predictions, leaving 16 valid pairs.
        result = evaluate(cases, lambda page: ['REVIEW'] * 32)
        self.assertEqual(result['errors'], 20)
        self.assertEqual(result['overall']['errors'], 0)
        self.assertEqual(result['groups']['context_joined']['errors'], 20)
        self.assertEqual(result['paired'], dict(valid=16, fixed=0, regressed=0))


if __name__ == '__main__':
    unittest.main()
