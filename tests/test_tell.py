"""요구 3·4와 PLAN.md 0절 m·o·p: 들려주면 바로 저장하고, 틀리면 지우고, 되묻기에는 글로 답한다.

가짜 AI와 임시 폴더만 쓴다.
"""

import json
import unittest

from pet.ai_client import AIError, OpenRouterAI
from pet.extraction import extract_fields
from pet.service import PetService
from pet.store import Store
from tests.fakes import FakeAI
from tests.helpers import EMOTIONS, FOLLOW, NOW, TODAY, day, fields
from tests.test_store import ANSWER, DECISION, RECORD, temp_path

FROM_AI = {"situation": "과제", "emotion": "불안", "action": "공부",
           "time_slot": "밤", "reason": "마감이 겹쳐서", "planned": False}
DIARY = "도서관에서 밤까지 과제를 했다.\n마감이 겹쳐서 불안했다 😥"
SAVED_KEYS = {"saved", "record", "records", "candidates", "decision", "reaction", "evidence"}
NOT_A_DICT = ("과제", ["과제"], None, 3)
NO_ITEM_KEY = ({}, {"error": "no credit"}, {"mood": "좋음", "상황": "과제"})


def answers_in_turn(*results):
    """extract를 부를 때마다 차례로 결과를 내는 가짜 AI. AIError는 던진다."""
    left = list(results)

    def extract(diary, today):
        result = left.pop(0)
        if isinstance(result, AIError):
            raise result
        return result

    return FakeAI(extract=extract)


class TellCase(unittest.TestCase):
    def setUp(self):
        self.path = temp_path(self)
        self.store = Store(self.path)

    def tell(self, ai, diary=DIARY, date=None):
        service = PetService(self.store, ai)
        result = service.tell(diary, date, NOW)
        if service._seeker:  # 펫이 새로운 것을 찾고 돌아올 때까지 기다린다.
            service._seeker.join(5)
        return result

    def assert_nothing_saved(self):
        self.assertEqual(self.store.records, [])
        self.assertEqual(self.store.decisions, [])
        again = Store(self.path)
        self.assertEqual((again.records, again.decisions), ([], []))


class TellTest(TellCase):
    def test_saves_exactly_one_record_and_one_decision(self):
        ai = FakeAI(extract=FROM_AI)
        result = self.tell(ai, date="2026-11-20")
        self.assertIs(result["saved"], True)
        self.assertEqual(set(result), SAVED_KEYS)
        [record] = self.store.records
        self.assertEqual(result["record"], record)
        for key, value in FROM_AI.items():
            self.assertEqual(record[key], value, key)
        self.assertEqual(record["date"], "2026-11-20")
        self.assertEqual(record["diary"], DIARY)
        [decision] = self.store.decisions
        self.assertEqual((decision["trigger"], decision["record_id"]),
                         ("save", record["id"]))
        self.assertEqual(ai.count("extract"), 1)
        self.assertEqual(Store(self.path).records, [record])

    def test_without_a_date_it_is_today(self):
        self.assertEqual(self.tell(FakeAI(extract=FROM_AI))["record"]["date"], TODAY)

    def test_missing_time_slot_comes_from_the_writing_time(self):
        ai = FakeAI(extract={**FROM_AI, "time_slot": None})
        self.assertEqual(self.tell(ai)["record"]["time_slot"], "낮")

    def test_planned_is_kept(self):
        ai = FakeAI(extract={**FROM_AI, "planned": True})
        result = self.tell(ai, date="2026-12-10")
        self.assertIs(result["record"]["planned"], True)

    def test_no_situation_becomes_etc(self):
        for raw in ({**FROM_AI, "situation": None}, {**FROM_AI, "situation": "여행"},
                    {"emotion": "불안"}):
            with self.subTest(raw=raw):
                result = PetService(Store(None), FakeAI(extract=raw)).tell(DIARY, None, NOW)
                self.assertIs(result["saved"], True)
                self.assertEqual(result["record"]["situation"], "기타")

    def test_judges_like_a_save(self):
        service = PetService(self.store, FakeAI(extract={**FROM_AI, "emotion": "편안"}))
        for number in (1, 2):
            service.save_record(fields("과제", "공부", "편안", date=day(number)),
                                f"{number}일 일기", NOW)
        result = service.tell("3일 일기", day(3), NOW)
        self.assertEqual(result["decision"]["choice"], FOLLOW)
        self.assertEqual(sorted(item["diary"] for item in result["evidence"]),
                         ["1일 일기", "2일 일기", "3일 일기"])

    def test_blank_diary_is_an_error(self):
        for diary in ("", "  ", "\n\t\n"):
            with self.subTest(diary=repr(diary)):
                with self.assertRaises(ValueError):
                    self.tell(FakeAI(extract=FROM_AI), diary=diary)
        self.assert_nothing_saved()

    def test_wrong_date_is_an_error(self):
        for date in ("2026/12/02", "12-02", "20261202", "어제"):
            with self.subTest(date=date):
                with self.assertRaises(ValueError):
                    self.tell(FakeAI(extract=FROM_AI), date=date)
        self.assert_nothing_saved()


