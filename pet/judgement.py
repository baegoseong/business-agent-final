"""펫의 판단: 코드가 후보를 정하고, 둘 이상일 때만 AI가 고른다."""

from __future__ import annotations

from collections import Counter

from .ai_client import AIError
from .constants import BAD_EMOTIONS, FALLBACK_ORDER, GOOD_EMOTIONS
from .patterns import (
    best_good_action,
    find_patterns,
    is_first_situation,
    latest_good_and_bad,
    pattern_of,
)

# AI의 선택 호출에 보내는 항목. 일기 원문은 보내지 않는다.
CONTEXT_KEYS = ("situation", "emotion", "action", "time_slot", "reason")

DETAILS = {
    "따라 하기": "여러 날 반복한 행동을 펫이 따라 한다",
    "예측하기": "예정된 상황에서 늘 하던 행동을 할 것 같은지 묻는다",
    "되묻기": "비어 있는 감정이나 이유를 하나만 묻는다",
    "비교하기": "같은 상황의 좋았던 날과 힘들었던 날을 함께 보여 준다",
    "먼저 해 보이기": "같은 상황에서 기분이 좋았던 행동을 펫이 먼저 해 보인다",
    "가만히 있기": "아무것도 하지 않고 곁에 있는다",
}


def blocked_predictions(records: list[dict], answers: list[dict]) -> set:
    """'아니야'라고 답해 막힌 (상황, 행동). 같은 일반 새 기록이 생기면 풀린다."""
    blocked = set()
    for answer in answers:
        if answer.get("kind") != "prediction" or answer.get("answer") != "아니야":
            continue
        pair = (answer["situation"], answer["action"])
        released = any(
            not r.get("planned")
            and (r["situation"], r.get("action")) == pair
            and r.get("seq", 0) > answer.get("after_seq", 0)
            for r in records
        )
        if not released:
            blocked.add(pair)
    return blocked


def prediction_target(records: list[dict], answers: list[dict], planned_record: dict) -> dict | None:
    """예정 기록에 대해 지금 예측할 수 있는 것."""
    situation = planned_record["situation"]
    blocked = blocked_predictions(records, answers)
    answered = {
        a.get("action") for a in answers
        if a.get("kind") == "prediction" and a.get("planned_record_id") == planned_record["id"]
    }
    for pattern in find_patterns(records):
        action = pattern["action"]
        if pattern["situation"] != situation or action in answered:
            continue
        if (situation, action) in blocked:
            continue
        return {
            "planned_record_id": planned_record["id"],
            "situation": situation,
            "action": action,
            "pattern": pattern,
        }
    return None


def open_prediction_target(records: list[dict], answers: list[dict], today: str) -> dict | None:
    """오늘 이후 예정 가운데 예측할 수 있는 가장 빠른 것."""
    upcoming = sorted(
        (r for r in records if r.get("planned") and r["date"] >= today),
        key=lambda r: (r["date"], r.get("seq", 0)),
    )
    for record in upcoming:
        target = prediction_target(records, answers, record)
        if target:
            return target
    return None


def _ordered(found: set) -> list[str]:
    return [c for c in FALLBACK_ORDER if c in found] or ["가만히 있기"]


def save_candidates(records: list[dict], answers: list[dict], new_record: dict) -> list[str]:
    """일기를 저장했을 때의 후보. new_record는 이미 records에 들어 있다."""
    situation = new_record["situation"]
    emotion = new_record.get("emotion")
    planned = bool(new_record.get("planned"))
    found = set()

    if not planned and (emotion is None or (emotion in BAD_EMOTIONS and not new_record.get("reason"))):
        found.add("되묻기")

    # 처음 겪는 상황에서는 되묻기나 가만히 있기만 고른다.
    if is_first_situation(records, situation, exclude_id=new_record["id"]):
        return _ordered(found)

    if planned and prediction_target(records, answers, new_record):
        found.add("예측하기")
    if not planned and pattern_of(records, new_record):
        found.add("따라 하기")
    if latest_good_and_bad(records, situation):
        found.add("비교하기")
    if emotion in BAD_EMOTIONS and best_good_action(records, situation, exclude_id=new_record["id"]):
        found.add("먼저 해 보이기")
    return _ordered(found)


def open_candidates(records: list[dict], answers: list[dict], today: str, time_slot: str) -> list[str]:
    """앱을 열었을 때의 후보: 예측하기, 따라 하기, 없으면 가만히 있기."""
    found = set()
    if open_prediction_target(records, answers, today):
        found.add("예측하기")
    if find_patterns(records, time_slot):
        found.add("따라 하기")
    return _ordered(found)


def _mood_count(records: list[dict]) -> str:
    good = sum(r.get("emotion") in GOOD_EMOTIONS for r in records)
    bad = sum(r.get("emotion") in BAD_EMOTIONS for r in records)
    return f"그 뒤 좋았던 기록 {good}번, 힘들었던 기록 {bad}번"


