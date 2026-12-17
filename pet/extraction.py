"""일기를 장면으로 나눠 기록의 항목을 뽑는다. 저장은 하지 않는다."""

from __future__ import annotations

from datetime import datetime

from .ai_client import AIError
from .constants import (ACTIONS, EMOTIONS, HEARTS, MAX_SCENES, SITUATIONS, TIME_SLOTS, TITLE_ME_MAX,
                        TITLE_WHEN_MAX)
from .constants import LINE_MAX, TITLE_SLACK
from .records import clean_line, clean_quote, time_slot_of

WHAT_MAX = 12  # 한 일의 짧은 이름


def clean_what(value) -> str | None:
    """AI가 붙인 한 일의 짧은 이름. 12자 이하의 글만 남긴다."""
    if not isinstance(value, str):
        return None
    words = value.strip().rstrip(" .!~…")
    return words if 0 < len(words) <= WHAT_MAX else None


def sanitize_extraction(raw) -> dict:
    """AI가 준 값에서 목록 안의 값만 남긴다. 항상 6개 항목을 돌려준다."""
    data = raw if isinstance(raw, dict) else {}

    def pick(key, allowed):
        value = data.get(key)
        return value if isinstance(value, str) and value in allowed else None

    reason = data.get("reason")
    planned = data.get("planned")
    return {
        "situation": pick("situation", SITUATIONS),
        "emotion": pick("emotion", EMOTIONS),
        "action": pick("action", ACTIONS),
        "time_slot": pick("time_slot", TIME_SLOTS),
        "reason": reason.strip() if isinstance(reason, str) and reason.strip() else None,
        "planned": planned if isinstance(planned, bool) else False,
    }


# 펫은 비추기만 한다. 충고·평가·위로의 말이 든 제목은 쓰지 않는다.
NOT_MIRROR = ("해야", "하세요", "해 봐", "해봐", "힘내", "괜찮을 거야", "괜찮아질 거야", "잘했어", "못했어")


def _short(value, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    words = " ".join(value.split())
    if not words or len(words) > limit or any(bad in words for bad in NOT_MIRROR):
        return None
    return words


def sanitize_reading(raw) -> dict:
    """일기 전체의 마음과 거울 제목, 속말. 맞지 않는 값은 None으로 두고 화면은 정해 둔 문장을 쓴다."""
    data = raw if isinstance(raw, dict) else {}
    heart = data.get("heart")
    title = data.get("title") if isinstance(data.get("title"), dict) else {}
    when = _short(title.get("when"), TITLE_WHEN_MAX + TITLE_SLACK)
    me = _short(title.get("me"), TITLE_ME_MAX + TITLE_SLACK)
    return {
        "heart": heart if heart in HEARTS else None,
        "title": {"when": when, "me": me} if when and me else None,
        "inner": _short(clean_line(data.get("inner")), LINE_MAX),
    }


def sanitize_scenes(raw) -> list[dict]:
    """AI의 답에서 장면 1~5개를 만든다. "scenes"가 없으면 답 전체가 장면 하나다."""
    data = raw if isinstance(raw, dict) else {}
    items = data.get("scenes")
    if not isinstance(items, list):
        items = [data]

    scenes = [
        {**sanitize_extraction(item), "line": clean_line(item.get("line")), "quote": item.get("quote"),
         "what": clean_what(item.get("what"))}
        for item in items if isinstance(item, dict)
    ]
    # 감정도 행동도 없고 예정도 아닌 장면은 펫이 따라 할 것이 없다.
    useful = [s for s in scenes if s["emotion"] or s["action"] or s["planned"]]
    kept = useful or scenes[-1:] or [{**sanitize_extraction({}), "line": None, "quote": None, "what": None}]
    return kept[-MAX_SCENES:]


def main_index(scenes: list[dict]) -> int:
    """마지막으로 겪은 장면의 위치. 모두 예정이면 마지막 위치."""
    done = [i for i, scene in enumerate(scenes) if not scene.get("planned")]
    return done[-1] if done else len(scenes) - 1


def extract_fields(diary: str, ai, now: datetime) -> dict:
    """AI가 없거나 실패하면 source가 'manual'이고 항목이 비어 있다."""
    if not isinstance(diary, str) or not diary.strip():
        raise ValueError("diary(일기): 일기를 써 주세요.")
    today = now.date().isoformat()

    raw = None
    if ai is not None:
        try:
            raw = ai.extract(diary, today)
        except AIError:
            raw = None

    scenes = sanitize_scenes(raw)
    for scene in scenes:
        scene["date"] = today
        scene["quote"] = clean_quote(scene["quote"], diary)
        if scene["time_slot"] is None:
            scene["time_slot"] = time_slot_of(now.hour)
    fields = {k: v for k, v in scenes[main_index(scenes)].items() if k not in ("line", "quote", "what")}
    return {
        "source": "ai" if isinstance(raw, dict) else "manual",
        "fields": fields,
        "scenes": scenes,
        "reading": sanitize_reading(raw),
    }
