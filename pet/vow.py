"""다짐을 미루지 않게: 하고 싶었던 일, 해야 할 일의 첫걸음을 작게 잘라 일정에 넣는다.

다짐을 알아채고 → 첫 단계 하나만 빈 시간에 넣고 → 했으면 다음 단계, 못 했으면 더 작게, 또 못 하면 다른 때로,
세 번 못 하면 아직 하고 싶은지 묻는다. 다짐이 여럿이어도 한 번에 하나만 움직인다.
"""

from __future__ import annotations

import re
from datetime import date as Date, datetime, timedelta

from .ideas import _say, same
from .joy import day_name
from .judgement import josa
from .planner import REST, _clock, _free, _minutes, clock_word, part_word, toward

ASK_AT = 3             # 이만큼 못 하면 아직 하고 싶은지 묻는다.
MAX_STEPS = 5
LOOK_DAYS = 10
EVENING, DAYTIME = ["19:00", "20:00", "18:00"], ["13:00", "15:00", "11:00"]
DID = ["했어", "못 했어"]
KEEP = ["아직 하고 싶어", "내려놓을래"]
NAME_MAX, STEP_MAX = 14, 16
# 다짐은 "술 끊기", "운전면허 따기"처럼 쓸 수 있어 정말 위험한 것만 거른다.
UNSAFE = ("자해", "자살", "죽", "도박", "카지노", "복권", "로또", "수면제", "복수", "굶", "단식", "폭식")
HINTS = ("배우", "배울", "다짐", "결심", "목표", "해야", "하고 싶", "하고싶", "꼭", "미루", "미뤄", "미룬", "시작", "못 했", "못했", "마감")


def hinted(diary: str) -> bool:
    """다짐이나 미룬 일이 있을 만한 일기인가. 그럴 때만 AI를 한 번 더 부른다."""
    return any(word in diary for word in HINTS)


# 하려던 걸 못 한 일기. 이런 일기에는 기분을 묻지 않고 계획을 세운다.
PUT_OFF = re.compile(r"다짐|결심|미루|미뤄|미룬|미뤘|작심삼일|배우고\s?싶|배울\s?거|배워야|실천(을|도)?\s?(못|안)|"
                     r"꼭[^.!?\n]{0,20}(싶|해야|할\s?거|하겠|하기로)|(하기로|하려고)\s?했는데[^.!?\n]{0,20}(못|안)")


def put_off(diary: str) -> bool:
    return bool(PUT_OFF.search(diary))


