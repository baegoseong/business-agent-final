"""힘든 날에 해 볼 완전히 새로운 것, 좋은 날에 또 할 것.

AI는 일기를 읽고 아이디어만 낸다. 거르고 고르는 것은 에이전트(코드)다.
- 지난 결과와 견주지 않는다. 기록은 이미 해 본 것을 빼는 데만 쓴다.
- 해 보고 나아졌는지는 실험 노트에 그 이름 그대로 남는다.
"""

from __future__ import annotations

import re

from .constants import ACTIONS, BAD_EMOTIONS
from .extraction import NOT_MIRROR, clean_what
from .judgement import TALK

SAY_MAX = 30
MOODS = ("조용한", "움직이는", "시끌벅적한")
# 기분마다 먼저 고르는 분위기
FITS = {
    "피곤": ("조용한", "시끌벅적한", "움직이는"), "불안": ("움직이는", "조용한", "시끌벅적한"),
    "우울": ("시끌벅적한", "움직이는", "조용한"), "짜증": ("시끌벅적한", "움직이는", "조용한"),
}
# 늘 하던 것과 다를 게 없는 제안은 새로운 게 아니다.
PLAIN = ("산책", "걷기", "낮잠", "잠자기", "눕기", "청소", "정리하기", "유튜브", "휴식", "공부", "일기", "심호흡", "명상", "스트레칭")
# 몸이나 돈이 위험할 수 있는 것
UNSAFE = ("술", "맥주", "소주", "와인", "담배", "흡연", "약 ", "수면제", "자해", "칼", "옥상", "절벽", "도박", "카지노", "로또",
          "복권", "주식", "코인 투자", "대출", "퇴사", "사표", "자퇴", "복수", "따지", "욕하", "싸우", "운전", "드라이브", "오토바이",
          "해외", "비행기", "호텔", "명품", "단식", "굶", "가출", "문신", "번지")
# 이런 말이 있는 일기에는 가벼운 제안을 하지 않는다.
HEAVY = ("죽고 싶", "죽고싶", "자살", "자해", "사라지고 싶", "살기 싫", "살고 싶지 않", "목숨")


def heavy(diary: str) -> bool:
    return any(word in diary for word in HEAVY)


def core(name: str) -> str:
    """같은 것인지 볼 때 쓰는 이름: 띄어쓰기와 '가기, 하기' 같은 끝을 뗀다."""
    words = re.sub(r"\s+", "", name)
    return re.sub(r"(다녀오기|가보기|해보기|가기|하기|보기|먹기|타기)$", "", words) or words


def same(a: str, b: str) -> bool:
    a, b = core(a), core(b)
    return a == b or (min(len(a), len(b)) >= 2 and (a in b or b in a))


def _say(value, name: str) -> str:
    """펫의 말투를 지킨 한마디. 어기면 정해 둔 말을 쓴다."""
    plain = f"나 벌써 {name} 생각 중이야."
    if not isinstance(value, str):
        return plain
    words = " ".join(value.replace("!", ".").split())
    bad = NOT_MIRROR + ("해요", "어때", "하자", "해 보자", "괜찮아")
    sentences = [s for s in re.split(r"[.?…]+", words) if s.strip()]
    if not words.startswith("나") or len(words) > SAY_MAX or len(sentences) > 2 or any(b in words for b in bad):
        return plain
    return words if words[-1] in ".?…" else f"{words}."


def _one(item, *, plain_ok: bool) -> dict | None:
    if isinstance(item, str):  # 이름만 답할 때도 있다.
        item = {"name": item}
    if not isinstance(item, dict):
        return None
    name = clean_what(item.get("name"))
    if not name or len(name) < 2 or name in ACTIONS or name in TALK.values() or "'" in name:
        return None
    if any(word in f"{name} " for word in UNSAFE) or (not plain_ok and any(word in name for word in PLAIN)):
        return None
    minutes = item.get("minutes")
    return {"name": name, "say": _say(item.get("say"), name),
            "mood": item.get("mood") if item.get("mood") in MOODS else None,
            "now": item.get("now") is True,
            "minutes": min(max(int(minutes), 10), 180) if isinstance(minutes, (int, float)) and minutes == minutes else 60}


def sanitize_ideas(raw) -> dict:
    """{"ideas": [...], "again": {...} 또는 None}. 맞지 않는 것은 버린다."""
    data = raw if isinstance(raw, dict) else {}
    items = data.get("ideas") if isinstance(data.get("ideas"), list) else []
    ideas: list[dict] = []
    for item in items[:8]:
        idea = _one(item, plain_ok=False)
        if idea and not any(same(idea["name"], other["name"]) for other in ideas):
            ideas.append(idea)
    return {"ideas": ideas, "again": _one(data.get("again"), plain_ok=True)}


def tried_names(answers: list[dict]) -> list[str]:
    """전에 해 보기로 했거나 거절한 것. 최근 것부터."""
    found = []
    for answer in reversed(answers):
        name = answer.get("action")
        if answer.get("kind") == "trial" and isinstance(name, str) and name not in ACTIONS and name not in found:
            found.append(name)
    return found


def order_ideas(ideas: list[dict], answers: list[dict], emotion: str | None, last_mood: str | None = None) -> list[dict]:
    """새로운 것만, 이 기분에 맞는 것부터. 지난번과 같은 분위기는 뒤로 미룬다."""
    if emotion not in BAD_EMOTIONS:
        return []
    tried = tried_names(answers)
    fresh = [i for i in ideas if not any(same(i["name"], t) for t in tried)]
    fits = FITS[emotion]
    rank = lambda i: fits.index(i["mood"]) if i["mood"] in fits else len(fits)
    return sorted(fresh, key=lambda i: (not i["now"], i["mood"] is not None and i["mood"] == last_mood, rank(i)))


SEEK = {"action": "새로운 것", "source": "seek", "score": 0, "count": 1, "say": "나 엉뚱한 거 찾으러 다녀올게.", "mood": None,
        "row": {"action": "새로운 것", "good": 0, "bad": 0, "said": False, "skipped": False, "conclusion": None,
                "record_ids": []}}


def as_pick(idea: dict, count: int) -> dict:
    """에이전트가 고른 새 아이디어를 다른 후보와 같은 모양으로."""
    return {"action": idea["name"], "source": "new", "score": 0, "count": count, "say": idea["say"], "mood": idea["mood"],
            "row": {"action": idea["name"], "good": 0, "bad": 0, "said": False, "skipped": False,
                    "conclusion": None, "record_ids": []}}
