"""요구 45: 노션 연결. 펫이 내 노션의 일정을 읽고, 판단한 것을 일지 DB에 쓴다.

진짜 노션에는 보내지 않는다. 가짜 노션(FakeNotion)이 요청을 받아 적어 둔다.
"""

import json
import os
import tempfile
import unittest
import urllib.error
from datetime import datetime
from unittest import mock

from pet.checkin import plan_checkin
from pet.notion import Notion, database_id, make_notion, situation_of
from pet.service import PetService
from pet.store import Store
from tests.helpers import rec

TODAY = "2026-12-17"
SCHEDULE = "a" * 32
JOURNAL = "b" * 32


def page(name, day, kind=None):
    props = {"이름": {"type": "title", "title": [{"plain_text": name}]},
             "날짜": {"type": "date", "date": {"start": day}}}
    if kind:
        props["종류"] = {"type": "select", "select": {"name": kind}}
    return {"id": f"p-{name}", "properties": props}


JOURNAL_SCHEMA = {"properties": {
    "제목": {"type": "title"}, "날짜": {"type": "date"}, "계기": {"type": "select"},
    "본 것": {"type": "rich_text"}, "알아챈 것": {"type": "rich_text"},
    "정한 것": {"type": "rich_text"}, "펫의 계획": {"type": "rich_text"},
}}


class FakeNotion:
    def __init__(self, pages=(), fail=None):
        self.pages = list(pages)
        self.fail = fail
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, headers, json.loads(body) if body else None))
        if self.fail:
            raise urllib.error.HTTPError(url, self.fail, "no", None, None)
        if url.endswith(f"databases/{SCHEDULE}/query"):
            return json.dumps({"results": self.pages}).encode()
        if url.endswith(f"databases/{JOURNAL}"):
            return json.dumps(JOURNAL_SCHEMA).encode()
        if url.endswith("/pages"):
            return b"{}"
        raise AssertionError(url)

    def written(self):
        return [body for method, url, _, body in self.calls if url.endswith("/pages")]


def notion(fake):
    return Notion("secret", SCHEDULE, JOURNAL, transport=fake, background=False)


class SettingsTest(unittest.TestCase):
    def test_off_without_token(self):
        self.assertIsNone(make_notion({}))
        self.assertIsNone(make_notion({"NOTION_TOKEN": "secret"}))
        self.assertIsNotNone(make_notion({"NOTION_TOKEN": "secret", "NOTION_JOURNAL_DB": JOURNAL}))

    def test_database_id_from_url(self):
        url = "https://www.notion.so/me/1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d?v=0123456789abcdef0123456789abcdef"
        self.assertEqual(database_id(url), "0123456789abcdef0123456789abcdef")
        self.assertEqual(database_id("https://www.notion.so/me/1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d"),
                         "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d")
        self.assertEqual(database_id("없음"), "")

    def test_situation_words(self):
        self.assertEqual(situation_of("", "기말고사"), "발표·시험")
        self.assertEqual(situation_of("마감"), "과제")
        self.assertEqual(situation_of("", "동아리 친구 생일"), "인간관계")
        self.assertEqual(situation_of("", "치과"), "기타")


