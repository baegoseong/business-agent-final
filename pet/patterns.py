"""기록에서 반복(패턴)과 근거를 찾는다."""

from __future__ import annotations

from collections import Counter

from .constants import (
    ACTIONS,
    BAD_EMOTIONS,
    EMOTIONS,
    GOOD_EMOTIONS,
    PATTERN_MIN_DAYS,
    SITUATIONS,
)


def top_emotion(records: list[dict]) -> str | None:
    """가장 많은 감정. 동점이면 감정 목록 순서, 감정이 없으면 None."""
    counts = Counter(r.get("emotion") for r in records if r.get("emotion") in EMOTIONS)
    if not counts:
        return None
    return max(EMOTIONS, key=lambda emotion: counts[emotion])


def rank_actions(records: list[dict]) -> list[dict]:
    """행동이 적힌 일반 기록을 (상황, 행동)별로 묶어 정렬한다.

    순서: 서로 다른 날 수가 많은 것 → 마지막 날짜가 가까운 것 → 행동 목록 → 상황 목록.
    """
    groups: dict = {}
    for record in records:
        if record.get("planned") or record.get("action") is None:
            continue
        groups.setdefault((record["situation"], record["action"]), []).append(record)

    ranked = []
    for (situation, action), items in groups.items():
        days = {r["date"] for r in items}
        ranked.append({
            "situation": situation,
            "action": action,
            "days": len(days),
            "last_date": max(days),
            "records": items,
        })
    # 뒤의 기준부터 차례로 정렬한다(정렬은 안정적이다).
    ranked.sort(key=lambda g: (ACTIONS.index(g["action"]), SITUATIONS.index(g["situation"])))
    ranked.sort(key=lambda g: g["last_date"], reverse=True)
    ranked.sort(key=lambda g: g["days"], reverse=True)
    return ranked


def find_patterns(records: list[dict], time_slot: str | None = None) -> list[dict]:
    """상황과 행동이 같은 일반 기록이 서로 다른 날 3번 이상인 것.

    '기타'는 어디에도 맞지 않는 일을 모은 칸이라 같은 상황으로 묶지 않는다.
    """
    records = [r for r in records if r["situation"] != "기타"]
    if time_slot is not None:
        records = [r for r in records if r.get("time_slot") == time_slot]
    return [
        {
            "situation": group["situation"],
            "action": group["action"],
            "days": group["days"],
            "record_ids": [r["id"] for r in group["records"]],
            "last_date": group["last_date"],
            "top_emotion": top_emotion(group["records"]),
        }
        for group in rank_actions(records)
        if group["days"] >= PATTERN_MIN_DAYS
    ]


def pattern_of(records: list[dict], record: dict) -> dict | None:
    """기록의 (상황, 행동)에 해당하는 패턴."""
    for pattern in find_patterns(records):
        if (pattern["situation"], pattern["action"]) == (record["situation"], record.get("action")):
            return pattern
    return None


def is_first_situation(records: list[dict], situation: str, exclude_id: str | None = None) -> bool:
    """exclude_id 기록과 예정 기록을 빼면 그 상황의 기록이 하나도 없는가."""
    return not any(
        r["situation"] == situation
        and not r.get("planned")
        and (exclude_id is None or r.get("id") != exclude_id)
        for r in records
    )


def latest_good_and_bad(records: list[dict], situation: str) -> tuple | None:
    """그 상황의 가장 최근 좋은 감정 기록과 나쁜 감정 기록. 하나라도 없으면 None."""
    mine = [r for r in records if r["situation"] == situation and not r.get("planned")]

    def latest(emotions):
        found = [r for r in mine if r.get("emotion") in emotions]
        if not found:
            return None
        return max(found, key=lambda r: (r["date"], r.get("seq", 0)))

    good, bad = latest(GOOD_EMOTIONS), latest(BAD_EMOTIONS)
    return (good, bad) if good and bad else None


def best_good_action(records: list[dict], situation: str, exclude_id: str | None = None) -> dict | None:
    """그 상황에서 좋은 감정과 함께 기록된 행동 중 첫 번째와 그 기록들."""
    mine = [
        r for r in records
        if r["situation"] == situation
        and r.get("emotion") in GOOD_EMOTIONS
        and (exclude_id is None or r.get("id") != exclude_id)
    ]
    ranked = rank_actions(mine)
    return ranked[0] if ranked else None
