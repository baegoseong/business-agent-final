"""펫의 판단: 에이전트(코드)가 정해 둔 순서대로 살피고, 가장 먼저 해당하는 것을 고른다.

AI는 고르지 않는다. 단계마다 해당했는지와 그 까닭을 남겨 화면에 보여 준다.
"""

from __future__ import annotations

import re

from .constants import ACTIONS, BAD_EMOTIONS, COMFORT_HEARTS, GOOD_EMOTIONS
from .experiment import CONCLUDE_AT, HELPED, asked_helps, choose, pending_trial, suggestion
from .patterns import find_patterns, is_first_situation, latest_good_and_bad, pattern_of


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



# (단계, 고르는 반응, 접힌 칸에 보이는 이름). 이 순서대로 살핀다.
STEPS = [
    ("check", "확인하기", "해 보기로 한 실험"),
    ("predict", "예측하기", "앞둔 일의 반복"),
    ("vow", "계획하기", "미뤄 둔 다짐"),
    ("ask_emotion", "되묻기", "적힌 기분"),
    ("recall", "기억하기", "좋았던 기억"),
    ("suggest", "먼저 해 보이기", "펫이 고른 해 볼 행동"),
    ("ask_helps", "되묻기", "도움이 되는 행동을 아는지"),
    ("follow", "따라 하기", "여러 날 반복한 행동"),
    ("remember", "기억하기", "좋았던 이유"),
    ("compare", "비교하기", "같은 상황의 좋았던 날과 힘든 날"),
    ("ask_reason", "되묻기", "힘든 이유"),
    ("still", "가만히 있기", "곁에 있기"),
]
OPEN_STEPS = ("check", "predict", "follow", "still")
ASK_KIND = {"ask_emotion": "emotion", "ask_helps": "helps", "ask_reason": "reason"}
WHEN = {"불안": "불안할 때", "우울": "우울할 때", "짜증": "짜증 날 때", "피곤": "피곤할 때"}


def josa(word: str, closed: str, open_: str) -> str:
    """받침이 있으면 앞의 조사, 없으면 뒤의 조사."""
    last = word[-1]
    has = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0
    return word + (closed if has else open_)


def when(emotion: str) -> str:
    return WHEN.get(emotion, f"{emotion}일 때")


# 펫이 말할 때 쓰는 이름: 목록 이름 대신 말하듯이.
TALK = {
    "폰 보기": "폰 보기", "눕기·자기": "눕기", "먹기": "먹기", "공부": "공부",
    "산책·운동": "산책", "사람 만나기": "사람 만나기", "쇼핑": "쇼핑", "청소·정리": "청소", "기타": "그거",
}
SITUATION_WHEN = {
    "발표·시험": "시험이나 발표 때", "과제": "과제할 때", "일·알바": "일할 때",
    "인간관계": "사람 때문에 신경 쓸 때", "휴식": "쉴 때", "기타": "그럴 때",
}
FELT = {"기쁨": "기뻤", "편안": "편안했", "불안": "불안했", "우울": "우울했", "짜증": "짜증 났", "피곤": "피곤했"}


# 전에 해 본 것을 말할 때의 말
DID = {
    "폰 보기": "폰 봤더니", "눕기·자기": "누워 있었더니", "먹기": "뭘 먹었더니", "공부": "공부했더니",
    "산책·운동": "산책했더니", "사람 만나기": "사람을 만났더니", "쇼핑": "구경 다녀왔더니",
    "청소·정리": "정리했더니",
}
# 예측하기: 그 뒤의 기분까지 내다본다.
DOING = {
    "폰 보기": "폰 보다가", "눕기·자기": "누워 있다가", "먹기": "먹다가", "공부": "공부하다",
    "산책·운동": "움직이다가", "사람 만나기": "사람 만나다가", "쇼핑": "쇼핑하다가", "청소·정리": "청소하다가",
}
DO_IF = {
    "폰 보기": "폰 보면", "눕기·자기": "누워 있으면", "먹기": "먹으면", "공부": "공부하면",
    "산책·운동": "산책하면", "사람 만나기": "사람 만나면", "쇼핑": "쇼핑하면", "청소·정리": "청소하면",
}
BECOME = {"피곤": "지칠", "불안": "불안해질", "우울": "우울해질", "짜증": "짜증 날"}
AFTER = {"피곤": "지쳤어", "불안": "불안했어", "우울": "우울했어", "짜증": "짜증 났어"}
BEFORE = {"피곤": "지치기", "불안": "불안해지기", "우울": "우울해지기", "짜증": "짜증 나기"}
NEXT_TIME = {"발표·시험": "이번 시험 때도", "과제": "이번 과제 때도", "일·알바": "이번에 일할 때도",
             "휴식": "이번에 쉴 때도"}
