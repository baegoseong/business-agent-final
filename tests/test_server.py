"""요구 13·16·18·20: HTTP 서버. 127.0.0.1의 빈 포트와 가짜 전송만 쓴다.

실제 .env는 읽지 않고 임시 폴더의 것을 쓴다.
"""

import http.client
import inspect
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

from pet import constants
from pet.ai_client import make_ai
from server import build_service, make_server
from tests.helpers import day, fields

WEB_DIR = str(Path(__file__).resolve().parents[1] / "web")
KEY = "TEST-KEY-123"
NOTICE = ("AI를 쓰는 동안 일기 내용이 외부 서비스(OpenRouter와 그 뒤의 모델 제공사)로 "
          "전송됩니다.")


class FakeTransport:
    def __init__(self, fail=False):
        self.fail = fail
        self.requests = []

    def __call__(self, url, headers, body, timeout):
        self.requests.append((url, dict(headers), body))
        if self.fail:
            # 오류 글에 헤더(키 포함)가 섞여도 브라우저로 나가면 안 된다.
            raise OSError(f"연결 실패: {headers}")
        content = json.dumps({
            "situation": "과제", "emotion": "불안", "action": "공부",
            "time_slot": "밤", "reason": "마감", "planned": False}, ensure_ascii=False)
        return json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")


class ServerCase(unittest.TestCase):
    env_text = f"OPENROUTER_API_KEY={KEY}\nOPENROUTER_MODEL=test/model\n"
    fail_ai = False

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env_path = os.path.join(folder.name, ".env")
        if self.env_text is not None:
            with open(env_path, "w", encoding="utf-8") as file:
                file.write(self.env_text)
        self.transport = FakeTransport(self.fail_ai)
        service, self.ai_enabled = build_service(
            env_path, os.path.join(folder.name, "pet.json"),
            make_ai=lambda env: make_ai(env, transport=self.transport))
        self.server = make_server(
            service, ai_enabled=self.ai_enabled, web_dir=WEB_DIR, port=0)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()

        def stop():
            self.server.shutdown()
            self.server.server_close()
            thread.join(timeout=5)
            if service._seeker:
                service._seeker.join(timeout=5)

        self.addCleanup(stop)

    def request(self, method, path, payload=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_address[1], timeout=5)
        try:
            body = None if payload is None else json.dumps(payload).encode("utf-8")
            headers = {} if body is None else {"Content-Type": "application/json"}
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            return response.status, response.getheaders(), response.read()
        finally:
            connection.close()

    def call(self, method, path, payload=None, status=200):
        got, _, body = self.request(method, path, payload)
        self.assertEqual(got, status, f"{method} {path}: {body!r}")
        return json.loads(body.decode("utf-8"))

    def save(self, diary="일기", **values):
        return self.call("POST", "/api/records",
                         {"fields": fields(**values), "diary": diary})


class PageTest(ServerCase):
    def test_root_has_the_three_screens(self):
        status, _, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        page = body.decode("utf-8")
        for tab in ("일기 쓰기", "나의 펫", "기록"):
            self.assertIn(tab, page)

    def test_script_and_style_are_served(self):
        for path in ("/app.js", "/style.css"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 200)

    def test_nothing_outside_web_is_served(self):
        for path in ("/.env", "/../.env", "/server.py", "/../server.py",
                     "/%2e%2e/server.py", "/pet/constants.py", "/data/pet.json",
                     "/REQUIREMENTS.md"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 404)

    def test_listens_only_on_this_computer_by_default(self):
        parameters = inspect.signature(make_server).parameters
        self.assertEqual(parameters["host"].default, "127.0.0.1")
        self.assertEqual(parameters["port"].default, 8000)
        self.assertEqual(parameters["web_dir"].default, "web")


class StatusWithKeyTest(ServerCase):
    def test_tells_that_diaries_leave_the_computer(self):
        self.assertTrue(self.ai_enabled)
        status = self.call("GET", "/api/status")
        self.assertEqual(set(status), {"ai_enabled", "notice", "options"})
        self.assertIs(status["ai_enabled"], True)
        self.assertEqual(constants.AI_NOTICE, NOTICE)
        self.assertEqual(status["notice"], NOTICE)
        self.assertIsInstance(status["options"], dict)


class StatusWithoutKeyTest(ServerCase):
    env_text = None

    def test_no_notice_and_manual_mode(self):
        self.assertFalse(self.ai_enabled)
        status = self.call("GET", "/api/status")
        self.assertEqual(set(status), {"ai_enabled", "notice", "options"})
        self.assertIs(status["ai_enabled"], False)
        self.assertIsNone(status["notice"])
        result = self.call("POST", "/api/extract", {"diary": "과제를 했다"})
        self.assertEqual(result["source"], "manual")
        self.assertEqual(self.transport.requests, [])


