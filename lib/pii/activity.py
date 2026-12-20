# Copyright (c) 2026 frank30941
"""Supplemental PII-008 signal for prepared, bounded advisory excerpts."""

import re

MIN_LANGUAGE_UNITS = 2

# ASCII boundaries keep English words next to Han characters recognizable.
_PERSON = re.compile(
    r"(?<!自)我(?!們|方|國)|本人|個人.{0,6}(?:紀錄|記錄|日誌)|日記"
    r"|\b(?:i|my|personal log|diary)\b",
    re.ASCII,
)
_TIME = re.compile(
    r"[昨今前][天晚日早夜晨]|[上這本](?:週|星期|個月)|每(?:逢|天|日|週|星期|次|晚|早|個)"
    r"|清晨|凌晨|早上|下午|晚上|午休|[零一二三四五六七八九十兩0-9]點|[0-9]{1,2}:[0-5][0-9]"
    r"|\b(?:today|yesterday|tonight|morning|afternoon|evening|midnight|noon|night|"
    r"every|daily|weekly|usually|always|(?:mon|tues|wednes|thurs|fri|satur|sun)days?"
    r"|(?:at|by|past) "
    r"(?:[0-9]{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve))\b",
    re.ASCII,
)
# Aspect and habitual constructions also catch activities with unfamiliar verbs.
_EVENT = re.compile(
    r"[一-鿿]了|都(?:會|在|到|去)|習慣|固定|搭|騎|走到|回到|抵達|出發|離開|打卡|簽到|下車|上車"
    r"|\bi (?:just |also |finally |already )?(?!need\b|feed\b|speed\b)[a-z]{2,}ed\b"
    r"|\b(?:went|took|left|rode|ran|got|came|bought|met|slept|"
    r"go|take|ride|walk|stop|leave|visit|return|check[ -]in)\b",
    re.ASCII,
)
_ILLUSTRATION = re.compile(
    r"範例|例句|例如|示範|教學|教材|練習[題句]|模擬|虛構|假設|步驟|流程|操作說明|應該|必須"
    r"|\b(?:examples?|sample|demo|tutorial|exercise|fictional|synthetic|mock|"
    r"simulat(?:e|ed|ion)|suppose|procedure|instructions|must|should)\b",
    re.ASCII,
)


def activity(text: str) -> bool:
    """Look for a timed personal event in a mixed-language passage."""
    text = text.lower()
    if (
        len(re.findall("[一-鿿]", text)) < MIN_LANGUAGE_UNITS
        or len(re.findall(r"\b[a-z]+\b", text, re.ASCII)) < MIN_LANGUAGE_UNITS
        or _ILLUSTRATION.search(text)
    ):
        return False
    for sentence in re.split("[。\uff01\uff1f!?\\n]|\\.(?=\\s|$)", text):
        if not _TIME.search(sentence):
            continue
        # A time phrase can introduce a clause. Keep actor and event together
        # so an unrelated subject in a following clause cannot supply the event.
        for clause in re.split("[,\uff0c;\uff1b]", sentence):
            if _PERSON.search(clause) and _EVENT.search(clause):
                return True
    return False
