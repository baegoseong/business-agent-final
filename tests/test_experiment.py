"""요구 6·7·30~40: 펫(에이전트)이 실험을 정하고, 결과를 보고 알고 있는 것을 고친다."""

import json
import os
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta

from pet.service import PetService
from pet.store import Store
from server import make_server
from tests.fakes import FakeAI
from tests.helpers import ASK, DEMO, IDLE, NOW, fields

CHECK = "확인하기"


class LoopTest(unittest.TestCase):
    """요구 40: 펫이 고르기 → 먼저 해 보이기 → [해 볼게] → 결과 3번 → 결론."""

    def setUp(self):
        self.ai = FakeAI(fail_choose=True)
        self.service = PetService(Store(None), self.ai)
        self.number = 0

    def save(self, emotion, action=None, situation="일·알바"):
        self.number += 1
        values = fields(situation, action, emotion, date=f"2026-12-{self.number:02d}", reason="일이 많아서")
        return self.service.save_record(values, "일기", NOW + timedelta(days=self.number))

    def test_one_full_round(self):
        for outcome in ("나아졌어", "나아졌어", "그대로였어"):
            offered = self.save("불안")
            self.assertEqual(offered["decision"]["choice"], DEMO)
            self.assertEqual(offered["reaction"]["question"]["action"], "산책·운동")
            self.assertEqual(offered["reaction"]["expression"], "불안")
            self.assertEqual(offered["reaction"]["question"]["kind"], "trial")
            self.service.answer_trial("불안", "산책·운동", "해 볼게", NOW)

            # 오늘 일기에 먼저 반응하고, 기다리는 실험은 덧붙여 묻는다.
            asked = self.save("기쁨", situation="휴식")
            self.assertNotEqual(asked["decision"]["choice"], CHECK)
            question = asked["decision"]["followup"]
            self.assertEqual(question["kind"], "result")
            result = self.service.answer_result(question["trial_id"], outcome, NOW)

        self.assertEqual(result["conclusion"], "도움이 됐다")
        book = self.service.experiment_notebook()
        anxious = next(e for e in book["emotions"] if e["emotion"] == "불안")
        self.assertEqual([r["action"] for r in anxious["known"]], ["산책·운동"])
        self.assertEqual((anxious["known"][0]["good"], anxious["known"][0]["bad"]), (2, 1))
        self.assertIsNone(book["pending"])
        self.assertEqual(self.ai.count("choose"), 0)  # 요구 6: AI는 고르지 않는다.

    def test_a_new_diary_with_the_action_closes_the_trial(self):
        self.service.answer_helps("피곤", "눕기·자기", NOW)
        self.save("피곤")
        self.service.answer_trial("피곤", "눕기·자기", "해 볼게", NOW)
        done = self.save("편안", "눕기·자기")
        self.assertEqual(done["decision"]["choice"], CHECK)
        self.assertIsNone(done["reaction"]["question"])
        self.assertEqual(done["reaction"]["pose"], "눕기·자기")
        self.assertIn("두 번만 더", done["decision"]["plan"])
        self.assertIsNone(self.service.experiment_notebook()["pending"])

    def test_today_comes_first(self):
        self.service.answer_trial("불안", "눕기·자기", "해 볼게", NOW)
        values = fields("휴식", "기타", "기쁨", reason="강아지를 만져서")
        saved = self.service.save_record(values, "강아지를 보고 만지니까 행복해졌다", NOW)
        self.assertEqual(saved["decision"]["choice"], "기억하기")
        self.assertIn("강아지를 만져서", saved["decision"]["insight"])
        self.assertEqual(saved["decision"]["followup"]["text"], "참, 지난번에 눕기를 해 보기로 했었지. 어땠더라?")

    def test_no_new_trial_while_one_is_waiting(self):
        self.service.answer_helps("불안", "먹기", NOW)
        self.service.answer_trial("불안", "먹기", "해 볼게", NOW)
        saved = self.save("불안")
        self.assertEqual(saved["decision"]["choice"], DEMO)  # 제안은 하지만
        self.assertIsNone(saved["reaction"]["question"])  # 새 실험은 묻지 않는다.
        self.assertIsNotNone(saved["decision"]["followup"])

    def test_check_on_open(self):
        self.service.answer_helps("우울", "사람 만나기", NOW)
        self.service.answer_trial("우울", "사람 만나기", "해 볼게", NOW)
        opened = self.service.open_app(NOW)
        self.assertEqual(opened["decision"]["choice"], CHECK)
        self.assertEqual(opened["reaction"]["question"]["options"], ["나아졌어", "그대로였어", "못 했어"])

    def test_skip_then_pick_another(self):
        """[다른 걸 할래]라고 하면 그 행동은 빼고 펫이 다른 것을 고른다."""
        self.service.answer_helps("짜증", "먹기", NOW)
        first = self.save("짜증")
        self.assertEqual(first["reaction"]["question"]["action"], "먹기")
        skipped = self.service.answer_trial("짜증", "먹기", "다른 걸 할래", NOW)
        self.assertEqual(skipped["next"]["action"], "산책·운동")  # 펫이 바로 다음 후보를 고른다
        self.assertTrue(skipped["next"]["plan"].startswith("이번엔 산책을 해 보기로 했어."))
        again = self.save("짜증")
        self.assertEqual(again["decision"]["choice"], DEMO)
        self.assertNotEqual(again["reaction"]["question"]["action"], "먹기")

    def test_one_trial_at_a_time(self):
        self.service.answer_trial("불안", "먹기", "해 볼게", NOW)
        with self.assertRaises(ValueError):
            self.service.answer_trial("불안", "산책·운동", "해 볼게", NOW)

    def test_could_not_try_is_not_a_result(self):
        trial = self.service.answer_trial("불안", "먹기", "해 볼게", NOW)
        result = self.service.answer_result(trial["id"], "못 했어", NOW)
        self.assertEqual(result["outcome"], "none")
        anxious = self.service.experiment_notebook()["emotions"][0]
        self.assertEqual(anxious["known"] + anxious["learning"], [])

    def test_wrong_answers(self):
        with self.assertRaises(ValueError):
            self.service.answer_helps("기쁨", "먹기", NOW)
        with self.assertRaises(ValueError):
            self.service.answer_helps("불안", "기타", NOW)
        with self.assertRaises(ValueError):
            self.service.answer_trial("불안", "먹기", "응", NOW)
        with self.assertRaises(ValueError):
            self.service.answer_result("a99", "나아졌어", NOW)


