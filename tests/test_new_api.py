"""요구 3·4·18과 PLAN.md 0절 n: 새 HTTP 요청 3개, 키 비노출, 실패 이유는 서버 터미널에만.

tests/test_server.py처럼 127.0.0.1의 빈 포트, 가짜 전송, 임시 .env만 쓴다.
"""

import contextlib
import datetime
import io
import json
import unittest
import urllib.error
from unittest import mock

from pet.store import Store
from tests import test_server
from tests.helpers import day
from tests.test_server import KEY, FakeTransport, ServerCase

DIARY = "도서관에서 밤까지 과제를 했다."
SECRET = "zq7fk9-비밀일기"
SAVED_KEYS = {"saved", "record", "records", "candidates", "decision", "reaction", "evidence"}


def reading_calls(transport) -> int:
    """일기를 읽는 호출만 센다(새 아이디어를 떠올리는 호출은 온도가 0이 아니다)."""
    return sum(not json.loads(body)["temperature"] for _, _, body in transport.requests)


class ApiCase(ServerCase):
    """저장 파일 경로를 기억하고, 가짜 전송의 종류를 바꿀 수 있는 ServerCase."""

    transport_class = FakeTransport

    def setUp(self):
        real_build = test_server.build_service

        def build(env_path, data_path, **kwargs):
            self.data_path = data_path
            return real_build(env_path, data_path, **kwargs)

        with mock.patch.object(test_server, "build_service", build), \
                mock.patch.object(test_server, "FakeTransport", self.transport_class):
            super().setUp()

    def tell(self, diary=DIARY, date=None, status=200):
        return self.call("POST", "/api/diaries", {"diary": diary, "date": date},
                         status=status)

    def delete(self, record_id, status=200):
        return self.call("POST", "/api/records/delete", {"record_id": record_id},
                         status=status)

    def clarify(self, record_id, field, text):
        return self.call("POST", "/api/answers/clarify-text",
                         {"record_id": record_id, "field": field, "text": text})

    def assert_nothing_saved(self):
        store = Store(self.data_path)
        self.assertEqual((store.records, store.decisions), ([], []))


class DiariesApiTest(ApiCase):
    def test_saves_one_record(self):
        result = self.tell(date="2026-11-20")
        self.assertIs(result["saved"], True)
        self.assertEqual(set(result), SAVED_KEYS)
        self.assertEqual(Store(self.data_path).records, [result["record"]])
        self.assertEqual(result["record"]["date"], "2026-11-20")
        self.assertEqual(result["record"]["diary"], DIARY)
        self.assertEqual(result["record"]["situation"], "과제")
        self.assertEqual(reading_calls(self.transport), 1)

    def test_null_date_is_today(self):
        before = datetime.date.today().isoformat()
        record = self.tell()["record"]
        after = datetime.date.today().isoformat()
        self.assertIn(record["date"], (before, after))

    def test_blank_diary_and_wrong_date_are_400(self):
        for diary, date in (("   ", None), (DIARY, "어제")):
            with self.subTest(diary=diary, date=date):
                self.assertIsInstance(self.tell(diary, date, status=400)["error"], str)
        self.assert_nothing_saved()


class DiariesApiFailingTest(ApiCase):
    fail_ai = True

    def test_tries_twice_and_saves_nothing(self):
        with contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            result = self.tell()
        self.assertEqual(result, {"saved": False, "reason": "failed"})
        self.assertEqual(reading_calls(self.transport), 2)
        self.assert_nothing_saved()


class DiariesApiOffTest(ApiCase):
    env_text = None

    def test_off_without_a_key(self):
        self.assertEqual(self.tell(), {"saved": False, "reason": "off"})
        self.assertEqual(self.transport.requests, [])
        self.assert_nothing_saved()


class DeleteApiTest(ApiCase):
    def test_deletes_the_record(self):
        saved = [self.save(f"{number}일 일기", situation="과제", action="공부",
                           emotion="편안", date=day(number))["record"]
                 for number in (1, 2, 3)]
        self.assertEqual(len(self.call("GET", "/api/patterns")["patterns"]), 1)
        self.assertEqual(self.delete(saved[1]["id"]), {"record": saved[1]})
        self.assertEqual(self.call("GET", "/api/patterns"), {"patterns": []})
        self.assertEqual(Store(self.data_path).records, [saved[0], saved[2]])

    def test_unknown_id_is_400(self):
        record_id = self.save(date=day(1))["record"]["id"]
        self.delete(record_id)
        for unknown in (record_id, "r999"):
            with self.subTest(record_id=unknown):
                self.assertIsInstance(self.delete(unknown, status=400)["error"], str)


class ClarifyTextApiTest(ApiCase):
    def setUp(self):
        super().setUp()
        self.record_id = self.save(situation="과제", date=day(1))["record"]["id"]

    def test_reason(self):
        result = self.clarify(self.record_id, "reason", "조원이 빠져서")
        self.assertIs(result["understood"], True)
        self.assertEqual(result["record"]["reason"], "조원이 빠져서")
        self.assertEqual(Store(self.data_path).records, [result["record"]])

    def test_emotion_name(self):
        result = self.clarify(self.record_id, "emotion", "짜증")
        self.assertEqual(result["record"]["emotion"], "짜증")

    def test_emotion_read_by_the_ai(self):
        result = self.clarify(self.record_id, "emotion", "가슴이 두근거렸어")
        self.assertIs(result["understood"], True)
        self.assertEqual(result["record"]["emotion"], "불안")
        self.assertEqual(len(self.transport.requests), 1)


