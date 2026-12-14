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


def pending_trial(answers: list[dict]) -> dict | None:
    """[해 볼게]라고 하고 아직 결과가 없는 실험. 한 번에 하나다."""
    closed = {a.get("trial_id") for a in answers if a.get("kind") == "result"}
    waiting = [t for t in trials(answers) if t.get("answer") == TRY and t["id"] not in closed]
    return waiting[-1] if waiting else None


def resolve_with_records(trial: dict | None, records: list[dict]) -> dict | None:
    """기다리는 실험의 행동을 그 뒤에 한 장면이 있고 감정이 있으면 그 장면."""
    if trial is None:
        return None
    for record in sorted(records, key=lambda r: r.get("seq", 0)):
        if (not record.get("planned") and record.get("action") == trial["action"]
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
    pending = pending_trial(answers)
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