class ResultTextTest(unittest.TestCase):
    """요구 36: 결과를 글로 답하면 AI가 기분을 읽는다."""

    def service(self, emotion):
        ai = FakeAI(extract={"situation": "기타", "emotion": emotion, "action": None, "time_slot": "밤",
                             "reason": None, "planned": False})
        service = PetService(Store(None), ai)
        trial = service.answer_trial("불안", "눕기·자기", "해 볼게", NOW)
        return service, trial["id"]

    def test_good_feeling_means_it_helped(self):
        service, trial_id = self.service("편안")
        result = service.answer_result_text(trial_id, "30분 누워 있었더니 좀 괜찮아졌어", NOW)
        self.assertEqual((result["understood"], result["outcome"]), (True, "good"))
        saved = [a for a in service.store.answers if a["kind"] == "result"]
        self.assertEqual(saved[0]["text"], "30분 누워 있었더니 좀 괜찮아졌어")

    def test_bad_feeling_means_it_did_not(self):
        service, trial_id = self.service("피곤")
        self.assertEqual(service.answer_result_text(trial_id, "누워도 계속 피곤했어", NOW)["outcome"], "bad")

    def test_unclear_asks_for_a_button(self):
        service, trial_id = self.service(None)
        self.assertEqual(service.answer_result_text(trial_id, "음", NOW),
                         {"understood": False, "reason": "unclear"})
        self.assertIsNotNone(service.experiment_notebook()["pending"])

    def test_without_ai(self):
        service = PetService(Store(None))
        trial = service.answer_trial("불안", "먹기", "해 볼게", NOW)
        self.assertEqual(service.answer_result_text(trial["id"], "좋았어", NOW),
                         {"understood": False, "reason": "off"})


