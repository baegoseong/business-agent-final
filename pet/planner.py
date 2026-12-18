"""앞둔 일을 위해 펫이 스스로 세우고 고치는 계획.

묻지 않고 먼저 한다: 앞둔 일을 알아채고 → 해 볼 행동과 시간을 골라 일정에 넣고 → 했는지 확인하고
→ 못 했으면 옮기고, 두 번 못 하면 다른 행동으로 바꾼다. 마음에 안 들면 [되돌리기]로 뺀다.

판단은 모두 코드가 센 값으로 한다. AI는 부르지 않는다. 여기서는 정하기만 하고, 저장과 노션은 service가 한다.
"""

from __future__ import annotations

from datetime import date as Date, datetime, timedelta

from .constants import ACTIONS, BAD_EMOTIONS
from .experiment import candidates, notebook
from .judgement import EVENT, FELT, josa, talk, when

SWAP_AT = 2  # 같은 행동을 이만큼 못 하면 다른 행동으로 바꾼다.
MINUTES = {"산책·운동": 20, "청소·정리": 15, "사람 만나기": 60, "쇼핑": 40}
# 먼저 보는 시각부터. 저녁 체크인(21:00)에 했는지 물을 수 있게 그 전에 끝난다.
HOURS = {"눕기·자기": ["20:00", "19:00", "18:00"], "먹기": ["18:30", "19:30", "12:30"]}
DEFAULT_HOURS = ["19:00", "20:00", "18:00", "17:00"]

# 펫의 몸짓. 조언하지 않고 펫이 하고 있는 것만 말한다.
READY = {
    "폰 보기": "나 충전기 꽂아 놨어.", "눕기·자기": "나 이불 펴 놨어.", "먹기": "나 숟가락 들고 있어.",
    "공부": "나 연필 깎아 놨어.", "산책·운동": "나 운동화 꺼내 놨어.", "사람 만나기": "나 목도리 둘러 놨어.",
    "쇼핑": "나 장바구니 챙겨 놨어.", "청소·정리": "나 걸레 빨아 놨어.",
}
READY_OTHER = "나 옆에서 기다리는 중."
MISSED = {
    "산책·운동": "나도 이불 밖에 못 나갔어.", "눕기·자기": "나도 아직 눈 뜨고 있어.", "먹기": "나도 아직 배고파.",
    "청소·정리": "나도 양말 하나 못 치웠어.", "사람 만나기": "나도 하루 종일 혼자 있었어.",
}
MISSED_OTHER = "나도 아직 엎드려 있어."
REST = "나 여기 앉아 있을게."
RESULT = {"good": "나도 어깨가 가벼워.", "bad": "나도 아직 축 처져 있어."}


def ready(action: str) -> str:
    return READY.get(action, READY_OTHER)


def missed(action: str) -> str:
    return MISSED.get(action, MISSED_OTHER)


# ── 말하기 ───────────────────────────────────────────────
def day_word(day: str, today: str) -> str:
    left = (Date.fromisoformat(day) - Date.fromisoformat(today)).days
    if left in (-1, 0, 1):
        return {-1: "어제", 0: "오늘", 1: "내일"}[left]
    _, month, number = (int(x) for x in day.split("-"))
    return f"{month}월 {number}일"


def part_word(start: str) -> str:
    hour = int(start[:2])
    return "아침" if hour < 11 else "낮" if hour < 17 else "저녁" if hour < 21 else "밤"


def clock_word(start: str) -> str:
    hour, minute = int(start[:2]), int(start[3:])
    return f"{part_word(start)} {(hour - 1) % 12 + 1}시" + (f" {minute}분" if minute else "")


def toward(word: str) -> str:
    """'(으)로'를 붙인다. ㄹ 받침은 '로'."""
    last = (ord(word[-1]) - 0xAC00) % 28 if "가" <= word[-1] <= "힣" else 0
    return word + ("로" if last in (0, 8) else "으로")


def left_days(event: dict, today: str) -> int:
    return (Date.fromisoformat(event["date"]) - Date.fromisoformat(today)).days


# ── 시간 고르기 ────────────────────────────────────────────
def _minutes(clock: str) -> int:
    return int(clock[:2]) * 60 + int(clock[3:])


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _free(day: str, start: int, end: int, schedule: list[dict]) -> bool:
    """시각이 적힌 일정과 겹치지 않는가. 끝 시각이 없으면 한 시간으로 본다."""
    for item in schedule:
        if item["date"] != day or not item.get("time"):
            continue
        begin = _minutes(item["time"])
        finish = _minutes(item["end_time"]) if item.get("end_time") else begin + 60
        if start < max(finish, begin + 1) and begin < end:
            return False
    return True


