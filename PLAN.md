# PLAN.md — 나를 비추는 가상 펫 첫 구현

번호는 REQUIREMENTS.md의 줄 번호와 같다. 첫 구현(커밋 7c8c596) 뒤에 일기 입력 흐름을 바꿨고, 그 뒤 일기를 장면으로 나눴다(0절 끝). Python 3 표준 라이브러리와 HTML/JS만 쓴다.

## 0. 확정한 결정

**사용자가 확정한 것 (질문 11개에 모두 추천대로 답함)**

1. AI가 실패하면 후보 중 이 순서에서 앞선 것을 고른다: 되묻기 → 예측하기 → 먼저 해 보이기 → 따라 하기 → 비교하기. 가만히 있기는 유일한 후보일 때만 나온다.
2. 23번의 "8번 이상"은 실제 AI를 쓰는 별도 명령으로 잰다. 자동 테스트는 가짜 AI로 10개가 모두 미리 정한 대로여야 통과한다.
3. 날짜는 쓰기 화면의 날짜 칸이다(기본 오늘, 예정이면 앞날). 시간대는 AI가 뽑되 없으면 쓰는 시각으로 정한다. 경계는 아침 05–11시, 낮 11–17시, 저녁 17–21시, 밤 21–05시다.
4. 앱을 열 때(페이지를 불러올 때마다) 후보는 따라 하기(지금 시간대 기준), 예측하기(예측할 수 있는 오늘 이후 예정 기록이 있을 때, 아래 c), 가만히 있기뿐이다. 나머지 셋은 일기를 저장할 때만 나온다.
5. 비교하기는 새 기록을 포함해 센다. 단 예정 기록은 세지 않는다(새 기록이 예정이어도 같다, 아래 f).
6. 일반(예정 아닌) 기록은 상황·날짜·시간대가 필수이고, 감정·행동·이유는 비어도 저장한다. 행동이 없으면 패턴에 세지 않는다.
7. 되묻기에는 글로 답한다. 이유는 답한 글 그대로, 감정은 AI가 답에서 알아들은 값을 그 기록의 빈 칸(감정 또는 이유)에 채워 넣고, 답변으로도 저장한다.
8. "처음 겪는 상황"을 가릴 때 예정 기록은 이전 기록으로 세지 않는다. 예정 기록에는 되묻기를 하지 않는다.
9. AI는 OpenRouter를 쓴다(처음엔 Anthropic API로 정했다가 바꿨다). `.env`의 `OPENROUTER_API_KEY`와 `OPENROUTER_MODEL`을 읽고, 표준 라이브러리 `urllib`로 `https://openrouter.ai/api/v1/chat/completions`를 OpenAI 호환 형식으로 호출한다(응답은 `choices[0].message.content`).
10. 패턴은 새 기록을 포함해 센다. 같은 상황·행동으로 세 번째 다른 날 저장하는 순간부터 따라 하기 후보가 된다. 같은 날 여러 건은 1번이다. 예정이거나 행동이 없는 기록은 세지 않고, "기타"는 센다(기본 자세로 따라 함).
11. 예측에 "맞아"든 "아니야"든 답하면 같은 예정 기록·같은 행동으로 다시 묻지 않는다. "맞아"는 기록을 만들지 않는다. "아니야"로 막은 예측은 같은 상황·행동의 일반(예정 아닌) 새 기록이 생기면 풀린다.

**계획에서 정한 것 (바꾸고 싶으면 승인할 때 말해 주세요)**

- a. 일기 1편은 장면 1~5개이고 장면마다 기록 1건이다(아래 r). 기록에는 근거 일기를 보여 주려고 일기 원문(`diary`)도 함께 저장한다.
- b. 패턴이 여럿일 때: 서로 다른 날 수가 많은 것 → 마지막 날짜가 가까운 것 → 행동 목록 순서 → 상황 목록 순서로 고른다.
- c. 예측 대상 예정 기록은 저장 때는 새 예정 기록이다. 앱 열기 때는 오늘 이후(오늘 포함) 예정 기록 중 **예측할 수 있는 것**(예측할 행동이 남아 있는 것) 가운데 날짜가 가장 빠른 것(같으면 먼저 저장된 것)이다. 예측할 수 없는 앞선 예정은 건너뛴다. 예측할 행동은 그 상황의 패턴 중 막히거나 답한 것을 뺀 첫 번째다.
- d. 선택의 말풍선과 되묻기 문구는 코드의 문구 틀이다(AI가 쓰지 않는다). 각각 1~30자다. 장면 말풍선만 AI가 쓴다(아래 u).
- e. 따라 하기 표정은 그 패턴 기록들에서 가장 많은 감정이다(동점이면 감정 목록 순서, 없으면 "기본").
- f. 예정인 새 기록은 따라 하기와 되묻기가 안 된다. 예측하기·비교하기·먼저 해 보이기는 조건이 맞으면 후보가 된다. 비교하기의 좋은·나쁜 감정 기록과 먼저 해 보이기의 "좋은 감정과 함께 기록된 행동"은 일반(예정 아닌) 기록만 센다. 예정인 새 기록의 감정은 비교하기에 세지 않지만, 나쁜 감정이면 먼저 해 보이기의 "새 기록이 나쁜 감정" 조건은 채운다.
- g. 비교하기 근거는 가장 최근 좋은 감정 기록 1건과 가장 최근 나쁜 감정 기록 1건이다. 먼저 해 보이기 행동은 같은 상황에서 좋은 감정과 함께 기록된 행동 중 b와 같은 순서로 고른다.
- h. AI의 선택 호출(`choose`)에는 일기 원문을 보내지 않고 항목 값(상황·감정·행동·시간대·이유)만 보낸다. 일기 원문은 항목 추출(`extract`) 때만 보낸다.
- i. 테스트의 "펫 2마리"는 서로 다른 저장소(`Store`) 2개다. 화면의 펫은 1마리다.
- j. 23번에서 각 일기는 펫의 처음 기록 상태에서 따로 넣는다(서로 영향 없음).
- k. 서버는 `127.0.0.1:8000`에만 연다. AI 모델 이름은 코드에 기본값을 두지 않고 `.env`의 `OPENROUTER_MODEL`에 직접 적는다(OpenRouter 모델 이름은 `제공사/모델` 형식). 키나 모델 이름이 비어 있으면 AI를 쓸 수 없는 것으로 보고, 일기를 저장할 수 없다고 화면에 알린다. `OPENROUTER_MODEL`에 쉼표로 여러 모델을 적으면 앞의 모델이 실패할 때 다음 모델로 넘어간다(요청의 `models`). 무료 모델만 쓴다(아래 q).
- l. 앱 열기는 페이지를 불러올 때 `POST /api/open`을 1번 부르는 것이다.

