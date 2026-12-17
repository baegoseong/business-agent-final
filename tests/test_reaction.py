"""요구 9·14·15: 자세, 표정, 짧은 말, 근거 일기."""

import unittest

from pet.experiment import EXPLORE

from pet import constants
from pet.reaction import build_reaction
from pet.records import pose_of
from pet.service import PetService
from pet.store import Store
from tests.helpers import (ACTIONS, ASK, COMPARE, DEMO, EMOTIONS, FOLLOW, IDLE, NOW,
                           PREDICT, TODAY, day, fields, rec)

POSES = ["폰 보기", "눕기·자기", "먹기", "공부", "산책·운동", "사람 만나기", "쇼핑", "청소·정리", "기본"]
EXPRESSIONS = EMOTIONS + ["기본"]


def ids(*records):
    return sorted(record["id"] for record in records)


def studied(*days, emotion="편안", **extra):
    return [rec("과제", "공부", emotion, date=day(number), **extra) for number in days]


class PoseTest(unittest.TestCase):
    def test_eight_poses_basic_pose_and_seven_expressions(self):
        """요구 15: 행동 8가지의 자세와 기본 자세."""
        self.assertEqual(constants.POSES, POSES)
        self.assertEqual(len(set(constants.POSES)), 9)
        self.assertEqual(constants.EXPRESSIONS, EXPRESSIONS)

    def test_eight_actions_have_their_own_pose(self):
        for action in ACTIONS[:8]:
            with self.subTest(action=action):
                self.assertEqual(pose_of(action), action)

    def test_etc_and_nothing_use_the_basic_pose(self):
        self.assertEqual(pose_of("기타"), "기본")
        self.assertEqual(pose_of(None), "기본")


class ReactionCase(unittest.TestCase):
    def assert_short(self, text):
        self.assertIsInstance(text, str)
        self.assertGreaterEqual(len(text), 1)
        self.assertLessEqual(len(text), 30)

    def assert_shape(self, reaction, choice):
        self.assertEqual(reaction["choice"], choice)
        self.assertIn(reaction["pose"], POSES)
        self.assertIn(reaction["expression"], EXPRESSIONS)
        self.assert_short(reaction["speech"])
        self.assertIsInstance(reaction["evidence_ids"], list)
        if reaction["question"] is not None:
            self.assert_short(reaction["question"]["text"])

    def on_save(self, choice, records, new):
        reaction = build_reaction(choice, records, [], trigger="save", new_record=new)
        self.assert_shape(reaction, choice)
        return reaction

    def on_open(self, choice, records, time_slot="낮"):
        reaction = build_reaction(choice, records, [], trigger="open",
                                  today=TODAY, time_slot=time_slot)
        self.assert_shape(reaction, choice)
        return reaction


class FollowReactionTest(ReactionCase):
    def test_copies_the_action_and_the_emotion(self):
        records = studied(1, 2, 3)
        reaction = self.on_save(FOLLOW, records, records[-1])
        self.assertEqual(reaction["pose"], "공부")
        self.assertEqual(reaction["expression"], "편안")
        self.assertEqual(sorted(reaction["evidence_ids"]), ids(*records))
        self.assertIsNone(reaction["question"])

    def test_follows_the_pattern_of_the_new_record(self):
        walks = [rec("휴식", "산책·운동", "기쁨", date=day(n)) for n in (1, 2, 3, 4)]
        study = studied(5, 6, 7)
        reaction = self.on_save(FOLLOW, walks + study, study[-1])
        self.assertEqual(reaction["pose"], "공부")
        self.assertEqual(sorted(reaction["evidence_ids"]), ids(*study))

    def test_expression_is_the_most_frequent_emotion(self):
        records = studied(1, emotion="불안") + studied(2, 3)
        self.assertEqual(self.on_save(FOLLOW, records, records[-1])["expression"], "편안")

    def test_expression_tie_follows_the_emotion_list(self):
        records = (studied(1, emotion="편안") + studied(2, emotion="기쁨")
                   + studied(3, emotion=None))
        self.assertEqual(self.on_save(FOLLOW, records, records[-1])["expression"], "기쁨")

    def test_basic_expression_without_emotion(self):
        records = studied(1, 2, 3, emotion=None)
        self.assertEqual(self.on_save(FOLLOW, records, records[-1])["expression"], "기본")

    def test_etc_action_uses_the_basic_pose(self):
        records = [rec("휴식", "기타", "편안", date=day(n)) for n in (1, 2, 3)]
        self.assertEqual(self.on_save(FOLLOW, records, records[-1])["pose"], "기본")

    def test_on_open_uses_only_the_current_time_slot(self):
        noon = studied(1, 2, 3, time_slot="낮")
        night = [rec("과제", "폰 보기", "불안", date=day(n), time_slot="밤") for n in (4, 5, 6)]
        reaction = self.on_open(FOLLOW, noon + night, "밤")
        self.assertEqual(reaction["pose"], "폰 보기")
        self.assertEqual(reaction["expression"], "불안")
        self.assertEqual(sorted(reaction["evidence_ids"]), ids(*night))

    def test_on_open_the_pattern_with_more_days_wins(self):
        walks = [rec("휴식", "산책·운동", "기쁨", date=day(n)) for n in (1, 2, 3, 4)]
        reaction = self.on_open(FOLLOW, walks + studied(5, 6, 7))
        self.assertEqual(reaction["pose"], "산책·운동")


