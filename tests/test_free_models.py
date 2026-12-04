"""요구 18과 PLAN.md 0절 k·q: 무료(:free) 모델만 쓰고, 여러 모델은 models로 보낸다.

urllib.request.urlopen은 가짜로 바꾸고 소켓 연결도 막아 아무것도 밖으로 나가지 않는다.
server.main 시험은 임시 폴더의 .env와 저장 파일만 쓰고, 실제 .env를 열면 실패한다.
"""

import contextlib
import inspect
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import server
from pet.ai_client import AIError, OpenRouterAI
from tests.helpers import ASK, COMPARE, NOW, TODAY

ROOT = Path(__file__).resolve().parents[1]
KEY = "TEST-KEY-123"
CONTEXT = {"trigger": "save", "new_record": None, "details": {}}
FROM_AI = {"situation": "과제", "emotion": "불안", "action": "공부",
           "time_slot": "밤", "reason": None, "planned": False}
PICKED = {"choice": COMPARE, "reason": "견줘 보려고"}
FREE = ("a/x:free", "a/x:free,b/y:free")
NOT_FREE = ("test/model", "a/x:free,b/y", "b/y,a/x:free", "a/x:free-preview", "a/free")


def reply(content):
    text = json.dumps(content, ensure_ascii=False)
    return json.dumps({"choices": [{"message": {"content": text}}]}).encode("utf-8")


class Response(io.BytesIO):
    """urlopen이 돌려주는 응답의 가짜."""

    status = 200

    def getcode(self):
        return self.status


class Transport:
    def __init__(self, response):
        self.response = response
        self.bodies = []

    def __call__(self, url, headers, body, timeout):
        self.bodies.append(body)
        return self.response


class NoNetworkCase(unittest.TestCase):
    """urlopen을 가짜로 바꾸고, 이름 풀이와 연결을 모두 막는다."""

    def setUp(self):
        self.connections = []

        def refuse(*args, **kwargs):
            self.connections.append(args)
            raise OSError("시험에서는 네트워크를 쓰지 않는다")

        for target in ("socket.getaddrinfo", "socket.create_connection",
                       "socket.socket.connect", "socket.socket.connect_ex"):
            self.start(mock.patch(target, refuse))
        self.urlopen = self.start(mock.patch("urllib.request.urlopen"))

    def start(self, patcher):
        started = patcher.start()
        self.addCleanup(patcher.stop)
        return started

    def respond(self, content):
        self.urlopen.side_effect = lambda *args, **kwargs: Response(reply(content))


class FreeModelGuardTest(NoNetworkCase):
    """결정 q: transport가 없으면 보내기 직전에 무료 모델인지 확인한다."""

    def test_nothing_is_sent_for_a_model_that_is_not_free(self):
        self.respond(FROM_AI)
        for model in NOT_FREE:
            ai = OpenRouterAI(KEY, model)
            for name, call in (("extract", lambda: ai.extract("일기", TODAY)),
                               ("choose", lambda: ai.choose([ASK, COMPARE], CONTEXT))):
                with self.subTest(model=model, method=name):
                    self.urlopen.reset_mock()
                    with self.assertRaises(AIError):
                        call()
                    self.assertEqual(self.urlopen.call_count, 0)
                    self.assertEqual(self.connections, [])

    def test_free_models_are_sent_through_urlopen(self):
        for model in FREE:
            ai = OpenRouterAI(KEY, model)
            with self.subTest(model=model, method="extract"):
                self.urlopen.reset_mock()
                self.respond(FROM_AI)
                self.assertEqual(ai.extract("일기", TODAY), FROM_AI)
                self.assertEqual(self.urlopen.call_count, 1)
            with self.subTest(model=model, method="choose"):
                self.urlopen.reset_mock()
                self.respond(PICKED)
                self.assertEqual(ai.choose([ASK, COMPARE], CONTEXT), PICKED)
                self.assertEqual(self.urlopen.call_count, 1)

    def test_a_fake_transport_is_not_checked(self):
        transport = Transport(reply(FROM_AI))
        ai = OpenRouterAI(KEY, "test/model", transport=transport)
        self.assertEqual(ai.extract("일기", TODAY), FROM_AI)
        self.assertEqual(len(transport.bodies), 1)
        self.assertEqual(self.urlopen.call_count, 0)