**첫 구현 뒤에 바꾼 것 (2026-12-04, 사용자 승인)**

- m. 화면에는 항목을 고르는 양식이 없다. [펫에게 들려주기]를 누르면 `PetService.tell`이 추출(실패하면 1번 더) → 장면마다 상황이 없으면 "기타" → 장면을 한 번에 저장 → 판단까지 한다.
- n. AI가 실패하면 저장하지 않는다. 실패 이유(종류와 HTTP 상태 코드)는 서버 터미널에만 출력하고, 키와 일기 내용은 출력하지 않는다.
- o. [틀렸어]는 그 일기의 기록(장면)을 모두 지운다. 답변과 선택 이유는 남기고, 지운 id와 seq는 다시 쓰지 않는다. 일기 글과 날짜는 쓰기 화면에 되돌려 놓는다.
- p. AI의 추출 답의 어느 장면에도 6항목의 키가 하나도 없으면 실패로 본다. `scenes` 목록이 없으면 답 전체를 장면 하나로 본다.
- q. 무료 모델만 쓴다. 모델 이름은 모두 `:free`로 끝나야 한다. `server.py`의 `main`은 아니면 AI를 끈다. `transport`를 주지 않은 `OpenRouterAI`는 보내기 직전에 한 번 더 확인해, 무료가 아니면 `urllib.request.urlopen`을 부르지 않고 `AIError`를 낸다(`evaluate_ai.py`에도 적용). 가짜 `transport`를 쓰는 자동 시험에는 적용하지 않는다.

**장면 나누기 (2026-12-04, 사용자 승인)**

- r. 한 일이나 기분이 바뀔 때마다 장면 하나, 일기 1편에 1~5개다(5개가 넘으면 뒤의 5개). 여러 행동 끝에 한 기분이 생겼으면 행동마다 장면을 만들고 모두 그 기분을 적는다. 감정·행동이 없고 예정도 아닌 장면은 버린다(모두 그러면 마지막 하나만 남긴다). 장면이 둘 이상이면 기록에 같은 `entry`(첫 장면의 id)를 붙인다. `entry`가 없는 기록은 그 자체가 일기 1편이다.
- s. 힘든 일 때문에 기분을 바꾸려고 한 행동은 그 힘든 일의 상황으로 적는다. 시간대는 장면마다 정하고, 단서가 없으면 쓰는 시각이다. 날짜는 모든 장면이 날짜 칸의 날짜다(예정 장면도 같다).
- t. 판단은 일기 1편에 1번이다. 예측할 수 있는 예정 장면이 있으면 그중 마지막 것, 없으면 마지막으로 겪은 장면(모두 예정이면 마지막 장면)이 기준이다. 판단할 때 같은 일기의 다른 장면은 빼고 본다.
- u. 장면 말풍선(`line`)은 추출할 때 AI가 함께 쓴다. 1~30자가 아니면 버리고 화면의 문구 틀을 쓴다. 화면은 장면을 약 2초씩 보여 준 뒤 선택의 반응을 보여 주고 [다시 보기]를 둔다. 비교하기·되묻기·가만히 있기는 `reaction.pose`가 "기본"이어도 화면에서는 기준 장면의 자세를 보여 준다.
- v. 행동 목록에 "청소·정리"를 더했다.

## 1. 인수 기준 (REQUIREMENTS 1~25번, 줄마다 하나)

확인 방법: [자동] = `python3 -m unittest`, [사람] = 화면에서 직접, [실제 AI] = 키와 인터넷이 필요한 별도 명령.

**1.** 공백이 아닌 어떤 자유 글(줄바꿈·이모지 포함)이든 일기로 받는다. 공백뿐인 글은 거절한다.
- [자동] `extract_fields("글", ai, now)`는 dict를 돌려주고, `extract_fields("  ", …)`는 `ValueError`다.
- [사람] 일기 쓰기 화면에 글을 쓰고 [펫에게 들려주기]를 누를 수 있다. 글이 비면 버튼이 눌리지 않는다.

**2.** AI가 뽑은 값 중 목록에 없는 값은 버린다.
- [자동] `sanitize_extraction`에 상황 "여행", 감정 "행복", 행동 "게임", 시간대 "새벽"을 넣으면 그 항목이 `None`이 되고 목록 안 값은 남는다.
- 6항목(상황·감정·행동·시간대·이유·예정 여부) 모두 확인한다. 예정 여부가 bool이 아니면 `False`다.

**3.** AI가 뽑으면 바로 저장하고, "틀렸어"를 누르면 지운다.
- [자동] `extract_fields`를 불러도 `Store`의 기록 수는 그대로다. `save_record`를 불러야 정확히 1건 늘고, 넘긴 값이 저장된다.
- [자동] `tell`이 성공하면 기록이 장면 수만큼 늘고 `saved`가 `True`다. `delete_record` 뒤에는 같은 일기의 기록이 모두 없고(다른 일기는 남는다), 다음 기록은 지운 id를 다시 쓰지 않는다.
- [사람] [펫에게 들려주기] 한 번으로 펫 방에 장면, 반응, 알아들은 내용이 보인다. [틀렸어]를 누르면 그 일기의 기록이 사라지고 글이 쓰기 화면에 돌아온다.

