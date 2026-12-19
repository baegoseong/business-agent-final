"""힘든 날에는 완전히 새로운 것을 고르고, 좋은 날에는 그 일을 일정에 또 넣는다."""

import json
import re
import unittest
from datetime import datetime

from pet import ideas, joy
from pet.ai_client import AIError
from pet.notion import Notion
from pet.service import PetService
from pet.store import Store
from tests.fakes import FakeAI
from tests.test_planner import JOURNAL, SCHEDULE, FakeBoard
from tests.test_voice import ADVICE

NOW = datetime(2026, 12, 18, 18, 0)  # 금요일 저녁


def idea(name, mood="조용한", now=True, say=None, minutes=60):
    return {"name": name, "say": say or f"나 {name} 갈 준비 끝났어.", "minutes": minutes, "mood": mood, "now": now}


SAUNA, BUS, SONG = idea("찜질방 가기"), idea("종점까지 버스 타기", "움직이는"), idea("코인노래방 가기", "시끌벅적한")


def scene(emotion, action=None, what=None, situation="일·알바"):
    return {"situation": situation, "emotion": emotion, "action": action, "time_slot": "저녁", "reason": "상사 때문에",
            "planned": False, "what": what}


class ImaginingAI(FakeAI):
    def __init__(self, reading, thought):
        super().__init__(extract=reading)
        self.thought, self.asked = thought, []

    def imagine(self, diary, clock, tried):
        self.asked.append((diary, clock, tried))
        if isinstance(self.thought, Exception):
            raise self.thought
        return json.loads(json.dumps(self.thought))


class Base(unittest.TestCase):
    def setUp(self):
        self.board = FakeBoard()

    def write(self, service, diary):
        """일기를 쓰고 펫이 돌아올 때까지 기다린다. (저장한 답, 가장 최근 편지)"""
        result = service.tell(diary, None, NOW)
        if service._seeker:
            service._seeker.join(5)
        return result, (service.store.letters or [None])[-1]

    def pet(self, emotion, thought, **more):
        self.ai = ImaginingAI(scene(emotion, **more), thought)
        service = PetService(Store(None), self.ai)
        service.notion = Notion("secret", SCHEDULE, JOURNAL, transport=self.board, background=False)
        return service


