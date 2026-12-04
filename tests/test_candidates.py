"""요구 5·8: 각 선택은 정해진 조건일 때만 후보가 된다.

비교하기와 먼저 해 보이기의 '감정 기록'은 일반(예정 아닌) 기록만 센다(사용자 확인).
앱을 열 때의 예측 대상은 예측할 수 있는 예정 중 가장 빠른 것이다(사용자 확인).
"""

import unittest

from pet.judgement import open_candidates, save_candidates
from tests.helpers import (ASK, BAD_EMOTIONS, COMPARE, DEMO, FOLLOW, IDLE, PREDICT,
                           TODAY, day, rec)


def saved(history, new):
    return save_candidates(history + [new], [], new)


def opened(records, time_slot="낮"):
    return open_candidates(records, [], TODAY, time_slot)


def studied(*days, **extra):
    return [rec("과제", "공부", "편안", date=day(number), **extra) for number in days]


class FollowTest(unittest.TestCase):
    def test_third_day_of_the_same_pair(self):
        history = studied(1, 2)
        [new] = studied(3)
        self.assertEqual(saved(history, new), [FOLLOW])

    def test_second_day_is_not_enough(self):
        history = studied(1)
        [new] = studied(2)
        self.assertEqual(saved(history, new), [IDLE])

    def test_same_day_counts_once(self):
        history = studied(1)
        [new] = studied(1)
        self.assertEqual(saved(history, new), [IDLE])
        history = studied(1, 2)
        [new] = studied(2)
        self.assertEqual(saved(history, new), [IDLE])

    def test_another_action_is_not_followed(self):
        history = studied(1, 2)
        new = rec("과제", "먹기", "편안", date=day(3))
        self.assertEqual(saved(history, new), [IDLE])

    def test_planned_records_are_not_counted(self):
        history = studied(1) + studied(2, planned=True)
        [new] = studied(3)
        self.assertEqual(saved(history, new), [IDLE])


class PredictTest(unittest.TestCase):
    def test_planned_situation_with_a_pattern(self):
        history = studied(1, 2, 3)
        new = rec("과제", date="2026-12-10", planned=True)
        self.assertEqual(saved(history, new), [PREDICT])

    def test_planned_situation_without_a_pattern(self):
        history = studied(1, 2)
        new = rec("과제", date="2026-12-10", planned=True)
        self.assertEqual(saved(history, new), [IDLE])

    def test_a_pattern_of_another_situation_does_not_count(self):
        history = studied(1, 2, 3) + [rec("발표·시험", "공부", "편안", date=day(4))]
        new = rec("발표·시험", date="2026-12-10", planned=True)
        self.assertEqual(saved(history, new), [IDLE])

    def test_saving_a_normal_record_does_not_predict(self):
        history = studied(1, 2, 3) + [rec("과제", date="2026-12-10", planned=True)]
        new = rec("과제", "먹기", "편안", date=day(4))
        self.assertEqual(saved(history, new), [IDLE])


class AskTest(unittest.TestCase):
    def history(self):
        return [rec("과제")]

    def test_no_emotion(self):
        self.assertEqual(saved(self.history(), rec("과제")), [ASK])

    def test_bad_emotion_without_reason(self):
        for emotion in BAD_EMOTIONS:
            with self.subTest(emotion=emotion):
                self.assertEqual(saved(self.history(), rec("과제", emotion=emotion)), [ASK])

    def test_bad_emotion_with_reason(self):
        new = rec("과제", emotion="불안", reason="마감 때문에")
        self.assertEqual(saved(self.history(), new), [IDLE])

    def test_good_emotion_needs_no_reason(self):
        self.assertEqual(saved(self.history(), rec("과제", emotion="기쁨")), [IDLE])

    def test_planned_record_is_never_asked(self):
        new = rec("과제", date="2026-12-10", planned=True)
        self.assertEqual(saved(self.history(), new), [IDLE])


