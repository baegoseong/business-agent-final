"""요구 1~4: 자유 글을 받고, 목록 밖 값을 버리고, 확인 전의 값을 만들고, AI가 없으면 직접 고른다."""

import unittest
from datetime import datetime

from pet import constants
from pet.extraction import extract_fields, sanitize_extraction
from pet.records import build_record, time_slot_of
from tests.fakes import FakeAI
from tests.helpers import (ACTIONS, BAD_EMOTIONS, EMOTIONS, GOOD_EMOTIONS, NOW,
                           SITUATIONS, TIME_SLOTS)

ITEM_KEYS = {"situation", "emotion", "action", "time_slot", "reason", "planned"}
FROM_AI = {"situation": "과제", "emotion": "불안", "action": "공부",
           "time_slot": "밤", "reason": "마감이 겹쳐서", "planned": False}
OUTSIDE = {"situation": "여행", "emotion": "행복", "action": "게임", "time_slot": "새벽"}
NAMES = {
    "date": ("date", "날짜"),
    "situation": ("situation", "상황"),
    "emotion": ("emotion", "감정"),
    "action": ("action", "행동"),
    "time_slot": ("time_slot", "시간대"),
}


class ListsTest(unittest.TestCase):
    def test_lists_match_requirements(self):
        self.assertEqual(constants.SITUATIONS, SITUATIONS)
        self.assertEqual(constants.GOOD_EMOTIONS, GOOD_EMOTIONS)
        self.assertEqual(constants.BAD_EMOTIONS, BAD_EMOTIONS)
        self.assertEqual(constants.EMOTIONS, EMOTIONS)
        self.assertEqual(constants.ACTIONS, ACTIONS)
        self.assertEqual(constants.TIME_SLOTS, TIME_SLOTS)
        self.assertEqual(constants.PATTERN_MIN_DAYS, 3)


class FreeTextTest(unittest.TestCase):
    """요구 1."""

    def test_any_non_blank_text_is_accepted(self):
        for diary in ["글", "첫 줄\n둘째 줄", "오늘은 😀🎉", "I studied all night.", "?!"]:
            with self.subTest(diary=diary):
                result = extract_fields(diary, FakeAI(extract=FROM_AI), NOW)
                self.assertIsInstance(result, dict)

    def test_blank_text_is_rejected(self):
        for diary in ["", "  ", "\n\t\n"]:
            for ai in (FakeAI(extract=FROM_AI), None):
                with self.subTest(diary=repr(diary), ai=ai):
                    with self.assertRaises(ValueError):
                        extract_fields(diary, ai, NOW)

    def test_diary_text_is_sent_to_extract(self):
        ai = FakeAI(extract=FROM_AI)
        extract_fields("도서관에서 밤까지 과제를 했다.", ai, NOW)
        self.assertEqual(ai.count("extract"), 1)
        self.assertIn("도서관에서 밤까지 과제를 했다.", ai.calls[0][1][0])


class SanitizeTest(unittest.TestCase):
    """요구 2."""

    def test_values_outside_the_lists_become_none(self):
        result = sanitize_extraction({**OUTSIDE, "reason": "그냥", "planned": False})
        for key in OUTSIDE:
            self.assertIsNone(result[key], key)
        self.assertEqual(result["reason"], "그냥")

    def test_values_inside_the_lists_are_kept(self):
        self.assertEqual(sanitize_extraction(dict(FROM_AI)), FROM_AI)
        for key, values in (("situation", SITUATIONS), ("emotion", EMOTIONS),
                            ("action", ACTIONS), ("time_slot", TIME_SLOTS)):
            for value in values:
                with self.subTest(key=key, value=value):
                    self.assertEqual(sanitize_extraction({key: value})[key], value)

    def test_wrong_types_become_none(self):
        keys = ("situation", "emotion", "action", "time_slot", "reason")
        for bad in (3, True, ["과제"], {"값": 1}):
            result = sanitize_extraction({key: bad for key in keys})
            for key in keys:
                with self.subTest(key=key, bad=bad):
                    self.assertIsNone(result[key])

    def test_reason_is_a_non_empty_string_or_none(self):
        for bad in ("", None):
            self.assertIsNone(sanitize_extraction({"reason": bad})["reason"])

    def test_planned_that_is_not_a_bool_is_false(self):
        for bad in ("true", "예", 1, None, []):
            with self.subTest(bad=bad):
                self.assertIs(sanitize_extraction({"planned": bad})["planned"], False)
        self.assertIs(sanitize_extraction({"planned": True})["planned"], True)

    def test_always_returns_the_six_items(self):
        for raw in ({}, None, "글", 3, []):
            with self.subTest(raw=raw):
                result = sanitize_extraction(raw)
                self.assertEqual(set(result), ITEM_KEYS)
                self.assertIs(result["planned"], False)
                for key in ITEM_KEYS - {"planned"}:
                    self.assertIsNone(result[key])
        extra = sanitize_extraction({"mood": "좋음", "situation": "과제"})
        self.assertEqual(set(extra), ITEM_KEYS)


