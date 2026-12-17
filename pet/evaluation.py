"""요구사항 21·23·42번을 재는 채점 함수."""

from __future__ import annotations

from datetime import datetime

from .ai_client import AIError
from .extraction import main_index, sanitize_reading, sanitize_scenes
from .service import PetService
from .store import Store

SCORED_KEYS = ("situation", "emotion", "action")
# 채점은 현재 시각에 기대지 않도록 날짜를 고정한다.
EVAL_NOW = datetime(2026, 1, 1, 12, 0)


def score_extraction(cases: list[dict], ai) -> dict:
    """일기마다 상황·감정·행동 3칸을 채점한다. 80% 이상이면 합격."""
    correct = 0
    for case in cases:
        try:
            scenes = sanitize_scenes(ai.extract(case["diary"], EVAL_NOW.date().isoformat()))
        except AIError:
            continue
        got = scenes[main_index(scenes)]
        correct += sum(got[key] == case["expected"].get(key) for key in SCORED_KEYS)
    total = len(SCORED_KEYS) * len(cases)
    return {"correct": correct, "total": total, "passed": correct * 5 >= total * 4}


def acted(outcome: dict, expected: str) -> str:
    """펫이 한 일. 기대한 값에 '선택:행동'처럼 행동이 있으면 펫이 고른 행동까지 본다."""
    choice = outcome["decision"]["choice"]
    if ":" not in expected:
        return choice
    question = outcome["reaction"].get("question") or {}
    return f"{choice}:{question.get('action')}"


def run_pets(spec: dict, ai, min_match: int = 8) -> dict:
    """일기마다 펫의 처음 기록 상태에서 따로 넣고 선택을 비교한다."""
    results = {}
    for pet in spec["pets"]:
        matched = 0
        for entry in spec["diaries"]:
            store = Store(None)
            for record in pet["records"]:
                store.add_record(record)
            for answer in pet.get("answers", []):  # 펫마다 다른 실험 노트
                store.add_answer(answer)
            outcome = PetService(store, ai).save_record(entry["fields"], entry["diary"], EVAL_NOW)
            matched += acted(outcome, entry["expected"][pet["name"]]) == entry["expected"][pet["name"]]
        results[pet["name"]] = {
            "matched": matched,
            "total": len(spec["diaries"]),
            "passed": matched >= min_match,
        }
    return results


def run_mirror(cases: list[dict], ai) -> list[dict]:
    """요구 42: 가상 일기마다 AI가 읽은 마음과 제목, 속말을 모은다. 어색한지는 사람이 읽고 정한다.

    점검: 마음이 예상한 것 중 하나인가, 제목과 속말이 규칙(길이, 충고·평가 없음)을 지켰는가.
    """
    rows = []
    for case in cases:
        try:
            raw = ai.extract(case["diary"], EVAL_NOW.date().isoformat())
        except AIError:
            rows.append({"diary": case["diary"], "failed": True})
            continue
        reading = sanitize_reading(raw)
        rows.append({
            "diary": case["diary"],
            "failed": False,
            "reading": reading,
            "heart_ok": reading["heart"] in case["hearts"],
            "title_ok": reading["title"] is not None,
            "inner_ok": reading["inner"] is not None,
        })
    return rows
