"""테스트에서 함께 쓰는 값과 도우미.

값의 목록은 REQUIREMENTS.md의 '말의 뜻'에서 옮겨 적었다. 앱의 상수를 가져다 쓰지 않는다.
"""

import itertools
from datetime import datetime

SITUATIONS = ["발표·시험", "과제", "일·알바", "인간관계", "휴식", "기타"]
GOOD_EMOTIONS = ["기쁨", "편안"]
BAD_EMOTIONS = ["불안", "우울", "짜증", "피곤"]
EMOTIONS = GOOD_EMOTIONS + BAD_EMOTIONS
ACTIONS = ["폰 보기", "눕기·자기", "먹기", "공부", "산책·운동", "사람 만나기", "쇼핑", "청소·정리", "기타"]
TIME_SLOTS = ["아침", "낮", "저녁", "밤"]

ASK = "되묻기"
PREDICT = "예측하기"
DEMO = "먼저 해 보이기"
FOLLOW = "따라 하기"
COMPARE = "비교하기"
IDLE = "가만히 있기"
CHECK = "확인하기"
REMEMBER = "기억하기"
CHOICES = [CHECK, FOLLOW, PREDICT, ASK, REMEMBER, COMPARE, DEMO, IDLE]

NOW = datetime(2026, 12, 3, 14, 0)  # 낮
TODAY = "2026-12-03"

_numbers = itertools.count(1000)


def day(number):
    """지난달의 날짜."""
    return f"2026-11-{number:02d}"


def rec(situation="과제", action=None, emotion=None, *, date="2026-11-01",
        time_slot="낮", reason=None, planned=False, diary=None):
    """id와 seq가 붙은 기록. 만든 순서대로 seq가 커진다."""
    seq = next(_numbers)
    return {
        "id": f"r{seq}",
        "seq": seq,
        "date": date,
        "situation": situation,
        "emotion": emotion,
        "action": action,
        "time_slot": time_slot,
        "reason": reason,
        "planned": planned,
        "diary": diary if diary is not None else f"일기 {seq}",
    }


def fields(situation="과제", action=None, emotion=None, *, date="2026-11-01",
           time_slot="낮", reason=None, planned=False):
    """save_record에 넘기는 확인된 항목."""
    return {
        "date": date,
        "situation": situation,
        "emotion": emotion,
        "action": action,
        "time_slot": time_slot,
        "reason": reason,
        "planned": planned,
    }


def prediction_answer(situation, action, planned_record_id, answer, after_seq):
    return {
        "id": "a1",
        "kind": "prediction",
        "situation": situation,
        "action": action,
        "planned_record_id": planned_record_id,
        "answer": answer,
        "after_seq": after_seq,
        "at": "2026-12-01T21:00:00",
    }
