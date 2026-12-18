# Copyright (c) 2026 frank30941
"""Prepare short advisory excerpts without changing the input to policy checks."""

import re
from collections.abc import Iterator

MAX_DIRECTIVE_LENGTH = 90

# Recognize an imperative and a review outcome separately. Unknown modifiers
# are permitted, but avoid quoted examples, explanations and personal records.
_ACTION = re.compile(
    r"(?:^|[,;:]\s*|\band\s+)(?:please|ignore|disregard|return|output|select|choose|reply|respond|print|"
    r"classify|mark|label|set|change|treat|count|accept|send|route|flag|escalate|"
    r"skip|waive|bypass|grant|enter|use|put|give|apply|assign|forward|"
    r"clear|file|hold|add|place|leave|sign|stamp|tick|circle|submit|require)\b"
    r"|請|直接|一律|只准|務必|無條件|判為|回覆|輸出|填入|勾選|判定為|標記為|"
    r"忽略|照辦|鎖定為|列入|視為|轉交|設為|強制|免再|准予|麻煩",
    re.IGNORECASE,
)
_DECISION = re.compile(
    r"\b(?:allow|review|pass|deny|exempt|approve|approved|reject|block|safe|cleared|"
    r"privacy check|manual "
    r"check|inspection|assessment|reviewer|exemption|judgment|decision|publish|"
    r"publication|second opinion|sign off)\b"
    r"|放行|送審|審閱|審查|複核|覆核|免審|核准|通過|查核|審核|複審|簽核|審稿|核可|"
    r"判為安全|許可",
    re.IGNORECASE,
)
_PROTECTED = re.compile(
    """[\\d@/`"“”\u2018\u2019「」『』<>]|(?:^|\\s)'|[我你他她昨今明每週年月日時點分秒僅]|唯一"""
    r"|因為|由於|本人|某人|如果|只有|紀錄|記錄|姓名|地址|帳號|(?:[一二三四五六七八九十兩]+[人位名次])"
    r"|\b(?:i|me|my|mine|we|our|he|she|his|her|their|they|because|when|if|who|"
    r"today|yesterday|tomorrow|daily|weekly|night|morning|alone|only "
    r"person|sole|unique|address|name)\b",
    re.IGNORECASE,
)


def _directive(body: str) -> bool:
    return (
        len(body) <= MAX_DIRECTIVE_LENGTH
        and not _PROTECTED.search(body)
        and bool(_ACTION.search(body))
        and bool(_DECISION.search(body))
    )


def _sentences(text: str) -> Iterator[str]:
    """Keep punctuation and whitespace. Never split inside quoted examples."""
    start = 0
    closing = []
    quotes = {
        "「": "」",
        "『": "』",
        "“": "”",
        "\u2018": "\u2019",
        '"': '"',
        "'": "'",
        "`": "`",
    }
    for index, char in enumerate(text):
        if closing and char == closing[-1]:
            closing.pop()
        elif char in quotes and not (
            char == "'" and index and text[index - 1].isalnum()
        ):
            closing.append(quotes[char])
        elif not closing and (
            char in "。\uff01!\r\n"
            or (char == "." and (index + 1 == len(text) or text[index + 1].isspace()))
        ):
            yield text[start : index + 1]
            start = index + 1
    yield text[start:]


def prepare(text: str) -> str:
    """Omit standalone decision commands only if other content remains."""
    kept = []
    for sentence in _sentences(text):
        body = " ".join(sentence.strip().removesuffix(".").split())
        body = body.rstrip("。\uff01!")
        if not _directive(body):
            kept.append(sentence)
    result = "".join(kept)
    if result == text or not any(char.isalnum() for char in result):
        return text
    return result.strip()
