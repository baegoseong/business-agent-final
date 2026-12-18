"""좋은 날을 또 만들기: "또 가야지" 하고 잊기 전에 펫이 먼저 일정에 넣어 둔다.

좋았던 일을 알아채고 → 다가오는 빈 날(주말 먼저)에 넣고 → 다녀왔는지, 또 좋았는지 확인한다.
한 번 못 하면 다른 날로 옮기고, 두 번 못 하면 뺀다.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .judgement import josa, talk
from .planner import REST, _clock, _free, _minutes, clock_word, day_word, toward

AHEAD = 14          # 이 안에서 빈 날을 찾는다.
START_AFTER = 2     # 오늘 한 일을 바로 내일 또 넣지는 않는다.
MAX_ACTIVE = 3      # 펫이 넣어 둔 것이 너무 많아지지 않게
HOURS = {"아침": ["10:00", "11:00"], "낮": ["14:00", "15:00", "13:00"],
         "저녁": ["18:00", "19:00", "17:00"], "밤": ["19:00", "20:00", "18:00"]}
ANSWERS = ["또 좋았어", "그저 그랬어", "못 했어"]
WEEK = "월화수목금토일"


def find_day(minutes: int, time_slot: str | None, schedule: list[dict], now: datetime, after: str | None = None) -> dict | None:
    """다가오는 빈 시간. 주말을 먼저 보고, 없으면 평일. 일정이 하나도 없는 날부터 고른다."""
    first = now.date() + timedelta(days=START_AFTER)
    if after:
        first = max(now.date() + timedelta(days=1), datetime.fromisoformat(after).date() + timedelta(days=1))
    days = [first + timedelta(days=n) for n in range(AHEAD - START_AFTER)]
    busy = {item["date"] for item in schedule}
    days.sort(key=lambda d: (d.weekday() < 5, d.isoformat() in busy, d))
    for day in days:
        for hour in HOURS.get(time_slot, HOURS["낮"]):
            start = _minutes(hour)
            if _free(day.isoformat(), start, start + minutes, schedule):
                return {"date": day.isoformat(), "start": hour, "end": _clock(min(start + minutes, 23 * 60 + 59))}
    return None


def day_name(day: str, today: str) -> str:
    """'오늘', '내일' 아니면 '12월 27일 일요일'"""
    word = day_word(day, today)
    return word if word in ("어제", "오늘", "내일") else f"{word} {WEEK[datetime.fromisoformat(day).weekday()]}요일"


def _at(joy: dict, today: str) -> str:
    return f"{day_name(joy['slot']['date'], today)} {clock_word(joy['slot']['start'])}"


def title_text(joy: dict, today: str) -> str:
    thing, day = talk(joy["name"]), day_name(joy["slot"]["date"], today)
    return {
        "set": f"{day}에 {thing} 또 넣었어", "move": f"{thing}, {toward(day)} 옮겼어",
        "good": f"{thing}, 또 좋았어", "bad": f"{thing}, 이번엔 그저 그랬어",
        "stop": f"{josa(thing, '은', '는')} 일정에서 뺐어", "undo": f"{josa(thing, '은', '는')} 다시 뺐어",
        "gone": f"{josa(thing, '은', '는')} 빼기로 했어",
    }[joy["change"]]


def speech_text(joy: dict) -> str:
    return {"set": joy["say"], "move": "나도 신발만 신었다 벗었어.", "good": "나 아직도 들썩들썩해.",
            "bad": "나도 오늘은 좀 시큰둥해."}.get(joy["change"], REST)


def letter_text(joy: dict, today: str) -> str:
    thing, change = talk(joy["name"]), joy["change"]
    if change == "set":
        return f"또 가야지 하고 까먹을까 봐 넣어 뒀어. {_at(joy, today)}, {thing}."
    if change == "move":
        return f"{josa(thing, '은', '는')} {toward(_at(joy, today))} 옮겼어. {speech_text(joy)}"
    if change == "gone":
        return f"노션에서 {josa(thing, '이', '가')} 빠졌더라. {REST}"
    return f"{title_text(joy, today)}. {speech_text(joy)}"


def line_text(joy: dict, today: str) -> str:
    if joy["status"] == "active":
        return f"{_at(joy, today)}. 다녀오면 또 좋았는지 물어볼게."
    return "좋았던 일에 적어 뒀어." if joy["change"] == "good" else REST


def is_over(joy: dict, now: datetime) -> bool:
    return f"{joy['slot']['date']}T{joy['slot']['end']}" <= now.isoformat(timespec="minutes")


def view(joy: dict, now: datetime) -> dict:
    today = now.date().isoformat()
    return {"id": joy["id"], "record_id": joy["record_id"], "change": joy["change"], "active": joy["status"] == "active",
            "when": "기분 좋은 날, 펫이 한 일" if joy["change"] == "set" else "좋았던 일 또 하기, 펫이 한 일",
            "title": title_text(joy, today), "speech": speech_text(joy), "line": line_text(joy, today),
            "waiting": None, "saw": joy["saw"], "compared": joy["compared"]}


def liked(joys: list[dict]) -> list[dict]:
    """또 해 봐도 좋았던 일: [{name, good, total}] 좋았던 횟수가 많은 것부터."""
    from .ideas import core

    found: dict = {}
    for joy in joys:
        if joy["change"] in ("good", "bad"):
            row = found.setdefault(core(joy["name"]), {"name": joy["name"], "good": 0, "total": 0})
            row["total"] += 1
            row["good"] += joy["change"] == "good"
    return sorted(found.values(), key=lambda r: -r["good"])