def _name(value, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    words = " ".join(value.split()).rstrip(" .!~…")
    return words if 2 <= len(words) <= limit and not any(bad in words for bad in UNSAFE) else None


def _length(value, default: int) -> int:
    return min(max(int(value), 2), 120) if isinstance(value, (int, float)) and value == value else default


def sanitize_wishes(raw, today: str) -> list[dict]:
    """AI가 읽은 다짐(두 개까지)과 단계. 단계가 없으면 움직일 수 없으니 버린다."""
    items = raw.get("wishes") if isinstance(raw, dict) else None
    found: list[dict] = []
    for item in items if isinstance(items, list) else []:
        name = _name(item.get("name"), NAME_MAX) if isinstance(item, dict) else None
        if not name or any(same(name, w["name"]) for w in found):
            continue
        steps = []
        for step in item.get("steps") if isinstance(item.get("steps"), list) else []:
            title = _name(step.get("name"), STEP_MAX) if isinstance(step, dict) else None
            if title and all(title != s["name"] for s in steps):
                steps.append({"name": title, "minutes": _length(step.get("minutes"), 15), "small": _name(step.get("small"), STEP_MAX)})
        if not steps:
            continue
        due = item.get("due")
        try:
            due = due if isinstance(due, str) and Date.fromisoformat(due).isoformat() > today else None
        except ValueError:
            due = None
        found.append({"name": name, "say": _say(item.get("say"), name), "steps": steps[:MAX_STEPS], "due": due})
    return found[:2]


def first_of(waiting: list[dict]) -> tuple[dict, list[dict]] | None:
    """여러 다짐 가운데 먼저 움직일 것: 마감이 가까운 것, 그다음 첫걸음이 짧은 것."""
    if not waiting:
        return None
    ordered = sorted(waiting, key=lambda v: (v["due"] or "9999", v["steps"][0]["minutes"], int(v["id"][1:])))
    first = ordered[0]

    def why(v):
        return f"{v['due']}까지야" if v["due"] else f"첫걸음이 {v['steps'][0]['minutes']}분이야"

    return first, [{"name": v["name"], "picked": v is first,
                    "why": why(v) if v is first else f"{why(v)}. 한 번에 하나만 해"} for v in ordered[:3]]


def find_time(minutes: int, schedule: list[dict], now: datetime, *, due: str | None = None, daytime: bool = False) -> dict | None:
    """가장 가까운 빈 시간. 한 시간 안에 시작하는 때는 고르지 않는다."""
    for ahead in range(LOOK_DAYS):
        day = now.date() + timedelta(days=ahead)
        if due and day.isoformat() > due:
            return None
        for hour in (DAYTIME + EVENING if daytime else EVENING + DAYTIME):
            start = _minutes(hour)
            if ahead == 0 and start < now.hour * 60 + now.minute + 60:
                continue
            if _free(day.isoformat(), start, start + minutes, schedule):
                return {"date": day.isoformat(), "start": hour, "end": _clock(start + minutes)}
    return None


def current(vow: dict) -> dict:
    """지금 할 것: 단계의 이름과 시간(줄였으면 줄인 것)."""
    step = vow["steps"][vow["step"]]
    if not vow.get("small"):
        return {"name": step["name"], "minutes": step["minutes"]}
    if step.get("small"):
        return {"name": step["small"], "minutes": min(5, step["minutes"])}
    return {"name": step["name"], "minutes": max(2, step["minutes"] // 3)}


def _at(vow: dict, today: str) -> str:
    return f"{day_name(vow['slot']['date'], today)} {clock_word(vow['slot']['start'])}"


def _part(vow: dict, today: str) -> str:
    return f"{day_name(vow['slot']['date'], today)} {part_word(vow['slot']['start'])}"


def title_text(vow: dict, today: str) -> str:
    name, step, change = vow["name"], current(vow)["name"], vow["change"]
    if change == "set":
        return f"{_part(vow, today)}에 {josa(step, '을', '를')} 넣었어"
    if change == "next":
        return f"다음 걸음으로 {josa(step, '을', '를')} 넣었어"
    if change == "small":
        return f"{toward(step)} 더 작게 줄였어"
    if change == "move":
        return f"{josa(step, '을', '를')} {toward(_part(vow, today))} 옮겼어"
    return {"ask": f"{name}, {ASK_AT}번 미뤄졌어", "done": f"{name}, 드디어 시작했어",
            "drop": f"{josa(name, '은', '는')} 내려놨어", "undo": f"{josa(name, '은', '는')} 다시 뺐어",
            "gone": f"{josa(name, '은', '는')} 빼기로 했어"}[change]


def speech_text(vow: dict) -> str:
    return {"set": vow["say"], "next": "나 벌써 다음 칸에 서 있어.", "small": "나도 딱 하나만 들고 왔어.",
            "move": "나도 문 앞까지만 갔다 왔어.", "ask": "나 아직 문 앞에 서 있어.", "done": "나 방방 뛰는 중."}.get(vow["change"], REST)


def letter_text(vow: dict, today: str) -> str:
    name, step, change = vow["name"], current(vow), vow["change"]
    if change == "set":
        return f"{name}, 첫걸음만 잘라 왔어. {_at(vow, today)}, {step['name']} {step['minutes']}분."
    if change == "next":
        return f"하나 끝났어. 다음은 {_at(vow, today)}, {step['name']} {step['minutes']}분."
    if change == "small":
        return f"더 작게 잘라 왔어. {_at(vow, today)}, {step['name']} {step['minutes']}분."
    if change == "ask":
        return f"{title_text(vow, today)}. 나 문 앞에 서 있는데, 아직 하고 싶어?"
    return f"{title_text(vow, today)}. {speech_text(vow)}"


def is_over(vow: dict, now: datetime) -> bool:
    return f"{vow['slot']['date']}T{vow['slot']['end']}" <= now.isoformat(timespec="minutes")


def view(vow: dict, now: datetime, checking: str) -> dict:
    today = now.date().isoformat()
    active = vow["status"] == "active"
    asking = vow["change"] == "ask" and active
    line = ("편지에서 기다릴게." if asking else f"{checking}에 했는지 확인할게." if active else REST)
    return {"id": vow["id"], "record_id": vow["record_id"], "change": vow["change"], "active": active,
            "when": f"{vow['name']} {min(vow['step'] + 1, len(vow['steps']))}/{len(vow['steps'])}, 펫이 한 일",
            "title": title_text(vow, today), "speech": speech_text(vow), "line": line,
            "waiting": f"{current(vow)['name']}, {checking}에 확인" if active and not asking else None,
            "saw": vow["saw"], "compared": vow["compared"]}
