"""[해 볼게]라고 하면 펫이 묻지 않고 가장 가까운 빈 시간에 일정을 넣는다."""

import unittest

from pet.experiment import pending_trial
from tests.test_ideas_joy import NOW, SAUNA, SONG, Base


class TryTest(Base):
    def tried(self, *, busy=None):
        service = self.pet("짜증", {"ideas": [SAUNA, SONG]})
        if busy:
            self.board.put("알바", busy)
        self.write(service, "상사한테 혼났다")
        saved = service.answer_trial("짜증", "코인노래방 가기", "해 볼게", NOW)
        return service, saved

    def test_puts_it_in_the_nearest_free_time(self):
        service, saved = self.tried()
        self.assertEqual(self.board.mine(), [("코인노래방 가기", "2026-12-18T19:00")])
        letter = service.letterbox(NOW)["letters"][0]
        self.assertEqual(letter["plan"], "오늘 저녁 7시에 코인노래방 가기를 넣어 뒀어. 나 옆에서 기다리는 중.")
        self.assertEqual(saved["scheduled"], letter["plan"])
        self.assertIsNone(letter["question"])
        self.assertTrue(letter["undoable"])
        self.assertEqual(service.store.decisions[-1]["choice"], "해 보기 넣기")

    def test_skips_my_busy_time(self):
        self.tried(busy="2026-12-18T19:00")
        self.assertEqual(self.board.mine(), [("코인노래방 가기", "2026-12-18T20:00")])

    def test_undo_takes_it_out_but_keeps_the_experiment(self):
        service, saved = self.tried()
        service.undo_plan("t1", NOW)
        self.assertEqual(self.board.mine(), [])
        self.assertEqual(pending_trial(service.store.answers)["id"], saved["id"])
        self.assertIn("일정에서 뺐어", service.store.letters[-1]["plan"])
        self.assertFalse(service.letterbox(NOW)["letters"][0]["undoable"])

    def test_answering_the_result_finishes_it(self):
        service, saved = self.tried()
        service.answer_result(saved["id"], "나아졌어", NOW)
        self.assertEqual(service.store.tries[0]["status"], "done")
        self.assertEqual(self.board.mine(), [("코인노래방 가기", "2026-12-18T19:00")])  # 해 본 일은 기록으로 남긴다.

    def test_says_nothing_when_notion_fails(self):
        service = self.pet("짜증", {"ideas": [SAUNA]})
        self.write(service, "상사한테 혼났다")
        self.board.fail = ("POST",)
        saved = service.answer_trial("짜증", "찜질방 가기", "해 볼게", NOW)
        self.assertNotIn("scheduled", saved)
        self.assertEqual(service.store.tries, [])
        self.assertNotIn("넣어 뒀어", service.store.letters[-1]["plan"])

    def test_nothing_without_notion_or_when_saying_no(self):
        service = self.pet("짜증", {"ideas": [SAUNA, SONG]})
        self.write(service, "상사한테 혼났다")
        service.answer_trial("짜증", "코인노래방 가기", "다른 걸 할래", NOW)
        self.assertEqual(self.board.mine(), [])
        service.notion = None
        self.assertNotIn("scheduled", service.answer_trial("짜증", "찜질방 가기", "해 볼게", NOW))


if __name__ == "__main__":
    unittest.main()