**4.** 사용자는 항목을 직접 고르지 않는다. AI가 실패하면 저장하지 않고 다시 시도하게 한다.
- [자동] `ai=None`이거나, 가짜 AI가 `AIError`를 던지거나, `extract` 결과가 dict가 아니면 `extract_fields`가 `source == "manual"`이고 상황·감정·행동·이유가 모두 `None`이다(날짜·시간대는 기본값).
- [자동] `ai=None`이거나 AI가 두 번 모두 실패하면 `tell`은 `saved`가 `False`이고 기록과 결정이 늘지 않는다.
- [사람] `.env` 없이 서버를 켜면 저장할 수 없다는 안내가 보이고, 항목을 고르는 양식은 없다.

**5.** 일기를 저장하거나 앱을 열면 6가지 중 하나를 고르고, 각 선택은 아래 조건일 때만 후보가 된다.
- [자동] 사례마다 `save_candidates` / `open_candidates` 테스트 하나:
  - 따라 하기: 같은 (상황, 행동)이 서로 다른 2일 있을 때 3번째 날 저장하면 후보에 있다. 2번째 날이나 같은 날 2건이면 없다. 앱 열기에서는 현재 시간대 기록만 센다(낮 기록만 3일이면 `"낮"`에서 있고 `"밤"`에서 없다).
  - 예측하기: 예정 기록의 상황에 패턴이 있으면 있고, 없으면 없다. 저장 때는 새 기록이 예정일 때, 앱 열기 때는 오늘 이후 예정 기록이 있을 때만 해당하며, 예측할 수 있는 예정 중 가장 빠른 것을 묻는다(결정 c). 예: 내일 예정에는 패턴이 없고 모레 예정에는 있으면 모레 것을 예측한다.
  - 되묻기: 새 일반 기록이 감정 없음, 또는 나쁜 감정+이유 없음이면 있다. 좋은 감정, 나쁜 감정+이유 있음, 예정 기록이면 없다.
  - 비교하기: 새 기록의 상황에 좋은 감정의 일반 기록과 나쁜 감정의 일반 기록이(새 기록이 일반 기록이면 포함) 모두 있으면 있다. 예정 기록의 감정은 세지 않는다.
  - 먼저 해 보이기: 새 기록이 나쁜 감정이고, 같은 상황의 다른 일반 기록에 좋은 감정과 함께 적힌 행동이 있으면 있다. 예정 기록의 행동은 세지 않는다.
  - 가만히 있기: 위가 하나도 없을 때 후보는 `["가만히 있기"]`뿐이다. 다른 후보가 있으면 들어가지 않는다.
  - 앱 열기에서는 따라 하기·예측하기·가만히 있기 말고는 나오지 않는다.
- [사람] 위 사례대로 일기를 써서 펫이 그 선택을 하는지 본다.

**6.** 후보가 둘 이상일 때만 AI가 하나를 고른다.
- [자동] 후보 1개면 가짜 AI의 `choose` 호출이 0번이고 `decided_by == "code"`다.
- 후보가 2개 이상이면 정확히 1번 호출하고, 가짜 AI가 고른 후보가 결과이며 `decided_by == "ai"`다.

**7.** AI가 실패하면 정해 둔 순서로 코드가 고른다.
- [자동] 후보가 2개 이상일 때 ai가 `None`이거나, `AIError`를 던지거나, 후보 밖의 값을 돌려주면 `FALLBACK_ORDER`에서 가장 앞선 후보가 결과이고 `decided_by == "fallback"`이다.
- 예: [따라 하기, 비교하기] → 따라 하기, [되묻기, 비교하기] → 되묻기. 서로 다른 쌍 5개 이상 확인한다.

**8.** 처음 겪는 상황에서는 되묻기나 가만히 있기만 고른다.
- [자동] 이전 일반 기록이 없는 상황의 새 기록은 후보가 `["되묻기"]` 또는 `["가만히 있기"]`뿐이다. 감정 없음, 또는 나쁜 감정+이유 없음이면 되묻기, 그 밖에는 가만히 있기다.
- 같은 상황에 예정 기록만 있어도 처음 겪는 상황이다.

**9.** 따라 하기·예측하기·비교하기·먼저 해 보이기에는 근거 일기를 함께 보여 준다.
- [자동] 이 4가지는 `reaction.evidence_ids`가 비어 있지 않고 모두 저장된 일반 기록의 id이며, 응답의 `evidence`에 그 일기 원문이 있다. 되묻기와 가만히 있기는 `[]`다.
- [사람] 펫 방에서 말풍선 아래에 근거 일기(날짜+원문)가 보인다.

**10.** 선택할 때마다 고른 이유를 저장한다.
- [자동] `save_record`나 `open_app`을 부를 때마다 `decisions`에 정확히 1건이 늘고, `reason`은 비어 있지 않은 문자열이다. 새 `Store`로 다시 열어도 읽힌다.
- 한 건의 키: `id, trigger, record_id, choice, candidates, decided_by, reason, evidence_ids, at`.

**11.** 예측에 "맞아" 또는 "아니야"로 답할 수 있다.
- [자동] `answer_prediction(..., "맞아"|"아니야")`가 `kind="prediction"`으로 저장되고, 다른 값은 `ValueError`다.
- 같은 예정 기록·같은 행동으로는 어느 답이든 다시 예측하지 않는다. "맞아"는 기록을 만들지 않는다.
- [사람] 예측 말풍선 밑에 [맞아] [아니야] 버튼이 있다.

**12.** "아니야"로 답한 예측(상황·행동)은 같은 상황·행동의 새 기록이 생기기 전까지 다시 하지 않는다.
- [자동] "아니야" 뒤에는 새 예정 기록을 저장해도, 앱을 열어도 그 (상황, 행동)이 예측으로 나오지 않는다(같은 상황의 다른 행동 패턴에는 영향이 없다).
- 같은 (상황, 행동)의 일반 기록을 저장하면 다시 나올 수 있다. 예정 기록만 저장해서는 풀리지 않는다.