class NewIdeaTest(Base):
    def test_picks_a_brand_new_thing_not_from_the_past(self):
        service = self.pet("짜증", {"ideas": [SAUNA, BUS, SONG]})
        # 짜증 날 때 산책이 세 번이나 도움이 됐어도 새로운 것을 고른다.
        for _ in range(3):
            trial = service.store.add_answer({"kind": "trial", "emotion": "짜증", "action": "산책·운동",
                                              "answer": "해 볼게", "after_seq": 0, "at": "2026-11-01T09:00:00"})
            service.store.add_answer({"kind": "result", "trial_id": trial["id"], "outcome": "good", "record_id": None,
                                      "after_seq": 0, "at": "2026-11-01T21:00:00"})
        result, letter = self.write(service, "상사한테 많이 혼났다")
        self.assertEqual(result["reaction"]["speech"], "나 엉뚱한 거 찾으러 다녀올게.")
        self.assertIsNone(result["reaction"]["question"])
        self.assertEqual(letter["question"]["action"], "코인노래방 가기")
        self.assertEqual(letter["plan"], SONG["say"])
        self.assertIn("한 번도 안 해 본", letter["noticed"])

    def test_saying_no_gives_the_next_new_thing(self):
        service = self.pet("짜증", {"ideas": [SAUNA, SONG]})
        self.write(service, "상사한테 혼났다")
        second = service.answer_trial("짜증", "코인노래방 가기", "다른 걸 할래", NOW)["next"]
        self.assertEqual((second["action"], second["say"]), ("찜질방 가기", SAUNA["say"]))
        self.assertEqual(service.store.letters[-1]["question"]["action"], "찜질방 가기")
        self.assertIsNone(service.answer_trial("짜증", "찜질방 가기", "다른 걸 할래", NOW)["next"])
        self.assertIsNone(service.store.letters[-1]["question"])

    def test_what_worked_is_written_down_and_not_offered_again(self):
        service = self.pet("짜증", {"ideas": [SONG, SAUNA]})
        self.write(service, "상사한테 혼났다")
        trial = service.answer_trial("짜증", "코인노래방 가기", "해 볼게", NOW)
        service.answer_result(trial["id"], "나아졌어", NOW)
        rows = next(e for e in service.experiment_notebook()["emotions"] if e["emotion"] == "짜증")["learning"]
        self.assertEqual([(r["action"], r["good"]) for r in rows], [("코인노래방 가기", 1)])
        _, again = self.write(service, "또 혼났다")
        self.assertEqual(again["question"]["action"], "찜질방 가기")
        self.assertEqual(self.ai.asked[-1][2], ["코인노래방 가기"])

    def test_a_diary_about_it_closes_the_experiment(self):
        service = self.pet("짜증", {"ideas": [SAUNA]})
        self.write(service, "상사한테 혼났다")
        service.answer_trial("짜증", "찜질방 가기", "해 볼게", NOW)
        self.ai._extract, self.ai.thought = scene("편안", "기타", "찜질방 다녀오기"), {"ideas": []}
        result = service.tell("찜질방 다녀왔더니 살겠다", None, NOW)
        self.assertEqual(result["decision"]["step"], "check")

    def test_falls_back_when_there_is_no_idea(self):
        for thought in (AIError("실패"), {}, {"ideas": "없음"}, [1]):
            with self.subTest(thought=thought):
                result, letter = self.write(self.pet("짜증", thought), "상사한테 혼났다")
                self.assertTrue(result["saved"])
                self.assertIn("못 찾고 돌아왔어", letter["plan"])
                self.assertEqual(letter["question"]["kind"], "trial")

    def test_waits_its_turn_when_one_is_running(self):
        service = self.pet("짜증", {"ideas": [SAUNA]})
        service.answer_trial("짜증", "산책·운동", "해 볼게", NOW)
        _, letter = self.write(service, "상사한테 혼났다")
        self.assertIsNone(letter["question"])

    def test_no_letter_when_the_diary_was_deleted(self):
        service = self.pet("짜증", None)

        def slow(*args):
            service.delete_record(service.store.records[0]["id"])
            return {"ideas": [SAUNA]}

        self.ai.imagine = slow
        _, letter = self.write(service, "상사한테 혼났다")
        self.assertIsNone(letter)

    def test_name_only_answers_are_read(self):
        self.assertEqual(ideas.sanitize_ideas({"ideas": [], "again": "엘피바 가기"})["again"]["name"], "엘피바 가기")

    def test_drops_unsafe_plain_and_repeated(self):
        raw = [idea("담배 사기"), idea("한강 산책하기"), idea("사표 쓰기"), idea("새벽 드라이브"), idea("찜질방 가기"),
               idea("찜질방"), idea("이 이름은 열두 글자가 훌쩍 넘어요"), "찜질방", {"name": None}]
        self.assertEqual([i["name"] for i in ideas.sanitize_ideas({"ideas": raw})["ideas"]], ["찜질방 가기"])
        self.assertEqual(ideas.sanitize_ideas({"ideas": [idea("미술관 가기")]})["ideas"][0]["name"], "미술관 가기")

    def test_no_light_ideas_for_a_heavy_diary(self):
        service = self.pet("우울", {"ideas": [SAUNA]})
        service.tell("요즘은 그냥 사라지고 싶다", None, NOW)
        self.assertEqual(self.ai.asked, [])

    def test_bad_lines_are_replaced(self):
        for say in ("찜질방 가 보세요!", "나 힘내", "나랑 같이 하자", None, "나 " + "가" * 40, "나 가. 나 가. 나 가."):
            line = ideas.sanitize_ideas({"ideas": [{**SAUNA, "say": say}]})["ideas"][0]["say"]
            self.assertEqual(line, "나 벌써 찜질방 가기 생각 중이야.")
        self.assertEqual(ideas._say("나 간다! 양머리 말았어!", "x"), "나 간다. 양머리 말았어.")

    def test_fits_the_mood_and_does_not_repeat_the_same_kind(self):
        names = lambda e, last=None: [i["name"] for i in ideas.order_ideas([SAUNA, BUS, SONG], [], e, last)]
        self.assertEqual(names("피곤")[0], "찜질방 가기")
        self.assertEqual(names("불안")[0], "종점까지 버스 타기")
        self.assertEqual(names("피곤", "조용한")[0], "코인노래방 가기")
        late = [{**SONG, "now": False}, SAUNA]
        self.assertEqual(ideas.order_ideas(late, [], "짜증")[0]["name"], "찜질방 가기")


