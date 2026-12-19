"""다짐을 미루지 않게: 첫걸음을 작게 잘라 넣고, 못 하면 더 작게 줄인다."""

import re
import unittest
from datetime import datetime

from pet import vow
from tests.test_ideas_joy import NOW, SAUNA, Base
from tests.test_voice import ADVICE

JIU = {"name": "주짓수 배우기", "say": "나 벌써 띠 묶는 중.", "due": None, "steps": [
    {"name": "가까운 체육관 찾기", "minutes": 10, "small": "지도에 주짓수 검색"},
    {"name": "체험 수업 예약하기", "minutes": 5, "small": "체육관 번호 저장"},
    {"name": "체험 수업 가기", "minutes": 60, "small": "운동복 가방에 넣기"}]}
DRUM = {"name": "드럼 배우기", "say": "나 젓가락으로 치는 중.", "due": None, "steps": [
    {"name": "연습실 두 곳 찾기", "minutes": 15, "small": "드럼 학원 검색"}]}
DIARY = "이번 학기에 주짓수랑 드럼을 꼭 배우겠다고 다짐했는데 둘 다 못 했다"


def night(day):
    return datetime(2026, 12, day, 21, 0)


class VowTest(Base):
    def made(self, wishes=(JIU, DRUM), emotion="우울", ideas=()):
        service = self.pet(emotion, {"ideas": list(ideas), "wishes": list(wishes)})
        self.write(service, DIARY)
        return service

    def answer(self, service, answer, now):
        letter = service.check_in("evening", now)
        self.assertEqual(letter["question"]["kind"], "vow")
        return service.answer_vow(letter["question"]["vow_id"], answer, now)

    def test_puts_only_the_first_small_step(self):
        service = self.made()
        self.assertEqual(self.board.mine(), [("가까운 체육관 찾기", "2026-12-18T19:00")])
        self.assertEqual([(v["name"], v["status"]) for v in service.store.vows],
                         [("주짓수 배우기", "active"), ("드럼 배우기", "waiting")])
        view = service.vow_view(NOW)
        self.assertEqual(view["title"], "오늘 저녁에 가까운 체육관 찾기를 넣었어")
        self.assertEqual(view["compared"][1], {"name": "드럼 배우기", "picked": False, "why": "첫걸음이 15분이야. 한 번에 하나만 해"})

    def test_a_deadline_comes_first(self):
        service = self.made([JIU, {**DRUM, "name": "장학금 서류 내기", "due": "2026-12-21"}])
        self.assertEqual(service.vow_view(NOW)["when"], "장학금 서류 내기 1/1, 펫이 한 일")

    def test_done_brings_the_next_step_until_the_end(self):
        service = self.made()
        self.answer(service, "했어", night(18))
        self.assertEqual(self.board.mine()[-1], ("체험 수업 예약하기", "2026-12-19T19:00"))
        self.answer(service, "했어", night(19))
        changed = self.answer(service, "했어", night(20))
        self.assertEqual(changed["text"], "주짓수 배우기, 드디어 시작했어. 나 방방 뛰는 중.")
        self.assertEqual(len(self.board.mine()), 3)  # 한 일은 노션에 남는다.
        service.check_in("morning", datetime(2026, 12, 21, 9, 0))  # 기다리던 드럼 차례
        self.assertEqual(self.board.mine()[-1][0], "연습실 두 곳 찾기")

    def test_missed_gets_smaller_then_moves_then_asks(self):
        service = self.made()
        self.answer(service, "못 했어", night(18))
        self.assertEqual(self.board.mine()[0][0], "지도에 주짓수 검색")
        first = self.board.mine()[0][1]
        self.answer(service, "못 했어", night(19))
        self.assertEqual(service.store.vows[0]["change"], "move")
        self.assertNotEqual(self.board.mine()[0][1][11:], first[11:])  # 다른 시간대로
        changed = self.answer(service, "못 했어", night(20))
        self.assertIn("아직 하고 싶어?", changed["text"])
        self.assertEqual(service.store.letters[-1]["question"]["options"], ["아직 하고 싶어", "내려놓을래"])

    def ask(self):
        service = self.made()
        for day in (18, 19, 20):
            self.answer(service, "못 했어", night(day))
        return service

    def test_still_want_it(self):
        service = self.ask()
        service.answer_vow("v1", "아직 하고 싶어", night(20))
        self.assertEqual(self.board.mine()[0][0], "지도에 주짓수 검색")
        self.assertEqual(service.store.vows[0]["misses"], 0)

    def test_let_go_and_the_other_one_starts(self):
        service = self.ask()
        service.answer_vow("v1", "내려놓을래", night(20))
        self.assertEqual(self.board.mine(), [])
        service.check_in("morning", datetime(2026, 12, 21, 9, 0))
        self.assertEqual([v["status"] for v in service.store.vows], ["dropped", "active"])

    def test_wrong_answer_for_the_question(self):
        service = self.made()
        with self.assertRaises(ValueError):
            service.answer_vow("v1", "내려놓을래", NOW)

    def test_undo_takes_it_out(self):
        service = self.made()
        service.undo_plan("v1", NOW)
        self.assertEqual(self.board.mine(), [])
        self.assertEqual(service.store.vows[0]["status"], "dropped")

    def test_removed_in_notion(self):
        service = self.made()
        self.board.pages[service.store.vows[0]["page_id"]]["archived"] = True
        self.assertIn("빼기로 했어", service.check_in("evening", night(18))["plan"])

    def test_nothing_changes_when_notion_fails(self):
        service = self.made()
        letter = service.check_in("evening", night(18))
        self.board.fail = ("PATCH", "POST")
        with self.assertRaises(ValueError):
            service.answer_vow("v1", "못 했어", night(18))
        self.assertEqual(service.store.vows[0]["misses"], 0)
        self.assertIsNotNone(letter["question"])

    def test_stops_when_the_deadline_leaves_no_time(self):
        service = self.made([{**JIU, "due": "2026-12-19"}])
        self.answer(service, "못 했어", night(18))
        self.answer(service, "못 했어", night(19))
        self.assertEqual(service.store.vows[0]["status"], "dropped")

    def test_one_letter_for_one_diary(self):
        service = self.made(ideas=[SAUNA])
        self.assertEqual([l["kind"] for l in service.store.letters], ["vow"])

    def test_same_vow_is_kept_once(self):
        service = self.made()
        self.write(service, DIARY)
        self.assertEqual(len(service.store.vows), 2)

    def test_asks_the_ai_only_when_there_is_a_reason(self):
        service = self.pet(None, {"wishes": [JIU]}, action="먹기")
        self.write(service, "점심에 김밥을 먹었다")
        self.assertEqual(self.ai.asked, [])
        self.write(service, DIARY)
        self.assertEqual(len(self.ai.asked), 1)
        self.assertEqual(len(service.store.vows), 1)


