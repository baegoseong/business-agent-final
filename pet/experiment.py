"""펫의 실험 노트: "나쁜 감정 E일 때 행동 A를 하면 나아지는가"를 기록과 답에서 센다.

결과는 두 가지로 센다.
- 일기: 같은 일기에서 E인 장면 바로 다음에 A를 한 장면의 감정
- 실험: 해 보기로 한 뒤 확인한 결과
사용자가 "E일 때 A를 하면 나아진다"고 답한 것은 해 볼 후보가 되지만 결과로 세지 않는다.
"""

from __future__ import annotations

from .constants import ACTIONS, BAD_EMOTIONS, GOOD_EMOTIONS

CONCLUDE_AT = 3  # 결과가 이만큼 모이면 결론을 낸다.
HELPED = "도움이 됐다"
NOT_HELPED = "도움이 안 됐다"
TRY = "해 볼게"
SKIP = "다른 걸 할래"
TRIAL_ANSWERS = [TRY, SKIP]
RESULT_GOOD = "나아졌어"
RESULT_BAD = "그대로였어"
RESULT_NONE = "못 했어"
RESULT_ANSWERS = [RESULT_GOOD, RESULT_BAD, RESULT_NONE]
TRIABLE = [a for a in ACTIONS if a != "기타"]  # '기타'는 해 보자고 할 수 없다.
OWN_MAX = 30  # 목록에 없는 행동을 내 말로 적을 때 길이


def clean_action(value) -> str | None:
    """해 볼 행동. 목록의 행동이거나, 목록에 없으면 내가 쓴 말 그대로(30자 이하). 아니면 None."""
    if value in TRIABLE:
        return value
    if not isinstance(value, str):
        return None
    words = value.strip().rstrip(" .!~…")
    if not words or len(words) > OWN_MAX or words in ACTIONS:
        return None
    return words


def _order(action: str) -> int:
    return ACTIONS.index(action) if action in ACTIONS else len(ACTIONS)


def _outcome(emotion: str | None) -> str | None:
    if emotion in GOOD_EMOTIONS:
        return "good"
    if emotion in BAD_EMOTIONS:
        return "bad"
    return None


def diary_results(records: list[dict]) -> list[dict]:
    """같은 일기에서 나쁜 감정 장면 바로 다음에 한 행동과 그 감정."""
    entries: dict = {}
    for record in records:
        if record.get("entry"):
            entries.setdefault(record["entry"], []).append(record)
    found = []
    for scenes in entries.values():
        scenes.sort(key=lambda r: r.get("seq", 0))
        for before, after in zip(scenes, scenes[1:]):
            if before.get("planned") or after.get("planned"):
                continue
            outcome = _outcome(after.get("emotion"))
            if before.get("emotion") in BAD_EMOTIONS and after.get("action") in TRIABLE and outcome:
                found.append({
                    "emotion": before["emotion"], "action": after["action"], "outcome": outcome,
                    "source": "일기", "record_id": after["id"], "order": after.get("seq", 0),
                })
    return found


def trials(answers: list[dict]) -> list[dict]:
    return [a for a in answers if a.get("kind") == "trial"]


def results_of_trials(answers: list[dict]) -> list[dict]:
    """확인한 실험 결과. '못 했어'는 결과로 세지 않는다."""
    by_id = {t["id"]: t for t in trials(answers)}
    found = []
    for answer in answers:
        if answer.get("kind") != "result" or answer.get("trial_id") not in by_id:
            continue
        outcome = {"good": "good", "bad": "bad"}.get(answer.get("outcome"))
        if outcome is None:
            continue
        trial = by_id[answer["trial_id"]]
        found.append({
            "emotion": trial["emotion"], "action": trial["action"], "outcome": outcome,
            "source": "실험", "record_id": answer.get("record_id"), "order": answer.get("after_seq", 0),
        })
    return found


def _open_trials(answers: list[dict]) -> list[dict]:
    closed = {a.get("trial_id") for a in answers if a.get("kind") == "result"}
    return [t for t in trials(answers) if t.get("answer") == TRY and t["id"] not in closed]


def pending_trial(answers: list[dict]) -> dict | None:
    """내가 [해 볼게]라고 하고 아직 결과가 없는 실험. 한 번에 하나다."""
    waiting = [t for t in _open_trials(answers) if t.get("by") != "pet"]
    return waiting[-1] if waiting else None


def pet_trial(answers: list[dict]) -> dict | None:
    """펫이 앞둔 일 때문에 일정에 넣고 결과를 기다리는 실험. 내가 고른 것과 따로 기다린다."""
    waiting = [t for t in _open_trials(answers) if t.get("by") == "pet"]
    return waiting[-1] if waiting else None