**13.** 화면은 일기 쓰기, 펫 방, 펫이 아는 나의 세 가지다.
- [자동] `GET /`의 HTML에 "일기 쓰기", "펫 방", "펫이 아는 나" 탭이 모두 있다.
- [사람] 탭을 눌러 세 화면을 오갈 수 있다.

**14.** 펫 방에서 행동은 자세로, 감정은 표정으로, 말은 짧은 말풍선으로 보여 준다.
- [자동] 모든 `reaction`에 `pose`(POSES 중), `expression`(EXPRESSIONS 중), `speech`(1~30자)가 있다.
- [사람] 장면이 차례로 보인 뒤, 펫 방의 표정·말풍선이 `reaction` 값과 일치해 보인다. 자세는 `reaction.pose`와 같고, 결정 u의 세 선택만 기준 장면의 자세다.

**15.** 자세는 행동 8가지를 만들고, 기타는 기본 자세다.
- [자동] `pose_of`는 폰 보기·눕기·자기·먹기·공부·산책·운동·사람 만나기·쇼핑·청소·정리를 각자 자기 이름으로, "기타"와 `None`을 "기본"으로 바꾼다. POSES 9개는 모두 다르다.
- [사람] 펫 방 `?preview=1`에서 9자세와 7표정이 서로 다르게 보인다.

**16.** 펫이 아는 나에는 패턴과 그 근거 일기가 보인다.
- [자동] `known_patterns()`가 패턴마다 `situation, action, days, evidence[{id, date, diary, emotion}]`를 준다. 패턴이 없으면 `[]`다.
- [사람] 화면에 패턴 카드와 근거 일기가 보이고, 패턴이 없으면 안내 문구가 보인다.

**17.** 기록, 답변, 선택 이유는 파일에 저장하고 앱을 다시 시작해도 남는다.
- [자동] 임시 폴더의 JSON(UTF-8) 파일로 `Store`를 만들어 기록·답변·결정을 넣고, 같은 경로로 `Store`를 다시 만들면 내용이 같다.
- [사람] 서버를 껐다 켜도 "펫이 아는 나"가 그대로다.

**18.** API 키는 `.env`에 두고 서버만 읽으며 브라우저로 보내지 않는다.
- [자동] 임시 `.env`에 `OPENROUTER_API_KEY=TEST-KEY-123`과 `OPENROUTER_MODEL=test/model`을 두고 서버를 띄운다. 모든 API와 정적 파일 응답(헤더 포함)에 `TEST-KEY-123`이 없다.
- `GET /.env`, `GET /../.env`, `GET /server.py`는 404다. `/api/status`는 `ai_enabled`(bool), `notice`, `options` 세 항목만 돌려주고, API 키와 모델 이름은 넣지 않는다.
- [자동] `transport` 없이 만든 `OpenRouterAI`에 `:free`가 아닌 모델이 하나라도 있으면 `extract`와 `choose`는 `urlopen`을 부르지 않고 `AIError`다(결정 q).

**19.** `.env`와 저장한 기록 파일은 Git에 올리지 않는다.
- [자동] `.gitignore`에 `.env`와 `data/`가 있고, 기본 저장 경로는 `data/pet.json`이다.

**20.** AI를 쓰면 일기 내용이 외부 서비스로 전송된다는 것을 화면에서 알린다.
- [자동] `ai_enabled`일 때 `/api/status`의 `notice`가 정해진 문구(`AI_NOTICE`)이고, 아닐 때는 `None`이다.
- [사람] AI를 쓰는 중에는 일기 쓰기 화면에 그 문구가 항상 보이고, 키가 없으면 AI 설정이 필요해 일기를 저장할 수 없다고 보인다. 되묻기의 감정 답도 AI에게 보낸다는 것을 입력 칸 옆에 알린다.

**21.** 일기 20개의 상황·감정·행동 60칸 중 48칸 이상을 AI가 맞힌다.
- [실제 AI] `python3 evaluate_ai.py extraction`이 `tests/fixtures/extraction_cases.json`의 20편으로 채점해 48/60 이상이면 "합격"을 출력하고 종료 코드 0, 아니면 1이다.
- [자동] 가짜 AI로 채점 함수만 확인한다. 60/60과 48/60은 합격, 47/60은 불합격이다.

**22.** 서로 다른 날 3번 이상 반복한 일 3가지는 모두 따라 하고, 한 번뿐인 일은 따라 하지 않는다.
- [자동] `tests/fixtures/repeat_cases.json`은 전부 좋은 감정의 일반 기록이다(다른 선택의 조건에 해당하지 않는다).
- 반복한 일 3가지의 3번째 저장에서 `choice == "따라 하기"`이고 `decided_by == "code"`이며 가짜 AI 호출이 0번이다. 1·2번째 저장과 한 번뿐인 일은 따라 하기가 아니라 가만히 있기다.

**23.** 기록이 다른 펫 2마리에 같은 일기 10개를 넣으면, 각 펫이 8번 이상 미리 정한 대로 행동한다.
- [자동] `tests/fixtures/pet_pairs.json`에 펫 2마리의 처음 기록과 일기 10개, 펫·일기마다 기대 선택을 적는다. 가짜 AI가 실패하게 두고(순서 폴백) 펫마다 10/10이어야 한다. 두 펫의 기대가 서로 다른 일기가 5개 이상이다.
- [실제 AI] `python3 evaluate_ai.py pets`는 펫마다 8/10 이상이면 합격이다.

