"""체험 모드. `python3 demo.py`로 켠다. API 키, 노션, 인터넷이 없어도 된다.

- 기록은 지어낸 것이고 메모리에만 둔다. data/ 폴더와 .env는 읽지도 쓰지도 않는다.
- AI와 노션 자리에는 정해 둔 답을 하는 가짜를 끼운다. 펫이 고르고, 넣고, 고치는 판단은 실제 앱과 같은 코드다.
- 시계를 넘길 수 있어 저녁이나 다음 날을 기다리지 않아도 된다.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time
from http.server import ThreadingHTTPServer

import pet.service
import server
from pet.ai_client import AIError
from pet.notion import PET_MARK, Notion
from pet.records import build_record
from pet.service import PetService
from pet.store import Store

HOST, PORT = "127.0.0.1", 8001  # 실제 앱(8000)과 겹치지 않게
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
TIMES = {"morning": "09:00", "evening": "21:00"}
THINK_SECONDS = 3  # 펫이 편지를 쓰러 나가 있는 시간


def _scene(situation, emotion, action, reason, line, quote, what=None) -> dict:
    return {"situation": situation, "emotion": emotion, "action": action, "time_slot": "저녁", "reason": reason,
            "planned": False, "line": line, "quote": quote, "what": what}


def _idea(name, say, minutes, mood) -> dict:
    return {"name": name, "say": say, "minutes": minutes, "mood": mood, "now": True}


def _step(name, minutes, small) -> dict:
    return {"name": name, "minutes": minutes, "small": small}


# 체험할 수 있는 일기 세 편과 정해 둔 AI의 답
SAMPLES = {
    "힘든 날": {
        "diary": "오늘 알바에서 손님한테 사람들 앞에서 크게 혼났다. 내 잘못도 아닌데 너무 억울하다.",
        "extract": {"heart": "답답함", "title": {"when": "손님한테 크게 혼나고", "me": "내 잘못도 아닌데 억울한 나"},
                    "inner": "왜 나한테만 그래…",
                    "scenes": [_scene("일·알바", "짜증", None, "손님한테 사람들 앞에서 크게 혼나서", "내 잘못도 아닌데…",
                                      "내 잘못도 아닌데 너무 억울하다.")]},
        "imagine": {"ideas": [
            _idea("인형뽑기방 가기", "나 인형 뽑았어. 토끼 하나 잡았어.", 30, "시끌벅적한"),
            _idea("지하철 종점 타기", "나 종점 탔어. 창문 불빛 봐.", 90, "움직이는"),
            _idea("코인 사진관 가기", "나 사진 찍었어. 표정 하나 찡그렸어.", 20, "조용한")], "again": None, "wishes": []},
    },
    "좋은 날": {
        "diary": "친구랑 엘피바에 처음 가 봤다. 음악이 좋아서 너무 행복했다.",
        "extract": {"heart": "기쁨", "title": {"when": "엘피바에 처음 가서", "me": "음악에 푹 빠진 나"}, "inner": "여기 또 오고 싶다.",
                    "scenes": [_scene("인간관계", "기쁨", "사람 만나기", "음악이 좋아서", "이 노래 진짜 좋다.",
                                      "음악이 좋아서 너무 행복했다.", "엘피바 가기")]},
        "imagine": {"ideas": [], "again": _idea("엘피바 가기", "나 아직도 그 노래 흥얼거려.", 90, "시끌벅적한"), "wishes": []},
    },
    "미룬 다짐": {
        "diary": "올해는 꼭 수영을 배우겠다고 다짐했는데 아직 등록도 못 했다. 기타 연습도 계속 미루고 있다.",
        "extract": {"heart": "자책", "title": {"when": "수영을 배우겠다고 해 놓고", "me": "아직 등록도 못 한 나"}, "inner": "또 미뤘네…",
                    "scenes": [_scene("기타", None, None, None, "또 미뤘네…", "아직 등록도 못 했다.")]},
        "imagine": {"ideas": [], "again": None, "wishes": [
            {"name": "수영 배우기", "say": "나 수경부터 썼어.", "due": None, "steps": [
                _step("가까운 수영장 찾기", 10, "지도에 수영장 검색"), _step("자유 수영 시간 보기", 5, "수영장 번호 저장"),
                _step("수영복 챙기기", 10, "가방 꺼내 놓기"), _step("수영장 가기", 60, "수영장 앞까지 걷기")]},
            {"name": "기타 연습하기", "say": "나 줄 하나 튕겨 봤어.", "due": None, "steps": [
                _step("기타 줄 맞추기", 15, "기타 꺼내 놓기"), _step("코드 하나 잡기", 10, "코드 그림 보기")]}]},
    },
}


class DemoAI:
    """정해 둔 일기 세 편에만 답한다."""

    @staticmethod
    def _find(diary: str) -> dict:
        for sample in SAMPLES.values():
            if sample["diary"] == " ".join(diary.split()):
                return sample
        raise AIError("체험 모드에서 읽을 수 없는 글")

    def extract(self, diary: str, today: str) -> dict:
        return json.loads(json.dumps(self._find(diary)["extract"]))

    def imagine(self, diary: str, clock: str, tried: list) -> dict:
        found = self._find(diary)
        time.sleep(THINK_SECONDS)
        return json.loads(json.dumps(found["imagine"]))


class DemoNotion:
    """메모리에만 있는 노션 일정. Notion 클래스가 보내는 요청을 그대로 받는다."""

    def __init__(self):
        self.pages: dict = {}

    def put(self, name: str, start: str, end: str | None = None, kind: str | None = None) -> str:
        page_id = f"demo{len(self.pages) + 1}"
        self.pages[page_id] = {"id": page_id, "archived": False, "properties": {
            "이름": {"type": "title", "title": [{"plain_text": name}]},
            "날짜": {"type": "date", "date": {"start": start, "end": end}},
            "종류": {"type": "select", "select": {"name": kind} if kind else None}}}
        return page_id

    def __call__(self, method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> bytes:
        payload = json.loads(body) if body else {}
        if url.endswith("/query"):
            answer = {"results": [p for p in self.pages.values() if not p["archived"]]}
        elif "/databases/" in url:
            answer = {"properties": {"이름": {"type": "title"}, "날짜": {"type": "date"}, "종류": {"type": "select"}}}
        elif method == "POST":
            props = payload["properties"]
            when = props["날짜"]["date"]
            answer = {"id": self.put(props["이름"]["title"][0]["text"]["content"], when["start"], when["end"])}
        else:
            answer = self.pages[url.rsplit("/", 1)[1]]
            if method == "PATCH":
                answer["archived"] = payload.get("archived", answer["archived"])
                props = payload.get("properties", {})
                if "날짜" in props:
                    answer["properties"]["날짜"]["date"] = props["날짜"]["date"]
                if "이름" in props:
                    answer["properties"]["이름"]["title"] = [{"plain_text": props["이름"]["title"][0]["text"]["content"]}]
        return json.dumps(answer).encode("utf-8")

    def schedule(self) -> list[dict]:
        rows = []
        for page in self.pages.values():
            if page["archived"]:
                continue
            name = page["properties"]["이름"]["title"][0]["plain_text"]
            start = page["properties"]["날짜"]["date"]["start"]
            rows.append({"name": name.replace(PET_MARK, "").strip(), "pet": name.endswith(PET_MARK),
                         "date": start[:10], "time": start[11:16]})
        return sorted(rows, key=lambda r: (r["date"], r["time"]))


class DemoClock(dt.datetime):
    """넘길 수 있는 시계."""

    _base = dt.datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    _from = time.monotonic()

    @classmethod
    def now(cls, tz=None):
        return cls._base + dt.timedelta(seconds=int(time.monotonic() - cls._from))

    @classmethod
    def set(cls, at: dt.datetime) -> None:
        cls._base, cls._from = at, time.monotonic()


def build_demo(now: dt.datetime) -> tuple[PetService, DemoNotion]:
    """지어낸 기록이 든 펫. 시험 전에 자주 불안했고, 산책이 세 번 중 두 번 도움이 됐다."""
    day = lambda ago: (now.date() - dt.timedelta(days=ago)).isoformat()
    store = Store(None)

    def record(ago, situation, emotion, action, slot, reason, diary):
        return store.add_record(build_record({
            "date": day(ago), "situation": situation, "emotion": emotion, "action": action,
            "time_slot": slot, "reason": reason}, diary))

    for ago, diary in ((45, "중간고사 공부를 하는데 하나도 안 외워져서 불안했다."), (31, "퀴즈 공부를 하다가 자꾸 초조해졌다."),
                       (17, "발표 연습을 했는데 틀릴까 봐 불안했다.")):
        record(ago, "발표·시험", "불안", "공부", "밤", "준비가 덜 된 것 같아서", diary)
    for ago, diary in ((24, "아무것도 하기 싫어서 밤늦게까지 폰만 봤다."), (12, "침대에 누워서 새벽까지 영상을 봤다."),
                       (5, "또 늦게까지 폰을 보다가 잤다.")):
        record(ago, "휴식", "우울", "폰 보기", "밤", "아무것도 하기 싫어서", diary)
    record(8, "인간관계", "기쁨", "사람 만나기", "저녁", "오랜만에 친구를 만나서", "오랜만에 친구를 만나서 떡볶이를 먹었다.")
    for ago, outcome in ((30, "good"), (16, "bad"), (10, "good")):
        at = f"{day(ago)}T20:00:00"
        trial = store.add_answer({"kind": "trial", "emotion": "불안", "action": "산책·운동", "answer": "해 볼게",
                                  "after_seq": store.last_seq, "at": at})
        store.add_answer({"kind": "result", "trial_id": trial["id"], "outcome": outcome, "record_id": None,
                          "text": None, "after_seq": store.last_seq, "at": at})

    board = DemoNotion()
    board.put("기말고사", (now.date() + dt.timedelta(days=3)).isoformat(), kind="시험")
    service = PetService(store, DemoAI())
    service.checkin_times = dict(TIMES)
    service.notion = Notion("demo", "d" * 32, "", transport=board, background=False)
    return service, board


# 화면 아래의 체험 막대. 실제 앱의 화면 파일은 바꾸지 않고, 여기서 보낼 때만 붙인다.
BAR = """
<style>
#demo { position: fixed; z-index: 50; left: 0; right: 0; bottom: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px;
  padding: 10px 18px; background: #4b3a32; color: #fff; font: 0.88rem/1.5 -apple-system, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif; }
