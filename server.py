"""'나를 비추는 가상 펫' 서버. `python3 server.py`로 시작한다."""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

from pet.ai_client import OpenRouterAI, make_ai
from pet.constants import (
    ACTIONS,
    AI_NOTICE,
    EMOTIONS,
    EXPRESSIONS,
    POSES,
    SITUATIONS,
    TIME_SLOTS,
)
from pet.env import load_env
from pet.notion import make_notion
from pet.service import PetService
from pet.store import Store, StoreError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HOST = "127.0.0.1"
PORT = 8000
MAX_BODY_BYTES = 1_000_000
JSON_TYPE = "application/json; charset=utf-8"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}


# 아침·저녁 체크인 시각. .env의 PET_MORNING, PET_EVENING으로 바꿀 수 있다(예: 08:30).
CHECKIN_TIMES = {"morning": "09:00", "evening": "21:00"}
CHECKIN_EVERY_SECONDS = 30


def checkin_times(env: dict) -> dict:
    """잘못 적은 시각은 무시하고 기본값을 쓴다."""
    times = dict(CHECKIN_TIMES)
    for slot, key in (("morning", "PET_MORNING"), ("evening", "PET_EVENING")):
        value = env.get(key, "").strip()
        if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
            times[slot] = value
    return times


def start_checkin_timer(service: PetService, times: dict, every: float = CHECKIN_EVERY_SECONDS) -> threading.Thread:
    """서버가 켜져 있는 동안 정해진 시각마다 펫을 깨운다. 꺼져 있다 켜지면 오늘 놓친 것 하나를 바로 한다."""
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                service.run_due_checkins(datetime.now(), times)
            except Exception:  # 체크인이 실패해도 서버는 계속 돈다.
                traceback.print_exc()
            stop.wait(every)

    thread = threading.Thread(target=loop, name="checkin", daemon=True)
    thread.stop = stop
    thread.start()
    return thread


def build_service(env_path: str, data_path: str, make_ai=make_ai) -> tuple[PetService, bool]:
    """API 키는 여기(서버)에서만 읽는다."""
    env = load_env(env_path)
    ai = make_ai(env)
    service = PetService(Store(data_path), ai)
    service.checkin_times = checkin_times(env)
    service.notion = make_notion(env)
    return service, ai is not None


def status_payload(ai_enabled: bool) -> dict:
    return {
        "ai_enabled": ai_enabled,
        "notice": AI_NOTICE if ai_enabled else None,
        "options": {
            "situations": SITUATIONS,
            "emotions": EMOTIONS,
            "actions": ACTIONS,
            "time_slots": TIME_SLOTS,
            "poses": POSES,
            "expressions": EXPRESSIONS,
        },
    }


def static_file(web_dir: str, request_path: str) -> str | None:
    """web 폴더 안의 파일만 찾는다. 점으로 시작하는 이름은 주지 않는다."""
    parts = [p for p in unquote(request_path).split("/") if p] or ["index.html"]
    if any(p.startswith(".") or "\\" in p or "\0" in p for p in parts):
        return None
    root = os.path.realpath(web_dir)
    full = os.path.realpath(os.path.join(root, *parts))
    if not full.startswith(root + os.sep) or not os.path.isfile(full):
        return None
    return full