class ClarifyTextApiOffTest(ApiCase):
    env_text = None

    def test_off_without_a_key(self):
        record_id = self.save(situation="과제", date=day(1))["record"]["id"]
        self.assertEqual(self.clarify(record_id, "emotion", "가슴이 두근거렸어"),
                         {"understood": False, "reason": "off"})


class ClarifyTextApiFailingTest(ApiCase):
    fail_ai = True

    def test_failed_when_the_ai_fails(self):
        record_id = self.save(situation="과제", date=day(1))["record"]["id"]
        with contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            result = self.clarify(record_id, "emotion", "가슴이 두근거렸어")
        self.assertEqual(result, {"understood": False, "reason": "failed"})
        self.assertIsNone(Store(self.data_path).records[0]["emotion"])


class NewResponsesKeepTheKeyTest(ApiCase):
    """요구 18: 새 요청의 응답(헤더 포함)에도 API 키가 없다."""

    def post(self, path, payload):
        status, headers, body = self.request("POST", path, payload)
        with self.subTest(path=path, payload=payload, status=status):
            self.assertFalse(KEY.encode() in body, "응답 본문에 API 키가 있다")
            self.assertFalse(KEY in repr(headers), "응답 헤더에 API 키가 있다")
        return body

    def test_key_never_appears(self):
        record_id = self.save(situation="과제", date=day(1))["record"]["id"]
        with contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            self.post("/api/diaries", {"diary": DIARY, "date": None})
            self.post("/api/diaries", {"diary": " ", "date": None})
            self.post("/api/answers/clarify-text",
                      {"record_id": record_id, "field": "emotion", "text": "두근거렸어"})
            self.post("/api/answers/clarify-text",
                      {"record_id": record_id, "field": "reason", "text": "마감"})
            self.post("/api/records/delete", {"record_id": record_id})
            self.post("/api/records/delete", {"record_id": "r999"})
        self.assertTrue(self.transport.requests, "AI 경로를 지나지 않았다")


class NewResponsesKeepTheKeyWhenAiFailsTest(NewResponsesKeepTheKeyTest):
    fail_ai = True


class StatusHidesTheModelTest(ApiCase):
    """요구 18: /api/status에는 키도 모델 이름도 없다."""

    env_text = (f"OPENROUTER_API_KEY={KEY}\n"
                "OPENROUTER_MODEL=hidden-maker/hidden-one:free,hidden-maker/hidden-two:free\n")

    def test_status(self):
        status, _, body = self.request("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertEqual(set(json.loads(body)), {"ai_enabled", "notice", "options"})
        self.assertFalse(KEY.encode() in body, "상태에 API 키가 있다")
        self.assertFalse(b"hidden-" in body, "상태에 모델 이름이 있다")


class RefusingTransport(FakeTransport):
    """429 오류. 오류 글에 일기 내용과 헤더(키)를 섞는다."""

    def __call__(self, url, headers, body, timeout):
        self.requests.append((url, dict(headers), body))
        echo = f"{SECRET} {headers}"
        raise urllib.error.HTTPError(url, 429, echo, None, io.BytesIO(echo.encode("utf-8")))


class ChattyTransport(FakeTransport):
    """JSON이 아닌 답. 답 글에 일기 내용과 키를 섞는다."""

    def __call__(self, url, headers, body, timeout):
        self.requests.append((url, dict(headers), body))
        content = f"잘 모르겠어요: {SECRET} {KEY}"
        return json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")


class TerminalCase(ApiCase):
    def tell_and_capture(self):
        printed = io.StringIO()
        with contextlib.redirect_stderr(printed), contextlib.redirect_stdout(printed):
            result = self.tell(f"{SECRET} 과제를 했다")
        return result, printed.getvalue()

    def assert_no_secrets(self, printed):
        self.assertFalse("zq7fk9" in printed, "서버 터미널 출력에 일기 내용이 있다")
        self.assertFalse(KEY in printed, "서버 터미널 출력에 API 키가 있다")


class HttpErrorInTerminalTest(TerminalCase):
    transport_class = RefusingTransport

    def test_status_code_goes_to_the_terminal_only(self):
        result, printed = self.tell_and_capture()
        self.assertEqual(result, {"saved": False, "reason": "failed"})
        self.assertTrue("429" in printed, "서버 터미널 출력에 HTTP 상태 코드 429가 없다")
        self.assert_no_secrets(printed)
        self.assert_nothing_saved()


class BadAnswerInTerminalTest(TerminalCase):
    transport_class = ChattyTransport

    def test_the_answer_is_not_printed(self):
        result, printed = self.tell_and_capture()
        self.assertEqual(result, {"saved": False, "reason": "failed"})
        self.assert_no_secrets(printed)
        self.assert_nothing_saved()


if __name__ == "__main__":
    unittest.main()
