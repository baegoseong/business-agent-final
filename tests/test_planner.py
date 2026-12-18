"""앞둔 일을 위해 펫이 스스로 일정을 넣고, 확인하고, 고친다. 진짜 노션에는 보내지 않는다."""

import json
import os
import re
import tempfile
import unittest
import urllib.error
from datetime import datetime

from pet import planner
from pet.notion import PET_MARK, Notion
from pet.service import PetService
from pet.store import Store
from tests.helpers import rec

SCHEDULE, JOURNAL = "a" * 32, "b" * 32
MORNING = datetime(2026, 12, 18, 9, 0)
NIGHT = datetime(2026, 12, 18, 21, 0)
SCHEMA = {"이름": {"type": "title"}, "날짜": {"type": "date"}, "종류": {"type": "select"}}


class FakeBoard:
    """일정 DB가 있는 가짜 노션. 넣기, 옮기기, 빼기를 실제로 따라 한다."""

    def __init__(self):
        self.pages, self.fail, self.calls = {}, None, []

    def put(self, name, start, kind=None, end=None):
        page_id = f"page{len(self.pages) + 1}"
        self.pages[page_id] = {"id": page_id, "archived": False, "properties": {
            "이름": {"type": "title", "title": [{"plain_text": name}]},
            "날짜": {"type": "date", "date": {"start": start, "end": end}},
            "종류": {"type": "select", "select": {"name": kind} if kind else None}}}
        return page_id

    def __call__(self, method, url, headers, body, timeout):
        body = json.loads(body) if body else {}
        self.calls.append((method, url, body))
        if self.fail and method in self.fail:
            raise urllib.error.HTTPError(url, 403, "no", None, None)
        if url.endswith(f"databases/{SCHEDULE}/query"):
            return json.dumps({"results": [p for p in self.pages.values() if not p["archived"]]}).encode()
        if "/databases/" in url:
            return json.dumps({"properties": SCHEMA if SCHEDULE in url else {}}).encode()
        if method == "POST":
            if body["parent"]["database_id"] == JOURNAL:
                return b"{}"
            props = body["properties"]
            when = props["날짜"]["date"]
            return json.dumps({"id": self.put(props["이름"]["title"][0]["text"]["content"], when["start"],
                                              end=when["end"])}).encode()
        page = self.pages[url.rsplit("/", 1)[1]]
        if method == "PATCH":
            page["archived"] = body.get("archived", page["archived"])
            props = body.get("properties", {})
            if "날짜" in props:
                page["properties"]["날짜"]["date"] = props["날짜"]["date"]
            if "이름" in props:
                page["properties"]["이름"]["title"] = [{"plain_text": props["이름"]["title"][0]["text"]["content"]}]
        return json.dumps(page).encode()

    def mine(self):
        """펫이 넣어 지금 보이는 일정: (이름, 시작)"""
        found = []
        for page in self.pages.values():
            name = page["properties"]["이름"]["title"][0]["plain_text"]
            if name.endswith(PET_MARK) and not page["archived"]:
                found.append((name.replace(PET_MARK, "").strip(), page["properties"]["날짜"]["date"]["start"][:16]))
        return found


class PlannerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.board = FakeBoard()
        self.exam = self.board.put("기말고사", "2026-12-20", "시험")

    def pet(self, emotion="불안", tried=("산책·운동", ["good", "good", "bad"])):
        """시험 전에 세 번 힘들었고, 한 가지 행동을 해 본 나의 펫."""
        store = Store(None)
        for n in (2, 4, 6):
            store.add_record({k: v for k, v in rec("발표·시험", "공부", emotion, date=f"2026-11-0{n}").items()
                              if k not in ("id", "seq")})
        action, outcomes = tried
        for outcome in outcomes:
            trial = store.add_answer({"kind": "trial", "emotion": emotion, "action": action, "answer": "해 볼게",
                                      "after_seq": 3, "at": "2026-11-10T09:00:00"})
            store.add_answer({"kind": "result", "trial_id": trial["id"], "outcome": outcome, "record_id": None,
                              "after_seq": 3, "at": "2026-11-10T21:00:00"})
        service = PetService(store)
        service.notion = Notion("secret", SCHEDULE, JOURNAL, transport=self.board, background=False)
        return service

    def answer(self, service, answer, now):
        return service.answer_result(service._active_plan()["trial_id"], answer, now)

    # ── 알아채고 넣기 ──
    def test_puts_it_in_the_schedule_without_asking(self):
        service = self.pet()
        letter = service.check_in("morning", MORNING)
        self.assertEqual(self.board.mine(), [("산책", "2026-12-18T19:00")])
        self.assertIsNone(letter["question"])
        self.assertEqual(letter["plan"], "기말고사까지 2일. 오늘 저녁 7시에 산책 넣고, 나 운동화 꺼내 놨어.")
        view = service.plan_view(MORNING)
        self.assertEqual(view["title"], "오늘 저녁에 산책을 넣었어")
        self.assertEqual(view["line"], "오늘 21:00에 했는지 확인할게.")
        self.assertEqual(view["compared"][0], {"name": "산책", "picked": True, "why": "불안할 때 3번 중 2번 나아졌어"})

    def test_different_past_makes_a_different_choice(self):
        self.pet().check_in("morning", MORNING)
        first = self.board.mine()
        self.setUp()
        self.pet("피곤", ("눕기·자기", ["good"] * 3)).check_in("morning", MORNING)
        self.assertEqual([name for name, _ in first], ["산책"])
        self.assertEqual([name for name, _ in self.board.mine()], ["눕기"])

    def test_my_long_sentence_never_becomes_a_schedule_name(self):
        mine = "이번에는 노래방에 가서 크게 노래를 불러야겠어"
        self.pet(tried=(mine, ["good", "good"])).check_in("morning", MORNING)
        self.assertEqual(len(self.board.mine()), 1)
        self.assertNotIn("노래방", json.dumps([c[2] for c in self.board.calls], ensure_ascii=False))

    def test_looks_past_an_easy_event(self):
        self.board.put("울산 여행", "2026-12-19", "휴식")
        service = self.pet()
        service.check_in("morning", MORNING)
        self.assertEqual(service.store.plans[-1]["event"]["name"], "기말고사")

    def test_avoids_a_busy_time(self):
        self.board.put("저녁 약속", "2026-12-18T18:30:00.000+09:00", end="2026-12-18T20:00:00.000+09:00")
        self.pet().check_in("morning", MORNING)
        self.assertEqual(self.board.mine(), [("산책", "2026-12-18T20:00")])

    def test_does_not_act_without_a_hard_past(self):
        service = self.pet("기쁨", ("먹기", []))
        service.check_in("morning", MORNING)
        self.assertEqual(self.board.mine(), [])

    def test_asks_instead_when_it_cannot_write(self):
        self.board.fail = ("POST",)
        service = self.pet()
        service.notion._cache = None
        real = service.notion.upcoming
        self.board.fail = None
        items = real("2026-12-18", 3)
        service.notion.upcoming = lambda *a: items
        self.board.fail = ("POST", "PATCH")
        letter = service.check_in("morning", MORNING)
        self.assertEqual(letter["question"]["kind"], "trial")
        self.assertEqual(service.store.plans, [])
        self.assertIsNone(service.plan_view(MORNING))

    def test_acts_once_per_event(self):
        service = self.pet()
        service.check_in("morning", MORNING)
        service.check_in("morning", datetime(2026, 12, 18, 10, 0))
        self.assertEqual(len(self.board.mine()), 1)

    # ── 확인하고 고치기 ──
    def test_missed_once_moves_and_twice_swaps(self):
        service = self.pet()
        self.board.pages[self.exam]["properties"]["날짜"]["date"]["start"] = "2026-12-21"
        service.check_in("morning", MORNING)
        self.assertEqual(service.check_in("evening", NIGHT)["question"]["kind"], "result")
        changed = self.answer(service, "못 했어", NIGHT)["change"]
        self.assertEqual(changed["text"], "산책은 내일 저녁 7시로 옮겼어. 나도 이불 밖에 못 나갔어.")
        self.assertEqual(self.board.mine(), [("산책", "2026-12-19T19:00")])
        self.assertEqual(service.plan_view(NIGHT)["title"], "산책을 내일 저녁으로 옮겼어")
        self.assertIsNone(service.store.letters[-1]["question"])

        later = datetime(2026, 12, 19, 21, 0)
        service.check_in("evening", later)
        self.answer(service, "못 했어", later)
        self.assertEqual(len(self.board.mine()), 1)
        name, start = self.board.mine()[0]
        self.assertNotEqual(name, "산책")
        self.assertTrue(start.startswith("2026-12-20"))
        self.assertEqual([h["change"] for h in service.store.plans[-1]["history"]], ["set", "move", "swap"])

    def test_my_experiment_waits_separately(self):
        service = self.pet()
        service.check_in("morning", MORNING)
        mine = service.answer_trial("짜증", "찜질방 가기", "해 볼게", MORNING)  # 펫의 일정이 있어도 고를 수 있다.
        self.assertNotEqual(mine["id"], service._active_plan()["trial_id"])
        self.answer(service, "나아졌어", NIGHT)
        service.answer_result(mine["id"], "나아졌어", NIGHT)

    def test_asks_only_in_the_letter(self):
        service = self.pet()
        service.check_in("morning", MORNING)
        for now in (MORNING, NIGHT):
            self.assertNotEqual(service.open_app(now)["reaction"]["choice"], "확인하기")

    def test_stops_when_no_time_is_left(self):
        self.board.pages[self.exam]["properties"]["날짜"]["date"]["start"] = "2026-12-19"
        service = self.pet()
        service.check_in("morning", MORNING)
        self.answer(service, "못 했어", NIGHT)
        self.assertEqual(self.board.mine(), [])
        self.assertEqual(service.plan_view(NIGHT)["title"], "산책을 뺐어")

    def test_result_goes_to_the_notebook(self):
        service = self.pet()
        service.check_in("morning", MORNING)
        result = self.answer(service, "나아졌어", NIGHT)
        self.assertEqual((result["good"], result["bad"]), (3, 1))
        self.assertEqual(result["change"]["text"], "산책을 하고 조금 나아졌어. 나도 어깨가 가벼워.")
        self.assertEqual(service.store.letters[-1]["noticed"], "불안할 때 4번 중 3번 나아졌어.")
        self.assertEqual(service.plan_view(NIGHT)["title"], "산책을 하고 조금 나아졌어")
        self.assertIsNone(service.plan_view(datetime(2026, 12, 19, 9, 0)))  # 다음 날은 보통 화면

    def test_does_not_claim_a_move_that_failed(self):
        service = self.pet()
        service.check_in("morning", MORNING)
        self.board.fail = ("PATCH",)
        changed = self.answer(service, "못 했어", NIGHT)["change"]
        self.assertIn("그 자리에 있어", changed["text"])
        self.assertEqual(self.board.mine(), [("산책", "2026-12-18T19:00")])

    # ── 내가 이긴다 ──
    def test_undo_removes_only_the_pets_entry(self):
        service = self.pet()
        service.check_in("morning", MORNING)
        before = service.experiment_notebook()["emotions"]
        service.undo_plan(service.store.plans[-1]["id"], MORNING)
        self.assertEqual(self.board.mine(), [])
        self.assertFalse(self.board.pages[self.exam]["archived"])
        self.assertEqual(service.experiment_notebook()["emotions"], before)  # 결과로 세지 않는다.
        service.check_in("morning", datetime(2026, 12, 19, 9, 0))
        self.assertEqual(self.board.mine(), [])  # 같은 일에 다시 넣지 않는다.

    def test_follows_what_i_changed_in_notion(self):
        service = self.pet()
        service.check_in("morning", MORNING)
        page = self.board.pages[service.store.plans[-1]["page_id"]]
        page["archived"] = True
        letter = service.check_in("evening", NIGHT)
        self.assertEqual(service.store.plans[-1]["status"], "undone")
        self.assertIn("노션에서 산책이 빠졌더라", letter["plan"])

    def test_never_changes_my_own_entries(self):
        service = self.pet()
        service.check_in("morning", MORNING)
        self.answer(service, "못 했어", NIGHT)
        service.undo_plan(service.store.plans[-1]["id"], NIGHT)
        mine = service.store.plans[-1]["page_id"]
        touched = {url.rsplit("/", 1)[1] for method, url, _ in self.board.calls if method == "PATCH"}
        self.assertEqual(touched, {mine})

    def test_diary_text_is_never_sent(self):
        service = self.pet()
        service.check_in("morning", MORNING)
        self.answer(service, "못 했어", NIGHT)
        sent = json.dumps([c[2] for c in self.board.calls], ensure_ascii=False)
        for record in service.store.records:
            self.assertNotIn(record["diary"], sent)