class StatusWithoutModelTest(ServerCase):
    env_text = f"OPENROUTER_API_KEY={KEY}\nOPENROUTER_MODEL=\n"

    def test_ai_is_off_without_a_model_name(self):
        self.assertIs(self.call("GET", "/api/status")["ai_enabled"], False)


class ApiTest(ServerCase):
    def test_extract_uses_the_key_on_the_server(self):
        result = self.call("POST", "/api/extract", {"diary": "과제를 했다"})
        self.assertEqual(result["source"], "ai")
        self.assertEqual(result["fields"]["situation"], "과제")
        self.assertEqual(self.transport.requests[0][1]["Authorization"], f"Bearer {KEY}")

    def test_save_open_patterns_and_answers(self):
        self.assertEqual(self.call("GET", "/api/patterns"), {"patterns": []})
        for number in (1, 2, 3):
            saved = self.save(f"{number}일 일기", situation="과제", action="공부",
                              emotion="편안", date=day(number))
        self.assertEqual(set(saved),
                         {"record", "candidates", "decision", "reaction", "evidence"})
        [pattern] = self.call("GET", "/api/patterns")["patterns"]
        self.assertEqual((pattern["situation"], pattern["action"], pattern["days"]),
                         ("과제", "공부", 3))
        self.assertEqual(sorted(item["diary"] for item in pattern["evidence"]),
                         ["1일 일기", "2일 일기", "3일 일기"])

        opened = self.call("POST", "/api/open", {})
        self.assertEqual(set(opened), {"candidates", "decision", "reaction", "evidence"})

        asked = self.save("예정", situation="과제", date="2099-01-01", planned=True)
        question = asked["reaction"]["question"]
        answered = self.call("POST", "/api/answers/prediction", {
            "situation": question["situation"], "action": question["action"],
            "planned_record_id": question["planned_record_id"], "answer": "아니야"})
        self.assertEqual(answered["answer"]["answer"], "아니야")

        unclear = self.save("감정 없는 일기", situation="과제", date=day(4))
        clarified = self.call("POST", "/api/answers/clarify", {
            "record_id": unclear["record"]["id"], "field": "emotion", "value": "불안"})
        self.assertEqual(clarified["record"]["emotion"], "불안")

    def test_bad_input_is_400_with_an_error_message(self):
        record_id = self.save(situation="과제", date=day(1))["record"]["id"]
        requests = (
            ("/api/extract", {"diary": "   "}),
            ("/api/records", {"fields": fields("여행"), "diary": "일기"}),
            ("/api/answers/prediction", {
                "situation": "과제", "action": "공부",
                "planned_record_id": record_id, "answer": "몰라"}),
            ("/api/answers/clarify", {
                "record_id": record_id, "field": "action", "value": "먹기"}),
        )
        for path, payload in requests:
            with self.subTest(path=path):
                body = self.call("POST", path, payload, status=400)
                self.assertIsInstance(body["error"], str)


class KeyStaysOnServerTest(ServerCase):
    """요구 18: 모든 응답(헤더 포함)에 API 키가 없다."""

    def responses(self):
        for path in ("/", "/app.js", "/style.css", "/api/status", "/api/patterns",
                     "/.env", "/../.env"):
            yield path, self.request("GET", path)
        posts = (
            ("/api/extract", {"diary": "과제를 했다"}),
            ("/api/extract", {"diary": " "}),
            ("/api/records", {"fields": fields("과제", "공부", "편안", date=day(1)),
                              "diary": "일기"}),
            ("/api/records", {"fields": fields("과제", "공부", "불안", date=day(2)),
                              "diary": "일기"}),
            ("/api/records", {"fields": fields("여행"), "diary": "일기"}),
            ("/api/open", {}),
            ("/api/answers/prediction", {
                "situation": "과제", "action": "공부",
                "planned_record_id": "r1", "answer": "맞아"}),
            ("/api/answers/clarify", {"record_id": "r2", "field": "reason", "value": "마감"}),
        )
        for path, payload in posts:
            yield path, self.request("POST", path, payload)

    def test_key_never_appears(self):
        for path, (_, headers, body) in self.responses():
            with self.subTest(path=path):
                self.assertNotIn(KEY.encode(), body)
                self.assertNotIn(KEY, repr(headers))
        self.assertTrue(self.transport.requests, "AI 경로를 지나지 않았다")


class KeyStaysOnServerWhenAiFailsTest(KeyStaysOnServerTest):
    fail_ai = True


if __name__ == "__main__":
    unittest.main()
