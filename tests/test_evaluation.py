"""요구 21: 일기 20개의 상황·감정·행동 60개 항목 중 48개 이상을 맞히면 합격.

여기서는 가짜 AI로 채점 함수만 확인한다. 실제 AI의 성적은 evaluate_ai.py로 잰다.
"""

import copy
import json
import unittest
from pathlib import Path

from pet.ai_client import AIError
from pet.evaluation import run_pets, score_extraction
from tests.fakes import FakeAI
from tests.helpers import ACTIONS, ASK, EMOTIONS, IDLE, SITUATIONS

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ITEMS = ("situation", "emotion", "action")


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class CasesTest(unittest.TestCase):
    def test_twenty_diaries_with_known_answers(self):
        cases = load("extraction_cases.json")
        self.assertEqual(len(cases), 20)
        self.assertEqual(len({case["diary"] for case in cases}), 20)
        # 감정이 드러나지 않는 일기는 감정 칸을 비운다. 청소·정리는 나중에 더한 행동이다.
        allowed = {"situation": SITUATIONS, "emotion": [*EMOTIONS, None], "action": [*ACTIONS, "청소·정리"]}
        for case in cases:
            with self.subTest(diary=case["diary"]):
                self.assertTrue(case["diary"].strip())
                self.assertEqual(set(case["expected"]), set(ITEMS))
                for key in ITEMS:
                    self.assertIn(case["expected"][key], allowed[key])
                self.assertIn(case["source"],
                              ("사용자 작성", "AI 작성, 사용자 검토", "AI 작성"))


class ScoreExtractionTest(unittest.TestCase):
    def setUp(self):
        self.cases = load("extraction_cases.json")

    def score(self, wrong=0, failing=0, wrong_value=None):
        """앞에서부터 wrong칸을 틀리고, 뒤에서부터 failing편은 AIError를 낸다."""
        answers = {case["diary"]: dict(case["expected"]) for case in self.cases}
        for number in range(wrong):
            diary = self.cases[number // 3]["diary"]
            answers[diary][ITEMS[number % 3]] = wrong_value
        broken = {case["diary"] for case in self.cases[len(self.cases) - failing:]}

        def extract(diary, today):
            if diary in broken:
                raise AIError("가짜 실패")
            return dict(answers[diary])

        return score_extraction(self.cases, FakeAI(extract=extract))

    def test_all_correct(self):
        self.assertEqual(self.score(), {"correct": 60, "total": 60, "passed": True})

    def test_48_passes_and_47_fails(self):
        self.assertEqual(self.score(wrong=12), {"correct": 48, "total": 60, "passed": True})
        self.assertEqual(self.score(wrong=13), {"correct": 47, "total": 60, "passed": False})

    def test_a_value_outside_the_list_is_wrong(self):
        self.assertEqual(self.score(wrong=3, wrong_value="행복")["correct"], 57)

    def test_a_failed_diary_loses_all_three(self):
        self.assertEqual(self.score(failing=4), {"correct": 48, "total": 60, "passed": True})
        self.assertEqual(self.score(failing=5), {"correct": 45, "total": 60, "passed": False})


class PetThresholdTest(unittest.TestCase):
    """요구 23: 펫마다 8번 이상이면 합격."""

    def report(self, misses):
        spec = copy.deepcopy(load("pet_pairs.json"))
        name = spec["pets"][0]["name"]
        for diary in spec["diaries"][:misses]:
            diary["expected"][name] = ASK if diary["expected"][name] == IDLE else IDLE
        return run_pets(spec, FakeAI(fail_choose=True))[name]

    def test_eight_of_ten_passes(self):
        self.assertEqual(self.report(2), {"matched": 8, "total": 10, "passed": True})

    def test_seven_of_ten_fails(self):
        self.assertEqual(self.report(3), {"matched": 7, "total": 10, "passed": False})


if __name__ == "__main__":
    unittest.main()