EVENT = {"발표·시험": "시험", "과제": "과제", "일·알바": "일", "인간관계": "약속", "휴식": "쉬는 날"}


def foresee(target: dict, records: list[dict], answers: list[dict]) -> dict:
    """예정된 일에 늘 하던 행동과 그 뒤의 기분을 내다본다. 힘들었다면 다음에 무엇을 할지도 정한다."""
    by_id = {r["id"]: r for r in records}
    past = [by_id[i] for i in target["pattern"]["record_ids"] if i in by_id]
    good = sum(r.get("emotion") in GOOD_EMOTIONS for r in past)
    bad_feels = [r["emotion"] for r in past if r.get("emotion") in BAD_EMOTIONS]
    bad = len(bad_feels)
    situation, action = target["situation"], target["action"]
    planned = by_id.get(target["planned_record_id"])
    month, day = (int(x) for x in planned["date"].split("-")[1:]) if planned else (None, None)
    event = EVENT.get(situation, "할 일")
    head = f"{month}월 {day}일에 {josa(event, '이', '가')} 있지. " if planned else ""
    habit = f"{SITUATION_WHEN.get(situation, '그럴 때')}마다 {josa(talk(action), '을', '를')} 했는데"
    when_next = NEXT_TIME.get(situation, "이번에도")
    if bad > good:
        feel = max(BAD_EMOTIONS, key=bad_feels.count)
        row = None if pending_trial(answers) else suggestion(records, answers, feel)
        return {
            "mood": "bad", "feel": feel,
            "insight": f"{head}{habit}, {len(past)}번 중 {bad}번은 그 뒤에 {AFTER[feel]}.",
            "question": f"{when_next} {DOING.get(action, '하다가')} {BECOME[feel]} 것 같아?",
            "next": {"emotion": feel, "before": BEFORE[feel], "action": row["action"] if row else None,
                     "ask": not row and not asked_helps(answers, feel) and not pending_trial(answers)},
        }
    if good:
        return {"mood": "good", "insight": f"{head}{habit}, {len(past)}번 중 {good}번 그 뒤에 괜찮았어.",
                "question": f"{when_next} {DO_IF.get(action, '그러면')} 괜찮을 것 같아?", "next": None}
    return {"mood": None, "insight": f"{head}{habit}. 벌써 {len(past)}번이야.",
            "question": f"{when_next} {josa(talk(action), '을', '를')} 할 것 같아?", "next": None}


COUNT = {1: "한", 2: "두", 3: "세"}


def talk(action: str) -> str:
    """말할 때의 행동 이름. 목록에 없는 행동은 짧은 이름 그대로, 길면(내가 쓴 말 그대로면) 따옴표로 감싼다."""
    if action in TALK:
        return TALK[action]
    return action if action in ACTIONS or len(action) <= 12 else f"'{action}'"