def candidate_facts(candidates: list[str], records: list[dict], answers: list[dict], *, trigger: str,
                    new_record: dict | None = None, today: str | None = None,
                    time_slot: str | None = None) -> dict:
    """AI가 고를 때 보는 후보별 근거. 기록에서 센 값만 담고 일기 글은 담지 않는다."""
    by_id = {r["id"]: r for r in records}

    def repeated(pattern):
        items = [by_id[i] for i in pattern["record_ids"]]
        return (f"상황 {pattern['situation']}, 행동 {pattern['action']}: "
                f"서로 다른 {pattern['days']}일 반복. {_mood_count(items)}")

    facts = {}
    for choice in candidates:
        if choice == "따라 하기":
            found = [pattern_of(records, new_record)] if trigger == "save" else find_patterns(records, time_slot)
            if found and found[0]:
                facts[choice] = repeated(found[0])
        elif choice == "예측하기":
            target = (prediction_target(records, answers, new_record) if trigger == "save"
                      else open_prediction_target(records, answers, today))
            if target:
                pair = (target["situation"], target["action"])
                said = Counter(
                    a.get("answer") for a in answers
                    if a.get("kind") == "prediction" and (a.get("situation"), a.get("action")) == pair
                )
                facts[choice] = (f"{repeated(target['pattern'])}. 전에 이 예측에 "
                                 f"'맞아' {said['맞아']}번, '아니야' {said['아니야']}번")
        elif choice == "되묻기":
            facts[choice] = ("방금 장면에 감정이 없음" if new_record.get("emotion") is None
                             else "힘든 감정인데 이유가 없음")
        elif choice == "비교하기":
            pair = latest_good_and_bad(records, new_record["situation"])
            if pair:
                good, bad = pair
                facts[choice] = (f"같은 상황에서 좋았던 장면: 행동 {good.get('action') or '없음'}, {good['emotion']}. "
                                 f"힘들었던 장면: 행동 {bad.get('action') or '없음'}, {bad['emotion']}")
        elif choice == "먼저 해 보이기":
            group = best_good_action(records, new_record["situation"], exclude_id=new_record["id"])
            if group:
                facts[choice] = f"같은 상황에서 행동 {group['action']} 뒤에 좋았던 기록 {len(group['records'])}번"
        else:
            facts[choice] = "덧붙일 근거 없음"
    return facts


def decide(candidates: list[str], ai, context: dict) -> dict:
    """후보가 하나면 코드가, 둘 이상이면 AI가 고른다. AI가 실패하면 정해 둔 순서."""
    if not candidates:
        raise ValueError("candidates(후보): 후보가 비어 있어요.")

    def decision(choice, decided_by, how):
        detail = (context or {}).get("details", {}).get(choice)
        reason = f"{detail} — {how}" if detail else how
        return {"choice": choice, "decided_by": decided_by, "reason": reason}

    if len(candidates) == 1:
        return decision(candidates[0], "code", "후보가 하나뿐이라 코드가 골랐어요.")

    if ai is not None:
        try:
            result = ai.choose(list(candidates), context)
        except AIError:
            result = None
        if isinstance(result, dict) and result.get("choice") in candidates:
            reason = result.get("reason")
            if isinstance(reason, str) and reason.strip():
                return {"choice": result["choice"], "decided_by": "ai", "reason": reason.strip()}
            return decision(result["choice"], "ai", "AI가 골랐어요.")

    choice = next((c for c in FALLBACK_ORDER if c in candidates), candidates[0])
    return decision(choice, "fallback", "AI 없이 정해 둔 순서로 골랐어요.")


def judge(records: list[dict], answers: list[dict], *, trigger: str, ai=None, new_record: dict | None = None,
          today: str | None = None, time_slot: str | None = None, recent: list[str] | None = None) -> dict:
    """후보 정하기 → 고르기 → 반응 만들기. 파일은 쓰지 않는다. recent는 최근에 고른 반응들."""
    from .reaction import build_reaction  # reaction이 이 모듈을 쓰므로 여기서 가져온다.

    if trigger == "save":
        if new_record is None:
            raise ValueError("new_record: 저장한 기록이 필요해요.")
        candidates = save_candidates(records, answers, new_record)
        item = {key: new_record.get(key) for key in CONTEXT_KEYS}
    elif trigger == "open":
        if today is None or time_slot is None:
            raise ValueError("today, time_slot: 오늘 날짜와 시간대가 필요해요.")
        candidates = open_candidates(records, answers, today, time_slot)
        item = None
    else:
        raise ValueError("trigger: 'save' 또는 'open'이어야 해요.")

    context = {
        "trigger": trigger,
        "new_record": item,
        "details": {c: DETAILS[c] for c in candidates},
        "facts": candidate_facts(candidates, records, answers, trigger=trigger,
                                 new_record=new_record, today=today, time_slot=time_slot),
        "recent_choices": list(recent or []),
    }
    decision = decide(candidates, ai, context)
    reaction = build_reaction(
        decision["choice"], records, answers, trigger=trigger,
        new_record=new_record, today=today, time_slot=time_slot,
    )
    return {"candidates": candidates, "decision": decision, "reaction": reaction}