def find_time(action: str, event: dict, schedule: list[dict], now: datetime, not_before: str | None = None) -> dict | None:
    """앞둔 일 전날까지의 빈 시간 가운데 가장 이른 날. 없으면 None."""
    length = MINUTES.get(action, 30)
    day = max(now.date(), Date.fromisoformat(not_before)) if not_before else now.date()
    while day < Date.fromisoformat(event["date"]):
        for hour in HOURS.get(action, DEFAULT_HOURS):
            start = _minutes(hour)
            if day == now.date() and start <= now.hour * 60 + now.minute:
                continue
            if _free(day.isoformat(), start, start + length, schedule):
                return {"date": day.isoformat(), "start": hour, "end": _clock(start + length)}
        day += timedelta(days=1)
    return None


# ── 견주기: 고른 것과 버린 것, 그 이유(모두 센 값) ──────────────────────
def _counted(row: dict, emotion: str) -> str:
    total = row["good"] + row["bad"]
    if row["good"]:
        return f"{when(emotion)} {total}번 중 {row['good']}번 나아졌어"
    return f"{when(emotion)} {total}번 해 봤는데 그대로였어"


def _why(pick: dict, emotion: str, chosen: bool) -> str:
    if pick["row"]["good"] + pick["row"]["bad"]:
        return _counted(pick["row"], emotion)
    if pick["source"] == "said":
        return "도움이 될 것 같다고 했었어"
    if pick["source"] == "other":
        return f"{when(pick['other'])} {pick['good']}번 나아졌어. {when(emotion)}는 처음이야"
    if pick["source"] == "good_day":
        return "기분 좋았던 날에 했던 거야"
    return "아직 몰라서 처음 해 보는 거야" if chosen else "아직 해 본 적이 없어"


def _nameable(action: str) -> bool:
    """일정 이름이 될 만큼 짧은가. 내가 쓴 긴 문장은 노션에 내보내지 않는다."""
    return talk(action) == action.strip("'") or action in ACTIONS


def weigh(records: list[dict], answers: list[dict], emotion: str, situation: str,
          avoid: str | None = None) -> tuple[dict | None, list[dict]]:
    """(고른 후보, 견준 것). 견준 것은 고른 것 하나와 버린 것 두 개까지."""
    found = [c for c in candidates(records, answers, emotion, situation=situation, avoid=avoid) if _nameable(c["action"])]
    if not found:
        return None, []
    pick = found[0]
    open_actions = {c["action"] for c in found}
    dropped = []
    for row in notebook(records, answers)[emotion]:  # 해 봤지만 도움이 안 됐거나 거절한 것
        if row["action"] in open_actions or row["action"] == avoid or not _nameable(row["action"]):
            continue
        if row["good"] + row["bad"]:
            dropped.append({"name": talk(row["action"]), "picked": False, "why": _counted(row, emotion)})
        elif row["skipped"]:
            dropped.append({"name": talk(row["action"]), "picked": False, "why": "전에 안 하기로 했어"})
    dropped += [{"name": talk(c["action"]), "picked": False, "why": _why(c, emotion, False)} for c in found[1:]]
    return pick, [{"name": talk(pick["action"]), "picked": True, "why": _why(pick, emotion, True)}, *dropped[:2]]


# ── 정하기 ───────────────────────────────────────────────
def start_plan(records: list[dict], answers: list[dict], event: dict, past: tuple, schedule: list[dict],
               now: datetime) -> dict | None:
    """앞둔 일을 위해 새로 넣을 계획. 힘들었던 적이 없거나, 고를 행동이나 시간이 없으면 None."""
    feel, bad, total = past
    if feel not in BAD_EMOTIONS:
        return None
    pick, compared = weigh(records, answers, feel, event["situation"])
    if pick is None:
        return None
    slot = find_time(pick["action"], event, schedule, now)
    if slot is None:
        return None
    name = EVENT.get(event["situation"], "할 일")
    compared.append({"name": "그냥 두기", "picked": False, "why": f"{name} 전에 {total}번 중 {bad}번 {FELT[feel]}어"})
    return {"change": "set", "action": pick["action"], "emotion": feel, "slot": slot, "compared": compared, "misses": 0}


def next_plan(plan: dict, records: list[dict], answers: list[dict], schedule: list[dict], now: datetime) -> dict:
    """못 했을 때: 옮기기 → (두 번째면) 다른 행동으로 바꾸기 → 남은 시간이 없으면 빼기."""
    today = now.date().isoformat()
    event, action = plan["event"], plan["action"]
    misses = plan["misses"] + 1
    after = (Date.fromisoformat(plan["slot"]["date"]) + timedelta(days=1)).isoformat()
    stop = {"name": "그만두기", "picked": False, "why": f"{event['name']}까지 {left_days(event, today)}일 남았어"}
    if misses < SWAP_AT:
        slot = find_time(action, event, schedule, now, after)
        if slot:
            return {"change": "move", "action": action, "slot": slot, "misses": misses, "compared": [
                {"name": f"{toward(day_word(slot['date'], today))} 옮기기", "picked": True, "why": f"못 한 건 {misses}번이야"},
                {"name": "다른 행동으로 바꾸기", "picked": False, "why": f"{SWAP_AT}번 못 하면 바꿔"}, stop]}
    else:
        pick, compared = weigh(records, answers, plan["emotion"], event["situation"], avoid=action)
        slot = find_time(pick["action"], event, schedule, now, after) if pick else None
        if slot:
            return {"change": "swap", "action": pick["action"], "slot": slot, "misses": 0, "compared": [
                *compared[:2], {"name": talk(action), "picked": False, "why": f"{misses}번 못 했어"}, stop]}
    return {"change": "stop", "action": action, "slot": plan["slot"], "misses": misses, "compared": [
        {"name": "빼기", "picked": True, "why": f"{event['name']} 전에 남은 시간이 없어"}]}