def _look(step: str, ctx: dict) -> tuple[bool, str, dict]:
    """한 단계를 살핀다. (해당하는가, 펫의 속마음 한 줄, 반응에 넘길 값)

    속마음이 빈 글이면 이번 일기와 상관없는 단계라 화면에 보이지 않는다.
    """
    record = ctx["new_record"]
    records, answers = ctx["records"], ctx["answers"]
    emotion = record.get("emotion") if record else None
    planned = bool(record and record.get("planned"))
    first = bool(record) and is_first_situation(records, record["situation"], exclude_id=record["id"])

    if step == "check":
        resolved = ctx.get("resolved")
        if resolved:
            trial = resolved["trial"]
            return True, f"{talk(trial['action'])} 해 보기로 했었지. 그 결과가 들어왔어.", {"resolved": resolved}
        trial = pending_trial(answers)
        if trial and ctx["trigger"] == "save":
            # 일기를 저장하면 오늘 일기에 먼저 반응하고, 기다리는 실험은 덧붙여 묻는다.
            return False, f"참, {talk(trial['action'])} 해 보기로 한 게 남았지. 그건 따로 물어볼게.", {}
        if trial:
            return True, (f"{when(trial['emotion'])} {talk(trial['action'])} 해 보기로 했었지. "
                          "아직 어땠는지 못 들었어."), {"trial": trial}
        return False, "해 보기로 한 건 아직 없네.", {}

    if step == "predict":
        if ctx["trigger"] == "open":
            target = open_prediction_target(records, answers, ctx["today"])
            if not target:
                return False, "", {}
        else:
            if not planned:
                return False, "", {}
            if first:
                return False, "처음 있는 일이라 아직 아는 게 없어.", {}
            target = prediction_target(records, answers, record)
            if not target:
                return False, "", {}
        ahead = foresee(target, records, answers)
        return True, ahead["insight"], {"target": target, "foresee": ahead}

    if step == "vow":
        if not (ctx.get("reading") or {}).get("vow"):
            return False, "", {}
        return True, "하려던 걸 아직 못 했네.", {}

    if step == "ask_emotion":
        if planned:
            return False, "곧 있을 일이구나.", {}
        if emotion is None:
            return True, "기분이 안 적혀 있네.", {}
        if emotion in BAD_EMOTIONS:
            return False, f"오늘은 {FELT[emotion]}구나.", {}
        return False, "", {}  # 좋은 기분은 기억하기나 가만히 있기에서 말한다.

    if step == "recall":
        heart = (ctx.get("reading") or {}).get("heart")
        if heart not in COMFORT_HEARTS or emotion not in BAD_EMOTIONS or _seeking(ctx):
            return False, "", {}
        memory = good_memory(records, record)
        if memory is None:
            return False, f"오늘은 {heart}이 커 보여. 떠올릴 좋았던 날은 아직 없네.", {}
        pick = _pick(ctx, record, emotion)
        note = _memory_line(memory, record)
        # 펫이 고른 행동의 근거가 떠올린 기억과 다르면 그 근거도 함께 보여 준다.
        if pick and not (pick["source"] == "good_day" and pick["action"] == memory.get("action")):
            note = f"{note} {_also(pick_note(pick, emotion))}"
        return True, note, {"memory": memory, "heart": heart, "emotion": emotion,
                                                     "pick": pick, "row": pick and pick["row"],
                                                     "light": bool(pending_trial(answers))}

    if step == "suggest":
        if emotion not in BAD_EMOTIONS:
            return False, "", {}
        pick = _pick(ctx, record, emotion)
        if not pick:
            return False, "", {}
        # 실험은 한 번에 하나라, 기다리는 실험이 있으면 제안만 하고 [해 볼게]는 묻지 않는다.
        return True, pick_note(pick, emotion), {"pick": pick, "row": pick["row"], "emotion": emotion,
                                                "light": _seeking(ctx) or bool(pending_trial(answers))}

    if step == "ask_helps":
        if emotion not in BAD_EMOTIONS or _pick(ctx, record, emotion):
            return False, "", {}
        if asked_helps(answers, emotion):
            return False, f"{when(emotion)} 뭐가 도움이 되는지는 전에 물어봤었지.", {}
        return True, f"근데 {when(emotion)} 뭘 하면 나아지는지 아직 몰라.", {"emotion": emotion}

    if step == "follow":
        if ctx["trigger"] == "open":
            found = find_patterns(records, ctx["time_slot"])
            if not found:
                return False, ("이 시간에 자주 하던 것도 아직 없어." if records else ""), {}
            pattern = found[0]
            note = f"이 시간엔 {josa(talk(pattern['action']), '을', '를')} 자주 했지. 벌써 {pattern['days']}번이야."
        else:
            pattern = None if planned else pattern_of(records, record)
            if not pattern:
                return False, "", {}
            note = (f"{SITUATION_WHEN.get(pattern['situation'], '그럴 때')} "
                    f"{josa(talk(pattern['action']), '을', '를')} 벌써 {pattern['days']}번 했네.")
        return True, note, {"pattern": pattern}

    if step == "remember":
        if emotion not in GOOD_EMOTIONS or not record.get("reason"):
            return False, "", {}
        reason = record["reason"].strip().rstrip(".")
        clause = reason if reason.endswith(("서", "때문에", "덕분에")) else f"'{reason}' 덕분에"
        return True, f"{clause} 기분이 좋구나.", {}

    if step == "compare":
        # 힘든 날에만 같은 상황의 좋았던 날을 함께 본다. '기타'끼리는 같은 상황이 아니다.
        if (emotion not in BAD_EMOTIONS or record["situation"] == "기타" or first
                or not latest_good_and_bad(records, record["situation"])):
            return False, "", {}
        return True, f"{SITUATION_WHEN.get(record['situation'], '그럴 때')} 좋았던 날도, 힘들었던 날도 있었어.", {}

    if step == "ask_reason":
        if planned or emotion not in BAD_EMOTIONS or record.get("reason"):
            return False, "", {}
        return True, f"왜 {FELT[emotion]}는지는 안 적혀 있네.", {}

    if ctx["trigger"] == "open":
        return (True, *_welcome(records, ctx["today"]))
    if emotion in GOOD_EMOTIONS:
        return True, "오늘은 기분 좋은 날이네.", {}
    return True, "지금은 더 할 게 없어 보여.", {}


def _last_record(records: list[dict], today: str) -> dict | None:
    """오늘까지 겪은 장면 가운데 가장 최근 것."""
    past = [r for r in records if not r.get("planned") and r["date"] <= today]
    return max(past, key=lambda r: (r["date"], r.get("seq", 0))) if past else None


