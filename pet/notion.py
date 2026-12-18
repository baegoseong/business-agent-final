"""노션 연결: 펫이 내 노션의 일정을 읽고, 자기가 판단한 것을 일지 DB에 한 줄씩 쓴다.

- 노션이 공식으로 열어 둔 API를 Python 기본 기능(urllib)으로 부른다. 설치할 것은 없다.
- 앞둔 일을 위해 펫이 고른 행동을 일정 DB에 넣고, 옮기고, 뺀다. 펫이 넣은 줄만 고친다(id를 저장해 둔다).
- 일기 원문은 보내지 않는다. 일지에는 펫이 본 것, 알아챈 것, 정한 것, 계획만 쓴다.
- 키가 없거나 연결이 실패해도 앱은 그대로 돈다. 실패는 상태에만 적는다.
- DB의 칸 이름은 조금 달라도 된다. 칸의 종류(제목, 날짜, 선택)로 찾는다.
"""

from __future__ import annotations

import json
import re
import threading
import time
import traceback
import urllib.error
import urllib.request
from datetime import date as Date, timedelta

API = "https://api.notion.com/v1"
VERSION = "2022-06-28"
TIMEOUT = 10
CACHE_SECONDS = 300
PET_MARK = "(펫이 넣음)"  # 펫이 넣은 일정의 이름 끝에 붙는다. 내 일정과 헷갈리지 않게 한다.
TEXT_MAX = 1900  # 노션 글 칸 하나의 한도(2000자)보다 조금 짧게

# 일정 DB의 "종류"나 이름에 들어 있는 말 → 펫이 쓰는 상황
SITUATION_WORDS = [
    ("발표·시험", ("시험", "발표", "고사", "퀴즈", "면접", "테스트")),
    ("과제", ("과제", "마감", "제출", "레포트", "리포트", "보고서", "프로젝트")),
    ("일·알바", ("알바", "근무", "출근", "회의", "업무", "회사")),
    ("인간관계", ("약속", "만남", "모임", "생일", "데이트", "친구")),
    ("휴식", ("휴식", "여행", "휴가", "쉬는")),
]

# 일지 DB에 쓰는 칸. 노션 DB에 없는 칸은 건너뛴다.
JOURNAL_TEXT = {"본 것": "saw", "알아챈 것": "noticed", "정한 것": "then", "펫의 계획": "plan", "기다리는 것": "waiting"}
TRIGGER_NAMES = {"morning": "아침 체크인", "evening": "저녁 체크인", "open": "앱을 열었을 때", "tell": "일기를 읽고",
                 "answer": "내 답을 듣고"}


class NotionError(Exception):
    pass


def database_id(text: str) -> str:
    """DB 주소나 ID에서 32자리 ID를 꺼낸다. 없으면 빈 글자."""
    text = (text or "").strip()
    found = re.findall(r"[0-9a-fA-F]{32}", text.replace("-", ""))
    return found[-1].lower() if found else ""


def situation_of(*words: str) -> str:
    joined = " ".join(w for w in words if w)
    for situation, keys in SITUATION_WORDS:
        if any(key in joined for key in keys):
            return situation
    return "기타"


