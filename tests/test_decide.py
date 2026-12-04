"""요구 6·7: 후보가 둘 이상일 때만 AI가 고르고, AI가 실패하면 정해 둔 순서로 고른다."""

import unittest

from pet import constants
from pet.judgement import decide, judge
from tests.fakes import FakeAI
from tests.helpers import (ASK, CHOICES, COMPARE, DEMO, FOLLOW, IDLE, PREDICT, TODAY,
                           day, rec)

ORDER = [ASK, PREDICT, DEMO, FOLLOW, COMPARE]
CONTEXT = {"trigger": "save", "new_record": None, "details": {}}
SENT_ITEMS = {"situation", "emotion", "action", "time_slot", "reason"}


class DecideCase(unittest.TestCase):
    def assert_reason(self, decision):
        self.assertIsInstance(decision["reason"], str)
        self.assertTrue(decision["reason"].strip())


class OrderTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(constants.CHOICES, CHOICES)
        self.assertEqual(constants.FALLBACK_ORDER, ORDER)


class SingleCandidateTest(DecideCase):
    def test_code_decides_without_calling_the_ai(self):
        for choice in CHOICES:
            with self.subTest(choice=choice):
                ai = FakeAI(choose={"choice": COMPARE, "reason": "가짜"})
                decision = decide([choice], ai, CONTEXT)
                self.assertEqual(decision["choice"], choice)
                self.assertEqual(decision["decided_by"], "code")
                self.assertEqual(ai.count("choose"), 0)
                self.assert_reason(decision)

    def test_without_ai(self):
        self.assertEqual(decide([FOLLOW], None, CONTEXT)["decided_by"], "code")

    def test_no_candidate_is_an_error(self):
        with self.assertRaises(ValueError):
            decide([], None, CONTEXT)


class AiChoiceTest(DecideCase):
    def test_the_ai_is_called_once_and_its_pick_wins(self):
        for candidates, pick in (([ASK, COMPARE], COMPARE),
                                 ([ASK, DEMO, FOLLOW, COMPARE], FOLLOW),
                                 ([PREDICT, FOLLOW], FOLLOW)):
            with self.subTest(candidates=candidates, pick=pick):
                ai = FakeAI(choose={"choice": pick, "reason": "이게 좋아 보여서"})
                decision = decide(list(candidates), ai, CONTEXT)
                self.assertEqual(decision["choice"], pick)
                self.assertEqual(decision["decided_by"], "ai")
                self.assertEqual(ai.count("choose"), 1)
                self.assertEqual(ai.calls[0][1][0], candidates)
                self.assert_reason(decision)


class FallbackTest(DecideCase):
    CASES = (
        ([FOLLOW, COMPARE], FOLLOW),
        ([ASK, COMPARE], ASK),
        ([PREDICT, FOLLOW], PREDICT),
        ([DEMO, FOLLOW], DEMO),
        ([ASK, DEMO], ASK),
        ([PREDICT, COMPARE], PREDICT),
        ([ASK, PREDICT], ASK),
        ([COMPARE, FOLLOW], FOLLOW),
        ([COMPARE, FOLLOW, DEMO], DEMO),
    )

    def broken_ais(self):
        return {
            "ai 없음": None,
            "AIError": FakeAI(fail_choose=True),
            "후보 밖의 선택": FakeAI(choose={"choice": IDLE, "reason": "가짜"}),
            "모르는 말": FakeAI(choose={"choice": "춤추기", "reason": "가짜"}),
        }

    def test_the_fixed_order_decides(self):
        for candidates, expected in self.CASES:
            for label, ai in self.broken_ais().items():
                with self.subTest(candidates=candidates, ai=label):
                    decision = decide(list(candidates), ai, CONTEXT)
                    self.assertEqual(decision["choice"], expected)
                    self.assertEqual(decision["decided_by"], "fallback")
                    self.assert_reason(decision)


class JudgeTest(DecideCase):
    def save_case(self):
        history = [rec("과제", "공부", "편안", date=day(1), diary="비밀원문-하나"),
                   rec("과제", "공부", "편안", date=day(2), diary="비밀원문-둘")]
        new = rec("과제", "공부", "불안", date=day(3), diary="비밀원문-셋")
        return history + [new], new

    def test_save_returns_candidates_decision_and_reaction(self):
        records, new = self.save_case()
        ai = FakeAI(choose={"choice": COMPARE, "reason": "견줘 보려고"})
        result = judge(records, [], trigger="save", ai=ai, new_record=new)
        self.assertEqual(result["candidates"], [ASK, DEMO, FOLLOW, COMPARE])
        self.assertEqual(result["decision"]["choice"], COMPARE)
        self.assertEqual(result["decision"]["decided_by"], "ai")
        self.assertEqual(result["reaction"]["choice"], COMPARE)
        self.assertEqual(ai.count("choose"), 1)

    def test_choose_gets_item_values_but_no_diary_text(self):
        records, new = self.save_case()
        ai = FakeAI(choose={"choice": ASK, "reason": "궁금해서"})
        judge(records, [], trigger="save", ai=ai, new_record=new)
        context = ai.calls[0][1][1]
        self.assertEqual(context["trigger"], "save")
        self.assertIsInstance(context["details"], dict)
        self.assertLessEqual(set(context["new_record"]), SENT_ITEMS)
        self.assertEqual(context["new_record"]["situation"], "과제")
        self.assertNotIn("비밀원문", repr(context))

    def test_open_has_no_new_record_in_the_context(self):
        records = [rec("과제", "공부", "편안", date=day(n), diary=f"비밀원문-{n}")
                   for n in (1, 2, 3)]
        records.append(rec("과제", date="2026-12-05", planned=True, diary="비밀원문-예정"))
        ai = FakeAI(choose={"choice": FOLLOW, "reason": "지금 이 시간이라"})
        result = judge(records, [], trigger="open", ai=ai, today=TODAY, time_slot="낮")
        self.assertEqual(result["candidates"], [PREDICT, FOLLOW])
        self.assertEqual(result["decision"]["choice"], FOLLOW)
        context = ai.calls[0][1][1]
        self.assertEqual(context["trigger"], "open")
        self.assertIsNone(context["new_record"])
        self.assertNotIn("비밀원문", repr(context))

    def test_open_with_nothing_to_do(self):
        ai = FakeAI(choose={"choice": FOLLOW, "reason": "가짜"})
        result = judge([], [], trigger="open", ai=ai, today=TODAY, time_slot="낮")
        self.assertEqual(result["candidates"], [IDLE])
        self.assertEqual(result["decision"]["decided_by"], "code")
        self.assertEqual(result["reaction"]["choice"], IDLE)
        self.assertEqual(ai.count("choose"), 0)


if __name__ == "__main__":
    unittest.main()