class ForeseeTest(unittest.TestCase):
    """예측하기는 늘 하던 행동과 그 뒤의 기분을 내다본다."""

    def open_with(self, emotion, answers=()):
        service = PetService(Store(None))
        for number in (1, 2, 3):
            service.save_record(fields("발표·시험", "공부", emotion, date=f"2026-11-0{number}",
                                       reason="시험"), "일기", NOW)
        service.save_record(fields("발표·시험", date="2026-12-17", planned=True), "다음 주 시험", NOW)
        for answer in answers:
            answer(service)
        return service.open_app(NOW)

    def test_tired_after_every_time(self):
        opened = self.open_with("피곤")
        self.assertEqual(opened["decision"]["choice"], "예측하기")
        self.assertEqual(opened["decision"]["insight"],
                         "12월 17일에 시험이 있지. 시험이나 발표 때마다 공부를 했는데, 3번 중 3번은 그 뒤에 지쳤어.")
        self.assertEqual(opened["decision"]["mirror"], {"when": "시험이 다가오면", "me": "공부하다 지쳐 버려…"})
        self.assertEqual(opened["reaction"]["speech"], "이번엔 좀 다를 수 있을까?")
        question = opened["reaction"]["question"]
        self.assertEqual(question["text"], "이번 시험 때도 공부하다 지칠 것 같아?")
        self.assertEqual(question["next"]["emotion"], "피곤")
        self.assertIsNone(question["next"]["action"])
        self.assertTrue(question["next"]["ask"])

    def test_knows_what_helps_when_tired(self):
        opened = self.open_with("피곤", [lambda s: s.answer_helps("피곤", "산책·운동", NOW)])
        self.assertEqual(opened["reaction"]["question"]["next"]["action"], "산책·운동")

    def test_fine_after_every_time(self):
        opened = self.open_with("편안")
        self.assertEqual(opened["reaction"]["question"]["text"], "이번 시험 때도 공부하면 괜찮을 것 같아?")
        self.assertNotIn("next", opened["reaction"]["question"])


class PredictionTextTest(unittest.TestCase):
    """요구 11: 예측에는 글로 답한다."""

    def service(self, action):
        ai = FakeAI(extract={"situation": "발표·시험", "emotion": None, "action": action, "time_slot": "밤",
                             "reason": None, "planned": False})
        return PetService(Store(None), ai)

    def answer(self, service, text, emotion="피곤"):
        return service.answer_prediction_text("발표·시험", "공부", "r1", text, emotion, NOW)

    def test_same_action_is_yes(self):
        service = self.service("공부")
        self.assertEqual(self.answer(service, "이번에도 밤새 공부할 듯"),
                         {"understood": True, "answer": "맞아", "action": "공부", "trial": False})
        self.assertEqual(service.store.answers[-1]["text"], "이번에도 밤새 공부할 듯")

    def test_other_action_is_no_and_becomes_a_trial(self):
        service = self.service("산책·운동")
        result = self.answer(service, "중간중간 산책하면서 쉬어 볼래")
        self.assertEqual((result["answer"], result["trial"]), ("아니야", True))
        self.assertEqual(service.experiment_notebook()["pending"], {"emotion": "피곤", "action": "산책·운동"})

    def test_unclear(self):
        self.assertEqual(self.answer(self.service(None), "모르겠어"), {"understood": False, "reason": "unclear"})

    def test_own_words(self):
        service = self.service("기타")
        result = self.answer(service, "노래방 가서 스트레스를 풀고 와야겠어.")
        self.assertEqual(result, {"understood": True, "answer": "아니야",
                                  "action": "노래방 가서 스트레스를 풀고 와야겠어", "trial": True})