def _urllib_transport(method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> bytes:
    """노션으로 나가는 유일한 길. api.notion.com 말고는 보내지 않는다."""
    if not url.startswith(API + "/"):
        raise NotionError("노션 주소가 아니에요.")
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _plain(rich: list) -> str:
    return "".join(part.get("plain_text") or part.get("text", {}).get("content", "") for part in rich or [])


def _of_type(properties: dict, kind: str) -> list[tuple[str, dict]]:
    return [(name, prop) for name, prop in properties.items() if prop.get("type") == kind]


def _text(value: str) -> list:
    return [{"type": "text", "text": {"content": value[:TEXT_MAX]}}]


def _with_zone(at: str) -> str:
    """시각에 시간대를 붙인다. 없으면 노션이 세계 표준시로 읽어 9시간 어긋난다."""
    zone = time.strftime("%z")
    return f"{at}{zone[:3]}:{zone[3:]}" if zone else at


class Notion:
    def __init__(self, token: str, schedule_db: str = "", journal_db: str = "", transport=None,
                 background: bool = True):
        self._token = token
        self.schedule_db = database_id(schedule_db)
        self.journal_db = database_id(journal_db)
        self._transport = transport or _urllib_transport
        self._background = background
        self._lock = threading.Lock()
        self._cache: tuple[float, tuple, list] | None = None
        self._journal_props: dict | None = None
        self.status = {"schedule": None, "journal": None, "error": None, "written": 0}

    # ── 부르기 ─────────────────────────────────────────────
    def _call(self, method: str, path: str, payload: dict | None = None) -> dict:
        headers = {"Authorization": f"Bearer {self._token}", "Notion-Version": VERSION,
                   "Content-Type": "application/json"}
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        try:
            raw = self._transport(method, f"{API}/{path}", headers, body, TIMEOUT)
        except urllib.error.HTTPError as error:
            raise NotionError(_http_reason(error.code)) from None
        except NotionError:
            raise
        except Exception as error:  # 인터넷이 끊겼거나 시간 초과
            raise NotionError(f"노션에 닿지 못했어요({type(error).__name__}).") from None
        return json.loads(raw.decode("utf-8"))

    def _fail(self, part: str, error: Exception) -> None:
        self.status[part] = "실패"
        self.status["error"] = str(error)

    # ── 노션 → 펫: 다가오는 일정 ───────────────────────────────
    def upcoming(self, today: str, days: int) -> list[dict]:
        """오늘부터 days일 안의 일정을 펫의 '앞둔 일' 기록 모양으로 돌려준다. 실패하면 빈 목록."""
        if not self.schedule_db:
            return []
        with self._lock:
            if self._cache and self._cache[1] == (today, days) and time.time() - self._cache[0] < CACHE_SECONDS:
                return list(self._cache[2])
        end = (Date.fromisoformat(today) + timedelta(days=days)).isoformat()
        try:
            pages = self._call("POST", f"databases/{self.schedule_db}/query", {"page_size": 100}).get("results", [])
        except NotionError as error:
            self._fail("schedule", error)
            return []
        items = []
        for page in pages:
            props = page.get("properties", {})
            titles = _of_type(props, "title")
            dates = _of_type(props, "date")
            if not titles or not dates or not dates[0][1].get("date"):
                continue
            start = dates[0][1]["date"].get("start") or ""
            day = start[:10]
            if not (today <= day <= end):
                continue
            name = _plain(titles[0][1].get("title")).strip() or "일정"
            if name.endswith(PET_MARK):  # 펫이 넣은 것은 앞둔 일이 아니다.
                continue
            kinds = [(p.get("select") or {}).get("name", "") for _, p in _of_type(props, "select")]
            items.append({
                "id": f"notion-{page.get('id', '').replace('-', '')}",
                "date": day, "name": name[:20], "situation": situation_of(*kinds, name),
                "planned": True, "source": "notion", "action": None, "emotion": None,
                "time": start[11:16] or None,
                "end_time": (dates[0][1]["date"].get("end") or "")[11:16] or None,
            })
        items.sort(key=lambda r: r["date"])
        with self._lock:
            self._cache = (time.time(), (today, days), items)
        self.status["schedule"] = "연결됨"
        if self.status.get("journal") != "실패":
            self.status["error"] = None
        return list(items)

    # ── 펫 → 노션: 펫이 넣은 일정 ──────────────────────────────
    # 실패하면 NotionError를 낸다. 넣지 못했는데 넣었다고 말하지 않기 위해서다.
    def _change(self, method: str, path: str, payload: dict | None = None) -> dict:
        try:
            answer = self._call(method, path, payload)
        except NotionError as error:
            self._fail("schedule", error)
            raise
        with self._lock:
            self._cache = None
        return answer

    def _entry_props(self, name: str | None, date: str, start: str, end: str) -> dict:
        schema = self._change("GET", f"databases/{self.schedule_db}").get("properties", {})
        titles, dates = _of_type(schema, "title"), _of_type(schema, "date")
        if not titles or not dates:
            raise NotionError("일정 DB에 이름 칸과 날짜 칸이 있어야 해요.")
        props = {dates[0][0]: {"date": {"start": _with_zone(f"{date}T{start}:00"),
                                        "end": _with_zone(f"{date}T{end}:00")}}}
        if name is not None:
            props[titles[0][0]] = {"title": _text(f"{name} {PET_MARK}")}
        return props

    def add_entry(self, name: str, date: str, start: str, end: str) -> str:
        """일정 DB에 한 줄을 넣고 그 줄의 id를 돌려준다."""
        page = self._change("POST", "pages", {"parent": {"database_id": self.schedule_db},
                                              "properties": self._entry_props(name, date, start, end)})
        if not page.get("id"):
            raise NotionError("노션이 넣은 일정을 알려 주지 않았어요.")
        return page["id"]

    def move_entry(self, page_id: str, date: str, start: str, end: str, name: str | None = None) -> None:
        self._change("PATCH", f"pages/{page_id}", {"properties": self._entry_props(name, date, start, end)})

    def remove_entry(self, page_id: str) -> None:
        """휴지통으로 보낸다. 노션에서 되살릴 수 있다."""
        self._change("PATCH", f"pages/{page_id}", {"archived": True})

    def read_entry(self, page_id: str) -> dict | None:
        """펫이 넣은 줄의 지금 날짜와 시각. 내가 지웠으면 None."""
        page = self._change("GET", f"pages/{page_id}")
        if page.get("archived") or page.get("in_trash"):
            return None
        dates = _of_type(page.get("properties", {}), "date")
        value = (dates[0][1].get("date") if dates else None) or {}
        start, end = value.get("start") or "", value.get("end") or ""
        return {"date": start[:10] or None, "start": start[11:16] or None, "end": end[11:16] or None}

    # ── 펫 → 노션: 펫의 일지 ─────────────────────────────────
    def _journal_schema(self) -> dict:
        if self._journal_props is None:
            self._journal_props = self._call("GET", f"databases/{self.journal_db}").get("properties", {})
        return self._journal_props

    def journal_page(self, decision: dict) -> dict:
        """판단 한 번을 일지 DB의 한 줄로. DB에 있는 칸만 채운다."""
        schema = self._journal_schema()
        props: dict = {}
        title = _of_type(schema, "title")
        heading = decision.get("then") or decision.get("plan") or decision.get("choice") or "펫의 판단"
        if title:
            props[title[0][0]] = {"title": _text(heading)}
        at = decision.get("at") or ""
        if len(at) >= 19:
            at = _with_zone(at[:19])
        else:
            at = at[:10]
        for name, prop in _of_type(schema, "date")[:1]:
            props[name] = {"date": {"start": at}}
        for name, key in JOURNAL_TEXT.items():
            value = decision.get(key)
            if value and schema.get(name, {}).get("type") == "rich_text":
                props[name] = {"rich_text": _text(str(value))}
        when = TRIGGER_NAMES.get(decision.get("trigger"), "일기를 읽고")
        for name, prop in _of_type(schema, "select")[:1]:
            props[name] = {"select": {"name": when}}
        return {"parent": {"database_id": self.journal_db}, "properties": props}

    def write_journal(self, decision: dict) -> None:
        """일지에 한 줄 쓴다. 기본은 뒤에서 조용히 해서 펫의 대답을 늦추지 않는다."""
        if not self.journal_db:
            return
        if self._background:
            threading.Thread(target=self._write, args=(dict(decision),), name="notion", daemon=True).start()
        else:
            self._write(decision)

    def _write(self, decision: dict) -> None:
        try:
            self._call("POST", "pages", self.journal_page(decision))
        except NotionError as error:
            self._journal_props = None  # 칸을 바꿨을 수 있으니 다음에 다시 읽는다.
            self._fail("journal", error)
            return
        except Exception as error:
            traceback.print_exc()
            self._fail("journal", NotionError(type(error).__name__))
            return
        self.status["journal"] = "연결됨"
        self.status["written"] += 1
        if self.status.get("schedule") != "실패":
            self.status["error"] = None

    def view(self) -> dict:
        return {"enabled": True, "schedule": bool(self.schedule_db), "journal": bool(self.journal_db), **self.status}


def _http_reason(code: int) -> str:
    return {
        400: "노션이 요청을 이해하지 못했어요. DB의 칸을 확인해 주세요.",
        401: "노션 키가 맞지 않아요. .env의 NOTION_TOKEN을 확인해 주세요.",
        403: "이 DB에 펫의 연결이 초대되지 않았어요. DB 오른쪽 위 메뉴에서 연결을 추가해 주세요.",
        404: "DB를 찾지 못했어요. DB 주소를 확인하고, 연결을 초대했는지 봐 주세요.",
        429: "노션에 너무 자주 보냈어요. 잠시 뒤에 다시 해요.",
    }.get(code, f"노션 오류({code})")


def make_notion(env: dict, transport=None) -> Notion | None:
    """키와 DB가 하나라도 있으면 연결을 만든다. 키가 없으면 노션은 꺼져 있다."""
    token = (env.get("NOTION_TOKEN") or "").strip()
    schedule = env.get("NOTION_SCHEDULE_DB", "")
    journal = env.get("NOTION_JOURNAL_DB", "")
    if not token or not (database_id(schedule) or database_id(journal)):
        return None
    return Notion(token, schedule, journal, transport=transport)
