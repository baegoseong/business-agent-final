"""화면이 쓰는 기능: 저장, 앱 열기, 답변, 패턴 목록."""

from __future__ import annotations

import threading
from datetime import date as Date, datetime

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
    pet_trial,
    resolve_with_records,
)
from .extraction import extract_fields, main_index
from . import ideas as idea_box, joy as joys, planner, vow as vows
from .checkin import AHEAD_DAYS, SLOTS, SLOT_NAME, _past_feel, _stale_action, _upcoming, due_slot, plan_checkin
from .journal import journal_view, saw_of, waiting_of
from .judgement import EVENT, FELT, josa, judge, pick_note, pick_plan, prediction_target, talk, when
from .notion import NotionError
from .patterns import find_patterns
from .records import build_record, time_slot_of
from .store import Store


SEEK_TRIES = 2  # 새로운 것을 찾으러 가는 횟수


def _stamp(now: datetime) -> str:
    return now.isoformat(timespec="seconds")


class PetService:
    def __init__(self, store: Store, ai=None):
        self.store = store
        self.ai = ai
        self.notion = None  # 노션 연결(pet/notion.py). 없으면 꺼져 있다.
        self._lock = threading.RLock()
        self._seeking = 0     # 새로운 것을 찾으러 나간 수
        self._seeker = None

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
            seek = self._can_seek(basis, diary)
            planning = seek and self._can_write() and vows.put_off(diary)
            reading = {**(result.get("reading") or {}), "vow": planning, "seek": seek and not basis["planned"] and basis["emotion"] in BAD_EMOTIONS}
            outcome = judge(
                self._history(records, basis), self.store.answers,
                trigger="save", new_record=basis, resolved=resolved, reading=reading,
            )
            answer = {
                "saved": True,
                "record": basis,
                "records": records,
                **self._finish("save", basis["id"], outcome, now),
            }
        if seek:
            self._seek(basis, diary, now, reading["seek"] and outcome["decision"]["step"] == "suggest",
                       outcome["decision"]["step"] == "vow")
        return answer

    # ── 새로운 것 찾아 오기 ───────────────────────────────────────
    def _can_seek(self, record: dict, diary: str) -> bool:
        if getattr(self.ai, "imagine", None) is None or idea_box.heavy(diary) or (
                record.get("planned") and not vows.hinted(diary)):
            return False
        if record.get("emotion") in BAD_EMOTIONS:
            return True
        # 좋은 날의 일과 다짐은 노션에 넣을 수 있을 때만 찾는다.
        return self._can_write() and (record.get("emotion") in GOOD_EMOTIONS or vows.hinted(diary))

    def _can_write(self) -> bool:
        return self.notion is not None and bool(self.notion.schedule_db)

    def _seek(self, record: dict, diary: str, now: datetime, told: bool, planning: bool = False) -> None:
        """일기를 저장한 뒤 뒤에서 찾는다. 무료 AI가 느려서 기다리게 하지 않고, 찾으면 편지로 알린다."""
        tried = idea_box.tried_names(self.store.answers)

        def work():
            found, wishes = {"ideas": [], "again": None}, []
            for _ in range(SEEK_TRIES):
                try:
                    raw = self.ai.imagine(diary, now.strftime("%Y-%m-%d %H:%M"), tried)
                    found = idea_box.sanitize_ideas(raw)
                    wishes = vows.sanitize_wishes(raw, now.date().isoformat())
                except Exception as error:
                    print(f"새로운 것을 찾지 못함: {type(error).__name__}", flush=True)
                    continue
                if wishes or (not planning and (found["ideas"] or not told)):  # 힘든 날인데 쓸 만한 게 없을 때만 한 번 더 찾는다.
                    break
            try:
                with self._lock:
                    if any(r["id"] == record["id"] for r in self.store.records):  # 그사이 지웠으면 그만둔다.
                        if record["emotion"] in GOOD_EMOTIONS:
                            self._keep_joy(record, found["again"], now)
                        started = self._keep_wishes(record, wishes, now)
                        if told and not started:  # 다짐의 첫걸음을 넣었으면 다른 제안으로 흩뜨리지 않는다.
                            self._idea_letter(record, found["ideas"], now)
                        elif planning and not started:
                            self._waiting_vow_letter(record, wishes, now)
            finally:
                with self._lock:
                    self._seeking -= 1

        with self._lock:
            self._seeking += 1
        self._seeker = threading.Thread(target=work, name="seek", daemon=True)
        self._seeker.start()

    def _idea_letter(self, record: dict, found: list[dict], now: datetime) -> None:
        """찾아 온 것 가운데 하나를 골라 편지로 알린다. 못 찾았으면 아는 것 가운데 고른다."""
        emotion, answers = record["emotion"], self.store.answers
        fresh = idea_box.order_ideas(found, answers, emotion, self._last_mood())
        if fresh:
            self.store.update_record(record["id"], ideas=fresh)
            pick = idea_box.as_pick(fresh[0], len(fresh))
            text, names = pick["say"], [i["name"] for i in fresh]
            noticed = f"{pick['action']}, 한 번도 안 해 본 거야."
            saw = f"새로운 것 {len(fresh)}개"
        else:
            pick = choose(self.store.records, answers, emotion, situation=record.get("situation"),
                          time_slot=record.get("time_slot"), avoid=record.get("action"))
            if pick is None:
                return
            text, names = f"새로운 건 못 찾고 돌아왔어. {planner.ready(pick['action'])}", [talk(pick["action"])]
            noticed, saw = pick_note(pick, emotion), "새로운 것을 못 찾음"
        busy = pending_trial(answers) is not None
        chosen = f"{josa(talk(pick['action']), '을', '를')} 골랐어."
        self.store.add_letter({
            "slot": "now", "kind": "idea", "title": "방금 쓴 편지", "saw": saw, "noticed": noticed, "decided": chosen,
            "plan": text, "record_id": record["id"], "date": now.date().isoformat(), "at": _stamp(now), "read": False,
            "question": None if busy else {"kind": "trial", "action": pick["action"], "emotion": emotion,
                                           "options": list(TRIAL_ANSWERS)}})
        self._decide({
            "trigger": "tell", "record_id": record["id"], "choice": "새로운 것 찾기", "candidates": names,
            "decided_by": "agent", "reason": f"{pick_note(pick, emotion)} {chosen}", "evidence_ids": [], "at": _stamp(now),
            "saw": saw, "noticed": pick_note(pick, emotion), "then": f"후보 {len(names)}개 중에 {chosen}", "plan": text,
            "waiting": self._waiting_text()})

    def _last_mood(self) -> str | None:
        """지난번에 해 보기로 한 새 아이디어의 분위기. 비슷한 것만 이어지지 않게 한다."""
        moods = {i["name"]: i.get("mood") for r in self.store.records for i in r.get("ideas", [])}
        return next((moods[n] for n in idea_box.tried_names(self.store.answers) if n in moods), None)

    def _next_idea(self, action: str) -> tuple[bool, dict | None]:
        """(펫이 낸 새 아이디어였는가, 그다음 아이디어)"""
        for record in reversed(self.store.records):
            found = record.get("ideas") or []
            names = [i["name"] for i in found]
            if action in names:
                left = [i for i in found if not any(
                    idea_box.same(i["name"], t) for t in [action, *idea_box.tried_names(self.store.answers)])]
                return True, left[0] if left else None
        return False, None

    # ── 좋은 날을 또 만들기 ───────────────────────────────────────
    def _keep_joy(self, record: dict, again: dict | None, now: datetime) -> None:
        """기분 좋게 한 일을 다가오는 빈 날에 넣는다. 노션에 못 넣으면 아무 말도 하지 않는다."""
        if not again or record.get("planned") or record.get("emotion") not in GOOD_EMOTIONS:
            return
        if self.notion is None or not self.notion.schedule_db:
            return
        active = [j for j in self.store.joys if j["status"] == "active"]
        if len(active) >= joys.MAX_ACTIVE or any(idea_box.same(j["name"], again["name"]) for j in active):
            return
        today = now.date().isoformat()
        schedule = self._busy(today)
        slot = joys.find_day(again["minutes"], record.get("time_slot"), schedule, now)
        if slot is None or self.notion.status["schedule"] == "실패":
            return
        try:
            page_id = self.notion.add_entry(again["name"], slot["date"], slot["start"], slot["end"])
        except NotionError:
            return
        busy = {item["date"] for item in schedule}
        kind = "주말" if Date.fromisoformat(slot["date"]).weekday() >= 5 else "평일"
        joy = self.store.add_joy({
            "name": again["name"], "say": again["say"], "minutes": again["minutes"], "record_id": record["id"],
            "time_slot": record.get("time_slot"), "slot": slot, "page_id": page_id, "status": "active", "change": "set",
            "misses": 0, "at": _stamp(now), "saw": f"기분 {record['emotion']}, {again['name']}",
            "noticed": f"{again['name']} 한 날 기분이 좋았어.",
            "compared": [
                {"name": joys.day_name(slot["date"], today), "picked": True,
                 "why": f"{'일정이 없는' if slot['date'] not in busy else '그 시간이 빈'} 가장 가까운 {kind}이야"},
                {"name": "다음에 생각하기", "picked": False, "why": "미루면 까먹어"}]})
        self._log_joy(joy, "tell", now)
        self._joy_letter(joy, "now", now)

    def _busy(self, today: str) -> list[dict]:
        """내 일정과 펫이 이미 넣어 둔 시간."""
        mine = [{"date": p["slot"]["date"], "time": p["slot"]["start"], "end_time": p["slot"]["end"]}
                for p in self.store.plans + self.store.joys + self.store.vows + self.store.tries if p["status"] == "active"]
        return self.notion.upcoming(today, joys.AHEAD) + mine

    def _log_joy(self, joy: dict, trigger: str, now: datetime) -> None:
        today = now.date().isoformat()
        self._decide({
            "trigger": trigger, "record_id": joy["record_id"], "choice": f"또 하기 {joy['change']}",
            "candidates": [c["name"] for c in joy["compared"]], "decided_by": "agent",
            "reason": "; ".join(f"{'고름' if c['picked'] else '버림'} {c['name']}: {c['why']}" for c in joy["compared"]),
            "evidence_ids": [joy["record_id"]], "at": _stamp(now), "saw": joy["saw"], "noticed": joy["noticed"],
            "then": f"{joys.title_text(joy, today)}.", "plan": joys.letter_text(joy, today), "waiting": None,
        })

    def _joy_letter(self, joy: dict, slot: str, now: datetime, **more) -> dict:
        today = now.date().isoformat()
        return self.store.add_letter({
            "slot": slot, "kind": "joy", "title": f"{SLOT_NAME.get(slot, '방금 쓴')} 편지", "question": None,
            "saw": joy["saw"], "noticed": joy["noticed"], "decided": f"{joys.title_text(joy, today)}.",
            "plan": joys.letter_text(joy, today), "plan_id": joy["id"],
            "date": today, "at": _stamp(now), "read": False, **more,
        })

    def _due_joy(self, slot: str, now: datetime) -> dict | None:
        """지난 일정이 있으면 또 좋았는지 묻는 편지. 노션에서 내가 바꾼 것을 먼저 따른다."""
        today = now.date().isoformat()
        for joy in self.store.joys:
            if joy["status"] != "active":
                continue
            if self.notion is not None:
                try:
                    entry = self.notion.read_entry(joy["page_id"])
                except NotionError:
                    entry = joy["slot"]
                if entry is None:
                    joy = self.store.update_joy(joy["id"], status="undone", change="gone", at=_stamp(now), compared=[
                        {"name": "그만두기", "picked": True, "why": "내가 노션에서 뺐어"}])
                    self._log_joy(joy, slot, now)
                    continue
                if entry["date"] and entry["start"]:
                    joy = self.store.update_joy(joy["id"], slot={
                        "date": entry["date"], "start": entry["start"], "end": entry["end"] or entry["start"]})
            if not joys.is_over(joy, now):
                continue
            name = talk(joy["name"])
            text = f"{joys.day_name(joy['slot']['date'], today)} {name}, 어땠어? 나 얘기 들으려고 앉아 있어."
            letter = self._joy_letter(joy, slot, now, plan=text, noticed=f"{name} 또 좋았는지 아직 몰라.",
                                      decided="또 좋았는지 물어보기로 했어.",
                                      question={"kind": "joy", "joy_id": joy["id"], "options": list(joys.ANSWERS)})
            self._decide({
                "trigger": slot, "record_id": joy["record_id"], "choice": "또 하기 확인", "candidates": ["또 하기 확인"],
                "decided_by": "agent", "reason": letter["noticed"], "evidence_ids": [], "at": _stamp(now),
                "saw": "펫이 넣어 둔 일정", "noticed": letter["noticed"], "then": letter["decided"], "plan": text,
                "waiting": None})
            return letter
        return None

    def _joy(self, joy_id: str) -> dict:
        joy = next((j for j in self.store.joys if j["id"] == joy_id and j["status"] == "active"), None)
        if joy is None:
            raise ValueError("joy_id: 넣어 둔 일정이 없어요.")
        return joy

    def answer_joy(self, joy_id: str, answer: str, now: datetime) -> dict:
        """[또 좋았어] [그저 그랬어] [못 했어]. 못 했으면 옮기고, 두 번이면 뺀다."""
        self._check_choice("answer(답)", answer, joys.ANSWERS)
        with self._lock:
            joy, today = self._joy(joy_id), now.date().isoformat()
            name = talk(joy["name"])
            if answer != joys.ANSWERS[2]:
                change = "good" if answer == joys.ANSWERS[0] else "bad"
                joy = self.store.update_joy(joy_id, status="done", change=change, at=_stamp(now), saw=f"내 답: {answer}")
                row = next(r for r in joys.liked(self.store.joys) if idea_box.same(r["name"], joy["name"]))
                why = f"다시 한 {row['total']}번 중 {row['good']}번 좋았어"
                joy = self.store.update_joy(joy_id, noticed=f"{why}.", compared=[{"name": "적어 두기", "picked": True, "why": why}])
            else:
                misses = joy["misses"] + 1
                slot = joys.find_day(joy["minutes"], joy.get("time_slot"), self._busy(today), now,
                                     joy["slot"]["date"]) if misses < planner.SWAP_AT and self.notion is not None else None
                try:
                    if slot:
                        self.notion.move_entry(joy["page_id"], slot["date"], slot["start"], slot["end"])
                    elif self.notion is not None:
                        self.notion.remove_entry(joy["page_id"])
                except NotionError as error:
                    raise ValueError(f"노션을 고치지 못했어요. {error}") from None
                why = f"못 한 건 {misses}번이야" if slot else f"{misses}번 못 했어"
                joy = self.store.update_joy(
                    joy_id, misses=misses, slot=slot or joy["slot"], change="move" if slot else "stop",
                    status="active" if slot else "ended", at=_stamp(now), saw="내 답: 못 했어", noticed=f"{why}.",
                    compared=[{"name": "다른 날로 옮기기", "picked": bool(slot), "why": why if slot else f"{planner.SWAP_AT}번 못 하면 빼"},
                              {"name": "그만두기", "picked": not slot, "why": why if not slot else "좋았던 일이라 한 번 더 둬"}])
            return self._tell_joy(joy, now)

    def _tell_joy(self, joy: dict, now: datetime) -> dict:
        today = now.date().isoformat()
        self._log_joy(joy, "answer", now)
        text = joys.letter_text(joy, today)
        latest = self.store.letters[-1] if self.store.letters else None
        if latest and latest.get("plan_id") == joy["id"]:
            self.store.update_letter(latest["id"], plan=text, question=None, noticed=joy["noticed"],
                                     decided=f"{joys.title_text(joy, today)}.")
        else:
            self._joy_letter(joy, "now", now)
        return {"text": text, "speech": joys.speech_text(joy)}

    def _undo_joy(self, joy_id: str, now: datetime) -> dict:
        joy = self._joy(joy_id)
        if self.notion is not None:
            try:
                if self.notion.read_entry(joy["page_id"]) is not None:
                    self.notion.remove_entry(joy["page_id"])
            except NotionError as error:
                raise ValueError(f"노션에서 빼지 못했어요. {error}") from None
        joy = self.store.update_joy(
            joy_id, status="undone", change="undo", at=_stamp(now), saw="내 답: 되돌리기",
            noticed=f"{josa(talk(joy['name']), '은', '는')} 한 번이면 됐나 봐.",
            compared=[{"name": "그만두기", "picked": True, "why": "내가 되돌렸어"}])
        return self._tell_joy(joy, now)

    # ── 다짐을 미루지 않게 ────────────────────────────────────────
    def _keep_wishes(self, record: dict, wishes: list[dict], now: datetime) -> bool:
        """새 다짐을 적어 두고, 움직이는 다짐이 없으면 하나를 골라 첫걸음을 넣는다."""
        if not wishes or not self._can_write():
            return False
        for wish in wishes:
            if any(idea_box.same(v["name"], wish["name"]) for v in self.store.vows if v["status"] in ("active", "waiting")):
                continue
            self.store.add_vow({**wish, "record_id": record["id"], "status": "waiting", "change": None, "step": 0,
                                "small": False, "misses": 0, "page_id": None, "slot": None, "at": _stamp(now),
                                "saw": f"일기에 적은 다짐, {wish['name']}", "noticed": "", "compared": []})
        return self._start_vow("now", now) is not None

    def _waiting_vow_letter(self, record: dict, wishes: list[dict], now: datetime) -> None:
        """편지 쓰겠다고 했으니, 첫걸음을 새로 넣지 않았어도 어떻게 됐는지 알린다."""
        active = next((v for v in self.store.vows if v["status"] == "active"), None)
        name = wishes[0]["name"] if wishes else None
        if name and active and idea_box.same(active["name"], name):
            today = now.date().isoformat()
            text = (f"{josa(active['name'], '은', '는')} 벌써 잘라 뒀어. {joys.day_name(active['slot']['date'], today)} "
                    f"{planner.clock_word(active['slot']['start'])}, {vows.current(active)['name']}.")
            noticed = f"{len(active['steps'])}조각 중 {active['step']}조각 했어."
        elif name and active:
            text = f"{josa(name, '은', '는')} 잘라서 줄 세워 뒀어. 지금은 {active['name']} 차례야."
            noticed = "한 번에 하나만 움직여."
        elif name:
            text, noticed = f"{josa(name, '은', '는')} 적어 뒀는데 아직 일정엔 못 넣었어. {planner.REST}", "빈 시간이나 노션이 안 닿았어."
        else:
            text, noticed = f"자를 걸 못 찾고 돌아왔어. {planner.REST}", "하고 싶은 일의 이름이 안 보였어."
        self.store.add_letter({
            "slot": "now", "kind": "vow", "title": "방금 쓴 편지", "question": None, "saw": "일기에 적은 다짐",
            "noticed": noticed, "decided": "", "plan": text, "record_id": record["id"],
            "date": now.date().isoformat(), "at": _stamp(now), "read": False})

    def _start_vow(self, slot: str, now: datetime) -> dict | None:
        """기다리는 다짐 가운데 하나의 첫걸음을 일정에 넣는다. 한 번에 하나만 움직인다."""
        if not self._can_write() or any(v["status"] == "active" for v in self.store.vows):
            return None
        today = now.date().isoformat()
        for vow in self.store.vows:  # 마감이 지난 다짐은 내려놓는다.
            if vow["status"] == "waiting" and vow["due"] and vow["due"] < today:
                self.store.update_vow(vow["id"], status="dropped")
        picked = vows.first_of([v for v in self.store.vows if v["status"] == "waiting"])
        if picked is None:
            return None
        vow, compared = picked
        step = vows.current(vow)
        at = vows.find_time(step["minutes"], self._busy(today), now, due=vow["due"])
        if at is None or self.notion.status["schedule"] == "실패":
            return None
        try:
            page_id = self.notion.add_entry(step["name"], at["date"], at["start"], at["end"])
        except NotionError:
            return None
        vow = self.store.update_vow(
            vow["id"], status="active", change="set", slot=at, page_id=page_id, at=_stamp(now), compared=compared,
            noticed=f"{josa(vow['name'], '은', '는')} 한 번에 하기엔 커서 {len(vow['steps'])}조각으로 잘랐어.")
        self._log_vow(vow, "tell" if slot == "now" else slot, now)
        return self._vow_letter(vow, slot, now)

    def _log_vow(self, vow: dict, trigger: str, now: datetime) -> None:
        today = now.date().isoformat()
        self._decide({
            "trigger": trigger, "record_id": vow["record_id"], "choice": f"다짐 {vow['change']}",
            "candidates": [c["name"] for c in vow["compared"]], "decided_by": "agent",
            "reason": "; ".join(f"{'고름' if c['picked'] else '버림'} {c['name']}: {c['why']}" for c in vow["compared"]),
            "evidence_ids": [vow["record_id"]], "at": _stamp(now), "saw": vow["saw"], "noticed": vow["noticed"],
            "then": f"{vows.title_text(vow, today)}.", "plan": vows.letter_text(vow, today), "waiting": None,
        })

    def _vow_letter(self, vow: dict, slot: str, now: datetime, **more) -> dict:
        today = now.date().isoformat()
        return self.store.add_letter({
            "slot": slot, "kind": "vow", "title": f"{SLOT_NAME.get(slot, '방금 쓴')} 편지", "question": None,
            "saw": vow["saw"], "noticed": vow["noticed"], "decided": f"{vows.title_text(vow, today)}.",
            "plan": vows.letter_text(vow, today), "plan_id": vow["id"],
            "date": today, "at": _stamp(now), "read": False, **more,
        })

    @staticmethod
    def _vow_question(vow: dict, options: list) -> dict:
        return {"kind": "vow", "vow_id": vow["id"], "options": list(options)}

    def _due_vow(self, slot: str, now: datetime) -> dict | None:
        """시간이 지난 걸음이 있으면 했는지 묻고, 움직이는 다짐이 없으면 기다리던 것을 시작한다(아침)."""
        today = now.date().isoformat()
        vow = next((v for v in self.store.vows if v["status"] == "active"), None)
        if vow is None:
            return self._start_vow(slot, now) if slot == "morning" else None
        if vow["change"] == "ask":
            return self._vow_letter(vow, slot, now, question=self._vow_question(vow, vows.KEEP))
        if self.notion is not None:
            try:
                entry = self.notion.read_entry(vow["page_id"])
            except NotionError:
                entry = vow["slot"]
            if entry is None:  # 내가 노션에서 뺐다.
                vow = self.store.update_vow(
                    vow["id"], status="dropped", change="gone", at=_stamp(now), noticed="노션에서 빠졌더라.",
                    compared=[{"name": "그만두기", "picked": True, "why": "내가 노션에서 뺐어"}])
                self._log_vow(vow, slot, now)
                return self._vow_letter(vow, slot, now)
            if entry["date"] and entry["start"]:
                vow = self.store.update_vow(vow["id"], slot={
                    "date": entry["date"], "start": entry["start"], "end": entry["end"] or entry["start"]})
        early = slot == "evening" and vow["slot"]["date"] == today and vow["slot"]["end"] <= self._times()["evening"]
        if not (vows.is_over(vow, now) or early):
            return None
        name = vows.current(vow)["name"]
        text = f"{joys.day_name(vow['slot']['date'], today)} {name}, 했어? 나 도장 들고 앉아 있어."
        letter = self._vow_letter(vow, slot, now, plan=text, noticed=f"{vow['name']} {vow['step'] + 1}번째 조각이야.",
                                  decided="했는지 물어보기로 했어.", question=self._vow_question(vow, vows.DID))
        self._decide({
            "trigger": slot, "record_id": vow["record_id"], "choice": "다짐 확인", "candidates": ["다짐 확인"],
            "decided_by": "agent", "reason": letter["noticed"], "evidence_ids": [], "at": _stamp(now),
            "saw": "펫이 넣어 둔 일정", "noticed": letter["noticed"], "then": letter["decided"], "plan": text, "waiting": None})
        return letter

    def _vow(self, vow_id) -> dict:
        vow = next((v for v in self.store.vows if v["id"] == vow_id and v["status"] == "active"), None)
        if vow is None:
            raise ValueError("vow_id: 움직이는 다짐이 없어요.")
        return vow

    def answer_vow(self, vow_id: str, answer: str, now: datetime) -> dict:
        """했으면 다음 걸음. 못 했으면 더 작게 → 다른 때로 → 아직 하고 싶은지 묻기."""
        with self._lock:
            vow = self._vow(vow_id)
            self._check_choice("answer(답)", answer, vows.KEEP if vow["change"] == "ask" else vows.DID)
            left, total = vow["step"] + 1, len(vow["steps"])
            changes: dict = {"saw": f"내 답: {answer}"}
            if answer == vows.KEEP[1]:
                changes.update(status="dropped", change="drop", noticed="이제 칸이 하나 비었어.",
                               compared=[{"name": "내려놓기", "picked": True, "why": "내가 정했어"}])
            elif answer == vows.DID[0] and left == total:
                changes.update(status="done", change="done", noticed=f"{total}조각을 다 했어.",
                               compared=[{"name": "마치기", "picked": True, "why": f"{total}조각을 다 했어"}])
            elif answer == vows.DID[0]:
                changes.update(step=left, small=False, misses=0, change="next", noticed=f"{total}조각 중 {left}조각 했어.",
                               compared=[{"name": "다음 걸음", "picked": True, "why": f"{left}번째를 끝냈어"},
                                         {"name": "쉬어 가기", "picked": False, "why": "이어질 때 가장 덜 미뤄"}])
            elif answer == vows.KEEP[0]:
                changes.update(small=True, misses=0, change="small", noticed="아직 하고 싶은 마음은 그대로야.",
                               compared=[{"name": "가장 작게 다시", "picked": True, "why": "아직 하고 싶다고 했어"},
                                         {"name": "내려놓기", "picked": False, "why": "내가 안 골랐어"}])
            else:
                misses = vow["misses"] + 1
                change = "small" if misses == 1 and not vow["small"] else "move" if misses < vows.ASK_AT else "ask"
                options = [("small", "더 작게 줄이기", "처음 못 했을 때는 크기를 줄여"),
                           ("move", "다른 때로 옮기기", "줄여도 못 하면 때를 바꿔"),
                           ("ask", "아직 하고 싶은지 묻기", f"{vows.ASK_AT}번 못 하면 물어봐")]
                changes.update(misses=misses, change=change, small=vow["small"] or change == "small",
                               noticed=f"못 한 게 {misses}번이야.",
                               compared=[{"name": n, "picked": c == change, "why": f"{misses}번 못 했어" if c == change else w}
                                         for c, n, w in options])
            return self._move_vow(vow, changes, now)

    def _move_vow(self, vow: dict, changes: dict, now: datetime) -> dict:
        """노션을 먼저 고치고, 되면 저장한다."""
        today, after = now.date().isoformat(), {**vow, **changes}
        goes_on = changes["change"] in ("next", "small", "move")
        if goes_on:
            step = vows.current(after)
            busy = [b for b in self._busy(today) if (b["date"], b.get("time")) != (vow["slot"]["date"], vow["slot"]["start"])]
            was_evening = vow["slot"]["start"] >= "17:00"
            at = vows.find_time(step["minutes"], busy, now, due=vow["due"],
                                daytime=was_evening if changes["change"] == "move" else not was_evening)
            if at is None:
                goes_on = False
                changes = {**changes, "status": "dropped", "change": "drop", "step": vow["step"], "noticed": "마감 전에 남은 시간이 없어.",
                           "compared": [{"name": "내려놓기", "picked": True, "why": "마감 전에 남은 시간이 없어"}]}
        if self.notion is None:
            raise ValueError("노션이 꺼져 있어 일정을 고칠 수 없어요.")
        try:
            if goes_on and changes["change"] == "next":  # 한 일은 노션에 그대로 남긴다.
                changes = {**changes, "slot": at, "page_id": self.notion.add_entry(step["name"], at["date"], at["start"], at["end"])}
            elif goes_on:
                self.notion.move_entry(vow["page_id"], at["date"], at["start"], at["end"], step["name"])
                changes = {**changes, "slot": at}
            elif changes["change"] in ("drop", "undo") and vow["change"] != "ask":
                if self.notion.read_entry(vow["page_id"]) is not None:
                    self.notion.remove_entry(vow["page_id"])
            elif changes["change"] in ("drop", "undo"):
                self.notion.remove_entry(vow["page_id"])
        except NotionError as error:
            raise ValueError(f"노션을 고치지 못했어요. {error}") from None
        vow = self.store.update_vow(vow["id"], **changes, at=_stamp(now))
        return self._tell_vow(vow, now)

    def _tell_vow(self, vow: dict, now: datetime) -> dict:
        today = now.date().isoformat()
        self._log_vow(vow, "answer", now)
        text = vows.letter_text(vow, today)
        question = self._vow_question(vow, vows.KEEP) if vow["change"] == "ask" else None
        latest = self.store.letters[-1] if self.store.letters else None
        if latest and latest.get("plan_id") == vow["id"]:
            self.store.update_letter(latest["id"], plan=text, question=question, noticed=vow["noticed"],
                                     decided=f"{vows.title_text(vow, today)}.")
        else:
            self._vow_letter(vow, "now", now, question=question)
        return {"text": text, "speech": vows.speech_text(vow)}

    def _undo_vow(self, vow_id: str, now: datetime) -> dict:
        return self._move_vow(self._vow(vow_id), {
            "status": "dropped", "change": "undo", "saw": "내 답: 되돌리기", "noticed": "지금은 때가 아닌가 봐.",
            "compared": [{"name": "그만두기", "picked": True, "why": "내가 되돌렸어"}]}, now)

    def vow_view(self, now: datetime) -> dict | None:
        """움직이는 다짐. 없으면 오늘 끝나거나 내려놓은 다짐."""
        today = now.date().isoformat()
        shown = [v for v in self.store.vows if v["change"] and v["slot"] and (v["status"] == "active" or v["at"][:10] == today)]
        if not shown:
            return None
        vow = max(shown, key=lambda v: (v["status"] == "active", v["at"], int(v["id"][1:])))
        day, at = planner.check_at(vow, self._times())
        return vows.view(vow, now, f"{joys.day_name(day, today)} {at}")

    def _latest(self, views: list) -> dict | None:
        """가장 최근에 펫이 한 일 하나만 보여 준다."""
        stamps = {x["id"]: x["at"] for x in self.store.plans + self.store.joys + self.store.vows}
        views = [v for v in views if v]
        return max(views, key=lambda v: stamps[v["id"]]) if views else None

    def act_view(self, now: datetime) -> dict | None:
        return self._latest([self.plan_view(now), self.vow_view(now), self.joy_view(now)])

    def made_view(self, now: datetime) -> dict | None:
        """방금 쓴 일기에서 나온 것."""
        return self._latest([self.vow_view(now), self.joy_view(now)])

    def joy_view(self, now: datetime) -> dict | None:
        """오늘 펫이 좋은 일로 한 것."""
        today = now.date().isoformat()
        made = [j for j in self.store.joys if j["at"][:10] == today]
        return joys.view(max(made, key=lambda j: (j["at"], int(j["id"][1:]))), now) if made else None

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
            # 틀린 일기에서 나온 일정도 함께 뺀다.
            gone = {r["id"] for r in records if r["id"] == record_id or (entry and r.get("entry") == entry)}
            for joy in self.store.joys:
                if joy["status"] == "active" and joy["record_id"] in gone:
                    self._undo_joy(joy["id"], datetime.now())
            for vow in self.store.vows:
                if vow["record_id"] in gone and vow["status"] == "active":
                    self._undo_vow(vow["id"], datetime.now())
                elif vow["record_id"] in gone and vow["status"] == "waiting":
                    self.store.update_vow(vow["id"], status="dropped", change="undo")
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
        found = []
        for trial in (pending_trial(self.store.answers), pet_trial(self.store.answers)):
            record = resolve_with_records(trial, new_records)
            if record is not None:
                outcome = "good" if record["emotion"] in GOOD_EMOTIONS else "bad"
                found.append(self._add_result(trial, outcome, record["id"], now))
        return found[0] if found else None

    def _waiting_text(self) -> str | None:
        answers = self.store.answers
        return waiting_of(pending_trial(answers) or pet_trial(answers))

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
        plan = self._active_plan()
        if plan and plan["trial_id"] == trial["id"] and outcome in ("good", "bad"):
            action, total = talk(trial["action"]), (row["good"] + row["bad"]) if row else 1
            why = f"{when(trial['emotion'])} {total}번 중 {row['good'] if row else 0}번 나아졌어"
            self.store.update_plan(
                plan["id"], status="done", change=outcome, at=_stamp(now), saw=f"{action} 결과", noticed=f"{why}.",
                compared=[{"name": "노트에 적기", "picked": True, "why": why}],
                history=plan["history"] + [{"change": outcome, "action": trial["action"], "at": _stamp(now)}])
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
                latest = self.store.letters[-1] if self.store.letters else None
                asked = ((latest or {}).get("question") or {}).get("action") == action
                self._answered_letter(action, None, None)
                saved = self.store.add_answer(answer_item)
                text = self._schedule_try(saved, latest if asked else None, now)
                return {**saved, "scheduled": text} if text else saved
            was_new, idea = self._next_idea(action)
            if was_new:  # 새 아이디어를 거절하면 그다음 새 아이디어를 낸다. 해 봤던 것으로 돌아가지 않는다.
                saved = self.store.add_answer({**answer_item, "next": idea["name"] if idea else None})
                self._answered_letter(action, idea and idea["name"], idea and idea["say"])
                return {**saved, "next": {"action": idea["name"], "say": idea["say"], "plan": pick_plan(
                    idea_box.as_pick(idea, 1), emotion)} if idea else None}
            # [다른 걸 할래]: 그 행동은 빼고 펫이 다음 후보를 스스로 고른다. 고른 것은 일지에 남긴다.
            done = [r for r in self.store.records if not r.get("planned")]
            last = max(done, key=lambda r: r.get("seq", 0)) if done else {}
            pick = choose(self.store.records, self.store.answers + [{**answer_item, "id": "skip"}], emotion,
                          situation=last.get("situation"), time_slot=last.get("time_slot"),
                          avoid=last.get("action"))
            saved = self.store.add_answer({**answer_item, "next": pick["action"] if pick else None})
            self._answered_letter(action, pick and pick["action"], None)
            return {**saved, "next": {"action": pick["action"], "plan": pick_plan(pick, emotion)} if pick else None}

    # ── 해 보기로 한 것을 일정에 넣기 ─────────────────────────────────
    def _try_minutes(self, action: str) -> int:
        """펫이 찾아 온 새로운 것이면 그때 정한 시간, 아니면 행동마다 정해 둔 시간."""
        for record in reversed(self.store.records):
            for idea in record.get("ideas") or []:
                if idea["name"] == action and isinstance(idea.get("minutes"), int):
                    return idea["minutes"]
        return planner.MINUTES.get(action, 30)

    def _schedule_try(self, trial: dict, letter: dict | None, now: datetime) -> str | None:
        """[해 볼게]라고 하면 묻지 않고 가장 가까운 빈 시간에 넣는다. 못 넣으면 넣었다고 하지 않는다."""
        if not self._can_write():
            return None
        today = now.date().isoformat()
        at = vows.find_time(self._try_minutes(trial["action"]), self._busy(today), now)
        if at is None or self.notion.status["schedule"] == "실패":
            return None
        name = talk(trial["action"])
        try:
            page_id = self.notion.add_entry(name, at["date"], at["start"], at["end"])
        except NotionError:
            return None
        item = self.store.add_try({
            "name": name, "action": trial["action"], "emotion": trial["emotion"], "trial_id": trial["id"],
            "slot": at, "page_id": page_id, "status": "active", "at": _stamp(now)})
        when_text = f"{joys.day_name(at['date'], today)} {planner.clock_word(at['start'])}"
        text = f"{when_text}에 {josa(name, '을', '를')} 넣어 뒀어. {planner.ready(trial['action'])}"
        decided = f"{when_text}에 {josa(name, '을', '를')} 넣었어."
        noticed = "해 보겠다고 했으니 잊기 전에 빈 시간을 찾았어."
        if letter:
            self.store.update_letter(letter["id"], plan=text, decided=decided, noticed=noticed, plan_id=item["id"])
        else:
            self.store.add_letter({
                "slot": "now", "kind": "try", "title": "방금 쓴 편지", "question": None, "saw": f"해 볼게, {name}",
                "noticed": noticed, "decided": decided, "plan": text, "plan_id": item["id"],
                "date": today, "at": _stamp(now), "read": False})
        self._decide({
            "trigger": "answer", "record_id": None, "choice": "해 보기 넣기", "candidates": [name], "decided_by": "agent",
            "reason": f"내 답: 해 볼게. {decided}", "evidence_ids": [], "at": _stamp(now), "saw": f"해 볼게, {name}",
            "noticed": noticed, "then": decided, "plan": text, "waiting": self._waiting_text()})
        return text

    def _undo_try(self, try_id: str, now: datetime) -> dict:
        """[되돌리기]: 일정에서만 뺀다. 해 보기로 한 실험은 그대로 기다린다."""
        item = next((t for t in self.store.tries if t["id"] == try_id), None)
        if item is None or item["status"] != "active":
            raise ValueError("plan_id: 되돌릴 일정이 없어요.")
        if self.notion is not None:
            try:
                if self.notion.read_entry(item["page_id"]) is not None:
                    self.notion.remove_entry(item["page_id"])
            except NotionError as error:
                raise ValueError(f"노션에서 빼지 못했어요. {error}") from None
        self.store.update_try(try_id, status="undone", at=_stamp(now))
        text = f"{josa(item['name'], '은', '는')} 일정에서 뺐어. 해 보기로 한 건 기억해 둘게."
        latest = self.store.letters[-1] if self.store.letters else None
        if latest and latest.get("plan_id") == try_id:
            self.store.update_letter(latest["id"], plan=text, decided=f"{josa(item['name'], '은', '는')} 일정에서 뺐어.")
        self._decide({
            "trigger": "answer", "record_id": None, "choice": "해 보기 빼기", "candidates": [item["name"]],
            "decided_by": "agent", "reason": "내 답: 되돌리기", "evidence_ids": [], "at": _stamp(now),
            "saw": "내 답: 되돌리기", "noticed": "내가 되돌렸어.", "then": text, "plan": text,
            "waiting": self._waiting_text()})
        return {"text": text, "speech": planner.REST}

    def _answered_letter(self, action: str, following: str | None, say: str | None) -> None:
        """답한 질문이 편지에 다시 나오지 않게 한다. 다음 것이 있으면 그것을 묻는다."""
        latest = self.store.letters[-1] if self.store.letters else None
        question = (latest or {}).get("question") or {}
        if question.get("kind") != "trial" or question.get("action") != action:
            return
        changes = {"question": {**question, "action": following} if following else None}
        if say:
            changes.update(plan=say, noticed=f"{following}, 한 번도 안 해 본 거야.")
        self.store.update_letter(latest["id"], **changes)

    def _waiting(self, trial_id: str) -> dict:
        answers = self.store.answers
        trial = next((t for t in (pending_trial(answers), pet_trial(answers)) if t and t["id"] == trial_id), None)
        if trial is None:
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
            for item in self.store.tries:  # 결과를 들었으면 넣어 둔 일정은 끝난 것이다.
                if item["trial_id"] == trial["id"] and item["status"] == "active":
                    self.store.update_try(item["id"], status="done", at=_stamp(now))
            row = resolved["row"]
            change = self._revise(trial, outcome, now)
            return {"change": change, "outcome": outcome, "conclusion": row["conclusion"] if row else None,
                    "good": row["good"] if row else 0, "bad": row["bad"] if row else 0,
                    "left": max(CONCLUDE_AT - row["good"] - row["bad"], 0) if row else CONCLUDE_AT,
                    "emotion": trial["emotion"], "action": trial["action"]}

    # ── 아침·저녁 체크인 ──────────────────────────────────────────
    def check_in(self, slot: str, now: datetime) -> dict:
        """펫이 스스로 기록을 살펴보고 편지 한 통을 남긴다. 일지에도 적는다."""
        with self._lock:
            today = now.date().isoformat()
            schedule = self.notion.upcoming(today, AHEAD_DAYS) if self.notion is not None else []
            own = self._planned_letter(slot, schedule, now) or self._due_vow(slot, now) or self._due_joy(slot, now)
            if own:
                return own
            # 펫이 이미 챙긴 일은 다시 묻지 않는다.
            handled = {p["event"]["id"] for p in self.store.plans}
            plan = plan_checkin(
                [r for r in self.store.records if not (r.get("planned") and r["id"] in handled)],
                self.store.answers,
                slot, today, [r for r in schedule if r["id"] not in handled],
            )
            self._decide({
                "trigger": slot, "record_id": None, "choice": plan["kind"], "candidates": [plan["kind"]],
                "decided_by": "agent", "reason": f"{plan['noticed']} {plan['decided']}",
                "evidence_ids": [], "at": _stamp(now),
                "saw": plan["saw"], "noticed": plan["noticed"], "then": plan["decided"],
                "plan": plan["plan"], "waiting": self._waiting_text(),
            })
            return self.store.add_letter({**plan, "date": today, "at": _stamp(now), "read": False})

    # ── 펫이 스스로 세우고 고치는 계획 ────────────────────────────────
    def _times(self) -> dict:
        return getattr(self, "checkin_times", None) or {"morning": "09:00", "evening": "21:00"}

    def _active_plan(self) -> dict | None:
        plans = self.store.plans
        return plans[-1] if plans and plans[-1]["status"] == "active" else None

    def plan_view(self, now: datetime) -> dict | None:
        return planner.plan_view(self.store.plans, now, self._times())

    def _log_plan(self, plan: dict, trigger: str, now: datetime) -> None:
        """펫의 일지에 남긴다: 본 것, 알아챈 것, 정한 것."""
        today = now.date().isoformat()
        picked = next((c for c in plan["compared"] if c["picked"]), None)
        self._decide({
            "trigger": trigger, "record_id": None, "choice": f"계획 {plan['change']}",
            "candidates": [c["name"] for c in plan["compared"]], "decided_by": "agent",
            "reason": "; ".join(f"{'고름' if c['picked'] else '버림'} {c['name']}: {c['why']}" for c in plan["compared"]),
            "evidence_ids": [], "at": _stamp(now), "saw": plan["saw"],
            "noticed": f"{picked['why']}." if picked else plan["noticed"],
            "then": f"{planner.title_text(plan, today)}.", "plan": planner.letter_text(plan, today),
            "waiting": self._waiting_text(),
        })

    def _plan_letter(self, entry: dict, slot: str, now: datetime, **more) -> dict:
        today = now.date().isoformat()
        return self.store.add_letter({
            "slot": slot, "kind": "plan", "title": f"{SLOT_NAME.get(slot, '방금 쓴')} 편지", "question": None,
            "saw": entry["saw"], "noticed": entry["noticed"], "decided": f"{planner.title_text(entry, today)}.",
            "plan": planner.letter_text(entry, today), "plan_id": entry["id"],
            "date": today, "at": _stamp(now), "read": False, **more,
        })

    def _start_trial(self, emotion: str, action: str, now: datetime) -> str:
        return self.store.add_answer({
            "kind": "trial", "emotion": emotion, "action": action, "answer": TRIAL_ANSWERS[0], "by": "pet",
            "after_seq": self.store.last_seq, "at": _stamp(now)})["id"]

    def _sync_plan(self, now: datetime) -> dict | None:
        """노션에서 내가 바꾼 것을 먼저 따른다. 내가 지웠으면 그 계획은 끝난다."""
        plan = self._active_plan()
        if plan is None or self.notion is None:
            return plan
        try:
            entry = self.notion.read_entry(plan["page_id"])
        except NotionError:
            return plan
        if entry is None:
            self._close_plan(plan, now)
            return self.store.update_plan(plan["id"], status="undone", change="gone", at=_stamp(now), compared=[
                {"name": "그만두기", "picked": True, "why": "내가 노션에서 뺐어"}])
        slot = {"date": entry["date"], "start": entry["start"], "end": entry["end"] or entry["start"]}
        if entry["date"] and entry["start"] and slot != plan["slot"]:
            plan = self.store.update_plan(plan["id"], slot=slot)
        return plan

    def _close_plan(self, plan: dict, now: datetime) -> None:
        trial = pet_trial(self.store.answers)
        if trial and trial["id"] == plan["trial_id"]:
            self._add_result(trial, "undone", None, now)

    def _planned_letter(self, slot: str, schedule: list[dict], now: datetime) -> dict | None:
        """펫의 계획과 관련된 편지. 계획과 상관없는 때면 None."""
        today = now.date().isoformat()
        before = self._active_plan()
        plan = self._sync_plan(now)
        if before and plan["status"] == "undone":
            self._log_plan(plan, slot, now)
            return self._plan_letter(plan, slot, now)
        if plan:
            # 저녁에는 오늘 저녁 체크인 전에 끝났을 것도 묻는다(영상에서 미리 눌러 볼 때도 같다).
            over = planner.is_over(plan, now) or (
                slot == "evening" and plan["slot"]["date"] == today and plan["slot"]["end"] <= self._times()["evening"])
            action = talk(plan["action"])
            if over:
                return self._ask_plan(plan, slot, now)
            if slot == "evening":
                return None  # 저녁에는 하루를 돌아본다.
            at = f"{planner.day_word(plan['slot']['date'], today)} {planner.clock_word(plan['slot']['start'])}"
            return self._plan_letter(plan, slot, now, plan=f"{at}에 {action}. {planner.ready(plan['action'])}")
        if slot != "morning" or self.notion is None or not self.notion.schedule_db:
            return None
        records, answers = self.store.records, self.store.answers
        handled = {p["event"]["id"] for p in self.store.plans}
        if _stale_action(answers):
            return None
        events = [r for r in records + schedule if r["id"] not in handled and r["date"] > today]
        made = None
        while made is None:  # 가까운 일부터 보고, 힘들었던 적이 없는 일은 지나친다.
            found = _upcoming(events, today)
            if found is None:
                return None
            events = [r for r in events if r["id"] != found["id"]]
            past = _past_feel(records, found["situation"])
            name = found.get("name") or EVENT.get(found["situation"], "할 일")
            event = {"id": found["id"], "name": name, "date": found["date"], "situation": found["situation"]}
            made = planner.start_plan(records, answers, event, past, schedule, now)
        at = made["slot"]
        try:
            page_id = self.notion.add_entry(talk(made["action"]), at["date"], at["start"], at["end"])
        except NotionError:
            return None  # 넣지 못했으면 넣었다고 하지 않는다. 묻는 편지로 돌아간다.
        feel, bad, _ = past
        plan = self.store.add_plan({
            **made, "event": event, "status": "active", "page_id": page_id, "at": _stamp(now),
            "trial_id": self._start_trial(made["emotion"], made["action"], now),
            "saw": f"{event['name']}까지 {planner.left_days(event, today)}일 남은 것과 지난 기록",
            "noticed": f"{EVENT.get(event['situation'], '할 일')} 앞두고 {FELT[feel]}던 날이 {bad}번 있었어.",
            "history": [{"change": "set", "action": made["action"], **at, "at": _stamp(now)}],
        })
        self._log_plan(plan, slot, now)
        return self._plan_letter(plan, slot, now)

    def _ask_plan(self, plan: dict, slot: str, now: datetime) -> dict:
        action, today = talk(plan["action"]), now.date().isoformat()
        at = f"{planner.day_word(plan['slot']['date'], today)} {planner.clock_word(plan['slot']['start'])}"
        text = f"{at} {action}, 해 봤어? 나 아직 노트 펴 놓고 있어."
        letter = self._plan_letter(
            plan, slot, now, plan=text, decided="어땠는지 물어보기로 했어.", noticed=f"{action} 결과가 아직 비어 있어.",
            question={"kind": "result", "trial_id": plan["trial_id"], "action": plan["action"],
                      "emotion": plan["emotion"], "options": list(RESULT_ANSWERS)})
        self._decide({
            "trigger": slot, "record_id": None, "choice": "계획 확인", "candidates": ["계획 확인"], "decided_by": "agent",
            "reason": letter["noticed"], "evidence_ids": [], "at": _stamp(now), "saw": "펫이 넣어 둔 일정",
            "noticed": letter["noticed"], "then": letter["decided"], "plan": text,
            "waiting": self._waiting_text(),
        })
        return letter

    def _revise(self, trial: dict, outcome: str, now: datetime) -> dict | None:
        """펫이 넣은 일정에 "못 했어"라고 답했을 때 스스로 고친다. 고친 뒤의 말을 돌려준다."""
        plan = self.store.plans[-1] if self.store.plans else None
        if plan is None or plan["trial_id"] != trial["id"]:
            return None
        if outcome != "none":
            self._log_plan(plan, "answer", now)
            return self._tell_change(plan, trial["id"], now)
        if plan["status"] != "active":
            return None
        today = now.date().isoformat()
        if self.notion is None:
            self.store.update_plan(plan["id"], status="done", at=_stamp(now))
            return None
        plan = self._sync_plan(now)
        if plan["status"] == "active":
            schedule = self.notion.upcoming(today, AHEAD_DAYS)
            made = planner.next_plan(plan, self.store.records, self.store.answers, schedule, now)
            at = made["slot"]
            try:
                if made["change"] == "stop":
                    self.notion.remove_entry(plan["page_id"])
                else:
                    self.notion.move_entry(plan["page_id"], at["date"], at["start"], at["end"],
                                           talk(made["action"]) if made["change"] == "swap" else None)
            except NotionError:
                # 노션을 고치지 못했으면 옮겼다고 하지 않는다.
                self.store.update_plan(plan["id"], status="done", at=_stamp(now))
                text = f"노션에 안 닿아서 {josa(talk(plan['action']), '은', '는')} 그 자리에 있어. {planner.REST}"
                return {"text": text, "speech": planner.REST}
            plan = self.store.update_plan(
                plan["id"], **made, before=plan["action"], at=_stamp(now),
                status="ended" if made["change"] == "stop" else "active",
                saw=f"내 답: 못 했어. {plan['event']['name']}까지 {planner.left_days(plan['event'], today)}일",
                noticed=f"{talk(plan['action'])} 못 한 게 {made['misses'] or planner.SWAP_AT}번이야.",
                history=plan["history"] + [{"change": made["change"], "action": made["action"], **at, "at": _stamp(now)}])
            if plan["status"] == "active":
                plan = self.store.update_plan(
                    plan["id"], trial_id=self._start_trial(plan["emotion"], plan["action"], now))
        self._log_plan(plan, "answer", now)
        return self._tell_change(plan, trial["id"], now)

    def _tell_change(self, plan: dict, trial_id: str, now: datetime) -> dict:
        """물어본 편지가 있으면 그 편지를 고쳐 쓰고, 없으면 새로 쓴다."""
        today = now.date().isoformat()
        text = planner.letter_text(plan, today)
        latest = self.store.letters[-1] if self.store.letters else None
        mine = latest and (latest.get("plan_id") == plan["id"]
                           or (latest.get("question") or {}).get("trial_id") == trial_id)
        if mine:
            self.store.update_letter(latest["id"], plan=text, question=None, noticed=plan["noticed"],
                                     decided=f"{planner.title_text(plan, today)}.", plan_id=plan["id"], kind="plan")
        else:
            self._plan_letter(plan, "now", now)
        return {"text": text, "speech": planner.speech_text(plan)}

    def undo_plan(self, plan_id: str, now: datetime) -> dict:
        """[되돌리기]: 펫이 넣은 일정을 뺀다. 같은 일에는 다시 넣지 않는다."""
        with self._lock:
            if isinstance(plan_id, str) and plan_id.startswith("j"):
                return self._undo_joy(plan_id, now)
            if isinstance(plan_id, str) and plan_id.startswith("v"):
                return self._undo_vow(plan_id, now)
            if isinstance(plan_id, str) and plan_id.startswith("t"):
                return self._undo_try(plan_id, now)
            plan = self._active_plan()
            if plan is None or plan["id"] != plan_id:
                raise ValueError("plan_id: 되돌릴 일정이 없어요.")
            if self.notion is not None:
                try:
                    if self.notion.read_entry(plan["page_id"]) is not None:
                        self.notion.remove_entry(plan["page_id"])
                except NotionError as error:
                    raise ValueError(f"노션에서 빼지 못했어요. {error}") from None
            self._close_plan(plan, now)
            plan = self.store.update_plan(
                plan_id, status="undone", change="undo", at=_stamp(now), saw="내 답: 되돌리기",
                noticed=f"{josa(talk(plan['action']), '은', '는')} 이번엔 안 맞았나 봐.",
                compared=[{"name": "그만두기", "picked": True, "why": "내가 되돌렸어"}],
                history=plan["history"] + [{"change": "undo", "action": plan["action"], "at": _stamp(now)}])
            self._log_plan(plan, "answer", now)
            return self._tell_change(plan, plan["trial_id"], now)

    def run_due_checkins(self, now: datetime, times: dict) -> dict | None:
        """서버 타이머가 부른다. 지금 받아야 할 체크인이 있으면 한 번만 한다."""
        today = now.date().isoformat()
        done = {item["slot"] for item in self.store.letters if item.get("date") == today}
        slot = due_slot(now.strftime("%H:%M"), times, done)
        return self.check_in(slot, now) if slot else None

    def letterbox(self, now: datetime | None = None) -> dict:
        """최근 편지 10통(최근 것부터)과 안 읽은 수."""
        letters = list(reversed(self.store.letters))
        now = now or datetime.now()
        active = {p["id"] for p in self.store.plans + self.store.joys + self.store.vows + self.store.tries
                  if p["status"] == "active"}
        for item in letters[:1]:  # 되돌리기는 가장 최근 편지에만 둔다.
            item["undoable"] = item.get("plan_id") in active and not item.get("question")
        return {"letters": letters[:10], "unread": sum(not item.get("read") for item in letters),
                "times": self._times(), "act": self.act_view(now), "joy": self.made_view(now), "seeking": self._seeking > 0}

    def read_letters(self) -> dict:
        self.store.mark_letters_read()
        return self.letterbox()

    def agent_journal(self) -> dict:
        """기록 화면의 펫의 일지(최근 것부터)."""
        return {"entries": journal_view(self.store.answers, self.store.decisions)}

    def experiment_notebook(self) -> dict:
        """기록 화면의 실험 노트."""
        return {**notebook_view(self.store.records, self.store.answers), "liked": joys.liked(self.store.joys), "vows": [
            {"name": v["name"], "step": v["step"], "total": len(v["steps"]), "status": v["status"],
             "now": vows.current(v)["name"] if v["status"] == "active" else None} for v in self.store.vows]}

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
            "waiting": self._waiting_text(),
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
        return [{**r, "planning": True} if self._is_planning(r) else r for r in self.store.records]

    def _is_planning(self, record: dict) -> bool:
        """기분 대신 계획을 세운 일기인가. 저장할 때와 같은 조건으로 본다."""
        diary = record.get("diary") or ""
        return self._can_write() and vows.put_off(diary) and not idea_box.heavy(diary)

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
