"""요구 11·12·24: 예측에 답하기, "아니야"로 막힌 예측."""

import os
import tempfile
import unittest

from pet.judgement import blocked_predictions, prediction_target
from pet.service import PetService
from pet.store import Store
from tests.helpers import NOW, PREDICT, day, fields, prediction_answer, rec

PAIR = ("과제", "공부")


def history(situation, action, days):
    return [rec(situation, action, "편안", date=day(number)) for number in days]


def plan(situation="과제"):
    return rec(situation, date="2026-12-10", planned=True)


def answered(planned_record, records, answer, action="공부"):
    """지금까지의 records를 모두 저장한 뒤에 한 답."""
    return prediction_answer(planned_record["situation"], action, planned_record["id"],
                             answer, after_seq=max(r["seq"] for r in records))


class BlockedTest(unittest.TestCase):
    def setUp(self):
        self.planned = plan()
        self.records = history("과제", "공부", [1, 2, 3]) + [self.planned]
        self.no = answered(self.planned, self.records, "아니야")

    def test_nothing_is_blocked_without_answers(self):
        self.assertEqual(blocked_predictions(self.records, []), set())

    def test_no_blocks_the_pair_and_yes_does_not(self):
        self.assertEqual(blocked_predictions(self.records, [self.no]), {PAIR})
        yes = answered(self.planned, self.records, "맞아")
        self.assertEqual(blocked_predictions(self.records, [yes]), set())

    def test_a_new_record_of_the_pair_releases_it(self):
        records = self.records + history("과제", "공부", [4])
        self.assertEqual(blocked_predictions(records, [self.no]), set())

    def test_other_records_do_not_release_it(self):
        others = {
            "예정 기록": rec("과제", "공부", date="2026-12-11", planned=True),
            "다른 행동": rec("과제", "먹기", date=day(4)),
            "다른 상황": rec("휴식", "공부", date=day(4)),
        }
        for label, extra in others.items():
            with self.subTest(label):
                self.assertEqual(
                    blocked_predictions(self.records + [extra], [self.no]), {PAIR})

    def test_clarify_answers_are_ignored(self):
        clarify = {"id": "a2", "kind": "clarify", "record_id": self.records[0]["id"],
                   "field": "reason", "value": "그냥", "at": "2026-12-01T21:00:00"}
        self.assertEqual(blocked_predictions(self.records, [clarify]), set())


class TargetTest(unittest.TestCase):
    def setUp(self):
        self.planned = plan()
        self.records = (history("과제", "공부", [1, 2, 3, 4])
                        + history("과제", "폰 보기", [5, 6, 7]) + [self.planned])

    def action_for(self, planned, answers):
        target = prediction_target(self.records, answers, planned)
        return None if target is None else target["action"]

    def test_returns_the_first_pattern(self):
        target = prediction_target(self.records, [], self.planned)
        self.assertEqual(target["planned_record_id"], self.planned["id"])
        self.assertEqual(target["situation"], "과제")
        self.assertEqual(target["action"], "공부")
        self.assertEqual(target["pattern"]["days"], 4)

    def test_none_without_a_pattern(self):
        other = plan("휴식")
        self.assertIsNone(prediction_target(self.records + [other], [], other))

    def test_an_answered_action_is_not_asked_again_for_the_same_plan(self):
        for answer in ("맞아", "아니야"):
            with self.subTest(answer=answer):
                first = answered(self.planned, self.records, answer)
                self.assertEqual(self.action_for(self.planned, [first]), "폰 보기")
                second = answered(self.planned, self.records, answer, "폰 보기")
                self.assertIsNone(self.action_for(self.planned, [first, second]))

    def test_yes_does_not_affect_another_plan(self):
        other = plan()
        self.records.append(other)
        yes = answered(self.planned, self.records, "맞아")
        self.assertEqual(self.action_for(other, [yes]), "공부")

    def test_no_blocks_another_plan_too(self):
        other = plan()
        self.records.append(other)
        no = answered(self.planned, self.records, "아니야")
        self.assertEqual(self.action_for(other, [no]), "폰 보기")


class ServiceCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "pet.json")
        self.restart()

    def restart(self):
        self.store = Store(self.path)
        self.service = PetService(self.store)

    def repeat(self, situation, action, days=(1, 2, 3)):
        for number in days:
            self.service.save_record(
                fields(situation, action, "편안", date=day(number)), "일기", NOW)

    def plan(self, situation="과제", date="2026-12-10"):
        return self.service.save_record(
            fields(situation, date=date, planned=True), "예정 일기", NOW)

    def answer(self, result, answer):
        question = result["reaction"]["question"]
        return self.service.answer_prediction(
            question["situation"], question["action"], question["planned_record_id"],
            answer, NOW)

    def assert_predicts(self, result, situation, action):
        self.assertEqual(result["decision"]["choice"], PREDICT)
        question = result["reaction"]["question"]
        self.assertEqual((question["situation"], question["action"]), (situation, action))

    def assert_no_prediction(self, result):
        self.assertNotIn(PREDICT, result["candidates"])
        self.assertNotEqual(result["decision"]["choice"], PREDICT)