def _remembered(record: dict) -> str:
    """지난 일기에서 기억해 둔 것 한 문장."""
    emotion, reason = record.get("emotion"), (record.get("reason") or "").strip().rstrip(".")
    if emotion is None:
        return "지난번 일기엔 기분이 안 적혀 있었어."
    if not reason:
        return f"지난번엔 {FELT[emotion]}지."
    clause = reason if reason.endswith(("서", "때문에", "덕분에")) else f"'{reason}' 때문에"
    if emotion in GOOD_EMOTIONS:
        return f"지난번엔 {clause} 기분이 좋았지."
    return f"지난번엔 {clause} {FELT[emotion]}지."


def _welcome(records: list[dict], today: str) -> tuple[str, dict]:
    """앱을 열었는데 할 일이 없을 때: 며칠 만에 왔는지와 지난번에 기억해 둔 것."""
    from datetime import date

    last = _last_record(records, today)
    if last is None:
        return "처음 만났네.", {"welcome": {"days": None, "date": None},
                                "insight": "아직 네 이야기를 하나도 못 들었어."}
    days = (date.fromisoformat(today) - date.fromisoformat(last["date"])).days
    note = {0: "오늘 또 왔네.", 1: "어제 이후로 처음이네."}.get(days, f"{days}일 만에 왔네.")
    return note, {"welcome": {"days": days, "date": last["date"]}, "insight": _remembered(last)}

# 고른 단계마다 펫이 하기로 한 것(접힌 칸의 마지막 줄)
# 마음마다 좋았던 기억을 떠올린 뒤 하고 싶은 것. 펫은 정해 주지 않고 내가 적게 한다.
COMFORT_PLAN = {
    "자책": "나도 오늘 해낸 것부터 세어 보는 중이야.",
    "지침": "나도 오늘은 바닥에 납작 엎드려 있을래.",
    "서운함": "나도 서운한 마음, 그냥 안 넘길래.",
    "착잡함": "나도 좋았던 날 일기를 꺼내 보는 중이야.",
    "답답함": "나도 창문 열고 숨 좀 돌리는 중이야.",
}
HEART_ME = {"자책": "자꾸 나를 탓하게 돼", "지침": "많이 지쳐 버렸어", "서운함": "마음이 서운해",
            "착잡함": "마음이 무거워", "답답함": "답답해서 숨이 막혀"}
DID_DAY = {
    "폰 보기": "폰 보며 쉰", "눕기·자기": "푹 쉰", "먹기": "맛있는 걸 먹은", "공부": "공부를 마친",
    "산책·운동": "산책한", "사람 만나기": "사람을 만난", "쇼핑": "구경을 다녀온", "청소·정리": "정리를 한",
}


def good_memory(records: list[dict], record: dict) -> dict | None:
    """힘든 날에 떠올릴 좋았던 날: 같은 상황(기타 말고)에서 행동이 있는 좋은 기록, 없으면 이유가 있는 좋은 기록."""
    good = [r for r in records if r.get("emotion") in GOOD_EMOTIONS and not r.get("planned")
            and r["id"] != record["id"]]
    good.sort(key=lambda r: (r["date"], r.get("seq", 0)), reverse=True)
    same = [r for r in good if r["situation"] == record["situation"] != "기타" and r.get("action") in DID_DAY]
    reasons = [r for r in good if r.get("reason")]
    return (same or reasons or [None])[0]


def _memory_line(memory: dict, record: dict) -> str:
    if memory["situation"] == record["situation"] and memory.get("action") in DID_DAY:
        return (f"{SITUATION_WHEN.get(memory['situation'], '그럴 때')}도 "
                f"{DID_DAY[memory['action']]} 날은 기분이 좋았지.")
    return f"전에는 {_reason_clause(memory['reason'])} 기분이 좋았던 날도 있었지."


# 아는 게 없어 새로 알아볼 때, 그 행동을 고른 까닭
EXPLORE_WHY = {
    "눕기·자기": "지칠 땐 쉬는 게 먼저일 수 있으니까",
    "산책·운동": "몸을 움직이면 생각이 정리될 수 있으니까",
    "먹기": "맛있는 걸 먹으면 한숨 돌릴 수 있으니까",
    "청소·정리": "주변을 정리하면 마음도 정리될 수 있으니까",
    "사람 만나기": "누구랑 이야기하면 마음이 풀릴 수 있으니까",
}


def _seeking(ctx: dict) -> bool:
    """펫이 이 일기에 맞는 새로운 것을 찾으러 가는가(찾으면 편지로 알린다)."""
    return bool((ctx.get("reading") or {}).get("seek"))


