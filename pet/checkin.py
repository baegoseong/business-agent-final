"""아침·저녁 체크인: 내가 말을 걸지 않아도 펫이 정해진 때에 기록을 살펴보고 할 일을 스스로 정한다.

판단은 모두 에이전트(코드)가 한다. AI는 부르지 않는다. 결과는 편지 한 통이다.
"""

from __future__ import annotations

from datetime import date as Date, timedelta

from .constants import BAD_EMOTIONS, GOOD_EMOTIONS
from .experiment import RESULT_ANSWERS, TRIAL_ANSWERS, choose, pending_trial
from .judgement import DID, EVENT, FELT, josa, pick_plan, talk, when
from .patterns import find_patterns

SLOTS = ("morning", "evening")
SLOT_NAME = {"morning": "아침", "evening": "저녁"}
AHEAD_DAYS = 3        # 며칠 앞의 일정까지 미리 챙기는가
STALE_AT = 2          # "못 했어"가 이만큼 이어지면 실험을 다시 짠다
RECENT_DAYS = 2       # 아침에 돌아볼 최근 기록의 날 수
BECAME = {"기쁨": "기뻐졌", "편안": "편안해졌", "불안": "불안해졌", "우울": "우울해졌",
          "짜증": "짜증이 났", "피곤": "피곤해졌"}


def _done(records: list[dict]) -> list[dict]:
    """이미 겪은 기록, 최근 것부터."""
    return sorted((r for r in records if not r.get("planned")),
                  key=lambda r: (r["date"], r.get("seq", 0)), reverse=True)


def _stale_action(answers: list[dict]) -> dict | None:
    """가장 최근 실험 결과가 같은 행동으로 STALE_AT번 이어서 "못 했어"면 그 실험."""
    trials = {a["id"]: a for a in answers if a.get("kind") == "trial"}
    results = [a for a in answers if a.get("kind") == "result" and a.get("trial_id") in trials]
    recent = results[-STALE_AT:]
    if len(recent) < STALE_AT or any(r.get("outcome") != "none" for r in recent):
        return None
    actions = {trials[r["trial_id"]]["action"] for r in recent}
    return trials[recent[-1]["trial_id"]] if len(actions) == 1 else None


def _upcoming(records: list[dict], today: str) -> dict | None:
    """오늘부터 AHEAD_DAYS일 안의 가장 가까운 예정 기록."""
    end = (Date.fromisoformat(today) + timedelta(days=AHEAD_DAYS)).isoformat()
    soon = [r for r in records if r.get("planned") and today <= r["date"] <= end]
    return min(soon, key=lambda r: r["date"]) if soon else None


def _past_feel(records: list[dict], situation: str) -> tuple[str | None, int, int]:
    """그 상황에서 반복한 모습의 기분: (가장 많았던 힘든 기분, 힘들었던 날 수, 모두 날 수)."""
    by_id = {r["id"]: r for r in records}
    for pattern in find_patterns(records):
        if pattern["situation"] != situation:
            continue
        past = [by_id[i] for i in pattern["record_ids"] if i in by_id]
        bad = [r["emotion"] for r in past if r.get("emotion") in BAD_EMOTIONS]
        if bad:
            feel = max(set(bad), key=bad.count)
            return feel, len(bad), len(past)
    return None, 0, 0


def _trial_question(action: str, emotion: str) -> dict:
    return {"kind": "trial", "action": action, "emotion": emotion, "options": list(TRIAL_ANSWERS)}


