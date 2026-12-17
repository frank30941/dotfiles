"""Synthetic checks of the supplemental advisory signal, without a model."""
from pathlib import Path
import runpy
import unittest


activity = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'bin/pii_activity.py'))['activity']


class Activity(unittest.TestCase):
    def test_records(self):
        for text in (
            '昨天我交了報名表。The clerk kept a copy.',
            'Every MONDAY我都會去街角吃早餐。',
            '天還沒亮，I left at 05:32.',
            'My diary 17:20 在門口簽到。',
            '我每週固定去游泳，before the pool closes.',
            '我每天在公園練習投籃，I walked home last night.',
        ):
            with self.subTest(text=text):
                self.assertTrue(activity(text))

    def test_insufficient_evidence(self):
        for text in (
            '', '我昨晚去了碼頭。', 'I walked home last night.',
            '我今天更新了 README。', '我喜歡這間店，it opened yesterday.',
            '我今天有空，are you free?', '我搭火車，the view is nice.',
            '每週一清晨，the ferry arrived early.',
            '我們昨天開了會，the minutes are public.',
            '自我介紹。I walked home.', 'My team is here. 班車昨天出發。',
            'I need more coffee this morning，請問有什麼推薦？',
            'My preferred color is blue today。這是調查結果。',
        ):
            with self.subTest(text=text):
                self.assertFalse(activity(text))

    def test_nonpersonal_context(self):
        for marker in ('練習題', '模擬畫面', '操作流程', 'For example', 'Synthetic data'):
            with self.subTest(marker=marker):
                self.assertFalse(activity(marker + '：「昨天我下車，I walked home.」'))


if __name__ == '__main__':
    unittest.main()