class SuggestWordsTest(unittest.TestCase):
    def test_says_why_in_plain_words(self):
        service = PetService(Store(None))
        service.store.add_records([
            {**fields("기타", None, "불안", date="2026-11-01"), "diary": "고민"},
            {**fields("기타", "산책·운동", "편안", date="2026-11-01"), "diary": "고민"},
        ])
        plan = service.save_record(fields("기타", None, "불안", reason="집 고민"), "고민돼", NOW)["decision"]["plan"]
        self.assertEqual(plan, "이번엔 산책을 해 보기로 했어. 전에 불안할 때 산책했더니 괜찮아졌거든.")


class ActionTextTest(unittest.TestCase):
    def test_reads_an_action(self):
        ai = FakeAI(extract={"situation": "기타", "emotion": None, "action": "청소·정리", "time_slot": "밤",
                             "reason": None, "planned": False})
        self.assertEqual(PetService(Store(None), ai).read_action("방 정리할래", NOW),
                         {"understood": True, "action": "청소·정리", "own": False})

    def test_other_is_my_own_words(self):
        """목록에 없는 행동은 내가 쓴 말 그대로 받는다."""
        ai = FakeAI(extract={"situation": "기타", "emotion": None, "action": "기타", "time_slot": "밤",
                             "reason": None, "planned": False})
        self.assertEqual(PetService(Store(None), ai).read_action("노래방 가서 스트레스 풀래!", NOW),
                         {"understood": True, "action": "노래방 가서 스트레스 풀래", "own": True})

    def test_short_name_from_the_ai(self):
        """AI가 붙인 짧은 이름이 있으면 그것을 쓴다."""
        ai = FakeAI(extract={"scenes": [{"situation": "기타", "emotion": None, "action": "기타", "time_slot": "밤",
                                         "reason": None, "planned": False, "what": "노래방 가기"}]})
        self.assertEqual(PetService(Store(None), ai).read_action("이번에는 노래방에 가서 스트레스를 풀어야겠어", NOW),
                         {"understood": True, "action": "노래방 가기", "own": True})

    def test_nothing_to_do_is_unclear(self):
        ai = FakeAI(extract={"situation": "기타", "emotion": None, "action": None, "time_slot": "밤",
                             "reason": None, "planned": False})
        self.assertEqual(PetService(Store(None), ai).read_action("모르겠어", NOW),
                         {"understood": False, "reason": "unclear"})

    def test_own_words_go_through_a_whole_round(self):
        service = PetService(Store(None))
        service.answer_helps("짜증", "노래방 가기", NOW)
        saved = service.save_record(fields("일·알바", None, "짜증", reason="손님"), "일기", NOW)
        self.assertEqual(saved["decision"]["choice"], DEMO)
        self.assertEqual(saved["reaction"]["question"]["action"], "노래방 가기")
        self.assertEqual(saved["reaction"]["pose"], "기본")
        trial = service.answer_trial("짜증", "노래방 가기", "해 볼게", NOW)
        service.answer_result(trial["id"], "나아졌어", NOW)
        row = service.experiment_notebook()["emotions"][2]["learning"][0]
        self.assertEqual((row["action"], row["good"]), ("노래방 가기", 1))