class AnswerTest(ServiceCase):
    """요구 11."""

    def setUp(self):
        super().setUp()
        self.repeat("과제", "공부")
        self.asked = self.plan()
        self.assert_predicts(self.asked, "과제", "공부")

    def test_yes_and_no_are_saved(self):
        for answer in ("맞아", "아니야"):
            with self.subTest(answer=answer):
                saved = self.answer(self.asked, answer)
                self.assertEqual(saved["kind"], "prediction")
                self.assertEqual(saved["situation"], "과제")
                self.assertEqual(saved["action"], "공부")
                self.assertEqual(saved["planned_record_id"], self.asked["record"]["id"])
                self.assertEqual(saved["answer"], answer)
                self.assertEqual(saved["after_seq"], self.store.last_seq)
                self.assertIsInstance(saved["at"], str)
                self.assertEqual(Store(self.path).answers[-1], saved)

    def test_other_answers_are_errors(self):
        for answer in ("몰라", "", "yes", None):
            with self.subTest(answer=answer):
                with self.assertRaises(ValueError):
                    self.answer(self.asked, answer)
        self.assertEqual(self.store.answers, [])

    def test_yes_makes_no_record(self):
        before = self.store.records
        self.answer(self.asked, "맞아")
        self.assertEqual(self.store.records, before)

    def test_the_same_plan_is_not_asked_again(self):
        self.answer(self.asked, "맞아")
        self.assert_no_prediction(self.service.open_app(NOW))

    def test_after_yes_a_new_plan_may_ask_again(self):
        self.answer(self.asked, "맞아")
        self.assert_predicts(self.plan(date="2026-12-11"), "과제", "공부")

    def test_open_moves_on_to_the_next_plan(self):
        self.answer(self.asked, "맞아")
        later = self.plan(date="2026-12-11")["record"]
        opened = self.service.open_app(NOW)
        self.assert_predicts(opened, "과제", "공부")
        self.assertEqual(opened["reaction"]["question"]["planned_record_id"], later["id"])


class RejectedPredictionTest(ServiceCase):
    """요구 12."""

    def test_not_asked_again_by_new_plans_or_by_opening(self):
        self.repeat("과제", "공부")
        self.answer(self.plan(), "아니야")
        self.assert_no_prediction(self.plan(date="2026-12-11"))
        self.assert_no_prediction(self.plan(date="2026-12-12"))
        self.assert_no_prediction(self.service.open_app(NOW))

    def test_another_action_of_the_situation_is_still_predicted(self):
        self.repeat("과제", "공부", (1, 2, 3, 4))
        self.repeat("과제", "폰 보기", (5, 6, 7))
        first = self.plan()
        self.assert_predicts(first, "과제", "공부")
        self.answer(first, "아니야")
        self.assert_predicts(self.plan(date="2026-12-11"), "과제", "폰 보기")

    def test_a_new_record_of_the_pair_releases_it(self):
        self.repeat("과제", "공부")
        self.answer(self.plan(), "아니야")
        self.repeat("과제", "공부", (4,))
        self.assert_predicts(self.plan(date="2026-12-11"), "과제", "공부")


class TenRejectedPredictionsTest(ServiceCase):
    """요구 24."""

    PAIRS = [
        ("발표·시험", "공부"), ("발표·시험", "폰 보기"),
        ("과제", "먹기"), ("과제", "눕기·자기"),
        ("일·알바", "산책·운동"), ("일·알바", "쇼핑"),
        ("인간관계", "사람 만나기"), ("인간관계", "기타"),
        ("휴식", "폰 보기"), ("기타", "공부"),
    ]

    def reject_all(self):
        for situation, action in self.PAIRS:
            self.repeat(situation, action)
            asked = self.plan(situation)
            self.assert_predicts(asked, situation, action)
            self.answer(asked, "아니야")

    def assert_all_blocked(self, pairs, date):
        self.assertEqual(
            blocked_predictions(self.store.records, self.store.answers), set(pairs))
        for situation in sorted({situation for situation, _ in pairs}):
            with self.subTest(situation=situation):
                self.assert_no_prediction(self.plan(situation, date))

    def test_ten_stay_away_even_after_a_restart(self):
        self.assertEqual(len(set(self.PAIRS)), 10)
        self.reject_all()
        self.assert_all_blocked(self.PAIRS, "2026-12-20")
        self.assert_no_prediction(self.service.open_app(NOW))

        self.restart()
        self.assert_no_prediction(self.service.open_app(NOW))
        self.assert_all_blocked(self.PAIRS, "2026-12-21")

        released, others = self.PAIRS[0], self.PAIRS[1:]
        self.repeat(*released, days=(4,))
        self.assertEqual(
            blocked_predictions(self.store.records, self.store.answers), set(others))
        self.assert_predicts(self.plan(released[0], "2026-12-22"), *released)
        for situation in sorted({s for s, _ in others} - {released[0]}):
            with self.subTest(after_release=situation):
                self.assert_no_prediction(self.plan(situation, "2026-12-22"))


if __name__ == "__main__":
    unittest.main()
