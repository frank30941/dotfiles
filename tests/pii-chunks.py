"""Offline checks with synthetic Markdown."""

from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
chunks = runpy.run_path(str(ROOT / 'bin/pii_chunks.py'))['chunks']


class ChunkTests(unittest.TestCase):
    def test_paragraphs(self):
        data = '\r\n# Example\r\n  測試  \r\n \t\n\nnext\n'
        self.assertEqual(list(chunks(data.encode())), [(2, '# Example\n  測試  '), (6, 'next')])
        self.assertEqual(list(chunks(b' \n\t\n')), [])

    def test_keep_whole_lines(self):
        first = '中' * 341
        self.assertEqual(list(chunks((first + '\nx\ny').encode())), [(1, first), (2, 'x\ny')])
        exact = 'a' * 1020 + '\n文'
        self.assertEqual(list(chunks(exact.encode())), [(1, exact)])

    def test_long_line(self):
        line = 'x' * 1023 + '🍎語' * 400
        parts = list(chunks(('before\n' + line + '\nend').encode()))
        self.assertEqual(parts[0], (1, 'before'))
        self.assertTrue(all(start == 2 for start, _ in parts[1:]))
        self.assertEqual(''.join(text for _, text in parts[1:]), line + '\nend')
        self.assertTrue(all(len(text.encode()) <= 1024 for _, text in parts))

    def test_no_blank_fragments(self):
        self.assertEqual(list(chunks(b' ' * 2048 + b'ok')), [(1, 'ok')])

    def test_validate_before_yielding(self):
        for suffix in (b'\0', b'\xff', b'\x01', b'\xf0\x9f'):
            with self.assertRaises(ValueError):
                next(chunks(b'valid\n\n' + suffix))

    def test_caller_controls_count(self):
        self.assertEqual(len(list(chunks(b'ok\n\n' * 33))), 33)


if __name__ == '__main__':
    unittest.main()
