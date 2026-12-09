"""요구사항 21·23번을 재는 채점 함수."""

from __future__ import annotations

from datetime import datetime

from .ai_client import AIError
from .extraction import main_index, sanitize_scenes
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
            matched += outcome["decision"]["choice"] == entry["expected"][pet["name"]]
        results[pet["name"]] = {
            "matched": matched,
            "total": len(spec["diaries"]),
            "passed": matched >= min_match,
        }
    return results