class ScheduleTest(unittest.TestCase):
    def test_reads_upcoming_only(self):
        fake = FakeNotion([page("기말고사", "2026-12-20", "시험"), page("지난 과제", "2026-12-10"),
                           page("먼 약속", "2027-01-30"), page("과제 마감", "2026-12-17T23:00:00.000+09:00")])
        items = notion(fake).upcoming(TODAY, 3)
        self.assertEqual([(i["date"], i["name"], i["situation"]) for i in items],
                         [("2026-12-17", "과제 마감", "과제"), ("2026-12-20", "기말고사", "발표·시험")])
        self.assertTrue(all(i["planned"] and i["source"] == "notion" for i in items))
        _, url, headers, _ = fake.calls[0]
        self.assertTrue(url.startswith("https://api.notion.com/v1/"))
        self.assertEqual(headers["Authorization"], "Bearer secret")

    def test_failure_gives_empty_and_reason(self):
        client = notion(FakeNotion(fail=403))
        self.assertEqual(client.upcoming(TODAY, 3), [])
        self.assertEqual(client.status["schedule"], "실패")
        self.assertIn("초대", client.status["error"])

    def test_morning_letter_uses_notion_name(self):
        records = [rec("발표·시험", "공부", "피곤", date=f"2026-11-0{n}") for n in (1, 3, 5)]
        schedule = notion(FakeNotion([page("기말고사", "2026-12-20", "시험")])).upcoming(TODAY, 3)
        letter = plan_checkin(records, [], "morning", TODAY, schedule)
        self.assertEqual(letter["kind"], "ahead")
        self.assertTrue(letter["plan"].startswith("12월 20일 기말고사까지 3일 남았어. 지난번엔 시험 전에"))
        self.assertEqual(letter["saw"], "아침에 노션 일정을 살펴봤어")

    def test_tomorrow_is_said_as_tomorrow(self):
        schedule = notion(FakeNotion([page("울산 여행", "2026-12-18")])).upcoming(TODAY, 3)
        self.assertEqual(schedule[0]["situation"], "휴식")
        letter = plan_checkin([], [], "morning", TODAY, schedule)
        self.assertEqual(letter["noticed"], "내일 울산 여행이 있지.")

    def test_never_sends_anywhere_else(self):
        from pet.notion import NotionError, _urllib_transport
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(NotionError):
                _urllib_transport("POST", "https://example.com/v1/pages", {}, b"{}", 1)
            urlopen.assert_not_called()


class JournalTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.service = PetService(Store(os.path.join(folder.name, "pet.json")))
        self.fake = FakeNotion([page("기말고사", "2026-12-19", "시험")])
        self.service.notion = notion(self.fake)

    def test_checkin_writes_one_row(self):
        letter = self.service.check_in("morning", datetime(2026, 12, 17, 9, 0))
        self.assertIn("기말고사", letter["plan"])
        rows = self.fake.written()
        self.assertEqual(len(rows), 1)
        props = rows[0]["properties"]
        self.assertEqual(rows[0]["parent"], {"database_id": JOURNAL})
        self.assertEqual(props["계기"], {"select": {"name": "아침 체크인"}})
        self.assertEqual(props["본 것"]["rich_text"][0]["text"]["content"], "아침에 노션 일정을 살펴봤어")
        self.assertIn("기말고사", props["펫의 계획"]["rich_text"][0]["text"]["content"])
        self.assertNotIn("기다리는 것", props)  # 노션 DB에 없는 칸은 건너뛴다.
        self.assertEqual(self.service.notion.status["written"], 1)

    def test_diary_text_is_never_sent(self):
        diary = "아무에게도 보여 주지 않을 비밀 문장"
        self.service.save_record({"situation": "과제", "action": None, "emotion": "불안",
                                  "time_slot": "저녁", "date": TODAY}, diary, datetime(2026, 12, 17, 20, 0))
        self.service.open_app(datetime(2026, 12, 17, 20, 1))
        self.assertTrue(self.fake.written())
        sent = json.dumps([call[3] for call in self.fake.calls], ensure_ascii=False)
        self.assertNotIn(diary, sent)
        self.assertNotIn("비밀", sent)

    def test_app_keeps_working_when_notion_fails(self):
        self.fake.fail = 401
        letter = self.service.check_in("evening", datetime(2026, 12, 17, 21, 0))
        self.assertTrue(letter["plan"])
        self.assertEqual(len(self.service.store.letters), 1)
        self.assertEqual(self.service.notion.status["journal"], "실패")
        self.assertIn("NOTION_TOKEN", self.service.notion.status["error"])

    def test_view(self):
        view = self.service.notion_view(TODAY)
        self.assertTrue(view["enabled"])
        self.assertEqual(view["upcoming"], [{"date": "2026-12-19", "name": "기말고사"}])
        self.service.notion = None
        self.assertEqual(self.service.notion_view(TODAY), {"enabled": False})


if __name__ == "__main__":
    unittest.main()