class PredictReactionTest(ReactionCase):
    def plan(self, situation="과제", date="2026-12-10"):
        return rec(situation, date=date, planned=True)

    def test_asks_whether_it_will_happen(self):
        history = studied(1, 2, 3)
        new = self.plan()
        reaction = self.on_save(PREDICT, history + [new], new)
        question = reaction["question"]
        self.assertEqual(question["kind"], "prediction")
        self.assertEqual(question["situation"], "과제")
        self.assertEqual(question["action"], "공부")
        self.assertEqual(question["planned_record_id"], new["id"])
        self.assertEqual(sorted(reaction["evidence_ids"]), ids(*history))

    def test_on_open_takes_the_earliest_upcoming_date(self):
        later = self.plan(date="2026-12-09")
        sooner = self.plan(date="2026-12-05")
        reaction = self.on_open(PREDICT, studied(1, 2, 3) + [later, sooner])
        self.assertEqual(reaction["question"]["planned_record_id"], sooner["id"])

    def test_on_open_same_date_takes_the_first_saved(self):
        first = self.plan(date="2026-12-05")
        second = self.plan(date="2026-12-05")
        reaction = self.on_open(PREDICT, studied(1, 2, 3) + [first, second])
        self.assertEqual(reaction["question"]["planned_record_id"], first["id"])

    def test_on_open_skips_a_plan_that_cannot_be_predicted(self):
        no_pattern = self.plan("휴식", "2026-12-04")
        has_pattern = self.plan("과제", "2026-12-05")
        reaction = self.on_open(PREDICT, studied(1, 2, 3) + [no_pattern, has_pattern])
        self.assertEqual(reaction["question"]["planned_record_id"], has_pattern["id"])

    def test_on_open_skips_a_past_plan(self):
        past = self.plan(date="2026-12-01")
        upcoming = self.plan(date="2026-12-05")
        reaction = self.on_open(PREDICT, studied(1, 2, 3) + [past, upcoming])
        self.assertEqual(reaction["question"]["planned_record_id"], upcoming["id"])


class AskReactionTest(ReactionCase):
    def ask(self, **extra):
        history = [rec("과제")]
        new = rec("과제", "공부", **extra)
        return self.on_save(ASK, history + [new], new), new

    def test_asks_only_the_emotion_when_it_is_missing(self):
        reaction, new = self.ask()
        self.assertEqual(reaction["question"]["kind"], "emotion")
        self.assertEqual(reaction["question"]["record_id"], new["id"])
        self.assertEqual(reaction["evidence_ids"], [])

    def test_asks_the_reason_of_a_bad_emotion(self):
        reaction, new = self.ask(emotion="우울")
        self.assertEqual(reaction["question"]["kind"], "reason")
        self.assertEqual(reaction["question"]["record_id"], new["id"])
        self.assertEqual(reaction["evidence_ids"], [])


class CompareReactionTest(ReactionCase):
    def test_shows_the_latest_good_and_the_latest_bad(self):
        old_good = rec("과제", emotion="편안", date=day(1))
        old_bad = rec("과제", emotion="불안", reason="마감", date=day(2))
        late_good = rec("과제", emotion="기쁨", date=day(3))
        new = rec("과제", emotion="짜증", reason="조원", date=day(4))
        reaction = self.on_save(COMPARE, [old_good, old_bad, late_good, new], new)
        self.assertEqual(sorted(reaction["evidence_ids"]), ids(late_good, new))
        self.assertIsNone(reaction["question"])

    def test_planned_record_is_never_evidence(self):
        good = rec("과제", emotion="편안", date=day(1))
        bad = rec("과제", emotion="불안", reason="마감", date=day(2))
        new = rec("과제", emotion="짜증", date="2026-12-10", planned=True)
        reaction = self.on_save(COMPARE, [good, bad, new], new)
        self.assertEqual(sorted(reaction["evidence_ids"]), ids(good, bad))