**24.** "아니야"라고 답한 예측 10개는 새 기록이 생기기 전까지, 앱을 다시 시작해도 나오지 않는다.
- [자동] 서로 다른 (상황, 행동) 10쌍에 패턴과 예정 기록을 만들고 모두 "아니야"로 답한다. 10쌍 모두 예측으로 나오지 않고, `Store`를 새로 만든(재시작) 뒤에도 같다.
- 그 뒤 한 쌍의 일반 기록을 저장하면 그 쌍만 다시 예측될 수 있고 나머지 9쌍은 계속 막힌다.

**25.** 처음 겪는 상황 5개에서는 되묻기나 가만히 있기만 나온다.
- [자동] 서로 다른 상황 5개에서 새 기록 5건을 넣는다: 감정 없음, 나쁜 감정+이유 없음, 나쁜 감정+이유 있음, 좋은 감정, 예정.
- 기대는 순서대로 되묻기, 되묻기, 가만히 있기, 가만히 있기, 가만히 있기다. 가짜 AI 호출은 0번이다.

## 2. 만들 파일 목록

| 경로 | 역할 | 기준 |
| --- | --- | --- |
| `server.py` | 진입점. `.env`를 읽어 서비스를 만들고 HTTP 서버를 연다. `build_service`, `make_server`, `main` | 13·16–20 |
| `pet/__init__.py` | 빈 파일 | |
| `pet/constants.py` | 목록, 선택, `FALLBACK_ORDER`, `POSES`, `EXPRESSIONS`, `AI_NOTICE` 등 상수 | 5·7·15·20 |
| `pet/records.py` | `time_slot_of`, `pose_of`, `build_record` | 3·6·15 |
| `pet/extraction.py` | `sanitize_extraction`, `extract_fields` | 1–4 |
| `pet/patterns.py` | `find_patterns`, `is_first_situation` | 5·8·16 |
| `pet/judgement.py` | `blocked_predictions`, `prediction_target`, `save_candidates`, `open_candidates`, `decide`, `judge` | 5–8·11·12·24·25 |
| `pet/reaction.py` | `build_reaction`(자세·표정·말풍선·질문·근거) | 9·14·15 |
| `pet/store.py` | `Store`(JSON 파일, 임시 파일에 쓴 뒤 교체, 기록 삭제) | 3·10·17 |
| `pet/service.py` | `PetService`(들려주기·저장·삭제·앱 열기·답변·패턴 목록) | 3·4·10·11·16·22–25 |
| `pet/ai_client.py` | `AIError`, `OpenRouterAI`, `parse_json_object`, `make_ai` | 4·18 |
| `pet/env.py` | `load_env` | 18 |
| `pet/evaluation.py` | `score_extraction`, `run_pets` | 21·23 |
| `evaluate_ai.py` | 실제 AI로 21·23번을 재는 명령(`extraction`, `pets`) | 21·23 |
| `web/index.html`, `web/app.js`, `web/style.css` | 세 화면, SVG 펫(9자세×7표정), 장면 보여 주기, `?preview=1` 미리보기 | 13–16·20 |
| `.gitignore` | 수정: `data/`, `__pycache__/` 추가(`.env`는 이미 있음) | 19 |
| `.env.example` | 새 파일: `OPENROUTER_API_KEY=`와 `OPENROUTER_MODEL=`만 적은 견본(값 없음, 모델 이름은 openrouter.ai/models에서 골라 적는다는 안내 주석) | 18 |
| `tests/__init__.py` | 빈 파일 | |
| `tests/fakes.py` | `FakeAI` | 4·6·7 |
| `tests/helpers.py` | `rec(...)` 기록 만들기 도우미 | |
| `tests/fixtures/extraction_cases.json` | 정답을 정한 가상 일기 20편 | 21 |
| `tests/fixtures/repeat_cases.json` | 반복 3가지 + 한 번뿐인 일 1가지 | 22 |
| `tests/fixtures/pet_pairs.json` | 펫 2마리의 기록, 일기 10개, 기대 선택 | 23 |
| `tests/test_extraction.py` | | 1–4 |
| `tests/test_patterns.py` | | 5(따라 하기)·8 |
| `tests/test_candidates.py` | | 5·8 |
| `tests/test_decide.py` | | 6·7 |
| `tests/test_reaction.py` | | 9·14·15 |
| `tests/test_store.py` | | 10·17 |
| `tests/test_predictions.py` | | 11·12·24 |
| `tests/test_acceptance.py` | | 3·22·23·25 |
| `tests/test_server.py` | | 13·16·18·20 |
| `tests/test_repo_files.py` | | 19 |
| `tests/test_ai_client.py` | JSON 파싱·`make_ai` 확인(네트워크 없음) | 4·18 |
| `tests/test_evaluation.py` | | 21 |

## 3. 테스트가 부를 Python 함수의 입력과 출력

모든 함수는 인자로 받은 값만 쓰고 현재 시각이나 파일을 직접 읽지 않는다(`Store`와 `server.py`만 파일을 쓴다). `datetime`과 AI는 인자로 받는다.

**Python 버전:** 이 컴퓨터의 `python3`는 3.9다. 3.10 이상에서만 되는 문법은 쓰지 않는다. 아래의 `str | None` 같은 표기를 코드에 쓰는 파일은 맨 위에 `from __future__ import annotations`를 넣는다.

**자료 모양**

