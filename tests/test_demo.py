"""체험 모드: 키, 노션, 인터넷 없이 켜지고, 펫의 판단은 실제 앱과 같은 코드로 움직인다."""

import json
import threading
import unittest
import urllib.request
from unittest import mock

import demo
import pet.service
import server


class DemoTest(unittest.TestCase):
    def setUp(self):
        for module in (server, pet.service):  # 다른 테스트의 시계를 건드리지 않게 되돌린다.
            patcher = mock.patch.object(module, "datetime", module.datetime)
            patcher.start()
            self.addCleanup(patcher.stop)
        base = demo.DemoClock._base.replace(hour=9, minute=0, second=0)
        demo.DemoClock.set(base)
        self.day = lambda n: (base.date() + demo.dt.timedelta(days=n)).isoformat()
        with mock.patch.object(demo, "THINK_SECONDS", 0):
            self.server = demo.make_demo_server(0)
        patcher = mock.patch.object(demo, "THINK_SECONDS", 0)
        patcher.start()
        self.addCleanup(patcher.stop)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        with urllib.request.urlopen(f"http://127.0.0.1:{self.server.server_address[1]}{path}", data=data, timeout=5) as answer:
            text = answer.read().decode()
        return text if path == "/" else json.loads(text)

    def mine(self):
        return [(r["name"], r["date"], r["time"]) for r in self.call("/demo/schedule")["schedule"] if r["pet"]]

    def letter(self):
        for _ in range(200):
            box = self.call("/api/letters")
            if not box["seeking"]:
                return box["letters"][0]
        self.fail("펫이 돌아오지 않았다")

    def tell(self, name):
        saved = self.call("/api/diaries", {"diary": demo.SAMPLES[name]["diary"], "date": self.day(0)})
        self.assertTrue(saved["saved"])
        return saved, self.letter()

    def test_the_page_says_it_is_a_demo(self):
        page = self.call("/")
        self.assertIn("체험 모드", page)
        self.assertNotIn("__DEMO__", page)

    def test_acts_moves_and_learns(self):
        self.assertEqual(self.mine(), [("산책", self.day(0), "19:00")])
        self.call("/demo/clock", {"to": "evening"})
        question = self.letter()["question"]
        self.call("/api/answers/result", {"trial_id": question["trial_id"], "answer": "못 했어"})
        self.assertEqual(self.mine(), [("산책", self.day(1), "19:00")])

    def test_three_diaries(self):
        _, letter = self.tell("힘든 날")
        self.assertEqual(letter["question"]["action"], "인형뽑기방 가기")
        self.tell("좋은 날")
        self.assertIn("엘피바 가기", [name for name, _, _ in self.mine()])
        saved, letter = self.tell("미룬 다짐")
        self.assertEqual(saved["reaction"]["choice"], "계획하기")
        self.assertIn("수영 배우기, 첫걸음만 잘라 왔어", letter["plan"])

    def test_other_diaries_are_not_read(self):
        self.assertFalse(self.call("/api/diaries", {"diary": "다른 이야기", "date": self.day(0)})["saved"])

    def test_never_touches_my_files_or_the_internet(self):
        with open(demo.__file__, encoding="utf-8") as stream:
            code = stream.read()
        for word in ("load_env", "pet.json", "make_ai", "make_notion"):
            self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