#demo button { padding: 4px 12px; border-radius: 6px; background: #fff; color: #4b3a32; font: inherit; }
#demo .mine { color: #a9e5d4; }
body { padding-bottom: 130px; }
</style>
<div id="demo" role="region" aria-label="체험 모드">
  <strong>체험 모드</strong>
  <span>지어낸 기록과 정해 둔 AI 답을 써요. <span id="demo-now"></span></span>
  <span id="demo-samples">일기 넣기:</span>
  <span>시간 넘기기: <button type="button" data-to="evening">저녁 9시로</button> <button type="button" data-to="morning">다음 날 아침 9시로</button></span>
  <span id="demo-board" style="flex-basis: 100%" aria-live="polite"></span>
</div>
<script>
const DEMO = __DEMO__;
const RealDate = Date;
const demoGap = new RealDate(DEMO.now).getTime() - RealDate.now();
window.Date = class extends RealDate {
  constructor(...args) { if (args.length) super(...args); else super(RealDate.now() + demoGap); }
  static now() { return RealDate.now() + demoGap; }
};
document.querySelector("#demo-now").textContent = `지금은 ${new Date().toLocaleString("ko-KR", { month: "long", day: "numeric", weekday: "short", hour: "numeric", minute: "2-digit" })}이에요.`;
Object.entries(DEMO.samples).forEach(([name, diary]) => {
  const pick = document.createElement("button");
  pick.type = "button";
  pick.textContent = name;
  pick.addEventListener("click", () => {
    document.querySelector('.tab[data-tab="write"]').click();
    const box = document.querySelector("#diary");
    box.value = diary;
    box.dispatchEvent(new Event("input"));
    window.scrollTo(0, 0);
  });
  document.querySelector("#demo-samples").append(" ", pick);
});
document.querySelectorAll("#demo [data-to]").forEach((b) => b.addEventListener("click", async () => {
  await fetch("/demo/clock", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ to: b.dataset.to }) });
  location.reload();
}));
async function demoBoard() {
  const { schedule } = await (await fetch("/demo/schedule")).json();
  const box = document.querySelector("#demo-board");
  box.replaceChildren("체험용 노션 일정: ");
  schedule.forEach((row, i) => {
    const item = document.createElement("span");
    const [, month, day] = row.date.split("-").map(Number);
    item.textContent = `${month}/${day} ${row.time ? `${row.time} ` : ""}${row.name}${row.pet ? " (펫이 넣음)" : ""}`;
    if (row.pet) item.className = "mine";
    if (i) box.append(", ");
    box.append(item);
  });
}
demoBoard();
setInterval(() => demoBoard().catch(() => {}), 2000);
</script>
"""


def next_time(now: dt.datetime, to: str) -> dt.datetime:
    """다음 저녁 9시나 다음 날 아침 9시."""
    if to == "evening":
        at = now.replace(hour=21, minute=0, second=0, microsecond=0)
        return at if at > now else at + dt.timedelta(days=1)
    if to == "morning":
        return (now + dt.timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    raise ValueError("to: 'evening' 또는 'morning'이어야 해요.")


def make_demo_server(port: int = PORT) -> ThreadingHTTPServer:
    server.datetime = pet.service.datetime = DemoClock  # 이 프로그램 안에서만 시계를 바꾼다.
    service, board = build_demo(DemoClock.now())
    service.check_in("morning", DemoClock.now())

    class Handler(server._make_handler(service, True, WEB)):
        def do_GET(self):
            path = self._path()
            if path == "/demo/schedule":
                self._send_json(200, {"schedule": board.schedule()})
            elif path in ("/", "/index.html"):
                with open(os.path.join(WEB, "index.html"), encoding="utf-8") as stream:
                    page = stream.read()
                info = {"now": DemoClock.now().isoformat(timespec="seconds"),
                        "samples": {name: s["diary"] for name, s in SAMPLES.items()}}
                bar = BAR.replace("__DEMO__", json.dumps(info, ensure_ascii=False))
                page = page.replace('  <script src="pets.js">', f'{bar}  <script src="pets.js">', 1)
                self._send(200, "text/html; charset=utf-8", page.encode("utf-8"))
            else:
                super().do_GET()

        def do_POST(self):
            if self._path() != "/demo/clock":
                super().do_POST()
                return

            def move():
                to = self._read_body().get("to")
                DemoClock.set(next_time(DemoClock.now(), to))
                service.check_in(to, DemoClock.now())
                return {"now": DemoClock.now().isoformat(timespec="seconds")}
            self._run(move)

    return ThreadingHTTPServer((HOST, port), Handler)


def main() -> None:
    demo = make_demo_server()
    print(f"체험 모드예요. http://{HOST}:{PORT} 를 브라우저에서 열어 주세요. (끄려면 Ctrl+C)", flush=True)
    try:
        demo.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
