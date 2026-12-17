"""요구 5·8·35·37: 각 선택은 정해진 조건일 때만 후보가 되고, 살피는 순서대로 온다.

힘든 기분이면 펫이 해 볼 행동을 스스로 골라 먼저 해 보인다(아는 게 없으면 새로 알아볼 행동).

비교하기와 먼저 해 보이기의 '감정 기록'은 일반(예정 아닌) 기록만 센다(사용자 확인).
앱을 열 때의 예측 대상은 예측할 수 있는 예정 중 가장 빠른 것이다(사용자 확인).
"""

import unittest

from pet.experiment import choose
from pet.judgement import open_candidates, save_candidates
from tests.helpers import (ASK, BAD_EMOTIONS, COMPARE, DEMO, FOLLOW, IDLE, PREDICT, REMEMBER,
                           TODAY, day, rec)


# 힘든 기분마다 "무엇이 도움이 되는지" 이미 물어봤고 "잘 모르겠어"라고 답한 상태.
# 해 볼 행동을 묻는 되묻기(요구 37)를 빼고 나머지 조건만 보려고 쓴다.
ASKED = [{"id": f"a{n}", "kind": "helps", "emotion": e, "action": None}
         for n, e in enumerate(BAD_EMOTIONS, 1)]


def saved(history, new, answers=ASKED):
    return save_candidates(history + [new], list(answers), new)


def helped(number, action, before="불안", after="편안", situation="과제"):
    """같은 일기에서 힘든 장면 바로 다음에 행동을 한 장면(실험 노트의 결과 하나)."""
    first = rec(situation, None, before, date=day(number), reason="그냥")
    second = rec(situation, action, after, date=day(number))
    first["entry"] = second["entry"] = first["id"]
    return [first, second]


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
                self.assertEqual(saved(self.history(), rec("과제", emotion=emotion)), [DEMO, ASK])

    def test_bad_emotion_with_reason(self):
        new = rec("과제", emotion="불안", reason="마감 때문에")
        self.assertEqual(saved(self.history(), new), [DEMO])

    def test_good_emotion_needs_no_reason(self):
        self.assertEqual(saved(self.history(), rec("과제", emotion="기쁨")), [IDLE])

    def test_planned_record_is_never_asked(self):
        new = rec("과제", date="2026-12-10", planned=True)
        self.assertEqual(saved(self.history(), new), [IDLE])


class CompareTest(unittest.TestCase):
    def test_new_bad_with_an_earlier_good(self):
        new = rec("과제", emotion="불안", reason="마감 때문에")
        self.assertEqual(saved([rec("과제", emotion="편안")], new), [DEMO, COMPARE])

    def test_not_on_a_good_day(self):
        """힘든 날에만 비교한다(좋은 날에 힘든 날을 꺼내지 않는다)."""
        history = [rec("과제", emotion="불안", reason="마감 때문에")]
        self.assertEqual(saved(history, rec("과제", emotion="편안")), [IDLE])

    def test_both_already_in_the_history(self):
        history = [rec("과제", emotion="편안"),
                   rec("과제", emotion="불안", reason="마감 때문에")]
        self.assertEqual(saved(history, rec("과제", emotion="짜증", reason="조원")), [DEMO, COMPARE])

    def test_other_is_not_one_situation(self):
        """'기타'는 어디에도 안 맞는 일을 모은 칸이라 같은 상황으로 보지 않는다."""
        history = [rec("기타", emotion="편안"), rec("기타", emotion="불안", reason="그냥")]
        self.assertEqual(saved(history, rec("기타", emotion="짜증", reason="조원")), [DEMO])

    def test_only_good_or_only_bad(self):
        self.assertEqual(saved([rec("과제", emotion="편안")], rec("과제", emotion="기쁨")), [IDLE])
        history = [rec("과제", emotion="불안", reason="마감")]
        self.assertEqual(saved(history, rec("과제", emotion="짜증", reason="조원")), [DEMO])

    def test_another_situation_does_not_count(self):
        history = [rec("휴식", emotion="편안"), rec("과제")]
        new = rec("과제", emotion="불안", reason="마감 때문에")
        self.assertEqual(saved(history, new), [DEMO])

    def test_emotion_of_an_earlier_planned_record_does_not_count(self):
        history = [rec("과제", emotion="편안"),
                   rec("과제", emotion="불안", date="2026-12-10", planned=True)]
        self.assertEqual(saved(history, rec("과제", emotion="편안")), [IDLE])

    def test_emotion_of_a_new_planned_record_does_not_count(self):
        new = rec("과제", emotion="불안", date="2026-12-10", planned=True)
        self.assertEqual(saved([rec("과제", emotion="편안")], new), [DEMO])

    def test_new_planned_record_with_a_bad_emotion_can_compare(self):
        history = [rec("과제", emotion="편안"),
                   rec("과제", emotion="불안", reason="마감 때문에")]
        new = rec("과제", emotion="불안", date="2026-12-10", planned=True)
        self.assertEqual(saved(history, new), [DEMO, COMPARE])


