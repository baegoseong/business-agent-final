"""요구 10·17: 기록·답변·선택 이유를 파일에 저장하고 다시 시작해도 남는다."""

import json
import os
import tempfile
import unittest

from pet.service import PetService
from pet.store import Store, StoreError
from tests.helpers import CHOICES, NOW, day, fields

RECORD = {"date": "2026-12-02", "situation": "과제", "emotion": "불안", "action": "공부",
          "time_slot": "밤", "reason": "마감이 겹쳐서", "planned": False,
          "diary": "일기 원문 😀\n둘째 줄"}
ANSWER = {"kind": "clarify", "record_id": "r1", "field": "reason", "value": "마감",
          "at": "2026-12-02T21:00:00"}
DECISION = {"trigger": "save", "record_id": "r1", "choice": "가만히 있기",
            "candidates": ["가만히 있기"], "decided_by": "code",
            "reason": "해당하는 것이 없어서", "evidence_ids": [],
            "at": "2026-12-02T21:00:00"}
DECISION_KEYS = {"id", "trigger", "record_id", "choice", "candidates", "decided_by",
                 "reason", "evidence_ids", "at",
                 "saw", "noticed", "then", "plan", "waiting"}  # 펫의 일지


def temp_path(test):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    return os.path.join(folder.name, "pet.json")


class MemoryStoreTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(None)

    def test_starts_empty(self):
        self.assertEqual(self.store.records, [])
        self.assertEqual(self.store.answers, [])
        self.assertEqual(self.store.decisions, [])

    def test_add_record_gives_id_and_seq(self):
        first = self.store.add_record(dict(RECORD))
        second = self.store.add_record(dict(RECORD))
        self.assertRegex(first["id"], r"^r\d+$")
        self.assertRegex(second["id"], r"^r\d+$")
        self.assertNotEqual(first["id"], second["id"])
        self.assertGreater(second["seq"], first["seq"])
        self.assertEqual(self.store.last_seq, second["seq"])
        self.assertEqual(self.store.records, [first, second])

    def test_returned_lists_are_copies(self):
        self.store.add_record(dict(RECORD))
        records = self.store.records
        records[0]["emotion"] = "기쁨"
        records.append({})
        self.assertEqual(len(self.store.records), 1)
        self.assertEqual(self.store.records[0]["emotion"], "불안")

    def test_update_record(self):
        saved = self.store.add_record(dict(RECORD))
        updated = self.store.update_record(saved["id"], emotion="짜증")
        self.assertEqual(updated["emotion"], "짜증")
        self.assertEqual(self.store.records[0]["emotion"], "짜증")

    def test_update_unknown_record(self):
        with self.assertRaises(KeyError):
            self.store.update_record("r999", emotion="짜증")

    def test_answers_and_decisions_get_ids(self):
        self.assertRegex(self.store.add_answer(dict(ANSWER))["id"], r"^a\d+$")
        self.assertRegex(self.store.add_decision(dict(DECISION))["id"], r"^d\d+$")
        self.assertEqual(len(self.store.answers), 1)
        self.assertEqual(len(self.store.decisions), 1)


class FileStoreTest(unittest.TestCase):
    def setUp(self):
        self.path = temp_path(self)

    def fill(self):
        store = Store(self.path)
        saved = store.add_record(dict(RECORD))
        store.add_record(dict(RECORD, date="2026-12-03"))
        store.update_record(saved["id"], reason="조원이 빠져서")
        store.add_answer(dict(ANSWER))
        store.add_decision(dict(DECISION))
        return store

    def test_missing_file_is_empty(self):
        self.assertEqual(Store(self.path).records, [])

    def test_everything_survives_a_restart(self):
        before = self.fill()
        after = Store(self.path)
        self.assertEqual(after.records, before.records)
        self.assertEqual(after.answers, before.answers)
        self.assertEqual(after.decisions, before.decisions)
        self.assertEqual(after.last_seq, before.last_seq)

    def test_file_is_utf8_json(self):
        self.fill()
        with open(self.path, encoding="utf-8") as file:
            json.load(file)

    def test_new_ids_do_not_collide_after_a_restart(self):
        before = self.fill()
        added = Store(self.path).add_record(dict(RECORD))
        self.assertNotIn(added["id"], [r["id"] for r in before.records])
        self.assertGreater(added["seq"], before.last_seq)

    def test_broken_file_is_an_error_and_is_left_alone(self):
        with open(self.path, "w", encoding="utf-8") as file:
            file.write("{깨진 파일")
        with self.assertRaises(StoreError):
            Store(self.path)
        with open(self.path, encoding="utf-8") as file:
            self.assertEqual(file.read(), "{깨진 파일")


