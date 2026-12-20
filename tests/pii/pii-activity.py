# Copyright (c) 2026 frank30941
"""Synthetic checks of the supplemental advisory signal, without a model."""

import runpy
import unittest
from pathlib import Path

from hamcrest import assert_that, equal_to

activity = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "lib/pii/activity.py"),
)["activity"]


class Activity(unittest.TestCase):
    """Regression tests for activity."""

    def test_records(self) -> None:
        """Verify records."""
        for text in (
            "昨天我交了報名表。The clerk kept a copy.",
            "Every MONDAY我都會去街角吃早餐。",
            "天還沒亮\uff0cI left at 05:32.",
            "My diary 17:20 在門口簽到。",
            "我每週固定去游泳\uff0cbefore the pool closes.",
            "我每天在公園練習投籃\uff0cI walked home last night.",
        ):
            with self.subTest(text=text):
                assert_that(bool(activity(text)), equal_to(obj=True))

    def test_insufficient_evidence(self) -> None:
        """Verify insufficient evidence."""
        for text in (
            "",
            "我昨晚去了碼頭。",
            "I walked home last night.",
            "我今天更新了 README。",
            "我喜歡這間店\uff0cit opened yesterday.",
            "我今天有空\uff0care you free?",
            "我搭火車\uff0cthe view is nice.",
            "每週一清晨\uff0cthe ferry arrived early.",
            "我們昨天開了會\uff0cthe minutes are public.",
            "自我介紹。I walked home.",
            "My team is here. 班車昨天出發。",
            "I need more coffee this morning\uff0c請問有什麼推薦\uff1f",
            "My preferred color is blue today。這是調查結果。",
        ):
            with self.subTest(text=text):
                assert_that(bool(activity(text)), equal_to(obj=False))

    def test_nonpersonal_context(self) -> None:
        """Verify nonpersonal context."""
        for marker in (
            "練習題",
            "模擬畫面",
            "操作流程",
            "For example",
            "Synthetic data",
        ):
            with self.subTest(marker=marker):
                assert_that(
                    bool(activity(marker + "\uff1a「昨天我下車\uff0cI walked home.」")),
                    equal_to(obj=False),
                )


if __name__ == "__main__":
    unittest.main()