```python
# 기록(Record) — id·seq는 Store가 붙인다. 순수 함수 시험에서는 tests/helpers.py의 rec()로 만든다.
{"id": "r1", "seq": 1, "date": "2026-12-02", "situation": "과제",
 "emotion": "불안" | None, "action": "공부" | None, "time_slot": "밤",
 "reason": "마감이 겹쳐서" | None, "planned": False, "diary": "일기 원문"}
# 선택 키: "entry": "r1" (장면이 둘 이상인 일기만, 첫 장면의 id), "line": "장면 말풍선"(있을 때만, 1~30자)

# 답변(Answer)
{"id": "a1", "kind": "prediction", "situation": "과제", "action": "공부",
 "planned_record_id": "r5", "answer": "맞아" | "아니야",
 "after_seq": 12, "at": "2026-12-02T21:00:00"}      # after_seq = 답한 시점의 마지막 기록 seq
{"id": "a2", "kind": "clarify", "record_id": "r7",
 "field": "emotion" | "reason", "value": "불안", "at": "..."}

# 패턴(Pattern)
{"situation": "과제", "action": "공부", "days": 3, "record_ids": ["r1", "r4", "r9"],
 "last_date": "2026-12-02", "top_emotion": "편안" | None}

# 반응(Reaction)
{"choice": "따라 하기", "pose": "공부", "expression": "편안", "speech": "나도 공부해 볼래!",
 "question": None | {"kind": "emotion" | "reason" | "prediction", "text": "...", "record_id": "r7",
                     "situation": "과제", "action": "공부", "planned_record_id": "r5"},
 "evidence_ids": ["r1", "r4", "r9"]}
# pose ∈ POSES = 행동 8가지 + "기본", expression ∈ EXPRESSIONS = 감정 6가지 + "기본"
# speech·question.text는 1~30자
# question은 되묻기(kind "emotion" | "reason")와 예측하기(kind "prediction")에만 있고, 나머지 선택은 None이다.

# 결정(Decision)
{"choice": "따라 하기", "decided_by": "code" | "ai" | "fallback", "reason": "…"}
```

**상수(`pet/constants.py`)**

```python
SITUATIONS = ["발표·시험", "과제", "일·알바", "인간관계", "휴식", "기타"]
GOOD_EMOTIONS = ["기쁨", "편안"]
BAD_EMOTIONS = ["불안", "우울", "짜증", "피곤"]
EMOTIONS = GOOD_EMOTIONS + BAD_EMOTIONS
ACTIONS = ["폰 보기", "눕기·자기", "먹기", "공부", "산책·운동", "사람 만나기", "쇼핑", "청소·정리", "기타"]
MAX_SCENES = 5
LINE_MAX = 30
TIME_SLOTS = ["아침", "낮", "저녁", "밤"]
CHOICES = ["따라 하기", "예측하기", "되묻기", "비교하기", "먼저 해 보이기", "가만히 있기"]
FALLBACK_ORDER = ["되묻기", "예측하기", "먼저 해 보이기", "따라 하기", "비교하기"]
PATTERN_MIN_DAYS = 3
POSES = ACTIONS[:-1] + ["기본"]
EXPRESSIONS = EMOTIONS + ["기본"]
AI_NOTICE = "AI를 쓰는 동안 일기 내용이 외부 서비스(OpenRouter와 그 뒤의 모델 제공사)로 전송됩니다."
```

**AI 인터페이스(가짜로 바꾸는 자리)**

```python
class AIError(Exception): ...

# 모든 함수는 ai 객체를 인자로 받는다. ai는 None(키 없음)이거나 아래 두 메서드를 가진 객체다.
class AI:
    def extract(self, diary: str, today: str) -> dict: ...
        # {"scenes": [{"situation","emotion","action","time_slot","reason","planned","line"}, ...]} (값이 목록 밖일 수 있음).
        # "scenes" 없이 6항목만 있으면 장면 하나로 본다. 실패하면 AIError.
    def choose(self, candidates: list[str], context: dict) -> dict: ...
        # {"choice": 후보 중 하나, "reason": str}. 실패하면 AIError.
        # context = {"trigger": "save"|"open", "new_record": 항목만(일기 원문 제외)|None, "details": {선택: 짧은 설명}}

# tests/fakes.py
class FakeAI:
    def __init__(self, extract=None, choose=None, fail_extract=False, fail_choose=False): ...
        # extract: dict 또는 callable(diary, today)->dict
        # choose: dict, callable(candidates, context)->dict, 또는 순서대로 돌려줄 dict의 list
    calls: list   # [("extract", (diary, today)), ("choose", (candidates, context)), ...]
```

**`pet/records.py`**

```python
def time_slot_of(hour: int) -> str            # 5–10 아침, 11–16 낮, 17–20 저녁, 21–23·0–4 밤
def pose_of(action: str | None) -> str        # 8행동 → 같은 이름, "기타"/None → "기본"
def build_record(fields: dict, diary: str) -> dict
    # fields: date, situation, time_slot(필수), emotion, action, reason, planned(선택)
    # 반환: id·seq 없는 기록. 빈 reason은 None. 필수 누락·목록 밖 값·날짜 형식(YYYY-MM-DD) 오류는 ValueError(메시지에 항목 이름)
```

**`pet/extraction.py`**

```python
def sanitize_extraction(raw) -> dict
    # raw: AI가 준 값(dict가 아닐 수도 있음). 반환: situation, emotion, action, time_slot, reason, planned 6키.
    # 목록 밖 값은 None, reason은 비어 있지 않은 str 또는 None, planned는 bool(아니면 False). 항상 6키를 돌려준다.
def sanitize_scenes(raw) -> list[dict]
    # 장면마다 sanitize_extraction의 6키 + "line"(1~30자 str 또는 None). 1~5개. 결정 p·r.
def main_index(scenes: list[dict]) -> int
    # 마지막으로 겪은(planned가 아닌) 장면의 위치. 모두 예정이면 마지막 위치.
def extract_fields(diary: str, ai, now: datetime) -> dict
    # 반환: {"source": "ai" | "manual",
    #        "fields": {"date", "situation", "emotion", "action", "time_slot", "reason", "planned"},   # main_index 장면
    #        "scenes": [fields와 같은 7키 + "line", ...]}
    # date = now의 날짜, 시간대가 None이면 time_slot_of(now.hour). 빈 일기는 ValueError.
    # ai가 None이거나 AIError이거나 dict가 아닌 값을 주면 source "manual", fields는 기본값(항목 None).
```

**`pet/patterns.py`**

