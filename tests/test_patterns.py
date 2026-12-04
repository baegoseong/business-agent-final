"""요구 5(따라 하기)·8·16: 패턴, 처음 겪는 상황, 펫이 아는 나."""

import unittest

from pet.patterns import find_patterns, is_first_situation
from pet.service import PetService
from pet.store import Store
from tests.helpers import NOW, day, fields, rec


def repeated(situation, action, days, emotion="편안", **extra):
    return [rec(situation, action, emotion, date=day(number), **extra) for number in days]


def pairs(patterns):
    return [(pattern["situation"], pattern["action"]) for pattern in patterns]


class FindPatternsTest(unittest.TestCase):
    def test_three_different_days_make_a_pattern(self):
        records = (repeated("과제", "공부", [1, 2])
                   + repeated("과제", "공부", [3], emotion="불안"))
        patterns = find_patterns(records)
        self.assertEqual(len(patterns), 1)
        pattern = patterns[0]
        self.assertEqual(pattern["situation"], "과제")
        self.assertEqual(pattern["action"], "공부")
        self.assertEqual(pattern["days"], 3)
        self.assertEqual(sorted(pattern["record_ids"]), sorted(r["id"] for r in records))
        self.assertEqual(pattern["last_date"], day(3))
        self.assertEqual(pattern["top_emotion"], "편안")

    def test_two_days_are_not_enough(self):
        self.assertEqual(find_patterns(repeated("과제", "공부", [1, 2])), [])

    def test_same_day_counts_once(self):
        self.assertEqual(find_patterns(repeated("과제", "공부", [1, 1, 1])), [])
        self.assertEqual(find_patterns(repeated("과제", "공부", [1, 2, 2])), [])

    def test_extra_records_on_one_day_stay_in_the_pattern(self):
        records = repeated("과제", "공부", [1, 2, 3, 3])
        [pattern] = find_patterns(records)
        self.assertEqual(pattern["days"], 3)
        self.assertEqual(len(pattern["record_ids"]), 4)

    def test_planned_records_are_not_counted(self):
        records = (repeated("과제", "공부", [1, 2])
                   + repeated("과제", "공부", [3], planned=True))
        self.assertEqual(find_patterns(records), [])

    def test_records_without_action_are_not_counted(self):
        self.assertEqual(find_patterns(repeated("과제", None, [1, 2, 3])), [])

    def test_other_action_or_situation_is_another_pair(self):
        records = (repeated("과제", "공부", [1, 2])
                   + repeated("과제", "먹기", [3])
                   + repeated("휴식", "공부", [4]))
        self.assertEqual(find_patterns(records), [])

    def test_the_etc_action_is_counted(self):
        self.assertEqual(pairs(find_patterns(repeated("휴식", "기타", [1, 2, 3]))),
                         [("휴식", "기타")])

    def test_time_slot_counts_only_that_slot(self):
        records = repeated("과제", "공부", [1, 2, 3], time_slot="낮")
        self.assertEqual(pairs(find_patterns(records, "낮")), [("과제", "공부")])
        self.assertEqual(find_patterns(records, "밤"), [])
        mixed = (repeated("과제", "공부", [1, 2], time_slot="낮")
                 + repeated("과제", "공부", [3], time_slot="밤"))
        self.assertEqual(pairs(find_patterns(mixed)), [("과제", "공부")])
        self.assertEqual(find_patterns(mixed, "낮"), [])

    def test_no_records(self):
        self.assertEqual(find_patterns([]), [])


class PatternOrderTest(unittest.TestCase):
    """결정 b: 날 수 → 마지막 날짜 → 행동 목록 순서 → 상황 목록 순서."""

    def test_more_days_come_first(self):
        records = (repeated("과제", "공부", [5, 6, 7])
                   + repeated("휴식", "먹기", [1, 2, 3, 4]))
        self.assertEqual(pairs(find_patterns(records)), [("휴식", "먹기"), ("과제", "공부")])

    def test_then_the_more_recent_one(self):
        records = (repeated("과제", "공부", [1, 2, 3])
                   + repeated("휴식", "먹기", [1, 2, 9]))
        self.assertEqual(pairs(find_patterns(records)), [("휴식", "먹기"), ("과제", "공부")])

    def test_then_the_action_list_order(self):
        records = (repeated("과제", "공부", [1, 2, 3])
                   + repeated("과제", "먹기", [1, 2, 3]))
        self.assertEqual(pairs(find_patterns(records)), [("과제", "먹기"), ("과제", "공부")])

    def test_then_the_situation_list_order(self):
        records = (repeated("휴식", "공부", [1, 2, 3])
                   + repeated("과제", "공부", [1, 2, 3]))
        self.assertEqual(pairs(find_patterns(records)), [("과제", "공부"), ("휴식", "공부")])


class TopEmotionTest(unittest.TestCase):
    def top(self, *emotions):
        records = [rec("과제", "공부", emotion, date=day(number))
                   for number, emotion in enumerate(emotions, start=1)]
        [pattern] = find_patterns(records)
        return pattern["top_emotion"]

    def test_most_frequent_emotion(self):
        self.assertEqual(self.top("불안", "짜증", "짜증"), "짜증")

    def test_tie_follows_the_emotion_list_order(self):
        self.assertEqual(self.top("편안", "기쁨", None), "기쁨")
        self.assertEqual(self.top("짜증", "불안", None), "불안")

    def test_none_when_there_is_no_emotion(self):
        self.assertIsNone(self.top(None, None, None))


class FirstSituationTest(unittest.TestCase):
    """요구 8."""

    def test_no_record_at_all(self):
        self.assertTrue(is_first_situation([], "과제"))

    def test_a_record_in_the_situation(self):
        self.assertFalse(is_first_situation([rec("과제")], "과제"))

    def test_records_of_other_situations_do_not_count(self):
        self.assertTrue(is_first_situation([rec("휴식")], "과제"))

    def test_planned_records_do_not_count(self):
        self.assertTrue(is_first_situation([rec("과제", planned=True)], "과제"))

    def test_the_excluded_record_does_not_count(self):
        only = rec("과제")
        self.assertTrue(is_first_situation([only], "과제", exclude_id=only["id"]))
        other = rec("과제")
        self.assertFalse(is_first_situation([only, other], "과제", exclude_id=only["id"]))


class KnownPatternsTest(unittest.TestCase):
    """요구 16: 펫이 아는 나에는 패턴과 근거 일기가 보인다."""

    def setUp(self):
        self.service = PetService(Store(None))

    def save(self, number, **extra):
        values = {"date": day(number), **extra}
        return self.service.save_record(
            fields("과제", "공부", "편안", **values), f"{number}일 일기", NOW)["record"]

    def test_empty_without_a_pattern(self):
        self.assertEqual(self.service.known_patterns(), [])
        self.save(1)
        self.save(2)
        self.save(3, planned=True)
        self.assertEqual(self.service.known_patterns(), [])

    def test_pattern_with_its_evidence_diaries(self):
        saved = [self.save(number) for number in (1, 2, 3)]
        self.save(4, planned=True)
        [pattern] = self.service.known_patterns()
        self.assertEqual(pattern["situation"], "과제")
        self.assertEqual(pattern["action"], "공부")
        self.assertEqual(pattern["days"], 3)
        self.assertEqual(
            sorted(pattern["evidence"], key=lambda item: item["date"]),
            [{"id": r["id"], "date": r["date"], "diary": r["diary"], "emotion": "편안"}
             for r in saved])


if __name__ == "__main__":
    unittest.main()
