"use strict";

/* ---------- 공통 ---------- */

const $ = (selector) => document.querySelector(selector);
const PET_KEY = "pet";
const SCENE_MS = 2200;
// 이 선택들은 따로 정한 자세가 없어, 기준 장면의 자세를 이어서 보여 준다.
const MIRROR_CHOICES = ["비교하기", "되묻기", "가만히 있기"];
const GOOD = ["기쁨", "편안"];
const BAD = ["불안", "우울", "짜증", "피곤"];
const MOODS = [...GOOD, ...BAD];
const WEEK = ["일", "월", "화", "수", "목", "금", "토"];
// 감정에 치는 색연필 동그라미
const CIRCLE = `<svg viewBox="0 0 50 28" preserveAspectRatio="none" aria-hidden="true">
  <path d="M28 3C11 1 2 8 3 15c1 8 13 11 24 10 12-1 21-5 20-13C46 5 35 2 20 5"/></svg>`;
const narrow = window.matchMedia("(max-width: 600px)");
const FEELING_LINES = {
  "기쁨": "기뻤구나!",
  "편안": "편안했구나.",
  "불안": "불안했구나…",
  "우울": "우울했구나…",
  "짜증": "짜증 났구나!",
  "피곤": "피곤했구나…",
};
const CHOICE_WHY = {
  "따라 하기": "여러 날 반복해 온 행동이라 따라 해요.",
  "예측하기": "전에 반복한 행동이 있어서 미리 물어봐요.",
  "되묻기": "빠진 게 있어서 하나만 물어봐요.",
  "비교하기": "같은 상황에서 좋았던 때와 힘들었던 때를 나란히 놓았어요.",
  "먼저 해 보이기": "같은 상황에서 기분이 좋았던 행동을 먼저 해 봐요.",
  "가만히 있기": "지금은 덧붙이지 않고 곁에 있어요.",
};
// 그림일기 제목 자리의 큰 문장에 쓰는 말: "어떤 때, 펫은 이렇게"
const MOOD_WHEN = {
  "기쁨": "기쁠 때",
  "편안": "편안할 때",
  "불안": "불안할 때",
  "우울": "우울할 때",
  "짜증": "짜증 날 때",
  "피곤": "피곤할 때",
};
// follow: 따라 하기, show: 먼저 해 보이기, ask: 예측하기
const ACTION_WORDS = {
  "폰 보기": { follow: "폰을 봐요", show: "폰을 들어 보여요", ask: "폰을 볼지" },
  "눕기·자기": { follow: "누워서 쉬어요", show: "누워 보여요", ask: "누워 있을지" },
  "먹기": { follow: "냠냠 먹어요", show: "먹어 보여요", ask: "뭘 먹을지" },
  "공부": { follow: "공부해요", show: "공부해 보여요", ask: "공부할지" },
  "산책·운동": { follow: "몸을 움직여요", show: "움직여 보여요", ask: "몸을 움직일지" },
  "사람 만나기": { follow: "친구를 만나요", show: "친구를 만나 보여요", ask: "누굴 만날지" },
  "쇼핑": { follow: "구경을 가요", show: "구경해 보여요", ask: "쇼핑할지" },
  "청소·정리": { follow: "치우고 정리해요", show: "치워 보여요", ask: "청소할지" },
  "기타": { follow: "따라 해요", show: "해 보여요", ask: "늘 하던 걸 할지" },
};
const OFF_MESSAGE = "AI 설정이 없어 일기를 저장할 수 없어요. .env에 OPENROUTER_API_KEY와 OPENROUTER_MODEL(무료 :free 모델만)을 적고 서버를 다시 켜 주세요.";