def _did(trial: dict, record: dict) -> bool:
    """그 장면이 해 보기로 한 바로 그 행동인가. 목록에 없는 행동은 이름으로 견준다."""
    if trial["action"] in ACTIONS:
        return record.get("action") == trial["action"]
    from .ideas import same

    return record.get("action") == trial["action"] or bool(record.get("what") and same(record["what"], trial["action"]))


def resolve_with_records(trial: dict | None, records: list[dict]) -> dict | None:
    """기다리는 실험의 행동을 그 뒤에 한 장면이 있고 감정이 있으면 그 장면."""
    if trial is None:
        return None
    for record in sorted(records, key=lambda r: r.get("seq", 0)):
        if (not record.get("planned") and _did(trial, record)
                and record.get("seq", 0) > trial.get("after_seq", 0) and _outcome(record.get("emotion"))):
            return record
    return None


def said_helps(answers: list[dict]) -> list[dict]:
    return [a for a in answers if a.get("kind") == "helps"]


def asked_helps(answers: list[dict], emotion: str) -> bool:
    return any(a.get("emotion") == emotion for a in said_helps(answers))


def notebook(records: list[dict], answers: list[dict]) -> dict:
    """감정마다 행동별 결과. {감정: [{action, good, bad, said, skipped, conclusion, record_ids}]}"""
    tried = results_of_trials(answers)
    counted = {r["record_id"] for r in tried if r["record_id"]}  # 같은 장면을 두 번 세지 않는다.
    results = [r for r in diary_results(records) if r["record_id"] not in counted] + tried
    book: dict = {}

    def item(emotion, action):
        rows = book.setdefault(emotion, {})
        return rows.setdefault(action, {
            "action": action, "good": 0, "bad": 0, "said": False, "skipped": False,
            "conclusion": None, "record_ids": [], "last": -1,
        })

    for result in results:
        row = item(result["emotion"], result["action"])
        row[result["outcome"]] += 1
        row["last"] = max(row["last"], result["order"])
        if result["record_id"] and result["record_id"] not in row["record_ids"]:
            row["record_ids"].append(result["record_id"])
    for answer in said_helps(answers):
        if clean_action(answer.get("action")):
            item(answer["emotion"], answer["action"])["said"] = True
    for trial in trials(answers):
        if trial.get("answer") == SKIP:
            row = item(trial["emotion"], trial["action"])
            # 거절한 뒤 새 결과가 없으면 다시 해 보자고 하지 않는다.
            row["skipped"] = row["last"] <= trial.get("after_seq", 0)

    ordered = {}
    for emotion in BAD_EMOTIONS:
        rows = list(book.get(emotion, {}).values())
        for row in rows:
            total = row["good"] + row["bad"]
            if total >= CONCLUDE_AT:
                row["conclusion"] = HELPED if row["good"] > row["bad"] else NOT_HELPED
            del row["last"]
        rows.sort(key=lambda r: (-(r["good"] - r["bad"]), r["good"] + r["bad"], _order(r["action"])))
        ordered[emotion] = rows
    return ordered


def suggestion(records: list[dict], answers: list[dict], emotion: str) -> dict | None:
    """그 감정일 때 해 보자고 할 행동. 없으면 None."""
    if emotion not in BAD_EMOTIONS:
        return None
    for row in notebook(records, answers)[emotion]:
        if row["conclusion"] == NOT_HELPED or row["skipped"]:
            continue
        if row["good"] - row["bad"] < 0:
            continue
        if row["good"] > 0 or row["said"]:
            return row
    return None


def summary(row: dict) -> str:
    """'좋았던 적 2번, 힘들었던 적 1번'처럼 센 값만."""
    if not row["good"] + row["bad"]:
        return "아직 해 본 결과가 없어요"
    return f"나아진 적 {row['good']}번, 그대로였던 적 {row['bad']}번"


def notebook_view(records: list[dict], answers: list[dict]) -> dict:
    """기록 화면의 실험 노트."""
    book = notebook(records, answers)
    pending = pending_trial(answers) or pet_trial(answers)
    emotions = []
    for emotion in BAD_EMOTIONS:
        rows = book[emotion]
        emotions.append({
            "emotion": emotion,
            "known": [{**r, "text": summary(r)} for r in rows if r["conclusion"]],
            "learning": [{**r, "text": summary(r)} for r in rows if not r["conclusion"]],
            "asked": asked_helps(answers, emotion),
        })
    # 기분이 좋았던 이유: 나중에 힘든 날에 쓸 수 있게 모아 둔다(최근 5개).
    good = [r for r in records if r.get("emotion") in GOOD_EMOTIONS and r.get("reason")]
    good.sort(key=lambda r: (r["date"], r.get("seq", 0)), reverse=True)
    return {
        "pending": {"emotion": pending["emotion"], "action": pending["action"]} if pending else None,
        "emotions": emotions,
        "good_reasons": [{"date": r["date"], "emotion": r["emotion"], "reason": r["reason"]} for r in good[:5]],
    }