```python
def find_patterns(records: list[dict], time_slot: str | None = None) -> list[dict]
    # 예정 기록, 행동 None인 기록은 뺀다. time_slot이 있으면 그 시간대 기록만.
    # (상황, 행동)별로 서로 다른 날 수가 3 이상이면 Pattern. 정렬은 결정 b(날 수↓, last_date↓, 행동 순서, 상황 순서).
def is_first_situation(records: list[dict], situation: str, exclude_id: str | None = None) -> bool
    # exclude_id 기록과 예정 기록을 빼고 그 상황의 기록이 하나도 없으면 True.
```

**`pet/judgement.py`**

```python
def blocked_predictions(records, answers) -> set[tuple[str, str]]
    # "아니야" 답마다 (상황, 행동). 그 답 이후(seq > after_seq) 같은 (상황, 행동)의 일반 기록이 생겼으면 풀린다.
def prediction_target(records, answers, planned_record: dict) -> dict | None
    # 반환: {"planned_record_id", "situation", "action", "pattern"} 또는 None.
    # 예정 기록의 상황 패턴 중, 막힌 것과 이 예정 기록으로 이미 답한 행동을 뺀 첫 번째.
def save_candidates(records, answers, new_record) -> list[str]
    # new_record는 이미 records에 들어 있다. 반환: 후보(FALLBACK_ORDER 순서). 비면 ["가만히 있기"].
    # 처음 겪는 상황이면 ["되묻기"] 또는 ["가만히 있기"]뿐.
def open_candidates(records, answers, today: str, time_slot: str) -> list[str]
    # "예측하기"(예측할 수 있는 오늘 이후 예정 기록, 결정 c), "따라 하기"(time_slot 기록만 센 패턴)만. 없으면 ["가만히 있기"].
    # 후보 순서는 save_candidates처럼 FALLBACK_ORDER 순서다.
def decide(candidates: list[str], ai, context: dict) -> dict
    # 후보 1개 → code. 2개 이상 → ai.choose 1번 호출, 후보 안의 값이면 "ai", 아니면(None·AIError·후보 밖) 폴백.
    # 후보가 비면 ValueError. 반환: Decision 모양.
def judge(records, answers, *, trigger: str, ai=None, new_record=None,
          today: str | None = None, time_slot: str | None = None) -> dict
    # trigger "save"는 new_record, "open"은 today·time_slot이 필요. 파일을 쓰지 않는다.
    # 반환: {"candidates": [...], "decision": Decision, "reaction": Reaction}
```

**`pet/reaction.py`**

```python
def build_reaction(choice, records, answers, *, trigger, new_record=None,
                   today=None, time_slot=None) -> dict
    # 반환: Reaction. 선택별 자세·표정·근거는 결정 e·g에 따른다.
    # 따라 하기·예측하기의 evidence_ids는 그 패턴의 모든 기록이다(앱 열기의 따라 하기는 지금 시간대 기록만 센 패턴).
    # 먼저 해 보이기의 자세는 고른 행동의 pose_of이고, evidence_ids에는 그 행동을 좋은 감정과 함께 적은 일반 기록이 들어간다.
```

**`pet/store.py`**

```python
class StoreError(Exception): ...
class Store:
    def __init__(self, path: str | None)   # None이면 메모리만. 파일이 없으면 빈 상태. 깨진 JSON이면 StoreError(파일은 건드리지 않음)
    records: list[dict]; answers: list[dict]; decisions: list[dict]   # 복사본. 돌려받은 목록이나 그 안의 항목을 고쳐도 저장된 내용은 그대로다
    last_seq: int
    def add_record(self, record: dict) -> dict            # id "r{n}", seq 부여 후 즉시 저장, 저장된 기록 반환
    def update_record(self, record_id: str, **changes) -> dict   # 없는 id는 KeyError
    def delete_record(self, record_id: str) -> dict       # 지운 기록 반환. 없는 id는 KeyError. last_seq는 줄지 않는다
    def add_records(self, records: list[dict]) -> list[dict]   # 한 번에 저장. 둘 이상이면 같은 "entry"를 붙인다
    def delete_records(self, record_ids: list[str]) -> None    # 한 번에 지운다. last_seq는 줄지 않는다
    def add_answer(self, answer: dict) -> dict            # id "a{n}"
    def add_decision(self, decision: dict) -> dict        # id "d{n}"
```

**`pet/service.py`**

```python
class PetService:
    def __init__(self, store: Store, ai=None)
    def extract(self, diary: str, now: datetime) -> dict
        # extract_fields와 같다. 저장하지 않는다.
    def save_record(self, fields: dict, diary: str, now: datetime) -> dict
        # build_record → 저장 → judge(trigger="save") → 결정 저장.
        # 반환: {"record", "candidates", "decision", "reaction", "evidence": [{"id","date","diary"}, ...]}
        # 잘못된 fields는 ValueError이고 아무것도 저장하지 않는다.
    def open_app(self, now: datetime) -> dict
        # judge(trigger="open", today=now 날짜, time_slot=time_slot_of(now.hour)) → 결정 저장. 반환은 save_record에서 "record"만 뺀 모양.
    def answer_prediction(self, situation: str, action: str, planned_record_id: str,
                          answer: str, now: datetime) -> dict
        # answer는 "맞아"/"아니야"만(아니면 ValueError). 저장된 Answer를 반환.
    def answer_clarify(self, record_id: str, field: str, value: str, now: datetime) -> dict
        # field는 "emotion"/"reason". emotion 값은 목록 안이어야 한다(아니면 ValueError). 기록을 고치고 Answer도 저장. 고친 기록을 반환.
    def tell(self, diary: str, date: str | None, now: datetime) -> dict
        # 추출(AI가 실패하면 1번 더) → 장면마다 상황이 None이면 "기타" → 장면을 한 번에 저장 → 판단 1번(결정 t).
        # date가 None이면 now의 날짜.
        # 성공: {"saved": True, "record": 기준 장면, "records": 모든 장면, "candidates", "decision", "reaction", "evidence"}.
        # 실패: {"saved": False, "reason": "off"(ai None) | "failed"}, 저장 없음.
        # 빈 일기, 잘못된 날짜는 ValueError.
    def delete_record(self, record_id: str) -> dict       # 같은 일기의 기록을 모두 지우고 넘긴 id의 기록을 반환. 없는 id는 ValueError
    def answer_clarify_text(self, record_id: str, field: str, text: str, now: datetime) -> dict
        # reason은 글 그대로, emotion은 글이 감정 이름이면 그대로, 아니면 AI가 추출한 감정.
        # 성공: {"understood": True, "record": 고친 기록}. 실패: {"understood": False, "reason": "off" | "failed" | "unclear"}
    def known_patterns(self) -> list[dict]
        # find_patterns(전체 일반 기록) → [{"situation","action","days","evidence":[{"id","date","diary","emotion"}]}]
```