def is_over(plan: dict, now: datetime) -> bool:
    """넣어 둔 시간이 지났는가."""
    return f"{plan['slot']['date']}T{plan['slot']['end']}" <= now.isoformat(timespec="minutes")


# ── 편지와 화면 ────────────────────────────────────────────
def letter_text(plan: dict, today: str) -> str:
    action, slot = talk(plan["action"]), plan["slot"]
    at = f"{day_word(slot['date'], today)} {clock_word(slot['start'])}"
    event, left = plan["event"], left_days(plan["event"], today)
    change = plan["change"]
    if change == "set":
        return f"{event['name']}까지 {left}일. {at}에 {action} 넣고, {ready(plan['action'])}"
    if change == "move":
        return f"{josa(action, '은', '는')} {toward(at)} 옮겼어. {missed(plan['action'])}"
    if change == "swap":
        before = josa(talk(plan["before"]), "은", "는")
        return f"{before} {SWAP_AT}번 못 했어. {at}에 {action} 넣고, {ready(plan['action'])}"
    if change in RESULT:
        return f"{title_text(plan, today)}. {RESULT[change]}"
    if change == "undo":
        return f"{josa(action, '은', '는')} 다시 뺐어. {REST}"
    if change == "gone":
        return f"노션에서 {josa(action, '이', '가')} 빠졌더라. {REST}"
    return f"{event['name']} 전에 남은 시간이 없어서 {josa(action, '은', '는')} 뺐어. {REST}"


def title_text(plan: dict, today: str) -> str:
    action, slot = talk(plan["action"]), plan["slot"]
    at = f"{day_word(slot['date'], today)} {part_word(slot['start'])}"
    thing = josa(action, "을", "를")
    return {
        "set": f"{at}에 {thing} 넣었어",
        "move": f"{thing} {toward(at)} 옮겼어",
        "swap": f"{josa(talk(plan.get('before') or plan['action']), '을', '를')} 빼고 {thing} 넣었어",
        "undo": f"{thing} 다시 뺐어",
        "gone": f"{thing} 빼기로 했어",
        "stop": f"{thing} 뺐어",
        "good": f"{thing} 하고 조금 나아졌어",
        "bad": f"{thing} 했는데 그대로였어",
    }[plan["change"]]


def speech_text(plan: dict) -> str:
    if plan["change"] in RESULT:
        return RESULT[plan["change"]]
    return {"set": ready, "swap": ready, "move": missed}.get(plan["change"], lambda _: REST)(plan["action"])


def check_at(plan: dict, times: dict) -> tuple[str, str]:
    """했는지 확인할 날과 시각: 그 시간이 끝난 뒤의 첫 체크인."""
    slot = plan["slot"]
    for at in sorted(times.values()):
        if at >= slot["end"]:
            return slot["date"], at
    return (Date.fromisoformat(slot["date"]) + timedelta(days=1)).isoformat(), min(times.values())


def plan_view(plans: list[dict], now: datetime, times: dict) -> dict | None:
    """나의 펫 화면이 보여 줄 것. 앞둔 일이 지났으면 None. 끝난 계획은 그날만 보여 준다."""
    today = now.date().isoformat()
    plan = plans[-1] if plans else None
    if plan is None or (plan["status"] == "done" and plan["change"] not in RESULT) or plan["event"]["date"] <= today:
        return None
    active = plan["status"] == "active"
    if not active and plan["at"][:10] != today:  # 뺀 것은 그날만 보여 준다.
        return None
    day, at = check_at(plan, times)
    checking = f"{day_word(day, today)} {at}"
    asking = active and f"{day}T{at}" <= now.isoformat(timespec="minutes")
    if asking:
        line = f"{talk(plan['action'])}, 어땠는지 궁금해."
    elif active:
        line = f"{checking}에 했는지 확인할게."
    else:
        line = "실험 노트에 적어 뒀어." if plan["change"] in RESULT else REST
    return {
        "id": plan["id"], "change": plan["change"], "active": active,
        "when": f"{plan['event']['name']} {left_days(plan['event'], today)}일 전, 펫이 한 일",
        "title": title_text(plan, today), "speech": speech_text(plan), "line": line,
        "waiting": f"{talk(plan['action'])}, {checking}에 확인" if active and not asking else None,
        "saw": plan["saw"], "compared": plan["compared"],
    }
