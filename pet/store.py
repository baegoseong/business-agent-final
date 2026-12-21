"""기록, 답변, 선택 이유를 JSON 파일에 저장한다."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading

KINDS = ("records", "answers", "decisions")
OPTIONAL_KINDS = ("letters", "plans", "joys", "vows", "tries")  # 나중에 생긴 칸. 예전 저장 파일에 없으면 빈 칸으로 시작한다.


class StoreError(Exception):
    """저장 파일을 읽을 수 없다."""


class Store:
    def __init__(self, path: str | None):
        """path가 None이면 메모리에만 둔다. 파일이 없으면 빈 상태로 시작한다."""
        self.path = path
        self._lock = threading.RLock()
        self._data = {kind: [] for kind in KINDS + OPTIONAL_KINDS}
        if path is not None and os.path.exists(path):
            self._data = self._load(path)

    @staticmethod
    def _load(path: str) -> dict:
        try:
            with open(path, encoding="utf-8") as stream:
                data = json.load(stream)
        except (OSError, ValueError) as error:
            raise StoreError(f"{path}: {error}") from error
        valid = isinstance(data, dict) and isinstance(data.get("last_seq", 0), int) and all(
            isinstance(data.get(kind), list) and all(isinstance(item, dict) for item in data[kind])
            for kind in KINDS
        )
        valid = valid and all(isinstance(data.get(kind, []), list) for kind in OPTIONAL_KINDS)
        if not valid:
            raise StoreError(f"{path}: 저장 파일의 모양이 아니에요.")
        return {**{kind: [] for kind in OPTIONAL_KINDS}, **data}

    def _commit(self, data: dict) -> None:
        """임시 파일에 다 쓴 뒤 바꿔 넣는다. 성공해야 메모리에도 반영한다."""
        if self.path is not None:
            folder = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(folder, exist_ok=True)
            handle, temp_path = tempfile.mkstemp(prefix=".pet-", suffix=".tmp", dir=folder)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as stream:
                    json.dump(data, stream, ensure_ascii=False, indent=2)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp_path, self.path)
            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
        self._data = data

    def _append(self, kind: str, item: dict) -> dict:
        data = dict(self._data)
        data[kind] = self._data[kind] + [copy.deepcopy(item)]
        self._commit(data)
        return copy.deepcopy(item)

    def _copy(self, kind: str) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self._data[kind])

    @property
    def records(self) -> list[dict]:
        return self._copy("records")

    @property
    def answers(self) -> list[dict]:
        return self._copy("answers")

    @property
    def decisions(self) -> list[dict]:
        return self._copy("decisions")

    @property
    def last_seq(self) -> int:
        """지금까지 쓴 가장 큰 seq. 기록을 지워도 줄지 않는다."""
        with self._lock:
            used = max((r.get("seq", 0) for r in self._data["records"]), default=0)
            return max(used, self._data.get("last_seq", 0))

    def add_record(self, record: dict) -> dict:
        with self._lock:
            seq = self.last_seq + 1
            return self._append("records", {**record, "id": f"r{seq}", "seq": seq})

    def add_records(self, records: list[dict]) -> list[dict]:
        """일기 한 편의 장면들을 한 번에 저장한다. 둘 이상이면 같은 "entry"를 붙인다."""
        with self._lock:
            start = self.last_seq + 1
            entry = {"entry": f"r{start}"} if len(records) > 1 else {}
            added = [
                {**record, **entry, "id": f"r{seq}", "seq": seq}
                for seq, record in enumerate(records, start)
            ]
            self._commit({**self._data, "records": self._data["records"] + copy.deepcopy(added)})
            return copy.deepcopy(added)

    def update_record(self, record_id: str, **changes) -> dict:
        with self._lock:
            records = copy.deepcopy(self._data["records"])
            for record in records:
                if record["id"] == record_id:
                    record.update(copy.deepcopy(changes))
                    self._commit({**self._data, "records": records})
                    return copy.deepcopy(record)
            raise KeyError(record_id)

    def delete_record(self, record_id: str) -> dict:
        """기록을 지운다. 지운 id를 다시 쓰지 않도록 last_seq를 남긴다."""
        with self._lock:
            records = self._data["records"]
            removed = next((r for r in records if r["id"] == record_id), None)
            if removed is None:
                raise KeyError(record_id)
            self.delete_records([record_id])
            return copy.deepcopy(removed)

    def delete_records(self, record_ids: list) -> None:
        """여러 기록을 한 번에 지운다."""
        with self._lock:
            gone = set(record_ids)
            kept = [r for r in self._data["records"] if r["id"] not in gone]
            self._commit({**self._data, "records": kept, "last_seq": self.last_seq})

    def add_answer(self, answer: dict) -> dict:
        with self._lock:
            number = len(self._data["answers"]) + 1
            return self._append("answers", {**answer, "id": f"a{number}"})

    @property
    def letters(self) -> list[dict]:
        return self._copy("letters")

    def add_letter(self, letter: dict) -> dict:
        with self._lock:
            number = len(self._data["letters"]) + 1
            return self._append("letters", {**letter, "id": f"l{number}"})

    @property
    def plans(self) -> list[dict]:
        """펫이 앞둔 일을 위해 일정에 넣은 것."""
        return self._copy("plans")

    def add_plan(self, plan: dict) -> dict:
        with self._lock:
            number = len(self._data["plans"]) + 1
            return self._append("plans", {**plan, "id": f"p{number}"})

    @property
    def joys(self) -> list[dict]:
        """좋아서 또 하려고 일정에 넣은 것."""
        return self._copy("joys")

    def add_joy(self, joy: dict) -> dict:
        with self._lock:
            number = len(self._data["joys"]) + 1
            return self._append("joys", {**joy, "id": f"j{number}"})

    def update_joy(self, joy_id: str, **changes) -> dict:
        return self._update("joys", joy_id, changes)

    @property
    def vows(self) -> list[dict]:
        """미루지 않으려고 펫이 잘게 자른 다짐."""
        return self._copy("vows")

    def add_vow(self, vow: dict) -> dict:
        with self._lock:
            number = len(self._data["vows"]) + 1
            return self._append("vows", {**vow, "id": f"v{number}"})

    def update_vow(self, vow_id: str, **changes) -> dict:
        return self._update("vows", vow_id, changes)

    @property
    def tries(self) -> list[dict]:
        """해 보기로 한 것을 펫이 일정에 넣은 것."""
        return self._copy("tries")

    def add_try(self, item: dict) -> dict:
        with self._lock:
            number = len(self._data["tries"]) + 1
            return self._append("tries", {**item, "id": f"t{number}"})

    def update_try(self, try_id: str, **changes) -> dict:
        return self._update("tries", try_id, changes)

    def _update(self, kind: str, item_id: str, changes: dict) -> dict:
        with self._lock:
            items = copy.deepcopy(self._data[kind])
            for item in items:
                if item["id"] == item_id:
                    item.update(copy.deepcopy(changes))
                    self._commit({**self._data, kind: items})
                    return copy.deepcopy(item)
            raise KeyError(item_id)

    def update_plan(self, plan_id: str, **changes) -> dict:
        return self._update("plans", plan_id, changes)

    def update_letter(self, letter_id: str, **changes) -> dict:
        return self._update("letters", letter_id, changes)

    def mark_letters_read(self) -> None:
        with self._lock:
            letters = [{**item, "read": True} for item in self._data["letters"]]
            self._commit({**self._data, "letters": letters})

    def add_decision(self, decision: dict) -> dict:
        with self._lock:
            number = len(self._data["decisions"]) + 1
            return self._append("decisions", {**decision, "id": f"d{number}"})