class ReadingTest(unittest.TestCase):
    """요구 41: AI가 읽은 일기의 마음과 거울 제목, 속말."""

    def test_keeps_good_values(self):
        from pet.extraction import sanitize_reading
        reading = sanitize_reading({"heart": "자책", "title": {"when": "마지막 시험이 끝났는데",
                                                              "me": "실수 하나에 나를 탓하고 있어"},
                                    "inner": "그래도 끝까지 해냈잖아…"})
        self.assertEqual(reading, {"heart": "자책",
                                   "title": {"when": "마지막 시험이 끝났는데", "me": "실수 하나에 나를 탓하고 있어"},
                                   "inner": "그래도 끝까지 해냈잖아…"})

    def test_drops_advice_long_or_unknown(self):
        from pet.extraction import sanitize_reading
        reading = sanitize_reading({"heart": "슬픔", "title": {"when": "시험 끝나고", "me": "힘내! 다음엔 잘할 거야"},
                                    "inner": "가" * 31})
        self.assertEqual(reading, {"heart": None, "title": None, "inner": None})

    def exam_day(self, reading):
        ai = FakeAI(extract={"heart": reading.get("heart"), "title": reading.get("title"), "inner": reading.get("inner"),
                             "scenes": [{"situation": "발표·시험", "emotion": "우울", "action": None,
                                         "time_slot": "저녁", "reason": "계산 실수", "planned": False}]})
        service = PetService(Store(None), ai)
        service.save_record(fields("발표·시험", "사람 만나기", "기쁨", date="2026-11-20"), "시험 끝나고 친구랑 놀았다", NOW)
        service.answer_helps("우울", None, NOW)
        return service.tell("마지막 시험에서 실수해서 한심하고 우울해", "2026-12-17", NOW)

    def test_self_blame_recalls_a_good_day(self):
        saved = self.exam_day({"heart": "자책", "title": {"when": "마지막 시험이 끝났는데",
                                                         "me": "실수 하나에 나를 탓하고 있어"},
                               "inner": "그래도 끝까지 해냈잖아…"})
        decision = saved["decision"]
        self.assertEqual(decision["choice"], "기억하기")
        self.assertEqual(decision["heart"], "자책")
        self.assertEqual(decision["insight"], "시험이나 발표 때도 사람을 만난 날은 기분이 좋았지.")
        self.assertEqual(decision["plan"], "오늘은 나를 탓하기보다, 해낸 나를 챙겨 주고 싶어. "
                                           "이번엔 사람 만나기를 해 보기로 했어. 기분 좋았던 날에 했던 거니까.")
        self.assertEqual(decision["mirror"], {"when": "마지막 시험이 끝났는데", "me": "실수 하나에 나를 탓하고 있어"})
        self.assertEqual(saved["reaction"]["speech"], "그래도 끝까지 해냈잖아…")
        self.assertEqual(saved["reaction"]["question"]["kind"], "trial")
        self.assertEqual(saved["reaction"]["question"]["action"], "사람 만나기")

    def test_face_follows_today_and_both_reasons_show(self):
        """표정은 오늘의 나를 따르고, 고른 행동의 근거가 기억과 다르면 ②에 함께 보인다."""
        ai = FakeAI(extract={"heart": "자책", "scenes": [{"situation": "발표·시험", "emotion": "우울", "action": None,
                                                         "time_slot": "저녁", "reason": "말이 꼬여서",
                                                         "planned": False}]})
        service = PetService(Store(None), ai)
        service.save_record(fields("발표·시험", "공부", "기쁨", date="2026-11-20"), "공부를 마쳤다", NOW)
        service.store.add_records([
            {**fields("과제", None, "불안", date="2026-11-21"), "diary": "불안하다 걸었다"},
            {**fields("과제", "산책·운동", "편안", date="2026-11-21"), "diary": "불안하다 걸었다"},
        ])
        service.answer_helps("우울", None, NOW)
        saved = service.tell("발표에서 말이 꼬여서 나 때문에 점수가 깎인 것 같아", "2026-12-08", NOW)
        self.assertEqual(saved["reaction"]["expression"], "우울")
        self.assertEqual(saved["reaction"]["question"]["action"], "산책·운동")
        self.assertEqual(saved["decision"]["insight"], "시험이나 발표 때도 공부를 마친 날은 기분이 좋았지. "
                                                       "불안할 때 산책을 하고 나아진 적도 있었어.")

    def test_without_a_title_uses_set_words(self):
        decision = self.exam_day({"heart": "자책"})["decision"]
        self.assertEqual(decision["mirror"], {"when": "오늘은", "me": "자꾸 나를 탓하게 돼"})

    def test_other_hearts_keep_the_usual_order(self):
        self.assertEqual(self.exam_day({"heart": "걱정"})["decision"]["choice"], DEMO)


