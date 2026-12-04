"""앱 전체에서 쓰는 목록과 정해 둔 값."""

SITUATIONS = ["발표·시험", "과제", "일·알바", "인간관계", "휴식", "기타"]
GOOD_EMOTIONS = ["기쁨", "편안"]
BAD_EMOTIONS = ["불안", "우울", "짜증", "피곤"]
EMOTIONS = GOOD_EMOTIONS + BAD_EMOTIONS
ACTIONS = ["폰 보기", "눕기·자기", "먹기", "공부", "산책·운동", "사람 만나기", "쇼핑", "청소·정리", "기타"]
TIME_SLOTS = ["아침", "낮", "저녁", "밤"]
CHOICES = ["따라 하기", "예측하기", "되묻기", "비교하기", "먼저 해 보이기", "가만히 있기"]
FALLBACK_ORDER = ["되묻기", "예측하기", "먼저 해 보이기", "따라 하기", "비교하기"]
PATTERN_MIN_DAYS = 3
MAX_SCENES = 5  # 일기 한 편의 장면 수
LINE_MAX = 30  # 장면 말풍선 길이
POSES = ACTIONS[:-1] + ["기본"]  # '기타'는 기본 자세
EXPRESSIONS = EMOTIONS + ["기본"]
PREDICTION_ANSWERS = ["맞아", "아니야"]
CLARIFY_FIELDS = ["emotion", "reason"]
AI_NOTICE = "AI를 쓰는 동안 일기 내용이 외부 서비스(OpenRouter와 그 뒤의 모델 제공사)로 전송됩니다."