class JoyTest(Base):
    AGAIN = {"ideas": [], "again": idea("한강 걷기", "움직이는", say="나 돗자리 아직 안 치웠어.")}

    def tell(self, emotion="기쁨", thought=None):
        service = self.pet(emotion, thought or self.AGAIN, action="산책·운동", what="한강 걷기", situation="휴식")
        self.result, _ = self.write(service, "한강 걸으니까 너무 좋다")
        return service

    def ask(self, service, at):
        letter = service.check_in("evening", at)
        self.assertEqual(letter["question"]["kind"], "joy")
        return letter["question"]["joy_id"]

    def test_puts_it_in_the_schedule_right_away(self):
        service = self.tell()
        self.assertEqual(self.board.mine(), [("한강 걷기", "2026-12-20T18:00")])  # 다가오는 주말
        view = service.joy_view(NOW)
        self.assertEqual(view["title"], "12월 20일 일요일에 한강 걷기 또 넣었어")
        self.assertEqual(view["record_id"], self.result["record"]["id"])
        self.assertTrue(service.letterbox(NOW)["letters"][0]["undoable"])

    def test_prefers_an_empty_day(self):
        self.board.put("기말고사", "2026-12-20", "시험")
        self.tell()
        self.assertEqual(self.board.mine()[0][1][:10], "2026-12-26")

    def test_only_on_good_days_and_once(self):
        self.tell("짜증")
        self.assertEqual(self.board.mine(), [])
        service = self.tell()
        self.write(service, "한강 또 좋다")
        self.assertEqual(len(self.board.mine()), 1)

    def test_says_nothing_when_notion_fails(self):
        self.board.fail = ("POST", "GET")
        service = self.tell()
        self.assertEqual((service.store.joys, service.store.letters), ([], []))

    def test_good_again_is_counted(self):
        service = self.tell()
        at = datetime(2026, 12, 20, 21, 0)
        service.answer_joy(self.ask(service, at), "또 좋았어", at)
        self.assertEqual(service.experiment_notebook()["liked"], [{"name": "한강 걷기", "good": 1, "total": 1}])
        self.assertIn("또 좋았어", service.store.letters[-1]["plan"])

    def test_missed_moves_then_stops(self):
        service = self.tell()
        at = datetime(2026, 12, 20, 21, 0)
        service.answer_joy(self.ask(service, at), "못 했어", at)
        self.assertEqual(self.board.mine(), [("한강 걷기", "2026-12-26T18:00")])
        at = datetime(2026, 12, 26, 21, 0)
        service.answer_joy(self.ask(service, at), "못 했어", at)
        self.assertEqual(self.board.mine(), [])

    def test_undo_and_wrong_diary_take_it_out(self):
        service = self.tell()
        service.undo_plan(service.store.joys[0]["id"], NOW)
        self.assertEqual(self.board.mine(), [])
        service = self.tell()
        service.delete_record(self.result["record"]["id"])
        self.assertEqual(self.board.mine(), [])

    def test_shows_the_newest_one(self):
        service = self.tell()
        service.undo_plan("j1", NOW)
        self.write(service, "한강 또 좋다")
        self.assertEqual(service.joy_view(NOW)["change"], "set")

    def test_does_not_block_the_exam_plan(self):
        service = self.tell()
        self.assertIsNone(service._active_plan())


class VoiceTest(unittest.TestCase):
    def test_voice(self):
        base = {"name": "한강 걷기", "say": "나 돗자리 아직 안 치웠어.", "slot": {"date": "2026-12-20", "start": "18:00", "end": "19:00"}}
        for change in ("set", "move", "good", "bad", "stop", "undo", "gone"):
            entry = {**base, "change": change, "status": "active" if change in ("set", "move") else "done"}
            for line in (joy.letter_text(entry, "2026-12-18"), joy.title_text(entry, "2026-12-18"),
                         joy.speech_text(entry), joy.line_text(entry, "2026-12-18")):
                self.assertNotIn("!", line)
                for word in ADVICE:
                    self.assertNotIn(word, line, line)
                self.assertLessEqual(len([s for s in re.split(r"[.?…]+", line) if s.strip()]), 2, line)


if __name__ == "__main__":
    unittest.main()