def _pick(ctx: dict, record: dict, emotion: str | None) -> dict | None:
    """이번 일기에서 펫이 고른 해 볼 행동. 지금 힘들게 한 행동은 고르지 않는다."""
    if emotion not in BAD_EMOTIONS:
        return None
    if _seeking(ctx):  # 지난 결과와 견주지 않고 새로운 것을 찾으러 간다.
        from .ideas import SEEK

        return dict(SEEK)
    return choose(ctx["records"], ctx["answers"], emotion, situation=record.get("situation"),
                  time_slot=record.get("time_slot"), avoid=record.get("action"))


def _also(note: str) -> str:
    """두 번째 근거는 '~도 있었어'로 잇는다."""
    return re.sub(r"적이 \d+번 있었어\.$", "적도 있었어.", note)


def pick_note(pick: dict, emotion: str) -> str:
    """② 거울에 비친 나: 펫이 고른 근거."""
    action, row = talk(pick["action"]), pick["row"]
    source = pick["source"]
    if source == "seek":
        return f"{FELT[emotion]}던 날이라 안 해 본 게 당겨."
    if source == "new":
        kind = f" {pick['mood']} 게" if pick.get("mood") else " 안 해 본 게"
        return f"{FELT[emotion]}던 날이라{kind} 당겼어."
    if source == "same" and row["conclusion"]:
        return f"{when(emotion)} {josa(action, '은', '는')} {row['good'] + row['bad']}번 중 {row['good']}번 도움이 됐어."
    if source == "same":
        return f"{when(emotion)} {josa(action, '을', '를')} 하고 나서 나아진 적이 {row['good']}번 있었어."
    if source == "said":
        return f"{when(emotion)} {josa(action, '이', '가')} 도움이 될 것 같다고 했었지."
    if source == "other":
        return f"{when(pick['other'])} {josa(action, '을', '를')} 하고 나아진 적이 {pick['good']}번 있었어."
    if source == "good_day":
        return _memory_line(pick["memory"], pick["memory"])
    return f"{when(emotion)} 뭐가 도움이 되는지는 아직 몰라."


def pick_plan(pick: dict, emotion: str, *, light: bool = False) -> str:
    """③ 펫이 정한 것: 고른 행동과 그 까닭. 내가 정한 것처럼 말한다."""
    action = talk(pick["action"])
    source, row = pick["source"], pick["row"]
    if source == "seek":
        return "새로운 걸 찾는 중이야. 찾으면 바로 편지 쓸게."
    if source == "new":
        if light:
            return f"{josa(action, '은', '는')} 다음 차례로 적어 뒀어. 지난번 실험 결과부터 들을래."
        return f"이번엔 {action}. 한 번도 안 해 본 거야."
    if source == "same" and row["conclusion"]:
        because = f"{row['good'] + row['bad']}번 중 {row['good']}번 나아졌거든."
    elif source == "same" and row["good"] == 1:
        because = f"전에 {when(emotion)} {DID.get(pick['action'], '해 봤더니')} 괜찮아졌거든."
    elif source == "same":
        because = f"{when(emotion)} {DID.get(pick['action'], '해 봤더니')} {row['good']}번 괜찮아졌거든."
    elif source == "said":
        because = "도움이 될 것 같다고 했었잖아."
    elif source == "other":
        because = f"{when(pick['other'])} 도움이 됐으니까, {when(emotion)}도 통할지 알아볼래."
    elif source == "good_day":
        because = "기분 좋았던 날에 했던 거니까."
    else:
        because = f"{EXPLORE_WHY.get(pick['action'], '아직 안 해 본 거라')}, 하나씩 알아보는 중이야."
    if light:
        return f"{when(emotion)} {josa(action, '이', '가')} 맞을 것 같아. {because} 지난번 실험 결과부터 보고 해 볼래."
    return f"이번엔 {josa(action, '을', '를')} 해 보기로 했어. {because}"


THEN = {
    "recall": "그래서 좋았던 날을 먼저 떠올려 보기로 했어.",
    "predict": "그래서 이번에도 그럴지 물어보기로 했어.",
    "vow": "그래서 작게 잘라 보기로 했어.",
    "ask_emotion": "그래서 기분을 물어보기로 했어.",
    "ask_helps": "그래서 물어보기로 했어.",
    "follow": "그래서 나도 따라 해 보기로 했어.",
    "remember": "그래서 좋았던 이유를 기억해 두기로 했어.",
    "compare": "그래서 좋았던 날과 힘들었던 날을 나란히 놓아 보기로 했어.",
    "ask_reason": "그래서 왜 그랬는지 물어보기로 했어.",
    "still": "그래서 오늘은 옆에 가만히 있기로 했어.",
}


