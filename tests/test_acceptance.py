"""요구 3·22·23·25."""

import json
import unittest
from pathlib import Path

from pet.evaluation import acted, run_pets
from pet.service import PetService
from pet.store import Store
from tests.fakes import FakeAI
from tests.helpers import (ASK, CHOICES, COMPARE, DEMO, FOLLOW, GOOD_EMOTIONS, IDLE, NOW, PREDICT, day, fields,
                           rec)

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class ConfirmBeforeSaveTest(unittest.TestCase):
    """요구 3: 사용자가 확인하거나 고친 뒤에만 저장한다."""

    def setUp(self):
        self.store = Store(None)
        self.ai = FakeAI(extract={"situation": "과제", "emotion": "불안", "action": "폰 보기",
                                  "time_slot": "밤", "reason": "마감", "planned": False})
        self.service = PetService(self.store, self.ai)

    def test_extracting_saves_nothing(self):
        self.service.extract("과제 때문에 불안했다", NOW)
        self.assertEqual(self.store.records, [])
        self.assertEqual(self.store.decisions, [])

    def test_saving_stores_what_the_user_confirmed(self):
        confirmed = self.service.extract("과제 때문에 불안했다", NOW)["fields"]
        confirmed.update(emotion="짜증", action="먹기")
        self.service.save_record(confirmed, "과제 때문에 불안했다", NOW)
        self.assertEqual(len(self.store.records), 1)
        record = self.store.records[0]
        self.assertEqual(record["emotion"], "짜증")
        self.assertEqual(record["action"], "먹기")
        self.assertEqual(record["diary"], "과제 때문에 불안했다")

    def test_result_shapes(self):
        saved = self.service.save_record(fields("과제", "공부", "편안"), "일기", NOW)
        self.assertEqual(set(saved),
                         {"record", "candidates", "decision", "reaction", "evidence"})
        self.assertEqual(saved["record"], self.store.records[0])
        opened = self.service.open_app(NOW)
        self.assertEqual(set(opened), {"candidates", "decision", "reaction", "evidence"})
        self.assertEqual(len(self.store.records), 1)


class RepeatTest(unittest.TestCase):
    """요구 22: 반복한 일 3가지는 따라 하고, 한 번뿐인 일은 따라 하지 않는다."""

    def setUp(self):
        self.cases = load("repeat_cases.json")

    def test_fixture_matches_no_other_choice(self):
        repeated = [c for c in self.cases if c["repeats"]]
        once = [c for c in self.cases if not c["repeats"]]
        self.assertEqual(len(repeated), 3)
        self.assertEqual(len(once), 1)
        for case in repeated:
            self.assertEqual(len({e["fields"]["date"] for e in case["entries"]}), 3)
        self.assertEqual(len(once[0]["entries"]), 1)
        for case in self.cases:
            for entry in case["entries"]:
                self.assertIn(entry["fields"]["emotion"], GOOD_EMOTIONS)
                self.assertIs(entry["fields"]["planned"], False)

    def test_follows_only_what_was_repeated(self):
        ai = FakeAI(fail_choose=True)
        service = PetService(Store(None), ai)
        entries = sorted(
            ((case, entry) for case in self.cases for entry in case["entries"]),
            key=lambda item: item[1]["fields"]["date"])
        seen = {}
        for case, entry in entries:
            seen[case["name"]] = seen.get(case["name"], 0) + 1
            third = case["repeats"] and seen[case["name"]] == 3
            result = service.save_record(dict(entry["fields"]), entry["diary"], NOW)
            with self.subTest(case=case["name"], nth=seen[case["name"]]):
                self.assertEqual(result["decision"]["choice"], FOLLOW if third else IDLE)
                self.assertEqual(result["decision"]["decided_by"], "agent")
        self.assertEqual(ai.count("choose"), 0)


class TwoPetsTest(unittest.TestCase):
    """요구 23: 기록이 다른 펫 2마리는 같은 일기에 각자 정한 대로 행동한다."""

    def setUp(self):
        self.spec = load("pet_pairs.json")
        self.names = [pet["name"] for pet in self.spec["pets"]]

    def test_fixture(self):
        self.assertEqual(len(self.names), 2)
        self.assertEqual(len(set(self.names)), 2)
        self.assertEqual(len(self.spec["diaries"]), 10)
        first, second = self.names
        different = 0
        for diary in self.spec["diaries"]:
            self.assertEqual(set(diary["expected"]), set(self.names))
            for choice in diary["expected"].values():
                self.assertIn(choice.split(":")[0], CHOICES)
            different += diary["expected"][first] != diary["expected"][second]
        self.assertGreaterEqual(different, 5)

    def test_every_pet_acts_as_expected(self):
        for pet in self.spec["pets"]:
            for number, diary in enumerate(self.spec["diaries"], start=1):
                with self.subTest(pet=pet["name"], diary=number):
                    store = Store(None)
                    for record in pet["records"]:
                        store.add_record(dict(record))
                    for answer in pet.get("answers", []):
                        store.add_answer(dict(answer))
                    service = PetService(store, FakeAI(fail_choose=True))
                    result = service.save_record(
                        dict(diary["fields"]), diary["diary"], NOW)
                    expected = diary["expected"][pet["name"]]
                    self.assertEqual(acted(result, expected), expected)

    def test_run_pets_scores_ten_out_of_ten(self):
        report = run_pets(self.spec, FakeAI(fail_choose=True))
        self.assertEqual(report, {
            name: {"matched": 10, "total": 10, "passed": True} for name in self.names})


class FirstTimeTest(unittest.TestCase):
    """요구 25: 처음 겪는 상황 5개에서는 지난 기록이 필요한 따라 하기·예측하기·비교하기가 나오지 않는다.

    힘든 기분이면 펫이 상황에 맞는 행동을 스스로 골라 먼저 해 보인다."""

    def test_five_new_situations(self):
        store = Store(None)
        for number in (1, 2, 3):
            record = rec("기타", "공부", "편안", date=day(number))
            del record["id"], record["seq"]
            store.add_record(record)
        ai = FakeAI(choose={"choice": FOLLOW, "reason": "가짜"})
        service = PetService(store, ai)
        cases = [
            ("감정 없음", fields("발표·시험", "공부"), ASK),
            ("나쁜 감정, 이유 없음", fields("과제", "폰 보기", "불안"), DEMO),
            # 짜증일 때 해 볼 행동을 아직 모르므로 펫이 새로 알아볼 행동을 고른다(요구 37).
            ("나쁜 감정, 이유 있음",
             fields("일·알바", "먹기", "짜증", reason="손님이 많아서"), DEMO),
            ("좋은 감정", fields("인간관계", "사람 만나기", "기쁨"), IDLE),
            ("예정", fields("휴식", date="2026-12-10", planned=True), IDLE),
        ]
        self.assertEqual(len({values["situation"] for _, values, _ in cases}), 5)
        for label, values, expected in cases:
            with self.subTest(label):
                result = service.save_record(values, label, NOW)
                self.assertEqual(result["candidates"][0], expected)
                self.assertFalse({FOLLOW, PREDICT, COMPARE} & set(result["candidates"]))
                self.assertEqual(result["decision"]["choice"], expected)
        self.assertEqual(ai.count("choose"), 0)


if __name__ == "__main__":
    unittest.main()
