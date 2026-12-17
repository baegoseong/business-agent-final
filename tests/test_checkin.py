"""요구 44: 아침·저녁 체크인. 내가 말을 걸지 않아도 펫이 정해진 때에 기록을 살펴보고 할 일을 스스로 정한다."""

import json
import os
import tempfile
import unittest
from datetime import datetime

from pet.checkin import due_slot, plan_checkin
from pet.service import PetService
from pet.store import Store
from tests.helpers import rec

TODAY = "2026-12-17"
TIMES = {"morning": "09:00", "evening": "21:00"}


def trial(n, action="산책·운동", emotion="불안", answer="해 볼게"):
    return {"id": f"t{n}", "kind": "trial", "emotion": emotion, "action": action, "answer": answer, "after_seq": 0}


def result(n, trial_id, outcome):
    return {"id": f"x{n}", "kind": "result", "trial_id": trial_id, "outcome": outcome}


class MorningTest(unittest.TestCase):
    def test_plans_ahead_of_an_event_from_past_feelings(self):
        """시험 3일 전: 지난번엔 시험 때마다 지쳤으니 미리 해 볼 것을 넣는다."""
        records = [rec("발표·시험", "공부", "피곤", date=f"2026-11-0{n}") for n in (1, 3, 5)]
        records.append(rec("발표·시험", date="2026-12-20", planned=True))
        letter = plan_checkin(records, [], "morning", TODAY)
        self.assertEqual(letter["kind"], "ahead")
        self.assertTrue(letter["plan"].startswith("12월 20일 시험까지 3일 남았어. 지난번엔 시험 전에 3번 중 3번 피곤했지."))
        self.assertIn("미리", letter["plan"])
        self.assertEqual(letter["question"]["kind"], "trial")
        self.assertEqual(letter["question"]["emotion"], "피곤")

    def test_redesigns_after_could_not_twice(self):
        """같은 실험을 두 번 연속 못 했으면 다른 것으로 다시 짠다."""
        answers = [trial(1), result(1, "t1", "none"), trial(2), result(2, "t2", "none")]
        letter = plan_checkin([rec("과제", emotion="불안", date="2026-12-10")], answers, "morning", TODAY)
        self.assertEqual(letter["kind"], "redesign")
        self.assertTrue(letter["plan"].startswith("산책은 요즘 하기 어려웠나 봐."))
        self.assertNotEqual(letter["question"]["action"], "산책·운동")

    def test_reminds_a_waiting_trial(self):
        letter = plan_checkin([], [trial(1)], "morning", TODAY)
        self.assertEqual(letter["kind"], "remind")
        self.assertEqual(letter["plan"], "오늘은 산책을 꼭 해 볼래. 저녁에 어땠는지 적어 둘게.")
        self.assertIsNone(letter["question"])

    def test_restarts_after_a_hard_yesterday(self):
        records = [rec("일·알바", None, "짜증", date="2026-12-16")]
        letter = plan_checkin(records, [], "morning", TODAY)
        self.assertEqual(letter["kind"], "restart")
        self.assertTrue(letter["plan"].startswith("최근엔 짜증 났지. 이번엔"))
        self.assertEqual(letter["question"]["kind"], "trial")

    def test_quiet_when_nothing_to_do(self):
        self.assertEqual(plan_checkin([], [], "morning", TODAY)["kind"], "quiet")


class EveningTest(unittest.TestCase):
    def test_asks_a_waiting_trial(self):
        letter = plan_checkin([], [trial(1)], "evening", TODAY)
        self.assertEqual(letter["kind"], "result")
        self.assertEqual(letter["question"]["trial_id"], "t1")
        self.assertEqual(letter["question"]["options"], ["나아졌어", "그대로였어", "못 했어"])

    def test_no_diary_today(self):
        letter = plan_checkin([rec("과제", emotion="기쁨", date="2026-12-16")], [], "evening", TODAY)
        self.assertEqual((letter["kind"], letter["question"]), ("write", {"kind": "write"}))

    def test_reviews_today(self):
        letter = plan_checkin([rec("과제", emotion="기쁨", date=TODAY)], [], "evening", TODAY)
        self.assertEqual(letter["plan"], "오늘은 기뻤던 날. 이 기분, 기억해 둘래.")

    def test_whole_day_not_only_the_last_scene(self):
        """힘든 장면이 많았다가 마지막에 나아졌으면, 마지막 기분만 보고 '편안했던 날'이라 하지 않는다."""
        records = [rec("발표·시험", None, "우울", date=TODAY), rec("발표·시험", None, "불안", date=TODAY),
                   rec("과제", "공부", "우울", date=TODAY), rec("과제", "기타", "편안", date=TODAY)]
        letter = plan_checkin(records, [], "evening", TODAY)
        self.assertEqual(letter["noticed"], "오늘 기분: 우울 → 불안 → 우울 → 편안")
        self.assertEqual(letter["plan"], "오늘은 우울했다가 편안해졌지. 무엇이 기분을 바꿨는지 기억해 둘래.")

    def test_names_what_turned_the_day(self):
        records = [rec("과제", None, "피곤", date=TODAY), rec("과제", "산책·운동", "편안", date=TODAY)]
        letter = plan_checkin(records, [], "evening", TODAY)
        self.assertEqual(letter["plan"], "오늘은 피곤했다가 편안해졌지. 산책했더니 편안해졌어. 이거, 기억해 둘래.")

    def test_good_then_bad(self):
        records = [rec("휴식", None, "기쁨", date=TODAY), rec("과제", None, "피곤", date=TODAY)]
        letter = plan_checkin(records, [], "evening", TODAY)
        self.assertEqual(letter["plan"], "오늘은 기뻤다가 피곤해졌지. 오늘은 푹 쉬고, 내일 다시 해 볼래.")


class DueSlotTest(unittest.TestCase):
    def test_times(self):
        self.assertIsNone(due_slot("08:59", TIMES, set()))
        self.assertEqual(due_slot("09:00", TIMES, set()), "morning")
        self.assertIsNone(due_slot("12:00", TIMES, {"morning"}))
        self.assertEqual(due_slot("21:30", TIMES, {"morning"}), "evening")
        # 서버를 밤에 켜면 놓친 아침은 건너뛰고 저녁 것 하나만 한다.
        self.assertEqual(due_slot("22:00", TIMES, set()), "evening")
        self.assertIsNone(due_slot("23:00", TIMES, {"evening"}))


class ServiceTest(unittest.TestCase):
    def test_once_per_slot_and_written_in_the_journal(self):
        service = PetService(Store(None))
        morning = datetime(2026, 12, 17, 9, 0, 30)
        self.assertEqual(service.run_due_checkins(morning, TIMES)["slot"], "morning")
        self.assertIsNone(service.run_due_checkins(morning.replace(minute=30), TIMES))
        box = service.letterbox()
        self.assertEqual((len(box["letters"]), box["unread"]), (1, 1))
        self.assertEqual(service.read_letters()["unread"], 0)
        [entry] = service.agent_journal()["entries"]
        self.assertEqual((entry["who"], entry["saw"]), ("pet", "아침에 기록을 살펴봤어"))
        self.assertEqual(service.store.decisions[-1]["decided_by"], "agent")

    def test_old_save_file_without_letters(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "pet.json")
        with open(path, "w", encoding="utf-8") as stream:
            json.dump({"records": [], "answers": [], "decisions": []}, stream)
        service = PetService(Store(path))
        service.check_in("evening", datetime(2026, 12, 17, 21, 0))
        self.assertEqual(len(Store(path).letters), 1)


if __name__ == "__main__":
    unittest.main()