def _then(step: str, data: dict) -> str:
    if step == "still" and "welcome" in data:
        if data["welcome"]["days"] == 0:
            return "그래서 옆에서 기다리기로 했어."
        return "그래서 그동안 이야기를 들어 보기로 했어."
    if step == "check":
        return "그래서 노트에 적었어." if data.get("resolved") else "그래서 어땠는지 물어보기로 했어."
    if step in ("suggest", "recall") and data.get("pick"):
        pick = data["pick"]
        if pick["source"] == "seek":
            return "그래서 새로운 걸 찾아보기로 했어."
        lead = THEN["recall"].removesuffix(".") + ", " if step == "recall" else "그래서 "
        if pick["count"] == 1:
            return f"{lead}{josa(talk(pick['action']), '을', '를')} 골랐어."
        return f"{lead}후보 {pick['count']}개 중에 {josa(talk(pick['action']), '을', '를')} 골랐어."
    return THEN[step]


def _plan(step: str, data: dict) -> str:
    """고른 단계로 펫이 하기로 한 것. 펫의 말투로 한두 문장."""
    if step == "check":
        resolved = data.get("resolved")
        if not resolved:
            return f"{talk(data['trial']['action'])}, 해 보니까 어땠는지 궁금해."
        row, trial = resolved["row"], resolved["trial"]
        action = talk(trial["action"])
        total = row["good"] + row["bad"]
        if row["conclusion"] == HELPED:
            return (f"이제 알겠어. {when(trial['emotion'])} {josa(action, '이', '가')} 도움이 돼. "
                    f"{total}번 중 {row['good']}번 나아졌거든.")
        if row["conclusion"]:
            return (f"이제 알겠어. {when(trial['emotion'])} {josa(action, '은', '는')} 별로 도움이 안 돼. "
                    f"{total}번 중 {row['good']}번만 나아졌거든.")
        felt = "해 보니 조금 나아졌어." if resolved["outcome"] == "good" else "해 봤는데 그대로였어."
        left = CONCLUDE_AT - total
        return f"{felt} {COUNT[left] + ' ' if left in COUNT else left}번만 더 해 보면 알 것 같아."
    if step == "predict":
        ahead = data["foresee"]
        if ahead["mood"] == "bad":
            return f"이번에도 {WOULD[ahead['feel']]}? 나도 벌써 어깨가 굳었어."
        return "이번에도 그럴지, 다르게 해 볼지 궁금해."
    if step == "suggest":
        return pick_plan(data["pick"], data["emotion"], light=data["light"])
    if step == "ask_helps":
        return f"{when(data['emotion'])} 뭘 하면 좀 나아지는지 알고 싶어."
    if step == "recall":
        if data.get("pick"):
            return f"{COMFORT_PLAN[data['heart']]} {pick_plan(data['pick'], data['emotion'], light=data['light'])}"
        return f"{COMFORT_PLAN[data['heart']]} 뭘 하면 좋을지 적어 볼래."
    if step == "still" and "welcome" in data:
        days = data["welcome"]["days"]
        if days is None:
            return "오늘 있었던 일을 들려줄래?"
        return "나 여기 앉아서 기다릴게." if days == 0 else "그동안 어땠는지 들려줄래?"
    return {
        "predict": "이번에도 그럴지 궁금해.",  # foresee가 있으면 _plan 위에서 정한다.
        "vow": "미뤄 둔 게 보여서 작게 자르는 중이야. 다 자르면 편지 쓸게.",
        "ask_emotion": "그때 기분이 어땠는지 알고 싶어.",
        "follow": "자주 하던 거, 나도 따라 해 볼게.",
        "remember": "좋았던 이유, 노트에 적어 둘게.",
        "compare": "좋았던 날이랑 힘들었던 날, 나란히 놓고 볼래.",
        "ask_reason": "왜 그랬는지 알고 싶어.",
        "still": "오늘은 그냥 옆에 있을게.",
    }[step]


def _walk(records: list[dict], answers: list[dict], *, trigger: str, new_record: dict | None,
          today: str | None, time_slot: str | None, resolved: dict | None,
          reading: dict | None = None) -> tuple:
    """정해 둔 순서로 모든 단계를 살핀다. (후보, 고를 때까지 살핀 단계, 고른 단계)"""
    if trigger == "save":
        if new_record is None:
            raise ValueError("new_record: 저장한 기록이 필요해요.")
        order = [s for s, _, _ in STEPS]
    elif trigger == "open":
        if today is None or time_slot is None:
            raise ValueError("today, time_slot: 오늘 날짜와 시간대가 필요해요.")
        order = list(OPEN_STEPS)
        new_record = None
    else:
        raise ValueError("trigger: 'save' 또는 'open'이어야 해요.")

    ctx = {"records": records, "answers": answers, "trigger": trigger, "new_record": new_record,
           "today": today, "time_slot": time_slot, "resolved": resolved, "reading": reading}
    names = {s: (choice, label) for s, choice, label in STEPS}
    looked, candidates, chosen = [], [], None
    for step in order:
        hit, note, data = _look(step, ctx)
        choice, label = names[step]
        if hit and choice not in candidates and step != "still":
            candidates.append(choice)
        if chosen is None:
            looked.append({"step": step, "label": label, "choice": choice, "hit": hit, "note": note})
            if hit:
                chosen = (step, choice, note, data)
    # 가만히 있기는 다른 것이 없을 때만 후보다.
    return candidates or ["가만히 있기"], looked, chosen