# ── 펫이 해 볼 것을 스스로 고르기 ─────────────────────────────────────────
# 아는 게 없을 때 기분마다 먼저 알아볼 행동(앞일수록 먼저). 이것저것 경험해 보도록 아직 안 해 본 것부터 고른다.
EXPLORE = {
    "피곤": ["눕기·자기", "산책·운동", "먹기", "청소·정리"],
    "불안": ["산책·운동", "청소·정리", "사람 만나기", "눕기·자기"],
    "우울": ["사람 만나기", "산책·운동", "먹기", "청소·정리"],
    "짜증": ["산책·운동", "청소·정리", "눕기·자기", "먹기"],
}
NIGHT_SKIP = ("사람 만나기", "쇼핑", "산책·운동")  # 밤에는 고르지 않는다.
SCORE = {"same": 3, "said": 2, "other": 1.5, "good_day": 1, "explore": 0.5}


def _good_day_actions(records: list[dict], situation: str | None) -> list[dict]:
    """같은 상황(기타 말고)에서 기분이 좋았던 날에 한 행동. 최근 것부터."""
    if not situation or situation == "기타":
        return []
    good = [r for r in records if r.get("emotion") in GOOD_EMOTIONS and not r.get("planned")
            and r.get("situation") == situation and r.get("action") in TRIABLE]
    return sorted(good, key=lambda r: (r["date"], r.get("seq", 0)), reverse=True)


def candidates(records: list[dict], answers: list[dict], emotion: str, *, situation: str | None = None,
               time_slot: str | None = None, avoid: str | None = None) -> list[dict]:
    """그 기분일 때 해 볼 행동의 후보와 점수. 점수가 높은 것부터.

    same: 이 기분일 때 나아진 적이 있다 / said: 도움이 된다고 내가 말했다 /
    other: 다른 힘든 기분일 때 도움이 됐다 / good_day: 같은 상황에서 기분 좋았던 날 했다 /
    explore: 아는 게 없어 새로 알아본다(상황과 시간에 맞는 것, 아직 안 해 본 것부터).
    """
    if emotion not in BAD_EMOTIONS:
        return []
    book = notebook(records, answers)
    mine = {row["action"]: row for row in book[emotion]}
    # 이 기분일 때 도움이 안 됐거나, 거절했거나, 나아진 것보다 그대로였던 게 많으면 빼 둔다.
    blocked = {a for a, row in mine.items()
               if row["conclusion"] == NOT_HELPED or row["skipped"] or row["good"] < row["bad"]}
    if avoid:
        blocked.add(avoid)
    found: dict = {}

    def add(action, source, score, **more):
        if action in blocked or action in found:
            return
        found[action] = {"action": action, "source": source, "score": score, **more}

    for action, row in mine.items():
        if row["good"] > 0:
            add(action, "same", SCORE["same"] + row["good"] - row["bad"], row=row)
        elif row["said"]:
            add(action, "said", SCORE["said"], row=row)
    for other in BAD_EMOTIONS:
        if other == emotion:
            continue
        for row in book[other]:
            if row["good"] > row["bad"] and row["conclusion"] != NOT_HELPED:
                add(row["action"], "other", SCORE["other"] + (row["good"] - row["bad"]) / 10,
                    other=other, good=row["good"], record_ids=row["record_ids"])
    for record in _good_day_actions(records, situation):
        add(record["action"], "good_day", SCORE["good_day"], memory=record, record_ids=[record["id"]])
    tried = {row["action"] for rows in book.values() for row in rows if row["good"] + row["bad"]}
    explore = [a for a in EXPLORE[emotion] if not (time_slot == "밤" and a in NIGHT_SKIP)]
    for rank, action in enumerate(sorted(explore, key=lambda a: a in tried)):
        add(action, "explore", SCORE["explore"] - rank / 100)

    picked = sorted(found.values(), key=lambda c: (-c["score"], _order(c["action"])))
    for c in picked:
        row = c.pop("row", None) or {"action": c["action"], "good": 0, "bad": 0, "said": False,
                                     "skipped": False, "conclusion": None, "record_ids": []}
        c["row"] = {**row, "record_ids": row["record_ids"] or c.get("record_ids", [])}
    return picked


def choose(records: list[dict], answers: list[dict], emotion: str, **where) -> dict | None:
    """후보 가운데 점수가 가장 높은 것. 후보가 하나도 없으면 None."""
    found = candidates(records, answers, emotion, **where)
    return {**found[0], "count": len(found)} if found else None