class DecisionLogTest(unittest.TestCase):
    """요구 10: 선택할 때마다 고른 이유를 저장한다."""

    def setUp(self):
        self.path = temp_path(self)
        self.store = Store(self.path)
        self.service = PetService(self.store)

    def assert_logged(self, count, result, trigger):
        self.assertEqual(len(self.store.decisions), count)
        decision = self.store.decisions[-1]
        self.assertEqual(set(decision), DECISION_KEYS)
        self.assertEqual(decision["trigger"], trigger)
        self.assertIn(decision["choice"], CHOICES)
        self.assertEqual(decision["choice"], result["decision"]["choice"])
        self.assertEqual(decision["candidates"], result["candidates"])
        self.assertEqual(decision["evidence_ids"], result["reaction"]["evidence_ids"])
        self.assertIsInstance(decision["reason"], str)
        self.assertTrue(decision["reason"].strip())

    def test_one_decision_per_save_and_per_open(self):
        saved = self.service.save_record(fields("과제", "공부", "편안"), "일기", NOW)
        self.assert_logged(1, saved, "save")
        self.assertEqual(self.store.decisions[-1]["record_id"], saved["record"]["id"])
        self.assert_logged(2, self.service.open_app(NOW), "open")
        self.assert_logged(3, self.service.open_app(NOW), "open")
        self.assertEqual(Store(self.path).decisions, self.store.decisions)

    def test_rejected_input_saves_nothing(self):
        with self.assertRaises(ValueError):
            self.service.save_record(fields("여행"), "일기", NOW)
        self.assertEqual(self.store.records, [])
        self.assertEqual(self.store.decisions, [])


class ClarifyAnswerTest(unittest.TestCase):
    """되묻기에 답하면 그 기록의 빈 칸을 채우고 답변으로도 저장한다."""

    def setUp(self):
        self.path = temp_path(self)
        self.store = Store(self.path)
        self.service = PetService(self.store)
        self.service.save_record(fields("과제", date=day(1)), "첫 일기", NOW)
        self.record = self.service.save_record(
            fields("과제", "공부", date=day(2)), "감정을 안 쓴 일기", NOW)["record"]

    def stored(self):
        return next(r for r in Store(self.path).records if r["id"] == self.record["id"])

    def test_fills_the_emotion_and_the_reason(self):
        updated = self.service.answer_clarify(self.record["id"], "emotion", "불안", NOW)
        self.assertEqual(updated["emotion"], "불안")
        updated = self.service.answer_clarify(self.record["id"], "reason", "마감 때문에", NOW)
        self.assertEqual(updated["reason"], "마감 때문에")
        self.assertEqual(self.stored()["emotion"], "불안")
        self.assertEqual(self.stored()["reason"], "마감 때문에")
        answers = Store(self.path).answers
        self.assertEqual(
            [(a["kind"], a["record_id"], a["field"], a["value"]) for a in answers],
            [("clarify", self.record["id"], "emotion", "불안"),
             ("clarify", self.record["id"], "reason", "마감 때문에")])

    def test_wrong_field_or_emotion_is_an_error(self):
        for field, value in (("emotion", "행복"), ("action", "먹기")):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.service.answer_clarify(self.record["id"], field, value, NOW)
        self.assertIsNone(self.stored()["emotion"])
        self.assertEqual(self.stored()["action"], "공부")
        self.assertEqual(self.store.answers, [])


if __name__ == "__main__":
    unittest.main()