const state = {
  options: null,
  aiEnabled: false,
  saves: 0,
  telling: false,
  pet: "dog",
  run: 0,        // 방이 바뀔 때마다 올린다(진행 중인 장면 보여 주기를 멈춘다).
  records: [],   // 저장한 장면 전부
  scenes: [],    // 지금 방에 컷으로 남아 있는 일기의 장면
  result: null,  // 펫이 고른 반응
  fresh: false,  // 방금 저장한 일기인가([틀렸어]를 둘 수 있다)
  view: null,    // 거울에 비친 장면 번호. null이면 펫의 반응
  playing: false,
  said: null,    // 질문에 답한 뒤 말풍선
};

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(label, onClick) {
  const node = el("button", label);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

async function api(path, body) {
  const init = body === undefined
    ? undefined
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(path, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "요청에 실패했어요.");
  return data;
}

function showError(error) {
  const box = $("#error");
  box.textContent = error ? (error.message || String(error)) : "";
  box.hidden = !error;
}

function localToday() {
  const now = new Date();
  const two = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

function dayName(date) {
  const [year, month, day] = date.split("-").map(Number);
  const short = `${month}월 ${day}일 ${WEEK[new Date(year, month - 1, day).getDay()]}요일`;
  return year === new Date().getFullYear() ? short : `${year}년 ${short}`;
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const draw = (pose, expression, view) => petSvg(pose, expression, state.pet, view);

async function loadRecords() {
  const { records } = await api("/api/history");
  state.records = records;
}

function showTab(name) {
  showError(null);
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.setAttribute("aria-selected", String(tab.dataset.tab === name));
  });
  for (const view of ["write", "room", "me"]) {
    $(`#view-${view}`).hidden = view !== name;
  }
  if (name === "me") loadPatterns();
}

/* ---------- 펫 고르기 ---------- */

function storedPet() {
  try {
    const value = window.localStorage.getItem(PET_KEY);
    return PETS[value] ? value : null;
  } catch {
    return null;
  }
}

function toggleChooser(open) {
  $("#chooser").hidden = !open;
  $("#change-pet").setAttribute("aria-expanded", String(open));
}

function renderChooser() {
  const box = $("#pets");
  box.replaceChildren();
  Object.entries(PETS).forEach(([kind, pet]) => {
    const choice = button("", () => choosePet(kind));
    choice.className = "pet-choice";
    choice.setAttribute("aria-pressed", String(kind === state.pet));
    choice.innerHTML = petSvg("기본", "기쁨", kind, "card");
    choice.append(el("span", pet.name));
    box.append(choice);
  });
}

// 고른 펫이 나오는 고정된 자리: 얼굴 단추, 빈 일기장.
function renderPetBadges() {
  $("#pet-face").innerHTML = petSvg("기본", "편안", state.pet, "face");
  $("#blank-pet").innerHTML = draw("기본", "기본");
}

function choosePet(kind) {
  state.pet = kind;
  try {
    window.localStorage.setItem(PET_KEY, kind);
  } catch {
    // 저장할 수 없는 브라우저에서는 이번에만 적용한다.
  }
  toggleChooser(false);
  renderChooser();
  renderPetBadges();
  renderRoomView();
  renderEvidence();
  if (state.options && !$("#preview").hidden) renderPreview();
  if (!$("#view-me").hidden) loadPatterns();
}

/* ---------- 일기 쓰기 ---------- */

function updateTellButton() {
  $("#tell").disabled = state.telling || !state.aiEnabled || !$("#diary").value.trim();
}

function setTellStatus(message) {
  const status = $("#tell-status");
  status.textContent = message;
  status.hidden = !message;
}

async function tellDiary() {
  showError(null);
  if (!$("#date").value) {
    showError("날짜를 골라 주세요.");
    return;
  }
  const tell = $("#tell");
  let label = "펫에게 들려주기";
  state.telling = true;
  updateTellButton();
  tell.textContent = "펫이 읽는 중…";
  $("#diary").readOnly = true;
  setTellStatus("");
  try {
    const result = await api("/api/diaries", { diary: $("#diary").value, date: $("#date").value });
    if (result.saved) {
      state.saves += 1;
      $("#diary").value = "";
      $("#date").value = localToday();
      showTab("room");
      window.scrollTo(0, 0); // 그림일기의 제목 자리부터 보이게 한다.
      await showSaved(result);
    } else {
      label = "다시 들려주기";
      setTellStatus(result.reason === "off"
        ? OFF_MESSAGE
        : "지금은 못 알아들었어. 쓴 글은 그대로 뒀으니 잠시 뒤에 다시 들려줄래?");
    }
  } catch (error) {
    showError(error);
  } finally {
    state.telling = false;
    $("#diary").readOnly = false;
    tell.textContent = label;
    updateTellButton();
  }
}

async function deleteDiary() {
  const record = state.scenes[0];
  if (!record) return;
  if (!window.confirm("이 일기의 기록을 모두 지울까요? 쓴 글은 고칠 수 있게 돌려놓을게요.")) return;
  showError(null);
  try {
    await api("/api/records/delete", { record_id: record.id });
    setRoom([], null, false);
    await loadRecords();
    $("#diary").value = record.diary;
    $("#date").value = record.date;
    updateTellButton();
    showTab("write");
    setTellStatus("지웠어. 조금 다르게 다시 들려줄래?");
  } catch (error) {
    showError(error);
  }
}

/* ---------- 나의 펫 ---------- */

const sceneSpeech = (record) => record.line || FEELING_LINES[record.emotion]
  || (record.planned ? "그럴 예정이구나." : "그랬구나.");

// 마지막으로 겪은 장면의 위치. 모두 예정이면 마지막 위치.
function mainIndex(records) {
  for (let i = records.length - 1; i >= 0; i -= 1) {
    if (!records[i].planned) return i;
  }
  return records.length - 1;
}

// 가장 최근 날짜에 마지막으로 쓴 일기의 장면들.
function latestEntry(records) {
  if (!records.length) return [];
  const newest = records.reduce((best, r) => (
    r.date > best.date || (r.date === best.date && r.seq > best.seq) ? r : best
  ));
  return records.filter((r) => r.id === newest.id || (newest.entry && r.entry === newest.entry));
}

function setRoom(scenes, result, fresh) {
  state.run += 1;
  state.playing = false;
  state.scenes = scenes;
  state.result = result;
  state.fresh = fresh;
  state.view = null;
  state.said = null;
  renderRoomView();
  renderQuestion(result ? result.reaction.question : null);
  renderEvidence();
}

// 기분 여섯 가지 중 그 장면의 것에 동그라미를 친다.
function renderMoods(box, emotion) {
  box.replaceChildren(el("span", "기분", "moods-title"));
  MOODS.forEach((mood) => {
    const item = el("span", mood, "mood");
    if (mood === emotion) {
      item.classList.add("circled");
      item.insertAdjacentHTML("beforeend", CIRCLE);
    }
    box.append(item);
  });
  box.setAttribute("aria-label", emotion ? `기분: ${emotion}` : "기분: 아직 모름");
}

// 원고지: 한 칸에 한 글자.
function renderManuscript(text) {
  const box = $("#words");
  const chars = [...text.replace(/\s+/g, " ").trim()];
  const columns = narrow.matches ? 11 : 16;
  box.style.setProperty("--columns", columns);
  box.replaceChildren(el("span", text, "sr-only"));
  const total = Math.ceil(chars.length / columns) * columns;
  for (let i = 0; i < total; i += 1) {
    const cell = el("span", chars[i] || "", "cell");
    cell.setAttribute("aria-hidden", "true");
    box.append(cell);
  }
}

// 그림일기의 날짜, 기분, 내가 쓴 말
function renderPage(record) {
  const empty = !record;
  $("#when").textContent = empty
    ? "아직 그린 날이 없어요"
    : record.planned
      ? `${dayName(record.date)}, 앞둔 일`
      : `${dayName(record.date)} ${record.time_slot}`;
  renderMoods($("#moods"), empty ? null : record.emotion);
  const words = $("#words");
  words.classList.toggle("plain", empty);
  if (empty) words.replaceChildren("오늘을 들려주면 여기에 그림일기가 생겨요.");
  else renderManuscript(record.quote || record.diary);
  $("#what").textContent = empty
    ? ""
    : [record.situation, record.action || "한 일은 없음", record.emotion ? null : "기분은 아직 몰라요"]
      .filter(Boolean).join(", ");
  const because = $("#felt-because");
  because.textContent = !empty && record.reason ? `이유: ${record.reason}` : "";
  because.hidden = !because.textContent;
  $("#go-write").hidden = !empty;
}

function renderMirror() {
  const { scenes, result, view } = state;
  let pose = "기본";
  let expression = "기본";
  let speech = "…";
  if (view !== null && scenes[view]) {
    pose = scenes[view].action;
    expression = scenes[view].emotion;
    speech = sceneSpeech(scenes[view]);
  } else if (result) {
    const reaction = result.reaction;
    // 앱을 열었을 때는 기준 장면이 없어, 가장 최근 장면의 자세와 표정을 비춘다.
    const basis = result.record || scenes[mainIndex(scenes)];
    const mirrored = basis && MIRROR_CHOICES.includes(reaction.choice);
    pose = mirrored ? basis.action : reaction.pose;
    // 되묻기에 답한 뒤에도 방금 말한 감정을 바로 비춘다.
    expression = mirrored && (!result.record || state.said) ? basis.emotion : reaction.expression;
    speech = state.said || reaction.speech;
  } else if (scenes.length) {
    const record = scenes[mainIndex(scenes)];
    pose = record.action;
    expression = record.emotion;
    speech = sceneSpeech(record);
  }
  const stage = $("#pet");
  const next = draw(pose, expression, "page");
  if (stage.dataset.drawn !== next) {
    stage.dataset.drawn = next;
    stage.innerHTML = next;
    stage.classList.remove("appear");
    void stage.offsetWidth; // 애니메이션을 처음부터 다시 돌린다.
    stage.classList.add("appear");
  }
  // 말풍선이 그림 위쪽에 놓이는 폭에서도 같은 하늘색 안에 있게 한다.
  stage.parentElement.style.background = SKY[expression] || SKY["기본"];
  $("#bubble").textContent = speech;
}

function renderStrip() {
  const { scenes, view, playing, fresh } = state;
  $("#strip-box").hidden = !scenes.length;
  if (!scenes.length) return;
  const day = dayName(scenes[0].date);
  $("#strip-title").textContent = fresh ? `${day}의 장면` : `지난번에 들려준 ${day}`;
  const strip = $("#strip");
  strip.replaceChildren();
  scenes.forEach((record, index) => {
    const slot = button("", () => {
      state.run += 1;
      state.playing = false;
      state.view = index;
      renderRoomView();
    });
    slot.className = "slot";
    slot.setAttribute("aria-pressed", String(view === index));
    const picture = el("span", null, "slot-picture");
    picture.innerHTML = draw(record.action, record.emotion, "card");
    slot.append(
      picture,
      el("span", `${record.planned ? "앞둔 일" : record.time_slot}, ${record.emotion || "감정 모름"}`, "slot-mood"),
      el("span", record.action || record.situation, "slot-what"),
    );
    const item = document.createElement("li");
    item.append(slot);
    strip.append(item);
  });

  const planned = scenes.find((record) => record.planned);
  const note = $("#planned-note");
  note.textContent = fresh && planned && planned.date <= localToday()
    ? `앞으로 있을 일도 ${planned.date}로 적었어요. 날짜가 다르면 [틀렸어]를 누르고 날짜 칸을 바꿔 다시 들려주세요.`
    : "";
  note.hidden = !note.textContent;
  $("#replay").disabled = playing;
  $("#wrong").hidden = !fresh;
}

// 받침이 있으면 앞의 조사, 없으면 뒤의 조사를 붙인다.
const josa = (word, closed, open) => word
  + ((word.charCodeAt(word.length - 1) - 0xAC00) % 28 ? closed : open);

const aheadOf = (situation) => (situation === "기타"
  ? "앞둔 일이 있으면"
  : `${josa(situation, "을", "를")} 앞두면`);

// 큰 문장의 첫 줄: 어떤 때인가
function whenLine(reaction, basis) {
  const { choice, question } = reaction;
  if (choice === "예측하기" && question) return aheadOf(question.situation);
  // 앱을 열었을 때의 따라 하기는 기분이 아니라 지금 시간대의 반복을 따라 한다.
  if (choice === "따라 하기" && !state.result.record) {
    const past = state.records.find((r) => r.id === reaction.evidence_ids[0]);
    if (past) return `${past.time_slot}이 되면`;
  }
  // 답을 듣고 감정이 채워진 뒤에도, 되물은 까닭은 그대로 적는다.
  if (choice === "되묻기" && question && question.kind === "emotion") return "기분을 안 적었을 때";
  if (basis.planned) return aheadOf(basis.situation);
  return MOOD_WHEN[basis.emotion] || "기분을 아직 모를 때";
}

// 큰 문장의 둘째 줄: 펫은 이렇게 한다
function reactionLine(reaction) {
  const { choice, pose, question } = reaction;
  const name = PETS[state.pet].name;
  const subject = josa(name, "은", "는");
  const words = ACTION_WORDS[pose] || ACTION_WORDS["기타"];
  if (choice === "따라 하기") return `${name}도 ${words.follow}`;
  if (choice === "먼저 해 보이기") return `${subject} 먼저 ${words.show}`;
  if (choice === "예측하기") {
    return `${subject} ${(ACTION_WORDS[question.action] || words).ask} 물어봐요`;
  }
  if (choice === "되묻기") {
    return `${subject} ${question.kind === "emotion" ? "기분을" : "왜 그랬는지"} 물어봐요`;
  }
  if (choice === "비교하기") return `${subject} 지난날을 나란히 놓아요`;
  return `${subject} 곁에 가만히 있어요`;
}

// 제목 자리: 반응이면 큰 문장, 장면을 보는 동안에는 안내나 돌아가는 단추.
function renderHeadline() {
  const { scenes, result, view, playing } = state;
  const basis = (result && result.record) || scenes[mainIndex(scenes)];
  const ready = Boolean(result && basis) && !playing;
  const big = ready && view === null;
  $("#headline").hidden = !(playing || ready);
  $("#following").hidden = !playing;
  $("#to-reaction").hidden = !(ready && view !== null);
  $("#reaction").hidden = !big;
  if (!big) return;
  $("#reaction-when").textContent = whenLine(result.reaction, basis);
  $("#reaction-what").textContent = reactionLine(result.reaction);
}

function renderRoomView() {
  const { scenes, result, view, playing } = state;
  const basis = result && result.record;
  const shown = view !== null ? scenes[view] : (basis || scenes[mainIndex(scenes)]);
  renderPage(shown);
  renderMirror();
  renderStrip();
  renderHeadline();
  // 질문의 답 칸은 펫의 말풍선이 그 질문일 때만 둔다.
  $("#reply").hidden = !result || playing || view !== null;
  if (result) renderThinking(result);
  $("#evidence").hidden = playing;
}

// 펫의 생각: 무엇을 보고, 무엇 중에서, 누가 왜 골랐는지.
function renderThinking(result) {
  const { record, candidates, decision, reaction } = result;
  const saw = record
    ? [record.situation, record.emotion || "기분 없음", record.action || "한 일 없음", record.planned ? "앞둔 일" : null]
    : ["앱을 연 시간대"];
  if (reaction.evidence_ids.length) saw.push(`지난 기록 ${reaction.evidence_ids.length}건`);
  $("#think-saw").textContent = saw.filter(Boolean).join(", ");

  const options = $("#think-options");
  options.replaceChildren();
  candidates.forEach((choice) => {
    const chosen = choice === decision.choice;
    const chip = el("span", choice, chosen ? "think-chip chosen" : "think-chip");
    if (chosen) chip.append(el("span", " (고름)", "sr-only"));
    options.append(chip);
  });

  const why = CHOICE_WHY[decision.choice] || "";
  const [who, text] = {
    ai: ["AI가 고른 이유", decision.reason],
    code: ["규칙이 골랐어요", `고를 수 있는 반응이 하나였어요. ${why}`],
    fallback: ["정해 둔 순서로 골랐어요", `AI가 답하지 않았어요. ${why}`],
  }[decision.decided_by] || ["고른 이유", why];
  $("#think-who").textContent = who;
  $("#think-why").textContent = text;
}

// 장면을 차례로 거울에 비춘다. 그 사이에 방이 바뀌면 멈춘다.
async function playScenes() {
  state.run += 1;
  const run = state.run;
  state.playing = true;
  for (let index = 0; index < state.scenes.length; index += 1) {
    state.view = index;
    renderRoomView();
    await sleep(SCENE_MS);
    if (run !== state.run) return;
  }
  state.playing = false;
  state.view = state.result ? null : mainIndex(state.scenes);
  renderRoomView();
}

async function showSaved(result) {
  try {
    await loadRecords();
  } catch (error) {
    showError(error);
  }
  setRoom(result.records, result, true);
  await playScenes();
}

function renderQuestion(question) {
  const box = $("#question");
  box.replaceChildren();
  if (!question) return;

  const say = (text) => {
    state.said = text;
    state.view = null;
    renderRoomView();
  };

  if (question.kind === "prediction") {
    for (const answer of ["맞아", "아니야"]) {
      const option = button(answer, async () => {
        showError(null);
        const controls = box.querySelectorAll("button");
        controls.forEach((c) => { c.disabled = true; });
        try {
          await api("/api/answers/prediction", {
            situation: question.situation,
            action: question.action,
            planned_record_id: question.planned_record_id,
            answer,
          });
          box.replaceChildren();
          say("알려 줘서 고마워.");
        } catch (error) {
          controls.forEach((c) => { c.disabled = false; });
          showError(error);
        }
      });
      option.className = "btn option";
      box.append(option);
    }
    return;
  }

  // 되묻기: 글로 답하면 펫(AI)이 알아듣는다.
  const input = document.createElement("input");
  input.type = "text";
  input.placeholder = question.kind === "emotion" ? "어떤 기분이었는지 말해 줘" : "이유를 짧게 말해 줘";
  input.setAttribute("aria-label", question.text);
  const submit = async () => {
    const text = input.value.trim();
    if (!text || input.disabled) return;
    showError(null);
    input.disabled = true;
    reply.disabled = true;
    try {
      const result = await api("/api/answers/clarify-text", {
        record_id: question.record_id, field: question.kind, text,
      });
      if (result.understood) {
        const swap = (record) => (record && record.id === result.record.id ? result.record : record);
        state.scenes = state.scenes.map(swap);
        state.records = state.records.map(swap);
        if (state.result) state.result.record = swap(state.result.record);
        box.replaceChildren();
        say("말해 줘서 고마워.");
        return;
      }
      say(result.reason === "unclear"
        ? "음, 잘 모르겠어. 다른 말로 말해 줄래?"
        : "지금은 못 알아들었어. 다시 말해 줄래?");
    } catch (error) {
      showError(error);
    }
    input.disabled = false;
    reply.disabled = false;
  };
  const reply = button("답하기", submit);
  reply.className = "btn";
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) submit();
  });
  box.append(input, reply);
  if (question.kind === "emotion" && state.aiEnabled) {
    box.append(el("p", "기분을 알아들으려고 답한 글을 AI에게 보내요.", "sub"));
  }
}