def save_candidates(records: list[dict], answers: list[dict], new_record: dict) -> list[str]:
    """일기를 저장했을 때의 후보(살피는 순서대로). new_record는 이미 records에 들어 있다."""
    return _walk(records, answers, trigger="save", new_record=new_record,
                 today=None, time_slot=None, resolved=None)[0]


def open_candidates(records: list[dict], answers: list[dict], today: str, time_slot: str) -> list[str]:
    """앱을 열었을 때의 후보: 확인하기, 예측하기, 따라 하기, 없으면 가만히 있기."""
    return _walk(records, answers, trigger="open", new_record=None,
                 today=today, time_slot=time_slot, resolved=None)[0]


# 거울에 비친 나: 큰 제목("어떤 때" / "~하는 나")과 말풍선(나의 속말)
WOULD = {"피곤": "지쳐 버릴까", "불안": "불안해질까", "우울": "우울해질까", "짜증": "짜증 날까"}
WORN = {"피곤": "지쳐 버려…", "불안": "불안해져…", "우울": "우울해져…", "짜증": "짜증이 나…"}
VOW_SPEECH = "나 가위 들고 왔어."
INNER_TRY = {
    "폰 보기": "잠깐 폰 보면서 머리 식힐까?",
    "눕기·자기": "잠깐 누워서 쉬어 볼까?",
    "먹기": "맛있는 거 먹고 한숨 돌릴까?",
    "공부": "할 일을 조금씩 해 볼까?",
    "산책·운동": "산책하면서 생각 좀 정리해 볼까?",
    "사람 만나기": "누구랑 이야기 좀 해 볼까?",
    "쇼핑": "가볍게 구경 다녀올까?",
    "청소·정리": "주변 정리하면서 마음도 정리할까?",
}


def _reason_clause(reason: str) -> str:
    reason = reason.strip().rstrip(".")
    return reason if reason.endswith(("서", "때문에", "덕분에")) else f"'{reason}' 덕분에"


def _mirror(step: str, data: dict, record: dict | None, time_slot: str | None) -> tuple[str, str, str]:
    """(어떤 때, 그때의 나를 담은 한마디, 나의 속말). 펫은 나를 비추므로 모두 내 말이다."""
    emotion = record.get("emotion") if record else None
    if step == "check":
        resolved = data.get("resolved")
        trial = resolved["trial"] if resolved else data["trial"]
        action = talk(trial["action"])
        if not resolved:
            return f"{action} 해 보기로 했는데", "어땠는지 아직 말을 못 했네", "해 보니 어땠더라?"
        if resolved["outcome"] == "good":
            return f"{action} 해 보니까", "조금은 나아졌어", "해 보길 잘했다."
        return f"{action} 해 봤는데", "그대로였어…", "다른 걸 해 볼까?"
    if step == "predict":
        target, ahead = data["target"], data["foresee"]
        action = target["action"]
        when_ = f"{josa(EVENT.get(target['situation'], '할 일'), '이', '가')} 다가오면"
        if ahead["mood"] == "bad":
            return when_, f"{DOING.get(action, '하다가')} {WORN[ahead['feel']]}", "이번엔 좀 다를 수 있을까?"
        if ahead["mood"] == "good":
            return when_, f"{josa(talk(action), '을', '를')} 하고 나면 괜찮아져", "이번에도 괜찮겠지?"
        return when_, f"늘 {josa(talk(action), '을', '를')} 하게 돼", "이번에도 그러겠지?"
    if step == "vow":
        return "하려고 했는데", "아직 시작을 못 했어", VOW_SPEECH
    if step == "ask_emotion":
        return "그날은", "기분이 어땠는지 안 적었네", "그때 기분이 어땠더라?"
    if step == "suggest":
        row, feel = data["row"], data["emotion"]
        better = "좀 나아지더라" if row["good"] or data["pick"]["source"] == "other" else "나아질지 알아볼래"
        if data["pick"]["source"] == "seek":
            return when(feel), "안 해 본 걸 해 보고 싶어", data["pick"]["say"]
        doing = DO_IF.get(row["action"], f"{talk(row['action'])} 하면")
        return when(feel), f"{doing} {better}", INNER_TRY.get(row["action"], "그거 또 해 볼까?")
    if step == "ask_helps":
        return when(data["emotion"]), "뭘 하면 나아지는지 아직 모르겠어", "뭘 하면 좀 나아지더라…?"
    if step == "follow":
        pattern = data["pattern"]
        action = josa(talk(pattern["action"]), "을", "를")
        when_ = f"{time_slot}이 되면" if record is None else f"{SITUATION_WHEN.get(pattern['situation'], '그럴 때')}면"
        return when_, f"또 {action} 하게 돼", "오늘도 그랬네."
    if step == "remember":
        return "오늘은", f"{_reason_clause(record['reason'])} 기분이 좋아", "이래서 좋았구나."
    if step == "recall":
        return "오늘은", HEART_ME[data["heart"]], "그래도 좋았던 날도 있었지."
    if step == "compare":
        return (SITUATION_WHEN.get(record["situation"], "그럴 때"), "좋은 날도 있고 힘든 날도 있었어",
                "그래도 좋은 날도 있었지.")
    if step == "ask_reason":
        return when(emotion), "왜 그런지 나도 잘 모르겠어", "왜 그런 기분이었더라?"
    welcome = data.get("welcome")
    if welcome:
        days = welcome["days"]
        if days is None:
            return "처음으로", "일기장을 펼쳤어", "어떤 이야기부터 쓸까?"
        if days == 0:
            return "오늘 또", "일기장을 펼쳤어", "또 쓰고 싶은 게 생겼어."
        return f"{days}일 만에", "다시 일기장을 펼쳤어", "그동안 어땠더라?"
    if emotion in GOOD_EMOTIONS:
        return "오늘은", "그냥 기분이 좋았어", "오늘은 그냥 좋다."
    if emotion in BAD_EMOTIONS:
        return "오늘은", f"좀 {FELT[emotion]}어…", "오늘은 좀 그런 날이네."
    return "오늘은", "이런 하루였어", "오늘은 이런 날이구나."