class PlannerVoiceTest(unittest.TestCase):
    """펫의 편지와 말풍선: 두 문장까지, 조언과 느낌표 없이."""

    def lines(self):
        from pet.constants import ACTIONS
        base = {"event": {"name": "기말고사", "date": "2026-12-20"}, "before": "공부",
                "slot": {"date": "2026-12-19", "start": "19:30", "end": "20:00"}}
        for action in ACTIONS:
            for change in ("set", "move", "swap", "stop", "undo", "gone", "good", "bad"):
                plan = {**base, "action": action, "change": change}
                yield planner.letter_text(plan, "2026-12-18")
                yield planner.title_text(plan, "2026-12-18")
                yield planner.speech_text(plan)

    def test_voice(self):
        from tests.test_voice import ADVICE
        for line in self.lines():
            self.assertNotIn("!", line)
            for word in ADVICE:
                self.assertNotIn(word, line, line)
            self.assertLessEqual(len([s for s in re.split(r"[.?…]+", line) if s.strip()]), 2, line)

    def test_particles(self):
        self.assertEqual(planner.toward("내일"), "내일로")
        self.assertEqual(planner.toward("저녁 7시"), "저녁 7시로")
        self.assertEqual(planner.toward("저녁 7시 30분"), "저녁 7시 30분으로")
        self.assertEqual(planner.toward("내일 저녁"), "내일 저녁으로")


if __name__ == "__main__":
    unittest.main()
