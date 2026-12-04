"""일기에서 기록의 항목을 뽑는다. 저장은 하지 않는다."""

from __future__ import annotations

from datetime import datetime

from .ai_client import AIError
from .constants import ACTIONS, EMOTIONS, SITUATIONS, TIME_SLOTS
from .records import time_slot_of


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


def extract_fields(diary: str, ai, now: datetime) -> dict:
    """AI가 없거나 실패하면 source가 'manual'이고 사용자가 직접 고른다."""
    if not isinstance(diary, str) or not diary.strip():
        raise ValueError("diary(일기): 일기를 써 주세요.")
    today = now.date().isoformat()

    raw = None
    if ai is not None:
        try:
            raw = ai.extract(diary, today)
        except AIError:
            raw = None

    fields = sanitize_extraction(raw)
    fields["date"] = today
    if fields["time_slot"] is None:
        fields["time_slot"] = time_slot_of(now.hour)
    return {"source": "ai" if isinstance(raw, dict) else "manual", "fields": fields}