/* ---------- 지난날의 나 ---------- */

// 근거 항목에 저장한 장면의 자세, 감정, 구절을 붙이고 날짜순으로 놓는다.
function pastItems(items, fallbackAction) {
  const byId = new Map(state.records.map((r) => [r.id, r]));
  const seen = new Set();
  return items
    .map((item) => ({ action: fallbackAction, ...byId.get(item.id), ...item }))
    .filter((item) => {
      const key = [item.date, item.diary, item.action, item.emotion].join("\n");
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .sort((a, b) => a.date.localeCompare(b.date));
}

function pastRow(items) {
  const row = el("div", null, "past-row");
  items.forEach((item) => {
    const card = el("figure", null, "past");
    const picture = el("div", null, "past-picture");
    picture.innerHTML = draw(item.action, item.emotion, "card");
    const mood = el("span", item.emotion ? `그 뒤 ${item.emotion}` : "감정 모름", "past-mood");
    if (item.emotion) {
      mood.classList.add("circled");
      mood.insertAdjacentHTML("beforeend", CIRCLE);
    }
    const caption = document.createElement("figcaption");
    caption.append(mood, el("span", item.quote || item.diary, "past-words"));
    if (item.quote) {
      const whole = document.createElement("details");
      whole.append(el("summary", "일기 전체"), el("p", item.diary, "diary"));
      caption.append(whole);
    }
    card.append(el("div", dayName(item.date), "past-date"), picture, caption);
    row.append(card);
  });
  return row;
}

// 평가 없이 센 값만 보여 준다.
function tally(items) {
  const good = items.filter((i) => GOOD.includes(i.emotion)).length;
  const bad = items.filter((i) => BAD.includes(i.emotion)).length;
  const unknown = items.length - good - bad;
  const rest = unknown ? `, 감정을 적지 않은 적 ${unknown}번` : "";
  return el("p", `그 뒤에 좋았던 적 ${good}번, 힘들었던 적 ${bad}번${rest}`, "tally");
}

function renderEvidence() {
  const box = $("#evidence");
  box.replaceChildren();
  const result = state.result;
  if (!result || !result.evidence.length) return;
  const items = pastItems(result.evidence);
  box.append(el("h2", "근거가 된 지난날의 나"), pastRow(items));
  if (["따라 하기", "예측하기"].includes(result.reaction.choice)) box.append(tally(items));
}

function renderPreview() {
  const preview = $("#preview");
  preview.replaceChildren();
  const section = (title, items) => {
    const grid = el("div", null, "preview-grid");
    items.forEach(([label, pose, expression]) => {
      const figure = document.createElement("figure");
      figure.innerHTML = draw(pose, expression);
      figure.append(el("figcaption", label));
      grid.append(figure);
    });
    preview.append(el("h2", title), grid);
  };
  section(`자세 ${state.options.poses.length}가지`, state.options.poses.map((pose) => [pose, pose, "기본"]));
  section("표정 7가지", state.options.expressions.map((face) => [face, "기본", face]));
  preview.hidden = false;
}

/* ---------- 기록 ---------- */

async function loadPatterns() {
  const box = $("#patterns");
  try {
    const [{ patterns }] = await Promise.all([api("/api/patterns"), loadRecords()]);
    box.replaceChildren();
    if (!patterns.length) {
      box.append(el("p", "아직 알게 된 반복이 없어요. 같은 상황에서 같은 행동을 서로 다른 날 3번 적으면 여기에 보여요.", "sub"));
      return;
    }
    patterns.forEach((pattern) => {
      const when = pattern.situation === "기타" ? "그 밖의 때" : `${pattern.situation} 때`;
      const items = pastItems(pattern.evidence, pattern.action);
      const block = el("article", null, "pattern");
      block.append(
        el("h2", `${when}, ${pattern.action}`),
        el("p", `서로 다른 ${pattern.days}일에 이랬어요.`, "sub"),
        pastRow(items),
        tally(items),
      );
      box.append(block);
    });
  } catch (error) {
    showError(error);
  }
}

/* ---------- 시작 ---------- */

async function start() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => showTab(tab.dataset.tab));
  });
  $("#date").value = localToday();
  $("#diary").addEventListener("input", () => {
    setTellStatus("");
    updateTellButton();
  });
  $("#tell").addEventListener("click", tellDiary);
  $("#change-pet").addEventListener("click", () => toggleChooser($("#chooser").hidden));
  $("#go-write").addEventListener("click", () => showTab("write"));
  $("#replay").addEventListener("click", playScenes);
  $("#wrong").addEventListener("click", deleteDiary);
  $("#to-reaction").addEventListener("click", () => {
    state.view = null;
    renderRoomView();
  });

  const chosen = storedPet();
  if (chosen) state.pet = chosen;
  $("#today").textContent = new Date().toLocaleDateString("ko-KR", { month: "long", day: "numeric", weekday: "long" });
  renderMoods($("#blank-moods"), null);
  narrow.addEventListener("change", renderRoomView);
  renderPetBadges();
  renderChooser();
  toggleChooser(!chosen);
  renderRoomView();
  showTab("room");

  try {
    const status = await api("/api/status");
    state.options = status.options;
    state.aiEnabled = status.ai_enabled;
    const notice = $("#notice");
    notice.textContent = status.ai_enabled ? status.notice : OFF_MESSAGE;
    notice.hidden = false;
    updateTellButton();
    if (new URLSearchParams(location.search).get("preview") === "1") renderPreview();

    // 앱 열기: 페이지를 불러올 때 한 번. 그 사이에 저장했으면 저장한 반응을 남긴다.
    const savesBefore = state.saves;
    await loadRecords();
    const opened = await api("/api/open", {});
    if (state.saves === savesBefore) setRoom(latestEntry(state.records), opened, false);
  } catch (error) {
    showError(error);
  }
}

start();
