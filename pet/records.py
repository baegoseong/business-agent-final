"""기록 한 건을 만드는 규칙."""

from __future__ import annotations

import re
from datetime import datetime

from .constants import ACTIONS, EMOTIONS, LINE_MAX, SITUATIONS, TIME_SLOTS

QUOTE_MAX = 100  # 장면 하나에 옮겨 적는 일기 구절 길이


def clean_line(value) -> str | None:
    """장면 말풍선은 1~30자 글만 받는다. 아니면 버린다."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if 0 < len(value) <= LINE_MAX else None


def clean_quote(value, diary: str) -> str | None:
    """일기에 실제로 있는 구절만 받는다. AI가 고쳐 쓰거나 지어낸 말은 버린다."""
    if not isinstance(value, str):
        return None
    value = value.strip().strip("\"'“”‘’").strip()
    for candidate in (value, value.rstrip(" .,!?…~")):  # 끝에 덧붙인 문장 부호는 눈감아 준다
        if 1 < len(candidate) <= QUOTE_MAX and candidate in diary:
            return candidate
    return None


def time_slot_of(hour: int) -> str:
    """아침 05–11시, 낮 11–17시, 저녁 17–21시, 밤 21–05시."""
    if 5 <= hour < 11:
        return "아침"
    if 11 <= hour < 17:
        return "낮"
    if 17 <= hour < 21:
        return "저녁"
    return "밤"


def pose_of(action: str | None) -> str:
    """행동 8가지는 같은 이름의 자세, '기타'와 None은 기본 자세."""
    return action if action in ACTIONS[:-1] else "기본"


def _check_date(value) -> str:
    message = "date(날짜): YYYY-MM-DD 형식의 날짜를 넣어 주세요."
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(message)
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError(message) from None
    return value


def _check_choice(fields: dict, key: str, label: str, allowed: list, required: bool):
    value = fields.get(key)
    if value is None and not required:
        return None
    if value not in allowed:
        raise ValueError(f"{key}({label}): 목록 안의 값을 골라 주세요.")
    return value


def build_record(fields: dict, diary: str) -> dict:
    """확인한 항목과 일기 원문으로 id·seq가 없는 기록을 만든다."""
    if not isinstance(fields, dict):
        raise ValueError("fields(항목): 항목이 필요해요.")
    if not isinstance(diary, str) or not diary.strip():
        raise ValueError("diary(일기): 일기를 써 주세요.")

    reason = fields.get("reason")
    if reason is not None and not isinstance(reason, str):
        raise ValueError("reason(이유): 글로 써 주세요.")
    planned = fields.get("planned")
    if planned is not None and not isinstance(planned, bool):
        raise ValueError("planned(예정 여부): 참 또는 거짓이어야 해요.")

    record = {
        "date": _check_date(fields.get("date")),
        "situation": _check_choice(fields, "situation", "상황", SITUATIONS, True),
        "emotion": _check_choice(fields, "emotion", "감정", EMOTIONS, False),
        "action": _check_choice(fields, "action", "행동", ACTIONS, False),
        "time_slot": _check_choice(fields, "time_slot", "시간대", TIME_SLOTS, True),
        "reason": (reason or "").strip() or None,
        "planned": bool(planned),
        "diary": diary,
    }
    line = clean_line(fields.get("line"))
    if line:
        record["line"] = line
    what = fields.get("what")
    if isinstance(what, str) and 0 < len(what) <= LINE_MAX:
        record["what"] = what  # 목록에 없는 행동의 이름(찜질방 가기 등)
    quote = clean_quote(fields.get("quote"), diary)
    if quote:
        record["quote"] = quote
    return record
