"""고른 선택을 자세, 표정, 말풍선, 질문, 근거로 바꾼다. 문구는 모두 30자 이하다."""

from __future__ import annotations

from .judgement import open_prediction_target, prediction_target
from .patterns import (
    best_good_action,
    find_patterns,
    latest_good_and_bad,
    pattern_of,
    top_emotion,
)
from .records import pose_of

FOLLOW_SPEECH = {
    "폰 보기": "나도 폰 좀 볼래!",
    "눕기·자기": "나도 누워서 쉴래…",
    "먹기": "나도 냠냠 먹을래!",
    "공부": "나도 공부해 볼래!",
    "산책·운동": "나도 몸 좀 움직일래!",
    "사람 만나기": "나도 친구 만나고 올래!",
    "쇼핑": "나도 구경하러 갈래!",
    "청소·정리": "나도 치우고 정리할래!",
    "기타": "나도 따라 해 볼래!",
}

PREDICT_VERB = {
    "폰 보기": "폰 볼",
    "눕기·자기": "누워 있을",
    "먹기": "뭘 먹을",
    "공부": "공부할",
    "산책·운동": "몸을 움직일",
    "사람 만나기": "누굴 만날",
    "쇼핑": "쇼핑할",
    "청소·정리": "청소할",
    "기타": "늘 하던 걸 할",
}

DEMO_SPEECH = {
    "폰 보기": "내가 먼저 폰 볼게. 어때?",
    "눕기·자기": "내가 먼저 누워 볼게. 어때?",
    "먹기": "내가 먼저 먹어 볼게. 어때?",
    "공부": "내가 먼저 공부해 볼게. 어때?",
    "산책·운동": "내가 먼저 움직여 볼게. 어때?",
    "사람 만나기": "내가 먼저 친구 만나 볼게!",
    "쇼핑": "내가 먼저 구경해 볼게. 어때?",
    "청소·정리": "내가 먼저 치워 볼게. 어때?",
    "기타": "내가 먼저 해 볼게. 어때?",
}

CLARIFY_TEXT = {"emotion": "그때 기분은 어땠어?", "reason": "왜 그런 기분이었어?"}
COMPARE_SPEECH = "좋았던 날도, 힘든 날도 있었어."
STILL_SPEECH = "여기 같이 있을게."
OPEN_SPEECH = "어서 와. 여기 있을게."


def _reaction(choice, pose, expression, speech, question=None, evidence_ids=()):
    return {
        "choice": choice,
        "pose": pose,
        "expression": expression or "기본",
        "speech": speech,
        "question": question,
        "evidence_ids": list(evidence_ids),
    }


def _question(kind, text, record_id=None, situation=None, action=None, planned_record_id=None):
    return {
        "kind": kind,
        "text": text,
        "record_id": record_id,
        "situation": situation,
        "action": action,
        "planned_record_id": planned_record_id,
    }


def _need(value, choice):
    if not value:
        raise ValueError(f"choice: '{choice}'의 조건에 맞는 기록이 없어요.")
    return value


def build_reaction(choice: str, records: list[dict], answers: list[dict], *, trigger: str,
                   new_record: dict | None = None, today: str | None = None,
                   time_slot: str | None = None) -> dict:
    new_emotion = new_record.get("emotion") if new_record else None

    if choice == "따라 하기":
        if trigger == "save":
            pattern = pattern_of(records, _need(new_record, choice))
        else:
            patterns = find_patterns(records, time_slot)
            pattern = patterns[0] if patterns else None
        pattern = _need(pattern, choice)
        return _reaction(
            choice, pose_of(pattern["action"]), pattern["top_emotion"],
            FOLLOW_SPEECH[pattern["action"]], evidence_ids=pattern["record_ids"],
        )

    if choice == "예측하기":
        if trigger == "save":
            target = prediction_target(records, answers, _need(new_record, choice))
        else:
            target = open_prediction_target(records, answers, today)
        target = _need(target, choice)
        situation, action = target["situation"], target["action"]
        when = "이번에도" if situation == "기타" else f"이번 {situation} 때도"
        text = f"{when} {PREDICT_VERB[action]} 것 같아?"
        question = _question(
            "prediction", text, situation=situation, action=action,
            planned_record_id=target["planned_record_id"],
        )
        return _reaction(
            choice, pose_of(action), target["pattern"]["top_emotion"], text,
            question=question, evidence_ids=target["pattern"]["record_ids"],
        )

    if choice == "되묻기":
        record = _need(new_record, choice)
        field = "emotion" if new_emotion is None else "reason"
        text = CLARIFY_TEXT[field]
        return _reaction(
            choice, "기본", new_emotion, text,
            question=_question(field, text, record_id=record["id"]),
        )

    if choice == "비교하기":
        record = _need(new_record, choice)
        pair = _need(latest_good_and_bad(records, record["situation"]), choice)
        return _reaction(
            choice, "기본", new_emotion, COMPARE_SPEECH,
            evidence_ids=[r["id"] for r in pair],
        )

    if choice == "먼저 해 보이기":
        record = _need(new_record, choice)
        group = _need(best_good_action(records, record["situation"], exclude_id=record["id"]), choice)
        return _reaction(
            choice, pose_of(group["action"]), top_emotion(group["records"]),
            DEMO_SPEECH[group["action"]], evidence_ids=[r["id"] for r in group["records"]],
        )

    if choice == "가만히 있기":
        speech = OPEN_SPEECH if trigger == "open" else STILL_SPEECH
        return _reaction(choice, "기본", new_emotion, speech)

    raise ValueError(f"choice: 알 수 없는 선택이에요: {choice}")