**`pet/ai_client.py`, `pet/env.py`**

```python
class OpenRouterAI:                                  # AI 인터페이스 구현. 실패는 모두 AIError
    def __init__(self, api_key: str, model: str, transport=None, timeout: float = 20)
        # model은 쉼표로 여러 개를 적을 수 있다. 둘 이상이면 요청 본문에 "model" 대신 "models" 목록을 보낸다.
        # transport(url, headers, body: bytes, timeout) -> bytes. None이면 urllib. 테스트는 가짜 transport.
        # 요청: POST https://openrouter.ai/api/v1/chat/completions, 헤더 Authorization: Bearer <api_key>
        # 응답: choices[0].message.content의 글에서 parse_json_object로 JSON을 꺼낸다.
def parse_json_object(text: str) -> dict             # 코드 펜스(```json)가 있어도 JSON 하나를 꺼낸다. 못 하면 AIError
def make_ai(env: dict, transport=None) -> OpenRouterAI | None   # OPENROUTER_API_KEY나 OPENROUTER_MODEL이 없거나 비면 None
def load_env(path: str = ".env") -> dict[str, str]   # KEY=VALUE 줄, # 주석, 따옴표 제거. 파일이 없으면 {}
```

**`pet/evaluation.py`**

```python
def score_extraction(cases: list[dict], ai) -> dict
    # cases 원소: {"diary", "expected": {"situation","emotion","action"}}.
    # 각 일기를 sanitize_scenes(ai.extract(...))의 main_index 장면으로 채점. AIError면 그 일기 3칸 모두 오답.
    # 반환: {"correct": int, "total": 3*len(cases), "passed": correct >= ceil(total*0.8)}  (60칸이면 48)
def run_pets(spec: dict, ai, min_match: int = 8) -> dict
    # spec: {"pets": [{"name", "records": [...]}], "diaries": [{"diary", "fields", "expected": {펫 이름: 선택}}]}
    # 일기마다 펫의 처음 기록으로 새 Store(None)를 만들어 PetService.save_record를 부른다(결정 j).
    # 반환: {펫 이름: {"matched": int, "total": int, "passed": matched >= min_match}}
```

**`server.py` (HTTP)**

```python
def build_service(env_path: str, data_path: str, make_ai=make_ai) -> tuple[PetService, bool]
    # .env 읽기 → make_ai(env) → Store(data_path) → (서비스, ai_enabled). make_ai에는 env 하나만 넘긴다.
def make_server(service: PetService, *, ai_enabled: bool, web_dir: str = "web",
                host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer   # port=0이면 빈 포트(시험용)
def main() -> None
    # 인자 없이 부른다. server 모듈의 build_service와 make_server를 부른 뒤 serve_forever()를 부른다.
    # build_service의 data_path는 data/pet.json이다(앞에 폴더 경로를 붙여도 된다).
```

| 요청 | 본문 | 응답 |
| --- | --- | --- |
| `GET /api/status` | | `{"ai_enabled", "notice", "options": {...목록...}}` |
| `POST /api/extract` | `{"diary"}` | `extract_fields` 결과 |
| `POST /api/records` | `{"fields", "diary"}` | `save_record` 결과 |
| `POST /api/open` | `{}` | `open_app` 결과 |
| `POST /api/answers/prediction` | `{"situation","action","planned_record_id","answer"}` | `{"answer": ...}` |
| `POST /api/answers/clarify` | `{"record_id","field","value"}` | `{"record": ...}` |
| `POST /api/diaries` | `{"diary","date"}` | `tell` 결과 |
| `POST /api/records/delete` | `{"record_id"}` | `{"record": 지운 기록}` |
| `POST /api/answers/clarify-text` | `{"record_id","field","text"}` | `answer_clarify_text` 결과 |
| `GET /api/patterns` | | `{"patterns": [...]}` |
| `GET /…` | | `web/` 아래 정적 파일만. 그 밖은 404 |

화면은 `/api/extract`, `/api/records`, `/api/answers/clarify`를 쓰지 않는다(자동 시험과 평가에서 쓰는 함수라 남겨 둔다).

오류는 `400 {"error": 메시지}`다(`ValueError`).

## 4. 실행 명령과 완료 조건

```bash
python3 server.py                                   # 앱 (http://127.0.0.1:8000)
python3 -m unittest discover -s tests -t .          # 자동 테스트: 키·인터넷 없이
python3 evaluate_ai.py extraction                   # 21번, 실제 AI (.env의 키 필요)
python3 evaluate_ai.py pets                         # 23번의 8/10, 실제 AI
```

- 세션 2: 위 함수 이름·입력·출력만 보고 테스트와 fixture를 쓴다. 구현은 보지 않고, 네트워크와 실제 `.env`는 건드리지 않는다.
- 세션 3: 자동 테스트가 모두 통과하고, 인수 기준의 [사람] 항목을 화면에서 확인하면 첫 구현이 끝난 것이다. [실제 AI] 항목은 사용자가 키를 넣고 직접 실행한다.
- 만들지 않는 것: 로그인, 푸시 알림, 음성 입력, 심리 진단, AI 모델 훈련.