class PlanningDiaryTest(Base):
    def decision(self, diary, emotion=None, wishes=(JIU,)):
        service = self.pet(emotion, {"ideas": [], "wishes": list(wishes)})
        return service, *self.write(service, diary)

    def test_plans_instead_of_asking_the_feeling(self):
        for emotion in (None, "우울", "기쁨"):
            _, result, letter = self.decision(DIARY, emotion)
            self.assertEqual(result["reaction"]["choice"], "계획하기")
            self.assertIsNone(result["reaction"]["question"])
            self.assertIn("작게 자르는 중", result["decision"]["plan"])
            self.assertIn("첫걸음만 잘라 왔어", letter["plan"])

    def test_an_ordinary_diary_still_asks(self):
        _, result, _ = self.decision("오늘은 과제를 해야 해서 도서관에 갔다")
        self.assertEqual(result["reaction"]["choice"], "되묻기")

    def test_always_writes_the_promised_letter(self):
        _, _, letter = self.decision(DIARY, wishes=())
        self.assertIn("자를 걸 못 찾고 돌아왔어", letter["plan"])
        service, _, _ = self.decision(DIARY)
        _, letter = self.write(service, DIARY)
        self.assertIn("벌써 잘라 뒀어", letter["plan"])
        self.ai.thought = {"wishes": [DRUM]}
        _, letter = self.write(service, DIARY)
        self.assertEqual(letter["plan"], "드럼 배우기는 잘라서 줄 세워 뒀어. 지금은 주짓수 배우기 차례야.")

    def test_past_records_remember_it_was_planning(self):
        """화면을 새로고침해도 계획하는 일기에는 기분 칸이 나오지 않게 한다."""
        service, _, _ = self.decision(DIARY)
        self.write(service, "오늘은 과제를 해야 해서 도서관에 갔다")
        self.assertEqual([r.get("planning", False) for r in service.history()], [True, False])
        self.assertFalse(any("planning" in r for r in service.store.records))  # 저장한 기록은 그대로다.

    def test_what_counts_as_put_off(self):
        for text in ("운동하기로 했는데 또 못 했다", "방 정리를 계속 미뤘다", "올해는 꼭 책을 읽고 싶었다", "드럼을 배우고 싶다"):
            self.assertTrue(vow.put_off(text), text)
        for text in ("친구랑 밥을 먹었다", "알바가 힘들었다", "시험을 못 봤다", "꼭 안아 줬다"):
            self.assertFalse(vow.put_off(text), text)


class CleanTest(unittest.TestCase):
    def test_drops_what_cannot_be_used(self):
        raw = {"wishes": [{"name": "굶기", "steps": JIU["steps"]}, {"name": "주짓수 배우기", "steps": []}, "드럼", None,
                          {**DRUM, "due": "내일"}, JIU, {**JIU, "name": "기타 배우기"}]}
        found = vow.sanitize_wishes(raw, "2026-12-18")
        self.assertEqual([(w["name"], w["due"]) for w in found], [("드럼 배우기", None), ("주짓수 배우기", None)])
        for bad in (None, [], {"wishes": "주짓수"}, {"wishes": [{"name": 3}]}):
            self.assertEqual(vow.sanitize_wishes(bad, "2026-12-18"), [])

    def test_voice(self):
        base = {**JIU, "step": 0, "small": False, "slot": {"date": "2026-12-19", "start": "19:00", "end": "19:10"}}
        for change in ("set", "next", "small", "move", "ask", "done", "drop", "undo", "gone"):
            entry = {**base, "change": change}
            for line in (vow.letter_text(entry, "2026-12-18"), vow.title_text(entry, "2026-12-18"), vow.speech_text(entry)):
                self.assertNotIn("!", line)
                for word in ADVICE:
                    self.assertNotIn(word, line, line)
                self.assertLessEqual(len([s for s in re.split(r"[.?…]+", line) if s.strip()]), 2, line)


if __name__ == "__main__":
    unittest.main()
