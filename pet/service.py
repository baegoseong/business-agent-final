"""화면이 쓰는 기능: 저장, 앱 열기, 답변, 패턴 목록."""

from __future__ import annotations

import threading
from datetime import datetime

from .constants import BAD_EMOTIONS, CLARIFY_FIELDS, EMOTIONS, GOOD_EMOTIONS, PREDICTION_ANSWERS
from .experiment import (
    CONCLUDE_AT,
    RESULT_ANSWERS,
    RESULT_BAD,
    RESULT_GOOD,
    TRIABLE,
    choose,
    clean_action,
    TRIAL_ANSWERS,
    notebook,
    notebook_view,
    pending_trial,
    resolve_with_records,
)
from .extraction import extract_fields, main_index
from .checkin import AHEAD_DAYS, SLOTS, due_slot, plan_checkin
from .journal import journal_view, saw_of, waiting_of
from .judgement import judge, pick_plan, prediction_target
from .patterns import find_patterns
from .records import build_record, time_slot_of
from .store import Store


def _stamp(now: datetime) -> str:
    return now.isoformat(timespec="seconds")


class PetService:
    def __init__(self, store: Store, ai=None):
        self.store = store
        self.ai = ai
        self.notion = None  # 노션 연결(pet/notion.py). 없으면 꺼져 있다.
        self._lock = threading.RLock()

    def _decide(self, decision: dict) -> dict:
        """펫의 판단을 저장하고, 노션이 연결되어 있으면 일지 DB에도 한 줄 쓴다."""
        saved = self.store.add_decision(decision)
        if self.notion is not None:
            self.notion.write_journal(decision)
        return saved

    def notion_view(self, today: str) -> dict:
        """왼쪽 탭에 보일 노션 상태와 다가오는 일정."""
        if self.notion is None:
            return {"enabled": False}
        upcoming = self.notion.upcoming(today, AHEAD_DAYS)
        return {**self.notion.view(), "upcoming": [{"date": r["date"], "name": r["name"]} for r in upcoming]}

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
            resolved = self._resolve(records, now)
            basis = self._basis(records)
            outcome = judge(
                self._history(records, basis), self.store.answers,
                trigger="save", new_record=basis, resolved=resolved, reading=result.get("reading"),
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
            resolved = self._resolve([record], now)
            outcome = judge(
                self.store.records, self.store.answers,
                trigger="save", new_record=record, resolved=resolved,
            )
            return {"record": record, **self._finish("save", record["id"], outcome, now)}

    def open_app(self, now: datetime) -> dict:
        with self._lock:
            outcome = judge(
                self.store.records, self.store.answers, trigger="open",
                today=now.date().isoformat(), time_slot=time_slot_of(now.hour),
            )
            return self._finish("open", None, outcome, now)

    def _resolve(self, new_records: list[dict], now: datetime) -> dict | None:
        """기다리는 실험의 행동을 이번에 한 장면이 있으면 그 감정으로 결과를 적는다."""
        trial = pending_trial(self.store.answers)
        record = resolve_with_records(trial, new_records)
        if record is None:
            return None
        outcome = "good" if record["emotion"] in GOOD_EMOTIONS else "bad"
        return self._add_result(trial, outcome, record["id"], now)

    def _add_result(self, trial: dict, outcome: str, record_id: str | None, now: datetime,
                    text: str | None = None) -> dict:
        self.store.add_answer({
            "kind": "result", "trial_id": trial["id"], "outcome": outcome, "record_id": record_id,
            "text": text, "after_seq": self.store.last_seq, "at": _stamp(now),
        })
        answers = self.store.answers
        row = next((r for r in notebook(self.store.records, answers)[trial["emotion"]]
                    if r["action"] == trial["action"]), None)
        record = next((r for r in self.store.records if r["id"] == record_id), None)
        return {"trial": trial, "outcome": outcome, "record": record, "row": row}

    @staticmethod
    def _own(action) -> str:
        """목록의 행동이거나 내가 쓴 말(30자 이하)."""
        cleaned = clean_action(action)
        if cleaned is None:
            raise ValueError("action(행동): 목록의 행동이나 30자 이하의 말로 적어 주세요.")
        return cleaned

    @staticmethod
    def _check_choice(name: str, value, allowed: list) -> None:
        if value not in allowed:
            raise ValueError(f"{name}: {', '.join(str(a) for a in allowed)} 중 하나여야 해요.")

    def answer_helps(self, emotion: str, action: str | None, now: datetime) -> dict:
        """'E일 때 뭘 하면 나아져?'에 답한다. action이 None이면 '잘 모르겠어'."""
        self._check_choice("emotion(감정)", emotion, BAD_EMOTIONS)
        if action is not None:
            action = self._own(action)
        with self._lock:
            return self.store.add_answer({"kind": "helps", "emotion": emotion, "action": action,
                                          "after_seq": self.store.last_seq, "at": _stamp(now)})

    def answer_trial(self, emotion: str, action: str, answer: str, now: datetime) -> dict:
        """펫이 해 보자고 한 행동에 [해 볼게] 또는 [다른 걸 할래]로 답한다."""
        self._check_choice("emotion(감정)", emotion, BAD_EMOTIONS)
        action = self._own(action)
        self._check_choice("answer(답)", answer, TRIAL_ANSWERS)
        with self._lock:
            if answer == TRIAL_ANSWERS[0] and pending_trial(self.store.answers):
                raise ValueError("answer(답): 이미 결과를 기다리는 실험이 있어요.")
            answer_item = {"kind": "trial", "emotion": emotion, "action": action,
                           "answer": answer, "after_seq": self.store.last_seq, "at": _stamp(now)}
            if answer == TRIAL_ANSWERS[0]:
                return self.store.add_answer(answer_item)
            # [다른 걸 할래]: 그 행동은 빼고 펫이 다음 후보를 스스로 고른다. 고른 것은 일지에 남긴다.
            done = [r for r in self.store.records if not r.get("planned")]
            last = max(done, key=lambda r: r.get("seq", 0)) if done else {}
            pick = choose(self.store.records, self.store.answers + [{**answer_item, "id": "skip"}], emotion,
                          situation=last.get("situation"), time_slot=last.get("time_slot"),
                          avoid=last.get("action"))
            saved = self.store.add_answer({**answer_item, "next": pick["action"] if pick else None})
            return {**saved, "next": {"action": pick["action"], "plan": pick_plan(pick, emotion)} if pick else None}

    def _waiting(self, trial_id: str) -> dict:
        trial = pending_trial(self.store.answers)
        if trial is None or trial["id"] != trial_id:
            raise ValueError("trial_id: 결과를 기다리는 실험이 아니에요.")
        return trial

    @staticmethod
    def _own_name(result: dict, text: str) -> str | None:
        scenes = result.get("scenes") or []
        what = scenes[main_index(scenes)].get("what") if scenes else None
        return clean_action(what) or clean_action(text)

    def read_action(self, text: str, now: datetime) -> dict:
        """해 볼 행동을 글로 답하면 AI가 행동 목록에서 가장 가까운 것을 읽는다."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text(답): 해 볼 것을 써 주세요.")
        result = self.extract(text.strip(), now)
        if result["source"] != "ai":
            return {"understood": False, "reason": "off" if self.ai is None else "failed"}
        action = result["fields"]["action"]
        if action is None:
            return {"understood": False, "reason": "unclear"}
        if action in TRIABLE:
            return {"understood": True, "action": action, "own": False}
        # 목록에 없는 행동(노래방 등)은 AI가 붙인 짧은 이름, 없으면 내가 쓴 말 그대로 받는다.
        own = self._own_name(result, text)
        if own is None:
            return {"understood": False, "reason": "too_long"}
        return {"understood": True, "action": own, "own": True}

    def answer_result_text(self, trial_id: str, text: str, now: datetime) -> dict:
        """기다리는 실험에 글로 답한다. AI가 글에서 기분을 읽어 나아졌는지 정한다."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text(답): 어땠는지 써 주세요.")
        self._waiting(trial_id)  # 답할 수 없는 실험이면 AI를 부르지 않는다.
        result = self.extract(text.strip(), now)
        if result["source"] != "ai":
            return {"understood": False, "reason": "off" if self.ai is None else "failed"}
        emotion = result["fields"]["emotion"]
        if emotion is None:
            return {"understood": False, "reason": "unclear"}
        answer = RESULT_GOOD if emotion in GOOD_EMOTIONS else RESULT_BAD
        return {"understood": True, "emotion": emotion,
                **self.answer_result(trial_id, answer, now, text=text.strip())}

    def answer_result(self, trial_id: str, answer: str, now: datetime, text: str | None = None) -> dict:
        """기다리는 실험에 [나아졌어] [그대로였어] [못 했어]로 답한다. text는 글로 답한 내용."""
        self._check_choice("answer(답)", answer, RESULT_ANSWERS)
        with self._lock:
            trial = self._waiting(trial_id)
            outcome = {RESULT_GOOD: "good", RESULT_BAD: "bad"}.get(answer, "none")
            resolved = self._add_result(trial, outcome, None, now, text)
            row = resolved["row"]
            return {"outcome": outcome, "conclusion": row["conclusion"] if row else None,
                    "good": row["good"] if row else 0, "bad": row["bad"] if row else 0,
                    "left": max(CONCLUDE_AT - row["good"] - row["bad"], 0) if row else CONCLUDE_AT,
                    "emotion": trial["emotion"], "action": trial["action"]}

    # ── 아침·저녁 체크인 ──────────────────────────────────────────
    def check_in(self, slot: str, now: datetime) -> dict:
        """펫이 스스로 기록을 살펴보고 편지 한 통을 남긴다. 일지에도 적는다."""
        with self._lock:
            today = now.date().isoformat()
            schedule = self.notion.upcoming(today, AHEAD_DAYS) if self.notion is not None else []
            plan = plan_checkin(self.store.records, self.store.answers, slot, today, schedule)
            self._decide({
                "trigger": slot, "record_id": None, "choice": plan["kind"], "candidates": [plan["kind"]],
                "decided_by": "agent", "reason": f"{plan['noticed']} {plan['decided']}",
                "evidence_ids": [], "at": _stamp(now),
                "saw": plan["saw"], "noticed": plan["noticed"], "then": plan["decided"],
                "plan": plan["plan"], "waiting": waiting_of(pending_trial(self.store.answers)),
            })
            return self.store.add_letter({**plan, "date": today, "at": _stamp(now), "read": False})

    def run_due_checkins(self, now: datetime, times: dict) -> dict | None:
        """서버 타이머가 부른다. 지금 받아야 할 체크인이 있으면 한 번만 한다."""
        today = now.date().isoformat()
        done = {item["slot"] for item in self.store.letters if item.get("date") == today}
        slot = due_slot(now.strftime("%H:%M"), times, done)
        return self.check_in(slot, now) if slot else None

    def letterbox(self) -> dict:
        """최근 편지 10통(최근 것부터)과 안 읽은 수."""
        letters = list(reversed(self.store.letters))
        times = getattr(self, "checkin_times", None) or {"morning": "09:00", "evening": "21:00"}
        return {"letters": letters[:10], "unread": sum(not item.get("read") for item in letters), "times": times}

    def read_letters(self) -> dict:
        self.store.mark_letters_read()
        return self.letterbox()

    def agent_journal(self) -> dict:
        """기록 화면의 펫의 일지(최근 것부터)."""
        return {"entries": journal_view(self.store.answers, self.store.decisions)}

    def experiment_notebook(self) -> dict:
        """기록 화면의 실험 노트."""
        return notebook_view(self.store.records, self.store.answers)

    def _finish(self, trigger: str, record_id: str | None, outcome: dict, now: datetime) -> dict:
        """선택 이유를 저장하고 근거 일기를 붙인다."""
        decision, reaction = outcome["decision"], outcome["reaction"]
        by_id = {r["id"]: r for r in self.store.records}
        self._decide({
            "trigger": trigger,
            "record_id": record_id,
            "choice": decision["choice"],
            "candidates": outcome["candidates"],
            "decided_by": decision["decided_by"],
            "reason": decision["reason"],
            "evidence_ids": reaction["evidence_ids"],
            "at": _stamp(now),
            # 펫의 일지: 본 것, 알아챈 것, 정한 것, 한 것, 기다리는 것
            "saw": saw_of(by_id.get(record_id), decision.get("heart"), trigger, time_slot_of(now.hour)),
            "noticed": decision.get("insight"),
            "then": decision.get("then"),
            "plan": decision.get("plan"),
            "waiting": waiting_of(pending_trial(self.store.answers)),
        })
        evidence = [
            {"id": i, "date": by_id[i]["date"], "diary": by_id[i].get("diary")}
            for i in reaction["evidence_ids"]
        ]
        return {**outcome, "evidence": evidence}

    def answer_prediction_text(self, situation: str, action: str, planned_record_id: str, text: str,
                               emotion: str | None, now: datetime) -> dict:
        """예측에 글로 답한다. AI가 글에서 이번에 할 행동을 읽는다.

        늘 하던 행동이면 '맞아', 다른 행동이면 '아니야'로 적는다. 다른 행동이고 그 뒤에 힘들었던
        기분(emotion)이 있으면, 그 행동을 결과를 기다리는 실험으로 둔다.
        """
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text(답): 이번엔 어떻게 할지 써 주세요.")
        result = self.extract(text.strip(), now)
        if result["source"] != "ai":
            return {"understood": False, "reason": "off" if self.ai is None else "failed"}
        mine = result["fields"]["action"]
        if mine is None:
            return {"understood": False, "reason": "unclear"}
        if mine == "기타":  # 목록에 없는 행동은 짧은 이름, 없으면 내가 쓴 말 그대로
            mine = self._own_name(result, text)
            if mine is None:
                return {"understood": False, "reason": "too_long"}
        answer = PREDICTION_ANSWERS[0] if mine == action else PREDICTION_ANSWERS[1]
        self.answer_prediction(situation, action, planned_record_id, answer, now, text=text.strip())
        trial = None
        if answer == PREDICTION_ANSWERS[1] and emotion in BAD_EMOTIONS:
            with self._lock:
                if pending_trial(self.store.answers) is None:
                    trial = self.answer_trial(emotion, mine, TRIAL_ANSWERS[0], now)
        return {"understood": True, "answer": answer, "action": mine, "trial": trial is not None}

    def answer_prediction(self, situation: str, action: str, planned_record_id: str,
                          answer: str, now: datetime, text: str | None = None) -> dict:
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
                "text": text,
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