def plan_checkin(records: list[dict], answers: list[dict], slot: str, today: str,
                 schedule: list[dict] | None = None) -> dict:
    """체크인 한 번에 펫이 정한 것. 편지와 일지에 쓸 내용을 돌려준다.

    schedule: 노션에서 읽어 온 다가오는 일정(앞둔 일 기록 모양). 일기의 앞둔 일과 함께 본다.

    {"slot", "kind", "title", "saw", "noticed", "decided", "plan", "question"}
    """
    if slot not in SLOTS:
        raise ValueError("slot: 'morning' 또는 'evening'이어야 해요.")
    waiting = pending_trial(answers)
    done = _done(records)
    name = SLOT_NAME[slot]
    letter = {"slot": slot, "title": f"{name} 편지", "question": None}

    if slot == "morning":
        stale = None if waiting else _stale_action(answers)
        if stale:
            emotion, action = stale["emotion"], stale["action"]
            pick = choose(records, answers, emotion, avoid=action)
            if pick:
                return {**letter, "kind": "redesign",
                        "saw": f"{name}에 실험 노트를 살펴봤어",
                        "noticed": f"{josa(talk(action), '은', '는')} {STALE_AT}번 연속 못 했어.",
                        "decided": f"그래서 {talk(action)} 대신 다른 걸로 실험을 다시 짜기로 했어.",
                        "plan": (f"{josa(talk(action), '은', '는')} 요즘 하기 어려웠나 봐. "
                                 f"{pick_plan(pick, emotion)}"),
                        "question": _trial_question(pick["action"], emotion)}

        planned = _upcoming(records + list(schedule or []), today)
        if planned:
            left = (Date.fromisoformat(planned["date"]) - Date.fromisoformat(today)).days
            event = EVENT.get(planned["situation"], "할 일")
            # 노션 일정은 내가 붙인 이름(예: 기말고사)으로 부른다.
            named = planned.get("name") or event
            month, day = (int(x) for x in planned["date"].split("-")[1:])
            head = (f"오늘 {josa(named, '이', '가')} 있는 날이야." if left == 0
                    else f"내일 {josa(named, '이', '가')} 있지." if left == 1
                    else f"{month}월 {day}일 {named}까지 {left}일 남았어.")
            looked = "노션 일정" if planned.get("source") == "notion" else "다가오는 일정"
            feel, bad, total = _past_feel(records, planned["situation"])
            if feel:
                pick = choose(records, answers, feel, situation=planned["situation"])
                if pick:
                    plan = (f"{head} 지난번엔 {event} 전에 {total}번 중 {bad}번 {FELT[feel]}지. "
                            f"그래서 오늘은 미리 {josa(talk(pick['action']), '을', '를')} 넣어 볼래.")
                    return {**letter, "kind": "ahead",
                            "saw": f"{name}에 {looked}을 살펴봤어",
                            "noticed": f"{head} {event} 앞두고 {FELT[feel]}던 날이 {bad}번 있었어.",
                            "decided": f"그래서 미리 {josa(talk(pick['action']), '을', '를')} 넣기로 했어.",
                            "plan": plan,
                            "question": None if waiting else _trial_question(pick["action"], feel)}
            return {**letter, "kind": "ahead",
                    "saw": f"{name}에 {looked}을 살펴봤어",
                    "noticed": head,
                    "decided": "그래서 그날 기분도 적어 두기로 했어.",
                    "plan": f"{head} 그날 기분도 적어 두면, 다음엔 미리 알아챌 수 있을 거야."}

        if waiting:
            return {**letter, "kind": "remind",
                    "saw": f"{name}에 기다리는 실험을 살펴봤어",
                    "noticed": f"{when(waiting['emotion'])} {josa(talk(waiting['action']), '을', '를')} 해 보기로 했었지.",
                    "decided": "그래서 오늘 해 볼 수 있게 미리 챙기기로 했어.",
                    "plan": (f"오늘은 {josa(talk(waiting['action']), '을', '를')} 꼭 해 볼래. "
                             "저녁에 어땠는지 적어 둘게.")}

        start = (Date.fromisoformat(today) - timedelta(days=RECENT_DAYS)).isoformat()
        recent = next((r for r in done if start <= r["date"] < today), None)
        if recent and recent.get("emotion") in BAD_EMOTIONS:
            emotion = recent["emotion"]
            pick = choose(records, answers, emotion, situation=recent["situation"], avoid=recent.get("action"))
            if pick:
                return {**letter, "kind": "restart",
                        "saw": f"{name}에 최근 일기를 살펴봤어",
                        "noticed": f"최근에 {FELT[emotion]}던 날이 있었어.",
                        "decided": f"그래서 오늘은 {josa(talk(pick['action']), '을', '를')} 먼저 해 보기로 했어.",
                        "plan": f"최근엔 {FELT[emotion]}지. {pick_plan(pick, emotion)}",
                        "question": _trial_question(pick["action"], emotion)}

        return {**letter, "kind": "quiet",
                "saw": f"{name}에 기록을 살펴봤어",
                "noticed": "오늘 따로 챙길 일은 없어.",
                "decided": "그래서 조용히 기다리기로 했어.",
                "plan": "오늘은 어떤 하루가 될까. 저녁에 들려줄게."}

    # 저녁
    if waiting:
        return {**letter, "kind": "result",
                "saw": f"{name}에 기다리는 실험을 살펴봤어",
                "noticed": f"{josa(talk(waiting['action']), '을', '를')} 해 보기로 한 결과가 아직 없어.",
                "decided": "그래서 어땠는지 적어 두기로 했어.",
                "plan": f"오늘 {talk(waiting['action'])}, 해 봤어? 어땠는지 적어 둘래.",
                "question": {"kind": "result", "trial_id": waiting["id"], "action": waiting["action"],
                             "emotion": waiting["emotion"], "options": list(RESULT_ANSWERS)}}
    today_records = [r for r in done if r["date"] == today]
    if not today_records:
        return {**letter, "kind": "write",
                "saw": f"{name}에 오늘 일기를 살펴봤어",
                "noticed": "오늘은 아직 일기가 없어.",
                "decided": "그래서 오늘 하루를 적어 두기로 했어.",
                "plan": "오늘은 아직 일기가 없네. 어떤 하루였는지 적어 둘래.",
                "question": {"kind": "write"}}
    # 하루 전체의 기분 흐름을 본다(마지막 장면 하나만 보지 않는다).
    ordered = sorted(today_records, key=lambda r: r.get("seq", 0))
    feels = [r["emotion"] for r in ordered if r.get("emotion")]
    flow = [f for i, f in enumerate(feels) if i == 0 or f != feels[i - 1]]
    bad = [f for f in feels if f in BAD_EMOTIONS]
    good = [f for f in feels if f in GOOD_EMOTIONS]
    last = feels[-1] if feels else None
    if bad and last in GOOD_EMOTIONS:
        worst = max(set(bad), key=bad.count)
        turn = next(r for r in reversed(ordered) if r.get("emotion") == last)
        did = DID.get(turn.get("action"))
        how = (f"{did} {BECAME[last]}어." if did
               else "무엇이 기분을 바꿨는지 기억해 둘래.")
        plan = f"오늘은 {FELT[worst]}다가 {BECAME[last]}지. {how}"
        if did:
            plan += " 이거, 기억해 둘래."
    elif good and last in BAD_EMOTIONS:
        best = max(set(good), key=good.count)
        plan = f"오늘은 {FELT[best]}다가 {BECAME[last]}지. 오늘은 푹 쉬고, 내일 다시 해 볼래."
    elif bad:
        worst = max(set(bad), key=bad.count)
        plan = f"오늘은 {FELT[worst]}지. 오늘은 푹 쉬고, 내일 다시 해 볼래."
    elif good:
        best = max(set(good), key=good.count)
        plan = f"오늘은 {FELT[best]}던 날. 이 기분, 기억해 둘래."
    else:
        plan = "오늘 하루도 적어 뒀어. 내일도 들려줄게."
    return {**letter, "kind": "review",
            "saw": f"{name}에 오늘 일기를 살펴봤어",
            "noticed": f"오늘 기분: {' → '.join(flow)}" if flow else "오늘 기분은 안 적혀 있어.",
            "decided": "그래서 오늘 하루를 정리해 두기로 했어.",
            "plan": plan}


def due_slot(now_hm: str, times: dict, done_slots: set) -> str | None:
    """지금 받아야 할 체크인. 지난 것 가운데 가장 늦은 것 하나만(놓친 아침은 저녁이 되면 건너뛴다)."""
    passed = [slot for slot in SLOTS if now_hm >= times[slot]]
    if not passed:
        return None
    latest = passed[-1]
    return None if latest in done_slots else latest