class TellFailureTest(TellCase):
    """요구 4: AI가 실패하면 저장하지 않는다."""

    def test_without_ai(self):
        self.assertEqual(self.tell(None), {"saved": False, "reason": "off"})
        self.assert_nothing_saved()

    def test_one_failure_is_tried_again(self):
        ai = answers_in_turn(AIError("한 번 실패"), FROM_AI)
        self.assertIs(self.tell(ai)["saved"], True)
        self.assertEqual(ai.count("extract"), 2)
        self.assertEqual(len(self.store.records), 1)
        self.assertEqual(len(self.store.decisions), 1)

    def test_two_failures_save_nothing(self):
        ai = answers_in_turn(AIError("첫 번째"), AIError("두 번째"))
        self.assertEqual(self.tell(ai), {"saved": False, "reason": "failed"})
        self.assertEqual(ai.count("extract"), 2)
        self.assert_nothing_saved()

    def test_an_answer_that_is_not_a_dict_is_a_failure(self):
        for bad in NOT_A_DICT:
            with self.subTest(bad=bad):
                ai = answers_in_turn(bad, bad)
                self.assertEqual(self.tell(ai), {"saved": False, "reason": "failed"})
                self.assertEqual(ai.count("extract"), 2)
        self.assert_nothing_saved()


class NoItemKeyTest(TellCase):
    """결정 p: 6항목의 키가 하나도 없는 AI 답은 실패다.

    AI 연결(OpenRouterAI)에서 거르므로, 가짜 AI 대신 OpenRouterAI에 가짜 전송을 끼운다.
    """

    def ai(self, *contents):
        """contents를 차례로 답하는 OpenRouterAI. 마지막 답은 되풀이한다."""
        responses = [
            json.dumps({"choices": [{"message": {
                "content": json.dumps(content, ensure_ascii=False)}}]}).encode("utf-8")
            for content in contents]
        self.sent = []

        def transport(url, headers, body, timeout):
            if json.loads(body)["temperature"]:  # 새 아이디어를 떠올리는 호출은 따로 센다.
                return responses[-1]
            self.sent.append(body)
            return responses[min(len(self.sent), len(responses)) - 1]

        return OpenRouterAI("TEST-KEY-123", "test/model", transport=transport)

    def test_tell_tries_twice_and_saves_nothing(self):
        for bad in NO_ITEM_KEY:
            with self.subTest(bad=bad):
                self.assertEqual(self.tell(self.ai(bad)),
                                 {"saved": False, "reason": "failed"})
                self.assertEqual(len(self.sent), 2)
        self.assert_nothing_saved()

    def test_tell_tries_again_after_it(self):
        self.assertIs(self.tell(self.ai({}, FROM_AI))["saved"], True)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(len(self.store.records), 1)

    def test_extract_fields_is_manual(self):
        for bad in NO_ITEM_KEY:
            with self.subTest(bad=bad):
                self.assertEqual(
                    extract_fields(DIARY, self.ai(bad), NOW)["source"], "manual")

    def test_clarify_text_is_failed(self):
        record = PetService(self.store).save_record(
            fields("과제", "공부"), "감정을 안 쓴 일기", NOW)["record"]
        for bad in NO_ITEM_KEY:
            with self.subTest(bad=bad):
                service = PetService(self.store, self.ai(bad))
                self.assertEqual(
                    service.answer_clarify_text(record["id"], "emotion", "축 처졌어", NOW),
                    {"understood": False, "reason": "failed"})
        self.assertEqual(self.store.records, [record])
        self.assertEqual(self.store.answers, [])

    def test_one_key_is_enough(self):
        for raw in ({"situation": None}, {"planned": False}, {"reason": "그냥"}):
            with self.subTest(raw=raw):
                result = PetService(Store(None), self.ai(raw)).tell(DIARY, None, NOW)
                self.assertIs(result["saved"], True)
                self.assertEqual(len(self.sent), 1)


