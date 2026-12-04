"""AI 자리에 끼우는 가짜. 네트워크를 쓰지 않는다."""

import copy

from pet.ai_client import AIError


class FakeAI:
    def __init__(self, extract=None, choose=None, fail_extract=False, fail_choose=False):
        self._extract = extract
        self._choose = list(choose) if isinstance(choose, list) else choose
        self._fail_extract = fail_extract
        self._fail_choose = fail_choose
        self.calls = []

    def extract(self, diary, today):
        self.calls.append(("extract", (diary, today)))
        if self._fail_extract:
            raise AIError("가짜 추출 실패")
        if callable(self._extract):
            return self._extract(diary, today)
        return copy.deepcopy(self._extract)

    def choose(self, candidates, context):
        self.calls.append(("choose", (list(candidates), copy.deepcopy(context))))
        if self._fail_choose:
            raise AIError("가짜 선택 실패")
        if callable(self._choose):
            return self._choose(candidates, context)
        if isinstance(self._choose, list):
            return self._choose.pop(0)
        if self._choose is None:
            raise AIError("정해 둔 선택이 없음")
        return dict(self._choose)

    def count(self, name):
        return sum(1 for called, _ in self.calls if called == name)
