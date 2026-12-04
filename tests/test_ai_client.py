"""요구 4·18: AI 연결. 가짜 전송만 쓰고 네트워크를 쓰지 않는다."""

import json
import os
import tempfile
import unittest
import urllib.error

from pet.ai_client import AIError, OpenRouterAI, make_ai, parse_json_object
from pet.env import load_env
from pet.judgement import decide
from tests.helpers import ASK, COMPARE

KEY = "TEST-KEY-123"
URL = "https://openrouter.ai/api/v1/chat/completions"
CONTEXT = {"trigger": "save", "new_record": None, "details": {}}


def reply(content):
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")


class Transport:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.requests = []

    def __call__(self, url, headers, body, timeout):
        self.requests.append((url, headers, body, timeout))
        if self.error is not None:
            raise self.error
        return self.response


class ParseJsonObjectTest(unittest.TestCase):
    def test_plain_and_fenced_json(self):
        for text in ('{"choice": "되묻기"}',
                     '```json\n{"choice": "되묻기"}\n```',
                     '```\n{"choice": "되묻기"}\n```'):
            with self.subTest(text=text):
                self.assertEqual(parse_json_object(text), {"choice": "되묻기"})

    def test_text_without_an_object_is_an_error(self):
        for text in ("", "잘 모르겠어요", "{깨진", "[1, 2]"):
            with self.subTest(text=text):
                with self.assertRaises(AIError):
                    parse_json_object(text)


class MakeAiTest(unittest.TestCase):
    def test_needs_both_key_and_model(self):
        for env in ({}, {"OPENROUTER_API_KEY": KEY}, {"OPENROUTER_MODEL": "test/model"},
                    {"OPENROUTER_API_KEY": "", "OPENROUTER_MODEL": "test/model"},
                    {"OPENROUTER_API_KEY": KEY, "OPENROUTER_MODEL": ""}):
            with self.subTest(env=env):
                self.assertIsNone(make_ai(env, transport=Transport()))

    def test_with_both(self):
        env = {"OPENROUTER_API_KEY": KEY, "OPENROUTER_MODEL": "test/model"}
        self.assertIsInstance(make_ai(env, transport=Transport()), OpenRouterAI)


class LoadEnvTest(unittest.TestCase):
    def test_reads_lines_skips_comments_and_removes_quotes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, ".env")
            with open(path, "w", encoding="utf-8") as file:
                file.write("# 설명\n\nOPENROUTER_API_KEY=abc123\n"
                           'OPENROUTER_MODEL="test/model"\n'
                           "OTHER='x y'\n")
            self.assertEqual(load_env(path), {
                "OPENROUTER_API_KEY": "abc123",
                "OPENROUTER_MODEL": "test/model",
                "OTHER": "x y"})

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(load_env(os.path.join(folder, "없는파일")), {})


class OpenRouterRequestTest(unittest.TestCase):
    def test_extract(self):
        expected = {"situation": "과제", "emotion": "불안", "action": "공부",
                    "time_slot": "밤", "reason": None, "planned": False}
        text = "```json\n" + json.dumps(expected, ensure_ascii=False) + "\n```"
        transport = Transport(reply(text))
        ai = OpenRouterAI(KEY, "test/model", transport=transport)
        self.assertEqual(ai.extract("도서관에서 과제를 했다", "2026-12-03"), expected)

        self.assertEqual(len(transport.requests), 1)
        url, headers, body, timeout = transport.requests[0]
        self.assertEqual(url, URL)
        self.assertEqual(headers["Authorization"], f"Bearer {KEY}")
        self.assertIsInstance(body, bytes)
        payload = json.loads(body.decode("utf-8"))
        self.assertEqual(payload["model"], "test/model")
        self.assertIsInstance(payload["messages"], list)
        self.assertIn("도서관에서 과제를 했다",
                      json.dumps(payload["messages"], ensure_ascii=False))
        self.assertNotIn(KEY.encode(), body)
        self.assertEqual(timeout, 20)

    def test_choose(self):
        picked = {"choice": COMPARE, "reason": "견줘 보려고"}
        transport = Transport(reply(json.dumps(picked, ensure_ascii=False)))
        ai = OpenRouterAI(KEY, "test/model", transport=transport, timeout=5)
        self.assertEqual(ai.choose([ASK, COMPARE], CONTEXT), picked)
        self.assertEqual(transport.requests[0][0], URL)
        self.assertEqual(transport.requests[0][3], 5)


class OpenRouterFailureTest(unittest.TestCase):
    def broken(self):
        return {
            "연결 실패": Transport(error=urllib.error.URLError("down")),
            "시간 초과": Transport(error=TimeoutError()),
            "입출력 오류": Transport(error=OSError("boom")),
            "JSON이 아닌 응답": Transport(b"not json"),
            "빈 choices": Transport(b'{"choices": []}'),
            "오류 응답": Transport(b'{"error": {"message": "no credit"}}'),
            "글만 있는 답": Transport(reply("잘 모르겠어요")),
            "내용 없음": Transport(reply(None)),
        }

    def test_every_failure_is_an_ai_error(self):
        for label, transport in self.broken().items():
            ai = OpenRouterAI(KEY, "test/model", transport=transport)
            with self.subTest(label, method="extract"):
                with self.assertRaises(AIError):
                    ai.extract("일기", "2026-12-03")
            with self.subTest(label, method="choose"):
                with self.assertRaises(AIError):
                    ai.choose([ASK, COMPARE], CONTEXT)

    def test_a_failing_ai_falls_back_to_the_fixed_order(self):
        ai = OpenRouterAI(KEY, "test/model", transport=Transport(error=OSError("down")))
        decision = decide([ASK, COMPARE], ai, CONTEXT)
        self.assertEqual(decision["choice"], ASK)
        self.assertEqual(decision["decided_by"], "fallback")


if __name__ == "__main__":
    unittest.main()