class ModelsFieldTest(unittest.TestCase):
    """결정 k: 쉼표로 여러 모델을 적으면 요청 본문에 models를 보낸다."""

    def payloads(self, model):
        """extract와 choose가 보낸 요청 본문."""
        for name, content in (("extract", FROM_AI), ("choose", PICKED)):
            transport = Transport(reply(content))
            ai = OpenRouterAI(KEY, model, transport=transport)
            if name == "extract":
                ai.extract("일기", TODAY)
            else:
                ai.choose([ASK, COMPARE], CONTEXT)
            [body] = transport.bodies
            yield name, json.loads(body.decode("utf-8"))

    def test_several_models(self):
        for models in (["a/x:free", "b/y:free"], ["a/x:free", "b/y:free", "c/z:free"]):
            for name, payload in self.payloads(",".join(models)):
                with self.subTest(models=models, method=name):
                    self.assertEqual(payload.get("models"), models)
                    self.assertNotIn("model", payload)

    def test_one_model(self):
        for name, payload in self.payloads("a/x:free"):
            with self.subTest(method=name):
                self.assertEqual(payload.get("model"), "a/x:free")
                self.assertNotIn("models", payload)


class MainTurnsAiOffTest(NoNetworkCase):
    """결정 q: server.main은 무료 모델이 아니면 AI를 끈다."""

    def run_main(self, model):
        """임시 .env로 main()을 돌려 make_server에 넘어간 (service, ai_enabled)를 돌려준다."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env_path = os.path.join(folder.name, ".env")
        data_path = os.path.join(folder.name, "pet.json")
        with open(env_path, "w", encoding="utf-8") as file:
            file.write(f"OPENROUTER_API_KEY={KEY}\nOPENROUTER_MODEL={model}\n")

        real_build = server.build_service
        real_open = io.open
        real_env = os.path.realpath(ROOT / ".env")
        opened_real_env = []
        served = []

        def build(*args, **kwargs):
            bound = inspect.signature(real_build).bind(*args, **kwargs)
            bound.arguments["env_path"] = env_path
            bound.arguments["data_path"] = data_path
            return real_build(*bound.args, **bound.kwargs)

        def make(service, **kwargs):
            served.append((service, kwargs["ai_enabled"]))
            return mock.MagicMock()

        def guarded_open(file, *args, **kwargs):
            if (isinstance(file, (str, bytes, os.PathLike))
                    and os.path.realpath(os.fsdecode(file)) == real_env):
                opened_real_env.append(file)
                raise AssertionError("실제 .env를 열려고 했다")
            return real_open(file, *args, **kwargs)

        before = os.getcwd()
        os.chdir(folder.name)
        try:
            with mock.patch.object(server, "build_service", build), \
                    mock.patch.object(server, "make_server", make), \
                    mock.patch.object(sys, "argv", ["server.py"]), \
                    mock.patch("builtins.open", guarded_open), \
                    mock.patch("io.open", guarded_open), \
                    contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                server.main()
        finally:
            os.chdir(before)
        self.assertEqual(opened_real_env, [])
        [result] = served
        return result

    def test_off_when_any_model_is_not_free(self):
        for model in NOT_FREE:
            with self.subTest(model=model):
                service, ai_enabled = self.run_main(model)
                self.assertIs(ai_enabled, False)
                self.assertEqual(service.tell("일기", None, NOW),
                                 {"saved": False, "reason": "off"})
                self.assertEqual(self.urlopen.call_count, 0)

    def test_on_when_every_model_is_free(self):
        for model in FREE:
            with self.subTest(model=model):
                _, ai_enabled = self.run_main(model)
                self.assertIs(ai_enabled, True)


if __name__ == "__main__":
    unittest.main()