class DemonstrateTest(unittest.TestCase):
    """요구 35: 실험 노트에 그 감정일 때 해 볼 행동이 있으면 먼저 해 보인다."""

    def bad_now(self, situation="과제"):
        return rec(situation, emotion="불안", reason="마감 때문에")

    def test_an_action_that_helped_after_the_same_feeling(self):
        self.assertEqual(saved(helped(1, "산책·운동"), self.bad_now()), [DEMO, COMPARE])

    def test_another_situation_counts_too(self):
        self.assertEqual(saved(helped(1, "산책·운동", situation="휴식"), self.bad_now()), [DEMO])

    def pick(self, history, answers=ASKED):
        return choose(history, list(answers), "불안", situation="과제")

    def test_another_feeling_counts_as_a_hint(self):
        """다른 힘든 기분일 때 도움이 된 행동도 후보가 된다."""
        history = helped(1, "산책·운동", before="피곤")
        self.assertEqual(saved(history, self.bad_now()), [DEMO, COMPARE])
        self.assertEqual(self.pick(history)["source"], "other")

    def test_an_action_the_user_said_helps(self):
        answers = [{"id": "a1", "kind": "helps", "emotion": "불안", "action": "청소·정리"}]
        self.assertEqual(saved([rec("휴식")], self.bad_now(), answers), [DEMO])

    def test_a_good_day_in_the_same_situation(self):
        """같은 상황에서 기분 좋았던 날에 한 행동도 후보가 된다."""
        history = [rec("과제", "산책·운동", "편안")]
        self.assertEqual(saved(history, self.bad_now()), [DEMO, COMPARE])
        self.assertEqual(self.pick(history)["source"], "good_day")

    def test_concluded_not_to_help(self):
        history = (helped(1, "산책·운동", after="피곤") + helped(2, "산책·운동", after="피곤")
                   + helped(3, "산책·운동"))
        self.assertNotEqual(self.pick(history)["action"], "산책·운동")

    def test_skipped_until_a_new_result(self):
        history = helped(1, "산책·운동")
        skip = {"id": "a9", "kind": "trial", "emotion": "불안", "action": "산책·운동",
                "answer": "다른 걸 할래", "after_seq": history[-1]["seq"]}
        self.assertNotEqual(self.pick(history, ASKED + [skip])["action"], "산책·운동")
        newer = history + helped(2, "산책·운동")
        self.assertEqual(self.pick(newer, ASKED + [skip])["action"], "산책·운동")

    def test_good_emotion_now(self):
        self.assertEqual(saved(helped(1, "산책·운동"), rec("과제", emotion="기쁨")), [IDLE])

    def test_new_planned_record_with_a_bad_emotion(self):
        new = rec("휴식", emotion="불안", date="2026-12-10", planned=True)
        self.assertEqual(saved(helped(1, "산책·운동"), new), [DEMO])


class RememberTest(unittest.TestCase):
    """좋은 기분에 이유가 있으면 그 이유를 기억해 둔다."""

    def test_good_feeling_with_a_reason(self):
        new = rec("기타", emotion="기쁨", reason="방 구조가 마음에 들어서")
        self.assertEqual(saved([rec("기타", emotion="불안", reason="그냥")], new), [REMEMBER])

    def test_without_a_reason(self):
        self.assertEqual(saved([rec("과제")], rec("과제", emotion="기쁨")), [IDLE])

    def test_bad_feeling_is_not_remembered(self):
        new = rec("과제", emotion="불안", reason="마감")
        self.assertNotIn(REMEMBER, saved([rec("과제")], new))


class AskHelpsTest(unittest.TestCase):
    """요구 37: 아는 게 없으면 펫이 상황에 맞는 행동을 스스로 골라 알아본다. 고를 게 없을 때만 묻는다."""

    def test_explores_when_nothing_is_known(self):
        new = rec("과제", emotion="불안", reason="마감")
        self.assertEqual(saved([rec("과제")], new, []), [DEMO])
        self.assertEqual(choose([new], [], "불안", situation="과제")["source"], "explore")

    def test_asks_only_when_nothing_is_left(self):
        skips = [{"id": f"s{n}", "kind": "trial", "emotion": "불안", "action": a, "answer": "다른 걸 할래",
                  "after_seq": 99} for n, a in enumerate(["산책·운동", "청소·정리", "사람 만나기", "눕기·자기"])]
        new = rec("과제", emotion="불안", reason="마감")
        self.assertEqual(saved([rec("과제")], new, skips), [ASK])

    def test_not_when_something_is_known(self):
        new = rec("과제", emotion="불안", reason="마감")
        self.assertEqual(saved(helped(1, "먹기"), new, []), [DEMO, COMPARE])


class SeveralCandidatesTest(unittest.TestCase):
    """후보는 정해 둔 순서로 온다. 가만히 있기는 섞이지 않는다."""

    def test_demonstrate_compare_ask(self):
        new = rec("과제", emotion="불안", date=day(2))
        self.assertEqual(saved(helped(1, "산책·운동"), new), [DEMO, COMPARE, ASK])

    def test_follow_and_compare(self):
        history = studied(1, 2) + [rec("과제", emotion="불안", reason="마감", date=day(3))]
        [new] = studied(4)
        self.assertEqual(saved(history, new), [FOLLOW])

    def test_demonstrate_follow_compare_ask(self):
        history = studied(1, 2) + helped(4, "산책·운동", situation="휴식")
        new = rec("과제", "공부", "불안", date=day(5))
        self.assertEqual(saved(history, new), [DEMO, FOLLOW, COMPARE, ASK])


class FirstSituationTest(unittest.TestCase):
    """요구 8: 처음 겪는 상황에서는 되묻기나 가만히 있기만."""

    CASES = (
        ({}, [ASK]),
        ({"emotion": "불안"}, [DEMO, ASK]),
        ({"emotion": "불안", "reason": "처음이라"}, [DEMO]),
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