class CompareTest(unittest.TestCase):
    def test_new_bad_with_an_earlier_good(self):
        new = rec("과제", emotion="불안", reason="마감 때문에")
        self.assertEqual(saved([rec("과제", emotion="편안")], new), [COMPARE])

    def test_new_good_with_an_earlier_bad(self):
        history = [rec("과제", emotion="불안", reason="마감 때문에")]
        self.assertEqual(saved(history, rec("과제", emotion="편안")), [COMPARE])

    def test_both_already_in_the_history(self):
        history = [rec("과제", emotion="편안"),
                   rec("과제", emotion="불안", reason="마감 때문에")]
        self.assertEqual(saved(history, rec("과제")), [ASK, COMPARE])

    def test_only_good_or_only_bad(self):
        self.assertEqual(saved([rec("과제", emotion="편안")], rec("과제", emotion="기쁨")), [IDLE])
        history = [rec("과제", emotion="불안", reason="마감")]
        self.assertEqual(saved(history, rec("과제", emotion="짜증", reason="조원")), [IDLE])

    def test_another_situation_does_not_count(self):
        history = [rec("휴식", emotion="편안"), rec("과제")]
        new = rec("과제", emotion="불안", reason="마감 때문에")
        self.assertEqual(saved(history, new), [IDLE])

    def test_emotion_of_an_earlier_planned_record_does_not_count(self):
        history = [rec("과제", emotion="편안"),
                   rec("과제", emotion="불안", date="2026-12-10", planned=True)]
        self.assertEqual(saved(history, rec("과제", emotion="편안")), [IDLE])

    def test_emotion_of_a_new_planned_record_does_not_count(self):
        new = rec("과제", emotion="불안", date="2026-12-10", planned=True)
        self.assertEqual(saved([rec("과제", emotion="편안")], new), [IDLE])

    def test_new_planned_record_can_compare_the_normal_records(self):
        history = [rec("과제", emotion="편안"),
                   rec("과제", emotion="불안", reason="마감 때문에")]
        new = rec("과제", date="2026-12-10", planned=True)
        self.assertEqual(saved(history, new), [COMPARE])


class DemonstrateTest(unittest.TestCase):
    def good_walk(self):
        return [rec("과제", "산책·운동", "편안")]

    def bad_now(self):
        return rec("과제", emotion="불안", reason="마감 때문에")

    def test_bad_now_and_an_action_that_came_with_a_good_emotion(self):
        self.assertEqual(saved(self.good_walk(), self.bad_now()), [DEMO, COMPARE])

    def test_good_record_without_action(self):
        self.assertEqual(saved([rec("과제", emotion="편안")], self.bad_now()), [COMPARE])

    def test_good_emotion_now(self):
        self.assertEqual(saved(self.good_walk(), rec("과제", emotion="기쁨")), [IDLE])

    def test_action_of_another_situation_does_not_count(self):
        history = [rec("휴식", "산책·운동", "편안"), rec("과제")]
        self.assertEqual(saved(history, self.bad_now()), [IDLE])

    def test_action_recorded_only_with_a_bad_emotion(self):
        history = [rec("과제", "폰 보기", "불안", reason="마감")]
        self.assertEqual(saved(history, self.bad_now()), [IDLE])

    def test_action_of_a_planned_record_does_not_count(self):
        history = [rec("과제"),
                   rec("과제", "산책·운동", "편안", date="2026-12-10", planned=True)]
        self.assertEqual(saved(history, self.bad_now()), [IDLE])

    def test_new_planned_record_with_a_bad_emotion(self):
        new = rec("과제", emotion="불안", date="2026-12-10", planned=True)
        self.assertEqual(saved(self.good_walk(), new), [DEMO])