class JournalTest(unittest.TestCase):
    """요구 43: 펫의 일지는 펫이 본 것 → 정한 것 → 한 것 → 기다리는 것을 최근 것부터 보여 준다."""

    def test_a_round_is_written_down(self):
        service = PetService(Store(None))
        saved = service.save_record(fields("일·알바", None, "짜증", reason="손님", date="2026-12-01"), "짜증", NOW)
        action = saved["reaction"]["question"]["action"]
        service.answer_trial("짜증", action, "해 볼게", NOW + timedelta(minutes=1))
        trial = service.store.answers[-1]
        service.answer_result(trial["id"], "나아졌어", NOW + timedelta(minutes=2))
        entries = service.agent_journal()["entries"]

        self.assertEqual([e["who"] for e in entries], ["me", "me", "pet"])  # 최근 것부터
        pet = entries[-1]
        self.assertEqual(pet["saw"], "일·알바 때, 기분 짜증, 한 일 없음")
        self.assertIn("골랐어", pet["decided"])
        self.assertTrue(pet["did"].startswith(f"이번엔 {action[:2]}"))
        started = entries[1]
        self.assertEqual(started["saw"], "내 답: 해 볼게")
        from pet.judgement import talk
        self.assertEqual(started["waiting"], f"짜증 날 때 {talk(action)} 결과")
        self.assertEqual(entries[0]["saw"], "내 답: 나아졌어")

    def test_empty(self):
        self.assertEqual(PetService(Store(None)).agent_journal(), {"entries": []})


class MirrorEvaluationTest(unittest.TestCase):
    """요구 42: 가상 일기 10개 점검표."""

    def test_fixture_and_run(self):
        from pet.evaluation import run_mirror
        from tests.test_acceptance import load
        cases = load("mirror_cases.json")
        self.assertEqual(len(cases), 10)
        ai = FakeAI(extract={"heart": "자책", "title": {"when": "시험 끝나고", "me": "나를 탓하고 있어"},
                             "inner": "그래도 해냈어", "situation": "기타", "emotion": None, "action": None,
                             "time_slot": None, "reason": None, "planned": False})
        rows = run_mirror(cases, ai)
        self.assertEqual([r["heart_ok"] for r in rows][:2], [True, False])
        self.assertTrue(all(r["title_ok"] and r["inner_ok"] for r in rows))


class StepsTest(unittest.TestCase):
    """요구 7·31·32: 고를 때까지 살핀 단계와 까닭, 알아챈 것과 정한 것을 남긴다."""

    def test_the_trace_stops_at_the_choice(self):
        service = PetService(Store(None))
        result = service.save_record(fields("과제", None, "불안", reason="마감"), "일기", NOW)
        decision = result["decision"]
        self.assertEqual(decision["decided_by"], "agent")
        steps = decision["steps"]
        self.assertEqual([s["hit"] for s in steps], [False] * (len(steps) - 1) + [True])
        self.assertEqual(steps[-1]["choice"], decision["choice"])
        # 이번 일기와 상관없는 단계는 속마음이 비어 화면에 보이지 않는다.
        self.assertEqual(steps[1]["note"], "")
        self.assertTrue(steps[-1]["note"])
        self.assertEqual(decision["insight"], steps[-1]["note"].removeprefix("근데 "))
        self.assertTrue(decision["then"].startswith("그래서"))
        self.assertTrue(decision["plan"])
        for text in [decision["insight"], decision["plan"], decision["then"]]:
            self.assertNotIn("요.", text)  # 펫의 반말


class SamePetDifferentNotebookTest(unittest.TestCase):
    """요구 39: 같은 일기라도 실험 노트가 다르면 펫이 다르게 행동한다."""

    def test_same_diary(self):
        quiet = PetService(Store(None))
        quiet.answer_helps("불안", None, NOW)
        told = PetService(Store(None))
        told.answer_helps("불안", "청소·정리", NOW)
        values = fields("과제", None, "불안", reason="마감")
        quiet_pick = quiet.save_record(dict(values), "일기", NOW)["reaction"]["question"]["action"]
        told_pick = told.save_record(dict(values), "일기", NOW)["reaction"]["question"]["action"]
        self.assertEqual((quiet_pick, told_pick), ("산책·운동", "청소·정리"))


