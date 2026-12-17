"""고른 선택을 자세, 표정, 말풍선, 질문, 근거로 바꾼다. 문구는 모두 30자 이하다."""

from __future__ import annotations

from .experiment import RESULT_ANSWERS, TRIAL_ANSWERS, TRIABLE, pending_trial, suggestion
from .judgement import foresee, josa, open_prediction_target, prediction_target, talk, when as feeling_when
from .patterns import find_patterns, latest_good_and_bad, pattern_of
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
FELT = {"good": "해 보니 나아졌구나!", "bad": "해 봐도 그대로였구나…"}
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


def _question(kind, text, record_id=None, situation=None, action=None, planned_record_id=None,
              emotion=None, trial_id=None, options=None):
    return {
        "kind": kind,
        "text": text,
        "record_id": record_id,
        "situation": situation,
        "action": action,
        "planned_record_id": planned_record_id,
        "emotion": emotion,
        "trial_id": trial_id,
        "options": list(options or []),
    }


def _need(value, choice):
    if not value:
        raise ValueError(f"choice: '{choice}'의 조건에 맞는 기록이 없어요.")
    return value


def build_reaction(choice: str, records: list[dict], answers: list[dict], *, trigger: str,
                   new_record: dict | None = None, today: str | None = None,
                   time_slot: str | None = None, ask: str | None = None, data: dict | None = None) -> dict:
    """ask는 되묻기의 종류(emotion, helps, reason), data는 판단 단계가 찾은 값."""
    new_emotion = new_record.get("emotion") if new_record else None
    data = data or {}

    if choice == "확인하기":
        resolved = data.get("resolved")
        if resolved:
            trial = resolved["trial"]
            record = resolved.get("record")
            emotion = record["emotion"] if record else ("기쁨" if resolved["outcome"] == "good" else "피곤")
            return _reaction(choice, pose_of(trial["action"]), emotion, FELT[resolved["outcome"]],
                             evidence_ids=[record["id"]] if record else [])
        trial = _need(data.get("trial") or pending_trial(answers), choice)
        text = f"{josa(talk(trial['action']), '은', '는')} 해 봤어? 어땠어?"
        if len(text) > 30:
            text = "해 보기로 한 거, 어땠어?"
        return _reaction(choice, pose_of(trial["action"]), "기본", text, question=_question(
            "result", text, action=trial["action"], emotion=trial["emotion"], trial_id=trial["id"],
            options=RESULT_ANSWERS,
        ))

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
        target = _need(data.get("target") or target, choice)
        situation, action = target["situation"], target["action"]
        ahead = data.get("foresee") or foresee(target, records, answers)
        text = ahead["question"]
        question = _question(
            "prediction", text, situation=situation, action=action,
            planned_record_id=target["planned_record_id"],
        )
        if ahead["next"]:
            question["next"] = {**ahead["next"], "options": list(TRIABLE)}
        return _reaction(
            choice, pose_of(action), target["pattern"]["top_emotion"], text,
            question=question, evidence_ids=target["pattern"]["record_ids"],
        )

    if choice == "되묻기":
        record = _need(new_record, choice)
        field = ask or ("emotion" if new_emotion is None else "reason")
        if field == "helps":
            text = f"{feeling_when(new_emotion)} 뭘 하면 좀 나아져?"
            return _reaction(choice, "기본", new_emotion, text, question=_question(
                "helps", text, record_id=record["id"], emotion=new_emotion, options=TRIABLE,
            ))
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
        row = _need(data.get("row") or suggestion(records, answers, new_emotion), choice)
        speech = DEMO_SPEECH.get(row["action"], DEMO_SPEECH["기타"])
        question = None if data.get("light") else _question("trial", "이대로 해 볼까?", record_id=record["id"],
                             action=row["action"], emotion=new_emotion, options=TRIAL_ANSWERS)
        # 펫은 나를 비추는 거울이라 표정과 자세는 오늘의 나를 따른다.
        return _reaction(choice, pose_of(record.get("action")), new_emotion, speech, question=question,
                         evidence_ids=row["record_ids"])

    if choice == "기억하기":
        record = _need(new_record, choice)
        memory = data.get("memory")
        if memory:  # 힘든 날에 좋았던 날을 떠올리고, 펫이 고른 것을 해 보자고 한다.
            pick = data.get("pick")
            if pick and data.get("light"):
                question = None
            elif pick:
                question = _question("trial", "이대로 해 볼까?", record_id=record["id"],
                                     action=pick["action"], emotion=new_emotion, options=TRIAL_ANSWERS)
            else:
                question = _question("plan", "뭘 하면 좋을지 적어 볼래?", record_id=record["id"],
                                     emotion=new_emotion)
            return _reaction(choice, pose_of(record.get("action")), new_emotion, "그래도 좋았던 날도 있었지.",
                             question=question, evidence_ids=[memory["id"]])
        return _reaction(choice, pose_of(record.get("action")), new_emotion, "좋았구나! 기억해 둘게.")

    if choice == "가만히 있기":
        welcome = data.get("welcome")
        if trigger == "open" and welcome:  # 다시 일기장을 펼친 나는 반가운 얼굴이다.
            return _reaction(choice, "기본", "기쁨", OPEN_SPEECH)
        speech = OPEN_SPEECH if trigger == "open" else STILL_SPEECH
        return _reaction(choice, "기본", new_emotion, speech)

    raise ValueError(f"choice: 알 수 없는 선택이에요: {choice}")
