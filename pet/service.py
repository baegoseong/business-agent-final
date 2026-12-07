"""화면이 쓰는 기능: 저장, 앱 열기, 답변, 패턴 목록."""

from __future__ import annotations

import threading
from datetime import datetime

from .constants import CLARIFY_FIELDS, EMOTIONS, PREDICTION_ANSWERS
from .extraction import extract_fields, main_index
from .judgement import judge, prediction_target
from .patterns import find_patterns
from .records import build_record, time_slot_of
from .store import Store


def _stamp(now: datetime) -> str:
    return now.isoformat(timespec="seconds")


class PetService:
    def __init__(self, store: Store, ai=None):
        self.store = store
        self.ai = ai
        self._lock = threading.RLock()

    def extract(self, diary: str, now: datetime) -> dict:
        return extract_fields(diary, self.ai, now)

    def tell(self, diary: str, date: str | None, now: datetime) -> dict:
        """일기를 AI가 읽어 바로 저장한다. AI가 실패하면 아무것도 저장하지 않는다."""
        if date is None:
            date = now.date().isoformat()
        # AI를 부르기 전에 일기와 날짜를 확인한다.
        build_record({"date": date, "situation": "기타", "time_slot": "밤"}, diary)

        for _ in range(2):  # 실패하면 한 번 더
            result = self.extract(diary, now)
            if result["source"] == "ai" or self.ai is None:
                break
        if result["source"] != "ai":
            return {"saved": False, "reason": "off" if self.ai is None else "failed"}

        built = [
            build_record({**scene, "date": date, "situation": scene["situation"] or "기타"}, diary)
            for scene in result["scenes"]
        ]  # 모든 장면을 만든 뒤에야 저장한다.
        with self._lock:
            records = self.store.add_records(built)
            basis = self._basis(records)
            outcome = judge(
                self._history(records, basis), self.store.answers,
                trigger="save", ai=self.ai, new_record=basis, recent=self._recent_choices(),
            )
            return {
                "saved": True,
                "record": basis,
                "records": records,
                **self._finish("save", basis["id"], outcome, now),
            }

    def _history(self, entry_records: list[dict], basis: dict) -> list[dict]:
        """판단에 쓸 기록: 같은 일기의 다른 장면은 과거 경험으로 치지 않는다."""
        siblings = {r["id"] for r in entry_records} - {basis["id"]}
        return [r for r in self.store.records if r["id"] not in siblings]

    def _basis(self, records: list[dict]) -> dict:
        """판단의 기준: 예측할 수 있는 예정 장면, 없으면 마지막으로 겪은 장면."""
        answers = self.store.answers
        for record in reversed(records):
            if record["planned"] and prediction_target(self._history(records, record), answers, record):
                return record
        return records[main_index(records)]

    def delete_record(self, record_id: str) -> dict:
        """그 기록이 속한 일기의 장면을 모두 지우고, 넘긴 id의 기록을 돌려준다."""
        with self._lock:
            records = self.store.records
            target = next((r for r in records if r["id"] == record_id), None)
            if target is None:
                raise ValueError("record_id: 없는 기록이에요.")
            entry = target.get("entry")
            self.store.delete_records([
                r["id"] for r in records
                if r["id"] == record_id or (entry and r.get("entry") == entry)
            ])
            return target

    def save_record(self, fields: dict, diary: str, now: datetime) -> dict:
        built = build_record(fields, diary)  # 잘못된 값이면 아무것도 저장하지 않는다.
        with self._lock:
            record = self.store.add_record(built)
            outcome = judge(
                self.store.records, self.store.answers,
                trigger="save", ai=self.ai, new_record=record, recent=self._recent_choices(),
            )
            return {"record": record, **self._finish("save", record["id"], outcome, now)}

    def open_app(self, now: datetime) -> dict:
        with self._lock:
            outcome = judge(
                self.store.records, self.store.answers, trigger="open", ai=self.ai,
                today=now.date().isoformat(), time_slot=time_slot_of(now.hour),
                recent=self._recent_choices(),
            )
            return self._finish("open", None, outcome, now)

    def _recent_choices(self) -> list[str]:
        """최근에 고른 반응 3개(오래된 것부터)."""
        return [d["choice"] for d in self.store.decisions[-3:]]

    def _finish(self, trigger: str, record_id: str | None, outcome: dict, now: datetime) -> dict:
        """선택 이유를 저장하고 근거 일기를 붙인다."""
        decision, reaction = outcome["decision"], outcome["reaction"]
        self.store.add_decision({
            "trigger": trigger,
            "record_id": record_id,
            "choice": decision["choice"],
            "candidates": outcome["candidates"],
            "decided_by": decision["decided_by"],
            "reason": decision["reason"],
            "evidence_ids": reaction["evidence_ids"],
            "at": _stamp(now),
        })
        by_id = {r["id"]: r for r in self.store.records}
        evidence = [
            {"id": i, "date": by_id[i]["date"], "diary": by_id[i].get("diary")}
            for i in reaction["evidence_ids"]
        ]
        return {**outcome, "evidence": evidence}

    def answer_prediction(self, situation: str, action: str, planned_record_id: str,
                          answer: str, now: datetime) -> dict:
        if answer not in PREDICTION_ANSWERS:
            raise ValueError("answer(답): '맞아' 또는 '아니야'로 답해 주세요.")
        for name, value in (("situation", situation), ("action", action),
                            ("planned_record_id", planned_record_id)):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{name}: 어떤 예측에 대한 답인지 알 수 없어요.")
        with self._lock:
            return self.store.add_answer({
                "kind": "prediction",
                "situation": situation,
                "action": action,
                "planned_record_id": planned_record_id,
                "answer": answer,
                "after_seq": self.store.last_seq,
                "at": _stamp(now),
            })

    def answer_clarify(self, record_id: str, field: str, value: str, now: datetime) -> dict:
        if field not in CLARIFY_FIELDS:
            raise ValueError("field: 'emotion' 또는 'reason'이어야 해요.")
        if field == "emotion":
            if value not in EMOTIONS:
                raise ValueError("emotion(감정): 목록 안의 값을 골라 주세요.")
        else:
            if not isinstance(value, str) or not value.strip():
                raise ValueError("reason(이유): 이유를 써 주세요.")
            value = value.strip()
        with self._lock:
            self._check_empty(record_id, field)
            updated = self.store.update_record(record_id, **{field: value})
            self.store.add_answer({
                "kind": "clarify",
                "record_id": record_id,
                "field": field,
                "value": value,
                "at": _stamp(now),
            })
            return updated

    def _check_empty(self, record_id: str, field: str) -> None:
        record = next((r for r in self.store.records if r["id"] == record_id), None)
        if record is None:
            raise ValueError("record_id: 없는 기록이에요.")
        if record.get(field) is not None:
            raise ValueError(f"{field}: 이미 채워진 칸이에요.")

    def answer_clarify_text(self, record_id: str, field: str, text: str, now: datetime) -> dict:
        """되묻기에 글로 답한다. 감정은 AI가 알아듣고, 이유는 글 그대로 넣는다."""
        if field not in CLARIFY_FIELDS:
            raise ValueError("field: 'emotion' 또는 'reason'이어야 해요.")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text(답): 답을 써 주세요.")
        value = text.strip()
        self._check_empty(record_id, field)  # 답할 수 없는 칸이면 AI를 부르지 않는다.

        if field == "emotion" and value not in EMOTIONS:
            result = self.extract(value, now)
            if result["source"] != "ai":
                return {"understood": False, "reason": "off" if self.ai is None else "failed"}
            value = result["fields"]["emotion"]
            if value is None:
                return {"understood": False, "reason": "unclear"}
        return {"understood": True, "record": self.answer_clarify(record_id, field, value, now)}

    def history(self) -> list[dict]:
        """저장한 장면 전부. 화면이 지난 모습을 다시 그리는 데 쓴다."""
        return self.store.records

    def known_patterns(self) -> list[dict]:
        records = self.store.records
        by_id = {r["id"]: r for r in records}
        return [
            {
                "situation": pattern["situation"],
                "action": pattern["action"],
                "days": pattern["days"],
                "evidence": [
                    {
                        "id": i,
                        "date": by_id[i]["date"],
                        "diary": by_id[i].get("diary"),
                        "emotion": by_id[i].get("emotion"),
                    }
                    for i in pattern["record_ids"]
                ],
            }
            for pattern in find_patterns(records)
        ]