class ExtractFieldsTest(unittest.TestCase):
    """요구 3·4."""

    def assert_manual(self, result):
        self.assertEqual(result["source"], "manual")
        self.assertEqual(result["fields"], {
            "date": "2026-12-03", "situation": None, "emotion": None, "action": None,
            "time_slot": "낮", "reason": None, "planned": False,
        })

    def test_ai_result_fills_the_form(self):
        result = extract_fields("과제를 했다", FakeAI(extract=FROM_AI), NOW)
        self.assertEqual(result["source"], "ai")
        self.assertEqual(result["fields"], {**FROM_AI, "date": "2026-12-03"})

    def test_values_outside_the_lists_are_dropped(self):
        raw = {**FROM_AI, "emotion": "행복", "action": "게임"}
        result = extract_fields("과제를 했다", FakeAI(extract=raw), NOW)
        self.assertIsNone(result["fields"]["emotion"])
        self.assertIsNone(result["fields"]["action"])
        self.assertEqual(result["fields"]["situation"], "과제")

    def test_missing_time_slot_comes_from_the_writing_time(self):
        for hour, slot in ((8, "아침"), (14, "낮"), (19, "저녁"), (23, "밤"), (2, "밤")):
            for value in (None, "새벽"):
                with self.subTest(hour=hour, value=value):
                    ai = FakeAI(extract={**FROM_AI, "time_slot": value})
                    result = extract_fields("글", ai, datetime(2026, 12, 3, hour, 0))
                    self.assertEqual(result["fields"]["time_slot"], slot)

    def test_without_ai_the_user_chooses(self):
        self.assert_manual(extract_fields("과제를 했다", None, NOW))

    def test_ai_error_means_the_user_chooses(self):
        self.assert_manual(extract_fields("과제를 했다", FakeAI(fail_extract=True), NOW))

    def test_non_dict_result_means_the_user_chooses(self):
        for bad in ("과제", ["과제"], None, 3):
            with self.subTest(bad=bad):
                ai = FakeAI(extract=lambda diary, today, bad=bad: bad)
                self.assert_manual(extract_fields("과제를 했다", ai, NOW))


class TimeSlotTest(unittest.TestCase):
    def test_every_hour(self):
        expected = {
            **{hour: "아침" for hour in range(5, 11)},
            **{hour: "낮" for hour in range(11, 17)},
            **{hour: "저녁" for hour in range(17, 21)},
            **{hour: "밤" for hour in (21, 22, 23, 0, 1, 2, 3, 4)},
        }
        for hour in range(24):
            with self.subTest(hour=hour):
                self.assertEqual(time_slot_of(hour), expected[hour])


class BuildRecordTest(unittest.TestCase):
    """요구 3: 사용자가 확인한 항목으로 기록을 만든다."""

    GIVEN = {"date": "2026-12-02", "situation": "과제", "emotion": "불안", "action": "공부",
             "time_slot": "밤", "reason": "마감이 겹쳐서", "planned": False}
    REQUIRED = {"date": "2026-12-02", "situation": "과제", "time_slot": "밤"}

    def assert_rejected(self, given, key):
        with self.assertRaises(ValueError) as caught:
            build_record(given, "원문")
        message = str(caught.exception)
        self.assertTrue(any(name in message for name in NAMES[key]),
                        f"오류 메시지에 항목 이름이 없다: {message}")

    def test_builds_a_record_without_id_and_seq(self):
        record = build_record(dict(self.GIVEN), "일기 원문")
        self.assertEqual(record, {**self.GIVEN, "diary": "일기 원문"})

    def test_only_date_situation_and_time_slot_are_required(self):
        record = build_record(dict(self.REQUIRED), "원문")
        self.assertIsNone(record["emotion"])
        self.assertIsNone(record["action"])
        self.assertIsNone(record["reason"])
        self.assertIs(record["planned"], False)

    def test_empty_reason_becomes_none(self):
        record = build_record({**self.GIVEN, "reason": ""}, "원문")
        self.assertIsNone(record["reason"])

    def test_missing_required_item_is_an_error(self):
        for key in self.REQUIRED:
            without = {k: v for k, v in self.REQUIRED.items() if k != key}
            for given in (without, {**self.REQUIRED, key: None}):
                with self.subTest(key=key, given=given):
                    self.assert_rejected(given, key)

    def test_value_outside_the_list_is_an_error(self):
        for key, value in OUTSIDE.items():
            with self.subTest(key=key):
                self.assert_rejected({**self.GIVEN, key: value}, key)

    def test_wrong_date_format_is_an_error(self):
        for value in ("2026/12/02", "12-02", "20261202", "어제"):
            with self.subTest(value=value):
                self.assert_rejected({**self.GIVEN, "date": value}, "date")


if __name__ == "__main__":
    unittest.main()