class StoreDeleteTest(unittest.TestCase):
    """3절 Store.delete_record, 결정 o."""

    def setUp(self):
        self.path = temp_path(self)
        self.store = Store(self.path)
        self.first = self.store.add_record(dict(RECORD))
        self.second = self.store.add_record(dict(RECORD, date="2026-12-03"))

    def assert_new(self, added):
        self.assertNotIn(added["id"], (self.first["id"], self.second["id"]))
        self.assertGreater(added["seq"], self.second["seq"])

    def test_returns_and_removes_the_record(self):
        self.assertEqual(self.store.delete_record(self.first["id"]), self.first)
        self.assertEqual(self.store.records, [self.second])
        self.assertEqual(Store(self.path).records, [self.second])

    def test_unknown_id_is_a_key_error(self):
        with self.assertRaises(KeyError):
            self.store.delete_record("r999")
        self.assertEqual(self.store.records, [self.first, self.second])
        self.store.delete_record(self.first["id"])
        with self.assertRaises(KeyError):
            self.store.delete_record(self.first["id"])

    def test_id_and_seq_are_not_used_again(self):
        self.store.delete_record(self.second["id"])
        self.assertEqual(self.store.last_seq, self.second["seq"])
        self.assert_new(self.store.add_record(dict(RECORD)))

    def test_not_used_again_after_a_restart(self):
        self.store.delete_record(self.second["id"])
        again = Store(self.path)
        self.assertEqual(again.last_seq, self.second["seq"])
        self.assert_new(again.add_record(dict(RECORD)))

    def test_not_used_again_when_every_record_was_deleted(self):
        self.store.delete_record(self.second["id"])
        self.store.delete_record(self.first["id"])
        self.assert_new(Store(self.path).add_record(dict(RECORD)))

    def test_answers_and_decisions_remain(self):
        self.store.add_answer(dict(ANSWER))
        self.store.add_decision(dict(DECISION))
        answers, decisions = self.store.answers, self.store.decisions
        self.store.delete_record(self.first["id"])
        again = Store(self.path)
        self.assertEqual((again.answers, again.decisions), (answers, decisions))


class ServiceDeleteTest(TellCase):
    """요구 3: 틀렸어를 누르면 지운다."""

    def test_deletes_what_was_told_and_does_not_reuse_the_id(self):
        service = PetService(self.store, FakeAI(extract=FROM_AI))
        told = service.tell(DIARY, None, NOW)["record"]
        self.assertEqual(service.delete_record(told["id"]), told)
        self.assertEqual(self.store.records, [])
        self.assertEqual(Store(self.path).records, [])
        again = service.tell(DIARY, None, NOW)["record"]
        self.assertNotEqual(again["id"], told["id"])
        self.assertGreater(again["seq"], told["seq"])

    def test_unknown_id_is_a_value_error(self):
        service = PetService(self.store)
        with self.assertRaises(ValueError):
            service.delete_record("r999")
        saved = service.save_record(fields(), "일기", NOW)["record"]
        service.delete_record(saved["id"])
        with self.assertRaises(ValueError):
            service.delete_record(saved["id"])

    def test_answers_and_decisions_remain(self):
        service = PetService(self.store)
        saved = service.save_record(fields("과제", "공부"), "감정을 안 쓴 일기", NOW)["record"]
        service.answer_clarify(saved["id"], "emotion", "불안", NOW)
        answers, decisions = self.store.answers, self.store.decisions
        service.delete_record(saved["id"])
        again = Store(self.path)
        self.assertEqual((again.answers, again.decisions), (answers, decisions))

    def test_a_deleted_record_no_longer_counts_for_patterns(self):
        service = PetService(self.store)
        saved = [service.save_record(fields("과제", "공부", "편안", date=day(number)),
                                     "일기", NOW)["record"] for number in (1, 2, 3)]
        self.assertEqual(len(service.known_patterns()), 1)
        service.delete_record(saved[1]["id"])
        self.assertEqual(service.known_patterns(), [])


