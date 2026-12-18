"""펫의 일지: 펫이 무엇을 보고, 무엇을 정하고, 무엇을 했고, 무엇을 기다리는지 시간 순서로 모은다.

새로 저장하는 것은 없다. 펫의 판단(decisions)과 내 답(answers)을 읽어 만든다.
"""

from __future__ import annotations

from .experiment import RESULT_ANSWERS, SKIP, TRY
from .judgement import josa, talk

FEEL_WHEN = {"불안": "불안할 때", "우울": "우울할 때", "짜증": "짜증 날 때", "피곤": "피곤할 때"}
RESULT_WORDS = {"good": RESULT_ANSWERS[0], "bad": RESULT_ANSWERS[1], "none": RESULT_ANSWERS[2]}
JOURNAL_MAX = 20


def saw_of(record: dict | None, heart: str | None, trigger: str, time_slot: str | None = None) -> str:
    """펫이 본 것 한 줄: 저장한 일기의 상황·기분·마음, 또는 앱을 연 때."""
    if trigger in ("morning", "evening"):
        return "아침 체크인" if trigger == "morning" else "저녁 체크인"
    if trigger == "open" or record is None:
        return f"{time_slot or ''}에 앱을 열었어".strip()
    parts = [f"{record['situation']} 때"]
    if record.get("emotion"):
        parts.append(f"기분 {record['emotion']}")
    if heart:
        parts.append(f"마음 {heart}")
    parts.append(f"한 일 {record['action']}" if record.get("action") else "한 일 없음")
    return ", ".join(parts)


def waiting_of(trial: dict | None) -> str | None:
    if trial is None:
        return None
    return f"{FEEL_WHEN.get(trial['emotion'], '')} {talk(trial['action'])} 결과".strip()


def _decision_row(item: dict) -> dict:
    return {
        "at": item.get("at"),
        "who": "pet",
        "saw": item.get("saw") or "",
        "noticed": item.get("noticed") or "",
        "decided": item.get("then") or item.get("reason") or "",
        "did": item.get("plan") or item.get("choice") or "",
        "waiting": item.get("waiting"),
    }


def _answer_row(item: dict, trials: dict) -> dict | None:
    kind = item.get("kind")
    when = FEEL_WHEN.get(item.get("emotion"), "")
    if kind == "trial" and item.get("by") == "pet":
        return None  # 펫이 스스로 시작한 것은 펫의 판단 줄에 이미 있다.
    if kind == "trial" and item.get("answer") == TRY:
        return {"at": item.get("at"), "who": "me", "saw": "내 답: 해 볼게",
                "decided": f"{when} {talk(item['action'])} 실험을 시작하기로 했어.".strip(),
                "did": "실험 노트에 적었어.", "waiting": f"{when} {talk(item['action'])} 결과".strip()}
    if kind == "trial" and item.get("answer") == SKIP:
        nxt = item.get("next")
        return {"at": item.get("at"), "who": "me", "saw": "내 답: 다른 걸 할래",
                "decided": f"{when} {josa(talk(item['action']), '은', '는')} 이번엔 빼기로 했어.".strip(),
                "did": f"다음 후보로 {josa(talk(nxt), '을', '를')} 골랐어." if nxt else "고를 후보가 더 없어.",
                "waiting": None}
    if kind == "result" and item.get("outcome") == "undone":
        action = talk(trials.get(item.get("trial_id"), {}).get("action", "기타"))
        return {"at": item.get("at"), "who": "me", "saw": "내가 일정에서 뺐어",
                "decided": f"{josa(action, '은', '는')} 결과로 세지 않기로 했어.", "did": "", "waiting": None}
    if kind == "result":
        trial = trials.get(item.get("trial_id"), {})
        said = RESULT_WORDS.get(item.get("outcome"), "")
        heard = f"내 답: {said}" if not item.get("text") else f"내 답: \"{item['text']}\" → {said}"
        action = trial.get("action", "")
        return {"at": item.get("at"), "who": "me", "saw": heard,
                "decided": "못 한 건 결과로 세지 않기로 했어." if item.get("outcome") == "none"
                else f"{action} 결과를 하나 더 세기로 했어.".strip(),
                "did": "실험 노트에 적었어.", "waiting": None}
    if kind == "helps":
        if item.get("action"):
            return {"at": item.get("at"), "who": "me", "saw": f"내 답: {when} {item['action']}".strip(),
                    "decided": "해 볼 후보에 넣기로 했어.", "did": "실험 노트에 적었어.", "waiting": None}
        return {"at": item.get("at"), "who": "me", "saw": "내 답: 잘 모르겠어",
                "decided": "내가 직접 알아볼 행동을 고르기로 했어.", "did": "", "waiting": None}
    return None


def journal_view(answers: list[dict], decisions: list[dict], limit: int = JOURNAL_MAX) -> list[dict]:
    """최근 것부터 펫의 일지. 시각이 없는 항목은 뺀다."""
    trials = {a["id"]: a for a in answers if a.get("kind") == "trial"}
    rows = [_decision_row(d) for d in decisions]
    rows += [row for row in (_answer_row(a, trials) for a in answers) if row]
    rows = [r for r in rows if r["at"]]
    rows.sort(key=lambda r: r["at"], reverse=True)
    return rows[:limit]