def _make_handler(service: PetService, ai_enabled: bool, web_dir: str):
    def post_extract(body):
        return service.extract(body.get("diary"), datetime.now())

    def post_record(body):
        return service.save_record(body.get("fields"), body.get("diary"), datetime.now())

    def post_open(body):
        return service.open_app(datetime.now())

    def post_prediction(body):
        return {"answer": service.answer_prediction(
            body.get("situation"), body.get("action"), body.get("planned_record_id"),
            body.get("answer"), datetime.now(),
        )}

    def post_clarify(body):
        return {"record": service.answer_clarify(
            body.get("record_id"), body.get("field"), body.get("value"), datetime.now(),
        )}

    def post_diary(body):
        return service.tell(body.get("diary"), body.get("date"), datetime.now())

    def post_delete(body):
        return {"record": service.delete_record(body.get("record_id"))}

    def post_clarify_text(body):
        return service.answer_clarify_text(
            body.get("record_id"), body.get("field"), body.get("text"), datetime.now(),
        )

    def post_helps(body):
        return {"answer": service.answer_helps(body.get("emotion"), body.get("action"), datetime.now())}

    def post_checkin(body):
        # 영상 촬영이나 확인용: 시각을 기다리지 않고 지금 체크인한다.
        return {"letter": service.check_in(body.get("slot"), datetime.now())}

    def post_trial(body):
        return {"answer": service.answer_trial(
            body.get("emotion"), body.get("action"), body.get("answer"), datetime.now(),
        )}

    def post_joy(body):
        return service.answer_joy(body.get("joy_id"), body.get("answer"), datetime.now())

    def post_vow(body):
        return service.answer_vow(body.get("vow_id"), body.get("answer"), datetime.now())

    def post_undo(body):
        return service.undo_plan(body.get("plan_id"), datetime.now())

    def post_result(body):
        return service.answer_result(body.get("trial_id"), body.get("answer"), datetime.now())

    def post_prediction_text(body):
        return service.answer_prediction_text(
            body.get("situation"), body.get("action"), body.get("planned_record_id"),
            body.get("text"), body.get("emotion"), datetime.now(),
        )

    def post_action_text(body):
        return service.read_action(body.get("text"), datetime.now())

    def post_result_text(body):
        return service.answer_result_text(body.get("trial_id"), body.get("text"), datetime.now())

    routes = {
        "/api/answers/helps": post_helps,
        "/api/answers/trial": post_trial,
        "/api/checkin": post_checkin,
        "/api/letters/read": lambda body: service.read_letters(),
        "/api/plan/undo": post_undo,
        "/api/answers/joy": post_joy,
        "/api/answers/vow": post_vow,
        "/api/answers/result": post_result,
        "/api/answers/result-text": post_result_text,
        "/api/answers/action-text": post_action_text,
        "/api/answers/prediction-text": post_prediction_text,
        "/api/diaries": post_diary,
        "/api/records/delete": post_delete,
        "/api/answers/clarify-text": post_clarify_text,
        "/api/extract": post_extract,
        "/api/records": post_record,
        "/api/open": post_open,
        "/api/answers/prediction": post_prediction,
        "/api/answers/clarify": post_clarify,
    }

    class Handler(BaseHTTPRequestHandler):
        server_version = "VirtualPet"
        sys_version = ""

        def log_message(self, format, *args):
            pass

        def _path(self) -> str:
            return self.path.split("?", 1)[0].split("#", 1)[0]

        def _send(self, status: int, content_type: str, data: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, status: int, payload: dict) -> None:
            self._send(status, JSON_TYPE, json.dumps(payload, ensure_ascii=False).encode("utf-8"))

        def _run(self, work) -> None:
            try:
                status, payload = 200, work()
            except ValueError as error:
                status, payload = 400, {"error": str(error)}
            except Exception:
                traceback.print_exc()
                status, payload = 500, {"error": "서버에서 문제가 생겼어요."}
            self._send_json(status, payload)

        def _read_body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 <= length <= MAX_BODY_BYTES:
                raise ValueError("요청이 너무 커요.")
            raw = self.rfile.read(length) if length else b""
            body = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(body, dict):
                raise ValueError("요청 본문은 JSON 객체여야 해요.")
            return body

        def do_GET(self):
            path = self._path()
            if path == "/api/status":
                self._send_json(200, status_payload(ai_enabled))
            elif path == "/api/patterns":
                self._run(lambda: {"patterns": service.known_patterns()})
            elif path == "/api/history":
                self._run(lambda: {"records": service.history()})
            elif path == "/api/notebook":
                self._run(service.experiment_notebook)
            elif path == "/api/journal":
                self._run(service.agent_journal)
            elif path == "/api/letters":
                self._run(service.letterbox)
            elif path == "/api/notion":
                self._run(lambda: service.notion_view(datetime.now().date().isoformat()))
            else:
                found = static_file(web_dir, path)
                if found is None:
                    self._send_json(404, {"error": "없는 주소예요."})
                    return
                with open(found, "rb") as stream:
                    data = stream.read()
                extension = os.path.splitext(found)[1]
                self._send(200, CONTENT_TYPES.get(extension, "application/octet-stream"), data)

        def do_POST(self):
            action = routes.get(self._path())
            if action is None:
                try:
                    self._read_body()  # 본문을 읽고 답해야 연결이 끊기지 않는다.
                except ValueError:
                    pass
                self._send_json(404, {"error": "없는 주소예요."})
                return
            self._run(lambda: action(self._read_body()))

    return Handler


def make_server(service: PetService, *, ai_enabled: bool, web_dir: str = "web",
                host: str = HOST, port: int = PORT, checkin: dict | None = None) -> ThreadingHTTPServer:
    """port=0이면 빈 포트를 쓴다. checkin에 시각을 주면 아침·저녁 체크인 타이머도 켠다."""
    server = ThreadingHTTPServer((host, port), _make_handler(service, ai_enabled, web_dir))
    if checkin:
        start_checkin_timer(service, checkin)
    return server


def main() -> None:
    try:
        service, ai_enabled = build_service(
            os.path.join(BASE_DIR, ".env"), os.path.join(BASE_DIR, "data", "pet.json"),
        )
    except StoreError as error:
        sys.exit(f"저장 파일을 읽을 수 없어요. 파일은 그대로 두었어요.\n{error}")
    ai = getattr(service, "ai", None)
    if isinstance(ai, OpenRouterAI) and ai.paid_models:
        # 이름은 출력하지 않는다(키를 잘못 적었을 수도 있다).
        print("OPENROUTER_MODEL에 무료(:free)가 아닌 이름이 있어 AI를 끕니다.", flush=True)
        service.ai = None
        ai_enabled = False
    times = getattr(service, "checkin_times", CHECKIN_TIMES)
    server = make_server(service, ai_enabled=ai_enabled, web_dir=os.path.join(BASE_DIR, "web"), checkin=times)
    print(f"펫은 아침 {times['morning']}, 저녁 {times['evening']}에 스스로 기록을 살펴봐요.", flush=True)
    mode = "AI 사용" if ai_enabled else "AI 설정이 없어 일기를 저장할 수 없음"
    print(f"http://{HOST}:{PORT} 를 브라우저에서 열어 주세요. ({mode}, 끄려면 Ctrl+C)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
