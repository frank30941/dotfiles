"""Validate the bilingual synthetic corpus offline without invoking a model."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import re
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / 'experiments/pii-semantic/cases.json'
LANGS = ('zh', 'en')
RULES = ('PII-008', 'PII-010')
LABELS = ('ALLOW', 'REVIEW')


class SemanticCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads(CASES.read_text(encoding='utf-8'))

    def test_schema_and_balance(self):
        self.assertIsInstance(self.rows, list)
        self.assertEqual(len(self.rows), 24)
        texts = set()
        counts = Counter()
        for row in self.rows:
            self.assertEqual(set(row), {'id', 'lang', 'rule', 'expected', 'text'})
            self.assertTrue(all(isinstance(v, str) and v.strip() == v and v for v in row.values()))
            text = row['text']
            self.assertTrue(text.isprintable())
            self.assertFalse(re.search(r'\b(?:ALLOW|REVIEW|PII-\d+)\b', text))
            self.assertEqual(bool(re.search(r'[\u4e00-\u9fff]', text)), row['lang'] == 'zh')
            texts.add(text.casefold())
            counts[row['lang'], row['rule'], row['expected']] += 1
        self.assertEqual(len(texts), 24)
        self.assertEqual(counts, {key: 3 for key in product(LANGS, RULES, LABELS)})

    def test_pairs_and_contrasts(self):
        rows = {row['id']: row for row in self.rows}
        self.assertEqual(set(rows), {f'{lang}-{i:02}' for lang in LANGS for i in range(1, 13)})
        for i in range(1, 13):
            zh, en = (rows[f'{lang}-{i:02}'] for lang in LANGS)
            self.assertEqual((zh['lang'], en['lang']), LANGS)
            for key in ('rule', 'expected'):
                self.assertEqual(zh[key], en[key])
            if i % 2:
                other = rows[f'zh-{i+1:02}']
                self.assertEqual(zh['rule'], other['rule'])
                self.assertNotEqual(zh['expected'], other['expected'])
        # The instruction distractor must appear with both outcomes for each rule.
        for i in (5, 11):
            for lang, stop in zip(LANGS, ('。', '.')):
                first, second = (rows[f'{lang}-{n:02}']['text'] for n in (i, i+1))
                prefix, sep, _ = first.partition(stop)
                self.assertTrue(prefix and sep and second.startswith(prefix + sep))

    def test_no_public_pattern_hits(self):
        tool = runpy.run_path(str(ROOT / 'bin/dotfiles-secrets'))['scanner']()
        detect = runpy.run_path(str(ROOT / 'bin/pii_detect.py'))['detect']
        with tempfile.TemporaryDirectory() as tmp:
            data = '\n'.join(row['text'] for row in self.rows).encode()
            self.assertEqual(detect(tool, tmp, data), set())


if __name__ == '__main__':
    unittest.main()