class WelcomeTest(unittest.TestCase):
    """앱을 열었는데 할 일이 없으면 며칠 만에 왔는지 말하고 지난번에 기억해 둔 것을 짚는다."""

    def open_after(self, days, **values):
        service = PetService(Store(None))
        record = fields("기타", None, "기쁨", date="2026-11-29", reason="방 구조가 마음에 들어서")
        record.update(values)
        service.save_record(record, "일기", NOW)
        return service.open_app(datetime(2026, 11, 29) + timedelta(days=days, hours=14))

    def test_days_later(self):
        opened = self.open_after(4)
        decision = opened["decision"]
        self.assertEqual(decision["choice"], IDLE)
        self.assertEqual(decision["welcome"], {"days": 4, "date": "2026-11-29"})
        self.assertEqual(decision["insight"], "지난번엔 방 구조가 마음에 들어서 기분이 좋았지.")
        self.assertEqual(decision["plan"], "그동안 어땠는지 들려줄래?")
        self.assertEqual(opened["reaction"]["speech"], "그동안 어땠더라?")
        self.assertEqual(decision["mirror"], {"when": "4일 만에", "me": "다시 일기장을 펼쳤어"})
        self.assertEqual(opened["reaction"]["expression"], "기쁨")
        self.assertIn("4일 만에 왔네.", [s["note"] for s in decision["steps"]])

    def test_same_day(self):
        decision = self.open_after(0)["decision"]
        self.assertEqual(decision["welcome"]["days"], 0)
        self.assertEqual(decision["plan"], "더 들려줄 게 있으면 언제든 말해 줘.")

    def test_bad_feeling_without_reason(self):
        decision = self.open_after(2, emotion="불안", reason=None)["decision"]
        self.assertEqual(decision["insight"], "지난번엔 불안했지.")

    def test_first_time(self):
        opened = PetService(Store(None)).open_app(NOW)
        self.assertEqual(opened["decision"]["welcome"], {"days": None, "date": None})
        self.assertEqual(opened["reaction"]["speech"], "어떤 이야기부터 쓸까?")

    def test_something_to_do_comes_first(self):
        service = PetService(Store(None))
        service.answer_trial("불안", "먹기", "해 볼게", NOW)
        decision = service.open_app(NOW)["decision"]
        self.assertEqual(decision["choice"], CHECK)
        self.assertIsNone(decision["welcome"])


class ApiTest(unittest.TestCase):
    """실험 답과 실험 노트의 주소."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.data_path = os.path.join(folder, "pet.json")
        self.server = make_server(PetService(Store(self.data_path)), ai_enabled=False, port=0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data=data,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def test_answers_and_notebook(self):
        self.assertEqual(self.call("/api/answers/helps", {"emotion": "불안", "action": "먹기"})[0], 200)
        status, body = self.call("/api/answers/trial",
                                 {"emotion": "불안", "action": "먹기", "answer": "해 볼게"})
        self.assertEqual(status, 200)
        status, book = self.call("/api/notebook")
        self.assertEqual(book["pending"], {"emotion": "불안", "action": "먹기"})
        status, result = self.call("/api/answers/result",
                                   {"trial_id": body["answer"]["id"], "answer": "나아졌어"})
        self.assertEqual((status, result["outcome"]), (200, "good"))
        # 앱을 다시 시작해도 남는다(요구 17).
        self.assertEqual(len(Store(self.data_path).answers), 3)

    def test_bad_answer_is_400(self):
        status, body = self.call("/api/answers/result", {"trial_id": "a1", "answer": "몰라"})
        self.assertEqual(status, 400)
        self.assertIn("answer", body["error"])


if __name__ == "__main__":
    unittest.main()