class SeveralCandidatesTest(unittest.TestCase):
    """후보는 정해 둔 순서로 온다. 가만히 있기는 섞이지 않는다."""

    def test_ask_demonstrate_compare(self):
        history = [rec("과제", "산책·운동", "편안", date=day(1))]
        new = rec("과제", emotion="불안", date=day(2))
        self.assertEqual(saved(history, new), [ASK, DEMO, COMPARE])

    def test_follow_and_compare(self):
        history = studied(1, 2) + [rec("과제", emotion="불안", reason="마감", date=day(3))]
        [new] = studied(4)
        self.assertEqual(saved(history, new), [FOLLOW, COMPARE])

    def test_ask_demonstrate_follow_compare(self):
        history = studied(1, 2)
        new = rec("과제", "공부", "불안", date=day(3))
        self.assertEqual(saved(history, new), [ASK, DEMO, FOLLOW, COMPARE])


class FirstSituationTest(unittest.TestCase):
    """요구 8: 처음 겪는 상황에서는 되묻기나 가만히 있기만."""

    CASES = (
        ({}, [ASK]),
        ({"emotion": "불안"}, [ASK]),
        ({"emotion": "불안", "reason": "처음이라"}, [IDLE]),
        ({"emotion": "기쁨"}, [IDLE]),
        ({"planned": True, "date": "2026-12-10"}, [IDLE]),
    )

    def test_no_earlier_record(self):
        history = [rec("휴식", "산책·운동", "편안", date=day(n)) for n in (1, 2, 3)]
        for extra, expected in self.CASES:
            with self.subTest(extra=extra):
                self.assertEqual(saved(history, rec("과제", "공부", **extra)), expected)

    def test_only_planned_records_before(self):
        history = [rec("과제", "산책·운동", "편안", date="2026-12-10", planned=True)]
        for extra, expected in self.CASES:
            with self.subTest(extra=extra):
                self.assertEqual(saved(history, rec("과제", "공부", **extra)), expected)


class OpenTest(unittest.TestCase):
    """앱을 열 때는 따라 하기·예측하기·가만히 있기뿐이다."""

    def planned(self, situation="과제", date="2026-12-05"):
        return rec(situation, date=date, planned=True)

    def test_follow_counts_only_the_current_time_slot(self):
        records = studied(1, 2, 3, time_slot="낮")
        self.assertEqual(opened(records, "낮"), [FOLLOW])
        self.assertEqual(opened(records, "밤"), [IDLE])

    def test_two_days_in_the_slot_are_not_enough(self):
        records = studied(1, 2, time_slot="낮") + studied(3, time_slot="밤")
        self.assertEqual(opened(records, "낮"), [IDLE])

    def test_predicts_for_today_and_later(self):
        for date in (TODAY, "2026-12-05"):
            with self.subTest(date=date):
                records = studied(1, 2, 3, time_slot="밤") + [self.planned(date=date)]
                self.assertEqual(opened(records, "낮"), [PREDICT])

    def test_past_planned_record_is_ignored(self):
        records = studied(1, 2, 3, time_slot="밤") + [self.planned(date="2026-12-02")]
        self.assertEqual(opened(records, "낮"), [IDLE])

    def test_predict_and_follow_together(self):
        records = studied(1, 2, 3, time_slot="밤") + [self.planned()]
        self.assertEqual(opened(records, "밤"), [PREDICT, FOLLOW])

    def test_planned_record_without_a_pattern(self):
        self.assertEqual(opened(studied(1, 2) + [self.planned()], "밤"), [IDLE])

    def test_earlier_unpredictable_plan_does_not_hide_a_later_one(self):
        records = studied(1, 2, 3, time_slot="밤") + [
            self.planned("휴식", "2026-12-04"), self.planned("과제", "2026-12-05")]
        self.assertEqual(opened(records, "낮"), [PREDICT])

    def test_never_asks_compares_or_demonstrates(self):
        records = [rec("과제", "산책·운동", "편안", date=day(1)),
                   rec("과제", "폰 보기", "불안", date=day(2)),
                   rec("과제", date=day(3))]
        self.assertEqual(opened(records), [IDLE])

    def test_no_records(self):
        self.assertEqual(opened([]), [IDLE])


if __name__ == "__main__":
    unittest.main()