def _followup(answers: list[dict]) -> dict | None:
    """일기를 저장했을 때 덧붙여 묻는 기다리는 실험."""
    from .experiment import RESULT_ANSWERS

    trial = pending_trial(answers)
    if trial is None:
        return None
    return {"kind": "result", "text": f"참, 지난번에 {josa(talk(trial['action']), '을', '를')} 해 보기로 했었지. 어땠더라?",
            "trial_id": trial["id"], "action": trial["action"], "emotion": trial["emotion"],
            "options": list(RESULT_ANSWERS)}


def judge(records: list[dict], answers: list[dict], *, trigger: str, new_record: dict | None = None,
          today: str | None = None, time_slot: str | None = None, resolved: dict | None = None,
          reading: dict | None = None) -> dict:
    """정해 둔 순서로 살피기 → 처음 해당하는 것 고르기 → 반응 만들기. 파일은 쓰지 않는다.

    resolved는 이번 일기로 결과가 들어온 실험이다(서비스가 이미 저장했다).
    reading은 AI가 읽은 일기 전체의 마음(heart)과 거울 제목(title), 속말(inner)이다.
    """
    from .reaction import build_reaction  # reaction이 이 모듈을 쓰므로 여기서 가져온다.

    candidates, looked, chosen = _walk(records, answers, trigger=trigger, new_record=new_record,
                                       today=today, time_slot=time_slot, resolved=resolved,
                                       reading=reading if trigger == "save" else None)
    if trigger == "open":
        new_record = None
    step, choice, note, data = chosen
    plan = _plan(step, data)
    decision = {
        "choice": choice, "decided_by": "agent", "reason": f"{note} {_then(step, data)}",
        "step": step, "insight": data.get("insight") or note.removeprefix("근데 "), "plan": plan, "then": _then(step, data), "steps": looked,
        "welcome": data.get("welcome"),
        "followup": _followup(answers) if trigger == "save" and step != "check" else None,
    }
    reaction = build_reaction(
        choice, records, answers, trigger=trigger, new_record=new_record, today=today,
        time_slot=time_slot, ask=ASK_KIND.get(step), data=data,
    )
    when_, me, inner = _mirror(step, data, new_record, time_slot)
    # 일기를 저장했을 때는 AI가 일기의 마음을 읽고 쓴 제목과 속말로 나를 비춘다.
    # 실험 결과와 예측은 에이전트가 센 근거가 중심이라 정해 둔 문장을 쓴다.
    reading = reading if trigger == "save" else None
    if reading and step not in ("check", "predict"):
        if reading.get("title"):
            when_, me = reading["title"]["when"], reading["title"]["me"]
        inner = reading.get("inner") or inner
    if step == "suggest" and data["pick"]["source"] == "seek":
        inner = data["pick"]["say"]
    if step == "vow":
        inner = VOW_SPEECH
    decision["mirror"] = {"when": when_, "me": me}
    decision["heart"] = (reading or {}).get("heart")
    reaction["speech"] = inner  # 말풍선은 펫이 비춘 나의 속말
    return {"candidates": candidates, "decision": decision, "reaction": reaction}