class DemonstrateReactionTest(ReactionCase):
    """요구 35: 실험 노트에서 그 감정일 때 해 볼 행동을 먼저 해 보이고 해 볼지 묻는다."""

    def scenes(self, number, action, after="편안", before="불안"):
        """같은 일기에서 힘든 장면 바로 다음에 행동을 한 장면."""
        first = rec("과제", None, before, date=day(number))
        second = rec("과제", action, after, date=day(number))
        first["entry"] = second["entry"] = first["id"]
        return [first, second]

    def demonstrate(self, history, answers=()):
        new = rec("과제", "폰 보기", "불안", reason="마감", date=day(20))
        reaction = build_reaction(DEMO, history + [new], list(answers), trigger="save", new_record=new)
        self.assert_shape(reaction, DEMO)
        return reaction

    def test_shows_the_action_that_helped_after_the_bad_feeling(self):
        history = self.scenes(1, "산책·운동")
        reaction = self.demonstrate(history)
        self.assertEqual(reaction["question"]["action"], "산책·운동")
        # 펫은 거울이라 표정과 자세는 오늘의 나(불안, 폰 보기)를 따른다.
        self.assertEqual((reaction["pose"], reaction["expression"]), ("폰 보기", "불안"))
        self.assertEqual(reaction["evidence_ids"], [history[1]["id"]])
        self.assertEqual(reaction["question"]["kind"], "trial")
        self.assertEqual(reaction["question"]["options"], ["해 볼게", "다른 걸 할래"])

    def test_more_good_results_win(self):
        history = self.scenes(1, "먹기") + self.scenes(2, "산책·운동") + self.scenes(3, "산책·운동")
        self.assertEqual(self.demonstrate(history)["question"]["action"], "산책·운동")

    def test_then_fewer_results_to_learn_more(self):
        history = self.scenes(1, "먹기") + self.scenes(2, "산책·운동") + self.scenes(3, "산책·운동", "피곤") \
            + self.scenes(4, "산책·운동")
        self.assertEqual(self.demonstrate(history)["question"]["action"], "먹기")

    def test_what_the_user_said_helps(self):
        answers = [{"id": "a1", "kind": "helps", "emotion": "불안", "action": "청소·정리"}]
        self.assertEqual(self.demonstrate([], answers)["question"]["action"], "청소·정리")


class IdleReactionTest(ReactionCase):
    def test_no_question_and_no_evidence(self):
        new = rec("과제", emotion="편안")
        reaction = self.on_save(IDLE, [new], new)
        self.assertEqual(reaction["evidence_ids"], [])
        self.assertIsNone(reaction["question"])


class EvidenceDiaryTest(unittest.TestCase):
    """요구 9: 근거가 된 일기를 함께 돌려준다."""

    def setUp(self):
        self.store = Store(None)
        self.service = PetService(self.store)

    def save(self, number, diary, **extra):
        values = {"situation": "과제", "action": "공부", "emotion": "편안", **extra}
        return self.service.save_record(fields(date=day(number), **values), diary, NOW)

    def assert_evidence_diaries(self, result):
        evidence_ids = result["reaction"]["evidence_ids"]
        self.assertTrue(evidence_ids)
        normal = {r["id"]: r for r in self.store.records if not r["planned"]}
        self.assertLessEqual(set(evidence_ids), set(normal))
        self.assertEqual(
            sorted(result["evidence"], key=lambda item: item["id"]),
            [{"id": i, "date": normal[i]["date"], "diary": normal[i]["diary"]}
             for i in sorted(evidence_ids)])

    def assert_no_evidence(self, result):
        self.assertEqual(result["reaction"]["evidence_ids"], [])
        self.assertEqual(result["evidence"], [])

    def test_follow_and_predict(self):
        self.save(1, "첫째 날 일기")
        self.save(2, "둘째 날 일기")
        followed = self.save(3, "셋째 날 일기")
        self.assertEqual(followed["decision"]["choice"], FOLLOW)
        self.assert_evidence_diaries(followed)
        predicted = self.service.save_record(
            fields("과제", date="2026-12-10", planned=True), "예정 일기", NOW)
        self.assertEqual(predicted["decision"]["choice"], PREDICT)
        self.assert_evidence_diaries(predicted)

    def test_compare_and_demonstrate(self):
        self.save(1, "산책한 날", action="산책·운동")
        # 불안한 장면 바로 다음에 산책하고 편안해진 일기(실험 노트의 결과 하나)
        self.store.add_records([
            {**fields("과제", None, "불안", date=day(1)), "diary": "불안하다 걸었다"},
            {**fields("과제", "산책·운동", "편안", date=day(1)), "diary": "불안하다 걸었다"},
        ])
        demonstrated = self.save(2, "힘든 날", action=None, emotion="불안", reason="마감")
        self.assertEqual(demonstrated["decision"]["choice"], DEMO)
        self.assert_evidence_diaries(demonstrated)
        for action in EXPLORE["피곤"]:  # 피곤할 때 펫이 고를 것이 남지 않게
            self.service.answer_trial("피곤", action, "다른 걸 할래", NOW)
        self.service.answer_helps("피곤", None, NOW)  # 해 볼 행동도 묻지 않게
        compared = self.save(3, "지친 날", action=None, emotion="피곤", reason="밤새서")
        self.assertEqual(compared["decision"]["choice"], COMPARE)
        self.assert_evidence_diaries(compared)

    def test_idle_and_ask(self):
        idle = self.save(1, "처음 일기")
        self.assertEqual(idle["decision"]["choice"], IDLE)
        self.assert_no_evidence(idle)
        asked = self.save(2, "감정 없는 일기", emotion=None)
        self.assertEqual(asked["decision"]["choice"], ASK)
        self.assert_no_evidence(asked)


if __name__ == "__main__":
    unittest.main()