class ClarifyTextTest(unittest.TestCase):
    """3절 answer_clarify_text: 되묻기에 글로 답한다."""

    def setUp(self):
        self.path = temp_path(self)
        self.store = Store(self.path)
        self.record = PetService(self.store).save_record(
            fields("과제", "공부", date=day(1)), "감정을 안 쓴 일기", NOW)["record"]

    def answer(self, ai, field, text):
        service = PetService(self.store, ai)
        return service.answer_clarify_text(self.record["id"], field, text, NOW)

    def stored(self):
        [record] = Store(self.path).records
        return record

    def assert_filled(self, result, field, value):
        self.assertEqual(set(result), {"understood", "record"})
        self.assertIs(result["understood"], True)
        self.assertEqual(result["record"], {**self.record, field: value})
        self.assertEqual(self.stored(), {**self.record, field: value})
        [saved] = Store(self.path).answers
        self.assertEqual(
            (saved["kind"], saved["record_id"], saved["field"], saved["value"]),
            ("clarify", self.record["id"], field, value))

    def assert_not_understood(self, result, reason):
        self.assertEqual(result, {"understood": False, "reason": reason})
        self.assertEqual(self.stored(), self.record)
        self.assertEqual(Store(self.path).answers, [])

    def test_reason_is_the_text_itself(self):
        text = "조원이 빠져서 혼자 했어 😢"
        ai = FakeAI(extract={**FROM_AI, "reason": "AI가 바꿔 쓴 이유"})
        self.assert_filled(self.answer(ai, "reason", text), "reason", text)

    def test_reason_needs_no_ai(self):
        self.assert_filled(self.answer(None, "reason", "마감 때문"), "reason", "마감 때문")

    def test_an_emotion_name_is_used_as_it_is(self):
        for name in EMOTIONS:
            with self.subTest(name=name):
                self.setUp()
                self.assert_filled(self.answer(None, "emotion", name), "emotion", name)

    def test_an_emotion_name_wins_over_the_ai(self):
        ai = FakeAI(extract={**FROM_AI, "emotion": "기쁨"})
        self.assert_filled(self.answer(ai, "emotion", "불안"), "emotion", "불안")

    def test_other_text_is_read_by_the_ai_and_only_the_emotion_changes(self):
        text = "그냥 축 처지고 아무것도 하기 싫었어"
        ai = FakeAI(extract={**FROM_AI, "situation": "휴식", "action": "먹기",
                             "emotion": "우울"})
        self.assert_filled(self.answer(ai, "emotion", text), "emotion", "우울")
        self.assertIn(text, ai.calls[0][1][0])

    def test_off_without_ai(self):
        self.assert_not_understood(self.answer(None, "emotion", "축 처졌어"), "off")

    def test_failed_when_the_ai_fails(self):
        ai = FakeAI(fail_extract=True)
        self.assert_not_understood(self.answer(ai, "emotion", "축 처졌어"), "failed")

    def test_failed_when_the_answer_is_unusable(self):
        for bad in NOT_A_DICT:
            with self.subTest(bad=bad):
                ai = FakeAI(extract=bad)
                self.assert_not_understood(self.answer(ai, "emotion", "축 처졌어"), "failed")

    def test_unclear_when_no_emotion_was_understood(self):
        for emotion in (None, "행복"):
            with self.subTest(emotion=emotion):
                ai = FakeAI(extract={**FROM_AI, "emotion": emotion})
                self.assert_not_understood(self.answer(ai, "emotion", "음..."), "unclear")


if __name__ == "__main__":
    unittest.main()
