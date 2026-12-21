"use strict";

/* ---------- 공통 ---------- */

const $ = (selector) => document.querySelector(selector);
const PET_KEY = "pet";
const SCENE_MS = 2200;
// 이 선택들은 따로 정한 자세가 없어, 기준 장면의 자세를 이어서 보여 준다.
const MIRROR_CHOICES = ["비교하기", "되묻기", "가만히 있기", "기억하기"];
const GOOD = ["기쁨", "편안"];
const BAD = ["불안", "우울", "짜증", "피곤"];
const MOODS = [...GOOD, ...BAD];
const WEEK = ["일", "월", "화", "수", "목", "금", "토"];
// 감정에 치는 색연필 동그라미
const CIRCLE = `<svg viewBox="0 0 50 28" preserveAspectRatio="none" aria-hidden="true">
  <path d="M28 3C11 1 2 8 3 15c1 8 13 11 24 10 12-1 21-5 20-13C46 5 35 2 20 5"/></svg>`;
const narrow = window.matchMedia("(max-width: 600px)");
const FEELING_LINES = {
  "기쁨": "기뻤구나. 나도 들썩들썩해.",
  "편안": "편안했구나. 나도 늘어져 있어.",
  "불안": "불안했구나. 나도 안절부절이야.",
  "우울": "우울했구나. 나도 축 처졌어.",
  "짜증": "짜증 났구나. 나도 볼이 잔뜩 부었어.",
  "피곤": "피곤했구나. 나도 눈이 감겨.",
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
// 펫이 말할 때 쓰는 이름(단추에는 목록 이름을 그대로 쓴다).
const TALK = { "눕기·자기": "눕기", "산책·운동": "산책", "청소·정리": "청소", "기타": "그거" };
// 목록에 없는 행동은 짧은 이름 그대로, 길면(내가 쓴 말 그대로면) 따옴표로 감싼다.
const talk = (action) => TALK[action] || (ACTION_WORDS[action] || action.length <= 12 ? action : `'${action}'`);
const COUNT = { 1: "한", 2: "두", 3: "세" };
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
  planNote: null, // 질문에 답한 뒤 펫이 새로 정한 것
  joy: null,     // 좋았던 일을 또 하려고 펫이 한 일
  act: null,     // 앞둔 일을 위해 펫이 스스로 한 일(일정에 넣기, 옮기기, 바꾸기)
};

// 방금 쓴 일기나 장면을 보는 동안에는 나를 비추고, 그 밖에는 펫이 한 일을 먼저 보여 준다.
const actNow = () => {
  if (state.view !== null || state.playing) return null;
  if (!state.fresh) return state.act || state.joy;
  // 방금 쓴 좋은 날의 일기에서 펫이 일정을 넣었으면 그것을 보여 준다.
  const record = state.result && state.result.record;
  return record && state.joy && state.joy.record_id === record.id ? state.joy : null;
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
  if (body !== undefined && /\/api\/(answers|diaries|checkin|plan|records\/delete)/.test(path)) setTimeout(refreshRail, 0);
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

// 가장 최근 날짜에 마지막으로 쓴 일기의 장면들. 앞으로 있을 날짜의 일기는 "지난번"이 아니다.
function latestEntry(records) {
  const past = records.filter((r) => r.date <= localToday());
  if (past.length) records = past;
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
  state.planNote = null;
  renderRoomView();
  renderQuestion(result ? result.reaction.question : null);
  renderFollowup(result ? result.decision.followup : null);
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

// 내가 쓴 말: 손글씨 인용 블록
function renderManuscript(text) {
  $("#words").replaceChildren(el("blockquote", `"${text.replace(/\s+/g, " ").trim()}"`, "my-words"));
}

// 노션 속성처럼: 이름과 값 한 줄씩
const PROP_ICONS = {
  "날짜": '<rect x="2" y="3" width="12" height="11" rx="2"/><path d="M2 7h12M5 1.5v3M11 1.5v3"/>',
  "기분": '<path d="M3 10a4 4 0 0 1 1-7.5A4.5 4.5 0 0 1 12.5 5 3 3 0 0 1 12 11H4"/>',
  "마음": '<path d="M8 14S2 10 2 6a3 3 0 0 1 6-1 3 3 0 0 1 6 1c0 4-6 8-6 8z"/>',
  "상황": '<circle cx="8" cy="8" r="6"/><path d="M8 4v4l3 2"/>',
  "한 일": '<path d="M3 8h10M8 3v10"/>',
  "이유": '<path d="M2 4h12M2 8h8M2 12h10"/>',
};
const MOOD_CLASS = { 기쁨: "joy", 편안: "calm", 불안: "anx", 우울: "blue", 짜증: "mad", 피곤: "tired" };
function tag(text, kind = "plain") {
  return el("span", text, `tag ${kind}`);
}
function addProp(box, name, value) {
  const dt = el("dt");
  dt.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true">${PROP_ICONS[name] || ""}</svg>`;
  dt.append(name);
  const dd = el("dd");
  dd.append(value);
  box.append(dt, dd);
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
  $("#pg-icon").innerHTML = draw("기본", empty ? "기본" : record.emotion || "기본", "face");
  const props = $("#props");
  props.replaceChildren();
  props.hidden = empty;
  if (!empty) {
    addProp(props, "날짜", $("#when").textContent);
    // 계획하는 일기에서는 안 적힌 기분을 굳이 보여 주지 않는다.
    const planning = record.planning || (state.result && state.result.reaction.choice === "계획하기");
    if (record.emotion || !planning) addProp(props, "기분", record.emotion ? tag(record.emotion, MOOD_CLASS[record.emotion]) : el("span", "아직 몰라요", "dim"));
    addProp(props, "상황", tag(record.planned ? `${record.situation}, 앞둔 일` : record.situation));
    const did = { 기타: "그 밖의 일", undefined: "없음", null: "없음" }[record.action] || record.action;
    addProp(props, "한 일", record.action ? did : el("span", "없음", "dim"));
    if (record.reason) addProp(props, "이유", record.reason);
  }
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
    // 일기를 저장했을 때만 그 장면을 비춘다. 앱을 열 때는 지난 기분이 아니라 펫의 반응을 보여 준다.
    const basis = result.record;
    const mirrored = basis && MIRROR_CHOICES.includes(reaction.choice);
    pose = mirrored ? basis.action : reaction.pose;
    // 되묻기에 답한 뒤에도 방금 말한 감정을 바로 비춘다.
    expression = mirrored && state.said ? basis.emotion : reaction.expression;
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
  const act = actNow();
  if (act) speech = state.said || act.speech;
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
// 앱을 열었을 때 며칠 만에 왔는지
const welcomeLine = ({ days }) => {
  if (days === null) return "처음 만났네";
  if (days === 0) return "오늘 또 왔네";
  return days === 1 ? "하루 만이네" : `${days}일 만이네`;
};

function whenLine(reaction, basis) {
  const { choice, question } = reaction;
  const { welcome } = state.result.decision;
  if (choice === "가만히 있기" && welcome) return welcomeLine(welcome);
  if (choice === "예측하기" && question) return aheadOf(question.situation);
  if (choice === "확인하기") return question ? "해 보기로 한 게 있으면" : "해 본 결과가 들어오면";
  if (choice === "기억하기") return MOOD_WHEN[basis.emotion];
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
  if (choice === "가만히 있기" && state.result.decision.welcome) return `${subject} 반갑게 맞아요`;
  if (choice === "따라 하기") return `${name}도 ${words.follow}`;
  if (choice === "먼저 해 보이기") return `${subject} 먼저 ${words.show}`;
  if (choice === "예측하기") {
    return question.next ? `${subject} 힘들어지기 전에 물어봐요` : `${subject} 이번에도 그럴지 물어봐요`;
  }
  if (choice === "확인하기") return question ? `${subject} 해 보니 어땠는지 물어봐요` : `${subject} 결과를 노트에 적어요`;
  if (choice === "되묻기") {
    const what = { emotion: "기분을", helps: "무엇이 도움이 되는지", reason: "왜 그랬는지" }[question.kind];
    return `${subject} ${what} 물어봐요`;
  }
  if (choice === "비교하기") return `${subject} 지난날을 나란히 놓아요`;
  if (choice === "기억하기") return `${subject} 좋았던 이유를 기억해요`;
  return `${subject} 곁에 가만히 있어요`;
}

// 제목 자리: 반응이면 큰 문장, 장면을 보는 동안에는 안내나 돌아가는 단추.
function renderHeadline() {
  const { scenes, result, view, playing } = state;
  const basis = (result && result.record) || scenes[mainIndex(scenes)];
  const act = actNow();
  const ready = Boolean((result && basis) || act) && !playing;
  const big = ready && view === null;
  $("#headline").hidden = !(playing || ready);
  $("#following").hidden = !playing;
  $("#to-reaction").hidden = !(ready && view !== null);
  $("#reaction").hidden = !big;
  if (!big) return;
  if (act) {
    $("#reaction-when").textContent = act.when;
    $("#reaction-what").textContent = act.title;
    return;
  }
  // 펫은 나를 비춘다: "어떤 때" / "~하는 나"
  const { mirror } = result.decision;
  $("#reaction-when").textContent = mirror ? mirror.when : whenLine(result.reaction, basis);
  $("#reaction-what").textContent = mirror ? mirror.me : reactionLine(result.reaction);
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
  if (result) {
    renderFlow(basis || scenes[mainIndex(scenes)], result.decision);
    renderThinking(result.decision);
    renderAct();
  }
  $("#evidence").hidden = playing;
}

const short = (text, max = 60) => {
  const chars = [...text.replace(/\s+/g, " ").trim()];
  return chars.length > max ? `${chars.slice(0, max).join("")}…` : chars.join("");
};
const situationWhen = (situation) => (situation === "기타" ? "그 밖의 때" : `${situation} 때`);

// ① 지금 나 → ② 펫이 알아챈 것 → ③ 펫이 정한 것. ②와 ③은 에이전트가 정한 그대로 보여 준다.
function renderFlow(basis, decision) {
  const now = $("#flow-now");
  now.replaceChildren();
  $("#flow-now-step").hidden = !basis;
  // 앱을 열 때 보이는 장면은 지난 일기라 "지난번 나는"으로 적는다.
  const past = !state.result.record;
  $("#flow-now-title").textContent = past ? "지난번 나는" : "지금 나는";
  $("#flow-write").hidden = !decision.welcome;
  if (basis) {
    if (past) now.append(el("span", dayName(basis.date), "flow-facts"));
    if (basis.quote) now.append(el("span", `"${short(basis.quote)}"`, "flow-quote"));
    now.append(el("span", [
      basis.planned ? `${basis.situation}을 앞두고` : situationWhen(basis.situation),
      basis.emotion ? `기분 ${basis.emotion}` : "기분은 아직 몰라요",
      !past && decision.heart ? `마음 ${decision.heart}` : null,
      basis.planned ? null : `한 일 ${{ 기타: "그 밖의 일", undefined: "없음", null: "없음" }[basis.action] || basis.action}`,
    ].filter(Boolean).join(", "), "flow-facts"));
  }
  if (basis && !past && decision.heart && !$("#props").querySelector("[data-heart]")) {
    addProp($("#props"), "마음", tag(decision.heart, "heart"));
    $("#props").lastElementChild.dataset.heart = "1";
  }
  $("#flow-insight").textContent = decision.insight;
  $("#flow-plan-title").textContent = decision.choice === "예측하기" ? "이번엔 어떻게 할까?" : "펫이 정한 것";
  $("#flow-plan").textContent = state.planNote || decision.plan;
}

// 펫이 한 일이 있으면 같은 자리의 내용만 바꾼다: 정한 것, 질문, 속마음.
function renderAct() {
  const act = actNow();
  // 어땠는지는 편지 한 곳에서만 묻는다.
  $("#question").hidden = Boolean(act);
  $("#flow-insight").parentElement.hidden = Boolean(act);
  if (!act) return;
  $("#flow-write").hidden = true;
  if (!state.planNote) $("#flow-plan").textContent = act.line;
  const list = $("#think-steps");
  list.replaceChildren(el("li", `본 것: ${act.saw}`));
  act.compared.forEach((item) => {
    list.append(el("li", `${item.picked ? "고름" : "버림"}: ${item.name}. ${item.why}`, item.picked ? "then" : null));
  });
}

// 접어 둔 칸: 펫의 속마음. 이번 일기와 상관있는 생각만 차례로, 마지막에 그래서 정한 것.
function renderThinking(decision) {
  const list = $("#think-steps");
  list.replaceChildren();
  const steps = (decision.steps || []).filter((step) => step.note);
  // 앱을 열었을 때는 "며칠 만에 왔네"를 먼저 떠올린다.
  if (decision.welcome) steps.unshift(...steps.splice(steps.length - 1, 1));
  steps.forEach((step) => {
    list.append(el("li", step.note));
  });
  list.append(el("li", decision.then, "then"));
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

// 펫이 새로운 것을 찾으러 나갔으면 돌아올 때까지 편지함을 살핀다.
async function waitForPet(recordId) {
  for (let i = 0; i < 200; i += 1) {
    const box = await loadLetters().catch(() => null);
    if (box && !box.seeking) {
      await refreshRail();
      const latest = box.letters[0];
      const here = state.fresh && state.result && state.result.record && state.result.record.id === recordId;
      if (here && latest && latest.kind === "idea" && latest.record_id === recordId) {
        state.said = latest.plan;
        state.planNote = "찾았어. 편지에 써 뒀어.";
        renderRoomView();
      } else if (here && state.result.reaction.choice === "계획하기" && !actNow()) {
        state.planNote = "편지에 써 뒀어.";
        renderRoomView();
      }
      return;
    }
    await sleep(4000);
  }
}

async function showSaved(result) {
  try {
    await loadRecords();
  } catch (error) {
    showError(error);
  }
  setRoom(result.records, result, true);
  waitForPet(result.record.id);
  await playScenes();
}

// 일기를 저장했을 때 덧붙여 묻는 기다리는 실험. 답하면 이 칸 안에 결과를 적는다.
function renderFollowup(question) {
  $("#followup").hidden = !question;
  $("#followup-note").hidden = true;
  renderQuestion(question, $("#followup-question"), true);
  if (question) $("#followup-text").textContent = question.text;
}

function renderQuestion(question, box = $("#question"), followup = false) {
  box.replaceChildren();
  if (!question) return;

  const say = (text) => {
    state.said = text;
    state.view = null;
    renderRoomView();
  };

  // 단추로 답하는 질문: 누르면 서버에 보내고 펫이 짧게 답한다.
  const choices = (options, send) => {
    box.replaceChildren();
    options.forEach(([label, value]) => {
      const option = button(label, async () => {
        showError(null);
        const controls = box.querySelectorAll("button");
        controls.forEach((c) => { c.disabled = true; });
        try {
          await send(value);
        } catch (error) {
          controls.forEach((c) => { c.disabled = false; });
          showError(error);
        }
      });
      option.className = "btn option";
      box.append(option);
    });
  };
  // 답한 뒤 펫이 새로 정한 것. 다시 그려도 남도록 state에 둔다.
  const plan = followup
    ? (text) => { $("#followup-note").textContent = text; $("#followup-note").hidden = false; }
    : (text) => { state.planNote = text; };

  // 단추 아래의 글 칸. 쓴 글은 AI가 읽는다(AI를 쓸 수 없으면 두지 않는다).
  const textRow = (placeholder, onText) => {
    if (!state.aiEnabled) return;
    const input = document.createElement("input");
    input.type = "text";
    input.placeholder = placeholder;
    input.setAttribute("aria-label", placeholder);
    // 글 칸 바로 아래에 지금 상태를 적는다(말풍선은 화면 위쪽이라 안 보일 수 있다).
    const status = el("p", "", "status");
    status.setAttribute("role", "status");
    const send = async () => {
      const text = input.value.trim();
      if (!text || input.disabled) return;
      showError(null);
      input.disabled = true;
      reply.disabled = true;
      status.textContent = "펫이 읽는 중이에요…";
      try {
        if (await onText(text)) return;
        status.textContent = state.said || "";  // 알아듣지 못했을 때 펫이 한 말
      } catch (error) {
        status.textContent = "";
        showError(error);
      }
      input.disabled = false;
      reply.disabled = false;
    };
    const reply = button("답하기", send);
    reply.className = "btn";
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.isComposing) send();
    });
    const row = el("div", null, "answer-row");
    row.append(input, reply);
    box.append(row, status, el("p", "글로 답하면 알아들으려고 AI에게 보내요.", "sub"));
  };
  // 글로 쓴 행동을 목록의 행동으로 읽는다. 못 읽으면 펫이 단추로 골라 달라고 한다.
  const readAction = async (text) => {
    const result = await api("/api/answers/action-text", { text });
    if (result.understood) return result.action;
    say({ unclear: "음, 뭘 할지 잘 모르겠어. 조금만 더 적어 줄래?",
          too_long: "조금만 짧게 적어 줄래? 30자까지 받을 수 있어." }[result.reason]
        || "지금은 못 알아들었어. 다시 적어 줄래?");
    return null;
  };

  const decideTrial = async (emotion, action, answer) => {
    const saved = (await api("/api/answers/trial", { emotion, action, answer })).answer;
    box.replaceChildren();
    if (answer === "해 볼게") {
      // 빈 시간에 넣었으면 언제 넣었는지 알리고, 편지함에도 되돌리기가 생긴다.
      plan(saved.scheduled || `이번엔 ${josa(talk(action), "을", "를")} 해 보기로 했어. 해 보고 나서 어땠는지 적어 볼래.`);
      say("좋아. 나도 옆에서 같이 할게.");
      if (saved.scheduled) loadLetters().catch(() => {});
    } else if (saved.next) {
      // 펫이 그 행동을 빼고 다음 후보를 스스로 골랐다.
      plan(`${josa(talk(action), "은", "는")} 이번엔 빼기로 했어. ${saved.next.plan}`);
      say(saved.next.say || "그럼 나 이거 먼저 해 볼게.");
      askTrial(emotion, saved.next.action);
    } else {
      plan(`${josa(talk(action), "은", "는")} 이번엔 안 하기로 했어.`);
      say("그렇구나. 나도 그냥 옆에 있을게.");
    }
  };
  const askTrial = (emotion, action) => {
    choices([["해 볼게", "해 볼게"], ["다른 걸 할래", "다른 걸 할래"]], (answer) => decideTrial(emotion, action, answer));
    // 펫이 고른 것 말고 내가 해 볼 것을 글로 쓴다.
    textRow("또는 해 보고 싶은 걸 글로 써 줘", async (text) => {
      const mine = await readAction(text);
      if (!mine) return false;
      await decideTrial(emotion, mine, "해 볼게");
      return true;
    });
  };

  if (question.kind === "trial") {
    askTrial(question.emotion, question.action);
    return;
  }

  const askHelps = (emotion, options) => {
    const picked = async (action) => {
      await api("/api/answers/helps", { emotion, action });
      if (action === null) {
        box.replaceChildren();
        plan("뭘 하면 나아지는지 아직 잘 모르겠어. 일기를 쓰다 보면 알게 되겠지.");
        say("나도 아직 몰라. 같이 적어 가는 중.");
        return;
      }
      plan(`${FEEL_WHEN[emotion]} ${josa(talk(action), "이", "가")} 도움이 될 것 같아.`);
      say(`나 ${talk(action)} 먼저 해 볼게.`);
      askTrial(emotion, action);
    };
    choices([...options.map((action) => [action, action]), ["잘 모르겠어", null]], picked);
    textRow("또는 뭘 하면 나아지는지 글로 써 줘", async (text) => {
      const action = await readAction(text);
      if (!action) return false;
      await picked(action);
      return true;
    });
  };

  if (question.kind === "prediction") {
    const next = question.next;
    // [맞아] 또는 같은 뜻의 글 다음: 힘들었던 적이 더 많으면 해 볼 행동으로 잇는다.
    const afterSame = () => {
      if (next && next.action) {
        plan(`그럼 ${next.before} 전에 나는 ${josa(talk(next.action), "을", "를")} 해 볼래.`);
        say(`나는 ${talk(next.action)}부터 해 볼래.`);
        askTrial(next.emotion, next.action);
      } else if (next && next.ask) {
        plan(`${next.before} 전에 뭘 하면 좋을지 찾아보고 싶어.`);
        say(`${FEEL_WHEN[next.emotion]} 뭘 하면 좀 나아지더라…?`);
        askHelps(next.emotion, next.options);
      } else {
        box.replaceChildren();
        plan("이번에도 그렇게 될 것 같아.");
        say("이번에도 그렇겠지. 나도 마음 단단히 먹었어.");
      }
    };
    const base = { situation: question.situation, action: question.action,
                   planned_record_id: question.planned_record_id };
    if (!state.aiEnabled) {
      // AI를 쓸 수 없을 때만 단추로 받는다.
      choices([["이번에도 그럴 것 같아", "맞아"], ["이번엔 다르게 해 볼래", "아니야"]], async (answer) => {
        await api("/api/answers/prediction", { ...base, answer });
        if (answer === "맞아") afterSame();
        else { box.replaceChildren(); say("이번엔 다르게 가는 거네. 나도 따라갈게."); }
      });
      return;
    }
    box.replaceChildren();
    textRow("이번엔 어떻게 할지 적어 줘", async (text) => {
      const result = await api("/api/answers/prediction-text",
        { ...base, text, emotion: next ? next.emotion : null });
      if (!result.understood) {
        say({ unclear: "음, 뭘 할지 조금만 더 적어 줄래?",
              too_long: "조금만 짧게 적어 줄래? 30자까지 받을 수 있어." }[result.reason]
            || "지금은 못 알아들었어. 다시 적어 줄래?");
        return false;
      }
      if (result.answer === "맞아") {
        afterSame();
      } else if (result.trial) {
        box.replaceChildren();
        plan(`이번엔 ${josa(talk(result.action), "을", "를")} 해 보기로 했어. 해 보고 나서 어땠는지 적어 볼래.`);
        say("이번엔 다르게 가는 거네. 나도 따라갈게.");
      } else {
        box.replaceChildren();
        plan(`이번엔 ${josa(talk(result.action), "을", "를")} 해 볼 생각이야.`);
        say("이번엔 다르게 가는 거네. 나도 따라갈게.");
      }
      return true;
    });
    return;
  }

  if (question.kind === "helps") {
    askHelps(question.emotion, question.options);
    return;
  }

  // 좋았던 날을 떠올린 뒤: 무엇을 할지는 내가 적는다.
  if (question.kind === "plan") {
    box.replaceChildren();
    textRow("오늘 나를 위해 해 볼 것을 적어 줘", async (text) => {
      const action = await readAction(text);
      if (!action) return false;
      const waiting = state.result && state.result.decision.followup;
      if (!waiting && BAD.includes(question.emotion)) {
        await decideTrial(question.emotion, action, "해 볼게");
      } else {
        box.replaceChildren();
        plan(`오늘은 ${josa(talk(action), "을", "를")} 해 보기로 했어.`);
        say("좋아. 나도 옆에서 같이 할게.");
      }
      return true;
    });
    return;
  }

  if (question.kind === "result") {
    const showResult = (result) => {
      box.replaceChildren();
      if (result.change) {
        plan(result.change.text);
        say(result.change.speech);
        return;
      }
      if (result.outcome === "none") {
        plan("이번엔 못 해 봤어. 다음엔 해 볼 수 있겠지.");
        say("못 했구나. 나도 오늘은 그냥 쉬었어.");
        return;
      }
      const name = talk(result.action);
      const when = FEEL_WHEN[result.emotion];
      const total = result.good + result.bad;
      const felt = result.outcome === "good" ? "해 보니 조금 나아졌어." : "해 봤는데 그대로였어.";
      if (result.conclusion === "도움이 됐다") {
        plan(`이제 알겠어. ${when} ${josa(name, "이", "가")} 도움이 돼. ${total}번 중 ${result.good}번 나아졌거든.`);
      } else if (result.conclusion) {
        plan(`이제 알겠어. ${when} ${josa(name, "은", "는")} 별로 도움이 안 돼. ${total}번 중 ${result.good}번만 나아졌거든.`);
      } else {
        plan(`${felt} ${COUNT[result.left] ? `${COUNT[result.left]} ` : result.left}번만 더 해 보면 알 것 같아.`);
      }
      say(result.outcome === "good" ? "나아졌구나. 나도 어깨가 가벼워." : "그대로였구나. 나도 아직 축 처져 있어.");
    };
    choices([["나아졌어", "나아졌어"], ["그대로였어", "그대로였어"], ["못 했어", "못 했어"]], async (answer) => {
      showResult(await api("/api/answers/result", { trial_id: question.trial_id, answer }));
    });
    // 단추 말고 글로도 답한다. 글에서 기분을 AI가 읽는다.
    if (state.aiEnabled) {
      const input = document.createElement("input");
      input.type = "text";
      input.placeholder = "또는 어땠는지 글로 써 줘";
      input.setAttribute("aria-label", "어땠는지 글로 답하기");
      const send = async () => {
        const text = input.value.trim();
        if (!text || input.disabled) return;
        showError(null);
        input.disabled = true;
        reply.disabled = true;
        try {
          const result = await api("/api/answers/result-text", { trial_id: question.trial_id, text });
          if (result.understood) {
            showResult(result);
            return;
          }
          say(result.reason === "unclear" ? "음, 잘 모르겠어. 단추로 골라 줄래?" : "지금은 못 알아들었어. 단추로 골라 줄래?");
        } catch (error) {
          showError(error);
        }
        input.disabled = false;
        reply.disabled = false;
      };
      const reply = button("답하기", send);
      reply.className = "btn";
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.isComposing) send();
      });
      const row = el("div", null, "answer-row");
      row.append(input, reply);
      box.append(row, el("p", "글로 답하면 기분을 알아들으려고 AI에게 보내요.", "sub"));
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

const FEEL_WHEN = { "불안": "불안할 때", "우울": "우울할 때", "짜증": "짜증 날 때", "피곤": "피곤할 때" };

// 펫의 실험 노트: 기분마다 알아낸 것, 알아보는 중인 것, 아직 모르는 것.
// 기록 화면의 보기 탭
function showDbView(name) {
  document.querySelectorAll(".view-tab").forEach((tab) => tab.setAttribute("aria-selected", String(tab.dataset.view === name)));
  document.querySelectorAll(".db-view").forEach((view) => { view.hidden = view.dataset.view !== name; });
}

// 하루들: 일기 한 편이 한 줄. 장면이 여럿이면 기분의 흐름을 보여 준다.
function renderRecordsTable(records) {
  const box = $("#records");
  box.replaceChildren();
  const entries = new Map();
  records.forEach((record) => {
    const key = record.entry || record.id;
    if (!entries.has(key)) entries.set(key, []);
    entries.get(key).push(record);
  });
  const rows = [...entries.values()]
    .map((scenes) => scenes.sort((a, b) => a.seq - b.seq))
    .sort((a, b) => (b[0].date.localeCompare(a[0].date)) || (b[0].seq - a[0].seq));
  if (!rows.length) {
    box.append(el("p", "아직 들려준 일기가 없어요. 일기를 쓰면 하루가 한 줄씩 쌓여요.", "sub"));
    return;
  }
  const table = el("table", null, "db-table");
  const head = el("tr");
  ["날짜", "일기", "기분", "상황", "한 일"].forEach((name) => head.append(el("th", name)));
  table.append(head);
  const unique = (values) => [...new Set(values.filter(Boolean))];
  rows.forEach((scenes) => {
    const main = scenes[mainIndex(scenes)];
    const row = el("tr");
    row.append(el("td", `${dayName(scenes[0].date).replace(/요일$/, "")}${scenes[0].planned ? ", 앞둔 일" : ""}`, "date"));
    const title = el("td", null, "ttl");
    const face = el("span", null, "face");
    face.innerHTML = draw("기본", main.emotion || "기본", "face");
    title.append(face, short(main.quote || main.diary || "", 34));
    row.append(title);
    const moods = el("td");
    unique(scenes.map((r) => r.emotion)).forEach((mood) => moods.append(tag(mood, MOOD_CLASS[mood])));
    row.append(moods, el("td", unique(scenes.map((r) => r.situation)).join(", ")),
      el("td", unique(scenes.map((r) => r.action)).join(", ") || "없음"));
    table.append(row);
  });
  box.append(table, el("p", `일기 ${rows.length}편`, "db-count"));
}

// 펫의 일지: 펫이 본 것 → 정한 것 → 한 것 → 기다리는 것을 최근 것부터 보여 준다.
function renderJournal(journal) {
  const box = $("#journal");
  box.replaceChildren(el("h2", "펫의 일지"),
    el("p", "펫이 무엇을 보고, 무엇을 정하고, 무엇을 했는지 적어 둔 거예요. 최근 것부터 보여요.", "sub"));
  if (!journal.entries.length) {
    box.append(el("p", "아직 적은 게 없어요. 일기를 쓰면 펫이 여기에 적어요.", "sub"));
    return;
  }
  const list = el("ol", null, "journal-list");
  journal.entries.forEach((entry) => {
    const item = el("li", null, `journal-item ${entry.who}`);
    const date = entry.at.slice(0, 10);
    const hour = entry.at.slice(11, 16);
    item.append(el("p", `${dayName(date)} ${hour} · ${entry.who === "me" ? "내 답을 듣고" : "펫이 살펴보고"}`, "journal-when"));
    const rows = [["본 것", entry.saw], ["알아챈 것", entry.noticed],
                  ["정한 것", entry.decided], ["한 것", entry.did], ["기다리는 것", entry.waiting]];
    const table = el("dl", null, "journal-rows");
    rows.filter(([, text]) => text).forEach(([label, text]) => table.append(el("dt", label), el("dd", text)));
    item.append(table);
    list.append(item);
  });
  box.append(list);
}

// 실험 노트: 알아보는 중 / 도움이 돼 / 도움이 안 돼 세 칸의 보드
function resultDots(row) {
  const dots = el("span", null, "dots");
  const total = Math.max(3, row.good + row.bad);
  for (let i = 0; i < total; i += 1) {
    dots.append(el("i", null, i < row.good ? "good" : i < row.good + row.bad ? "bad" : ""));
  }
  return dots;
}
function renderNotebook(book) {
  const box = $("#notebook");
  box.replaceChildren(el("p", "힘든 기분일 때 무엇을 하면 나아지는지, 펫이 하나씩 해 보고 적어 둬요. 결과가 3번 모이면 결론을 내요.", "sub"));
  const lanes = [
    { name: "알아보는 중", kind: "trying", cards: [] },
    { name: "도움이 돼", kind: "calm", cards: [] },
    { name: "도움이 안 돼", kind: "plain", cards: [] },
  ];
  book.emotions.forEach((entry) => {
    entry.learning.forEach((row) => lanes[0].cards.push({ emotion: entry.emotion, row }));
    entry.known.forEach((row) => lanes[row.conclusion === "도움이 됐다" ? 1 : 2].cards.push({ emotion: entry.emotion, row }));
  });
  if (book.pending && !lanes[0].cards.some((c) => c.emotion === book.pending.emotion && c.row.action === book.pending.action)) {
    lanes[0].cards.unshift({ emotion: book.pending.emotion, row: { action: book.pending.action, good: 0, bad: 0 } });
  }
  const board = el("div", null, "board");
  lanes.forEach((lane) => {
    const column = el("div", null, `lane ${lane.kind}`);
    const head = el("div", null, "lane-head");
    head.append(tag(lane.name, lane.kind), el("span", String(lane.cards.length)));
    column.append(head);
    lane.cards.forEach(({ emotion, row }) => {
      const card = el("article", null, "card");
      const waiting = book.pending && book.pending.emotion === emotion && book.pending.action === row.action;
      if (waiting) card.classList.add("waiting");
      card.append(el("h4", `${FEEL_WHEN[emotion]} ${talk(row.action)}`));
      const kv = el("div", null, "kv");
      const result = el("span");
      result.append(resultDots(row), ` ${row.good + row.bad ? `${row.good + row.bad}번 중 ${row.good}번 나아짐` : "아직 결과 없음"}`);
      kv.append(el("span", "결과"), result);
      if (waiting) kv.append(el("span", "지금"), el("span", "결과를 기다리는 중"));
      else if (row.said) kv.append(el("span", "처음"), el("span", "내가 말해 준 것"));
      card.append(kv);
      column.append(card);
    });
    if (lane.kind === "trying") column.append(el("p", "힘든 날에 펫이 다음 실험을 골라요.", "lane-note"));
    board.append(column);
  });
  box.append(board);
  if ((book.vows || []).length) {
    const wishes = el("div", null, "good-reasons");
    wishes.append(el("h3", "미루지 않기로 한 일"));
    const list = document.createElement("ul");
    book.vows.forEach((vow) => list.append(el("li", `${vow.name}: ${{
      active: `${vow.total}조각 중 ${vow.step}조각 했어. 지금은 ${vow.now}`, waiting: "차례를 기다리는 중",
      done: "시작했어", dropped: "내려놨어" }[vow.status]}`)));
    wishes.append(list);
    box.append(wishes);
  }
  if ((book.liked || []).length) {
    const again = el("div", null, "good-reasons");
    again.append(el("h3", "또 해 봐도 좋았던 일"));
    const list = document.createElement("ul");
    book.liked.forEach((item) => list.append(el("li", `${item.name}: 다시 한 ${item.total}번 중 ${item.good}번 좋았어`)));
    again.append(list);
    box.append(again);
  }
  if (book.good_reasons.length) {
    const reasons = el("div", null, "good-reasons");
    reasons.append(el("h3", "기분이 좋았던 이유"));
    const list = document.createElement("ul");
    book.good_reasons.forEach((item) => list.append(el("li", `${dayName(item.date)}: ${item.reason}`)));
    reasons.append(list);
    box.append(reasons);
  }
}

// 왼쪽 탭의 "펫이 지금 하는 일"
async function refreshRail() {
  try {
    const [book, box, notion] = await Promise.all([
      api("/api/notebook"), api("/api/letters"), api("/api/notion").catch(() => ({ enabled: false })),
    ]);
    const rail = $("#rail-status");
    rail.replaceChildren(el("h3", "펫이 지금 하는 일"));
    const stat = (name, value) => {
      const item = el("div", null, "stat");
      item.append(el("span", name, "stat-name"), value);
      rail.append(item);
    };
    state.act = box.act;
    state.joy = box.joy;
    renderRoomView();
    stat("기다리는 실험", el("span", box.act && box.act.waiting ? box.act.waiting : book.pending ? `${FEEL_WHEN[book.pending.emotion]} ${talk(book.pending.action)}` : "없어요", "stat-value"));
    const known = book.emotions.flatMap((e) => e.known.filter((r) => r.conclusion === "도움이 됐다").map((r) => `${FEEL_WHEN[e.emotion]} ${talk(r.action)}`));
    stat("알아낸 것", el("span", known.length ? known[0] : "아직 없어요", "stat-value"));
    const now = new Date().toTimeString().slice(0, 5);
    const times = box.times || { morning: "09:00", evening: "21:00" };
    const next = now < times.morning ? `오늘 아침 ${times.morning}` : now < times.evening ? `오늘 저녁 ${times.evening}` : `내일 아침 ${times.morning}`;
    stat("다음 편지", el("span", next, "stat-value"));
    // 노션: 펫이 읽는 일정과 쓰는 일지
    if (notion.enabled) {
      const broken = notion.schedule === "실패" || notion.journal === "실패";
      const soon = (notion.upcoming || [])[0];
      const value = el("span", broken ? "연결이 안 돼요" : soon
        ? `${soon.name}, ${dayName(soon.date).replace(/요일$/, "")}` : "다가오는 일정 없음", "stat-value");
      stat(broken ? "노션" : "노션에서 읽은 일정", value);
      if (broken && notion.error) rail.append(el("p", notion.error, "stat-error"));
      else if (notion.written) rail.append(el("p", `노션 일지에 ${notion.written}줄 썼어요`, "stat-note"));
    }
  } catch (error) { /* 왼쪽 탭은 없어도 된다. */ }
}

// ── 펫의 편지: 아침·저녁에 펫이 스스로 기록을 살펴보고 남긴 편지 ──────────────
const SLOT_TIME = { morning: "아침", evening: "저녁", now: "방금 쓴" };
let lastLetterId = null;

// 편지 안의 답과 단추는 추신과 서명 위에 둔다.
function letterInsert(box, node) {
  const after = box.querySelector(".letter-noticed");
  if (after) box.insertBefore(node, after);
  else box.append(node);
}
function letterAnswer(box, text) {
  box.querySelector(".letter-actions")?.remove();
  letterInsert(box, el("p", text, "letter-done"));
}

function renderLetterQuestion(letter, box) {
  const q = letter.question;
  if (!q) return;
  const row = el("div", null, "letter-actions");
  const button = (label, onClick) => {
    const b = el("button", label, "btn");
    b.type = "button";
    b.addEventListener("click", () => onClick().catch(showError));
    row.append(b);
  };
  if (q.kind === "trial") {
    const decide = async (action, answer) => {
      const saved = (await api("/api/answers/trial", { emotion: q.emotion, action, answer })).answer;
      if (answer === "해 볼게") {
        if (saved.scheduled) {
          await loadLetters();  // 넣은 때와 되돌리기가 적힌 편지로 바꿔 보여 준다.
          return;
        }
        letterAnswer(box, `이번엔 ${josa(talk(action), "을", "를")} 해 보기로 했어. 해 보고 나서 어땠는지 적어 볼래.`);
      } else if (saved.next) {
        letterAnswer(box, saved.next.say
          ? `${josa(talk(action), "은", "는")} 뺐어. ${saved.next.say}`
          : `${josa(talk(action), "은", "는")} 이번엔 빼기로 했어. ${saved.next.plan}`);
        renderLetterQuestion({ question: { ...q, action: saved.next.action } }, box);
      } else {
        letterAnswer(box, `${josa(talk(action), "은", "는")} 이번엔 안 하기로 했어.`);
      }
    };
    button("해 볼게", () => decide(q.action, "해 볼게"));
    button("다른 걸 할래", () => decide(q.action, "다른 걸 할래"));
  } else if (q.kind === "result") {
    q.options.forEach((answer) => button(answer, async () => {
      const result = await api("/api/answers/result", { trial_id: q.trial_id, answer });
      $("#question").replaceChildren(); // 같은 질문이 본문에 남지 않게 한다.
      if (result.change) {
        await loadLetters();
        return;
      }
      const name = talk(result.action);
      let text = result.outcome === "good" ? "해 보니 조금 나아졌어." : result.outcome === "bad" ? "해 봤는데 그대로였어." : "이번엔 못 해 봤어. 다음엔 해 볼 수 있겠지.";
      if (result.conclusion === "도움이 됐다") text += ` 이제 알겠어. ${FEEL_WHEN[result.emotion]} ${josa(name, "이", "가")} 도움이 돼.`;
      else if (result.conclusion) text += ` 이제 알겠어. ${FEEL_WHEN[result.emotion]} ${josa(name, "은", "는")} 별로 도움이 안 돼.`;
      letterAnswer(box, `${text} 실험 노트에 적어 뒀어.`);
    }));
  } else if (q.kind === "joy" || q.kind === "vow") {
    q.options.forEach((answer) => button(answer, async () => {
      if (q.kind === "joy") await api("/api/answers/joy", { joy_id: q.joy_id, answer });
      else await api("/api/answers/vow", { vow_id: q.vow_id, answer });
      await loadLetters();
    }));
  } else if (q.kind === "write") {
    button("일기 쓰러 가기", async () => showTab("write"));
  }
  letterInsert(box, row);
}

function renderLetters({ letters, unread, seeking, times = { morning: "09:00", evening: "21:00" } }) {
  const badge = $("#unread");
  badge.textContent = unread ? String(unread) : "";
  badge.hidden = !unread;
  const box = $("#letter");
  box.replaceChildren();
  if (!letters.length && !seeking) {
    // 아직 편지가 없으면 접힌 봉투
    const empty = el("article", null, "letter letter-empty");
    empty.innerHTML = `<svg class="envelope" viewBox="0 0 120 80" aria-hidden="true"><rect x="4" y="6" width="112" height="70" rx="6"/><path d="M6 10l54 38 54-38"/></svg>`;
    empty.append(el("p", `아직 편지가 없어요. 아침 ${times.morning.replace(/^0/, "")}에 펫이 써 둘게요.`, "letter-plan"));
    box.append(empty);
    $("#old-letters").hidden = true;
    return;
  }
  // 펫이 찾으러 나가 있는 동안에는 쓰는 중인 편지를 맨 위에 두고, 전 편지는 "지난 편지"로 내린다.
  const [latest, ...older] = seeking ? [null, ...letters] : letters;
  renderOldLetters(older);
  if (!latest) {
    const writing = el("article", null, "letter letter-empty");
    writing.innerHTML = `<svg class="envelope" viewBox="0 0 120 80" aria-hidden="true"><rect x="4" y="6" width="112" height="70" rx="6"/><path d="M6 10l54 38 54-38"/></svg>`;
    writing.append(el("p", "펫이 편지를 쓰는 중이에요. 몇 분 걸릴 수 있어요.", "letter-plan"));
    box.append(writing);
    return;
  }
  const card = el("article", null, `letter ${latest.read ? "" : "letter-new"}`);
  if (!latest.read) card.append(el("span", null, "seal"));
  const stamp = el("span", null, "stamp");
  stamp.innerHTML = draw("기본", "기쁨", "face");
  card.append(stamp);
  card.append(el("h3", `${SLOT_TIME[latest.slot]} 편지`, "letter-title"));
  card.append(el("p", `${dayName(latest.date)} ${latest.at.slice(11, 16)}`, "letter-when"));
  card.append(el("p", latest.plan, "letter-plan"));
  // 질문은 아직 답하지 않은 가장 최근 편지에만 단추를 단다.
  if (!latest.read || lastLetterId === null) renderLetterQuestion(latest, card);
  // 펫이 넣은 일정은 묻지 않고 한 것이라, 언제든 되돌릴 수 있다.
  if (latest.undoable) {
    const row = el("div", null, "letter-actions");
    const undo = button("되돌리기", async () => {
      undo.disabled = true;
      try {
        await api("/api/plan/undo", { plan_id: latest.plan_id });
        await loadLetters();
      } catch (error) {
        undo.disabled = false;
        showError(error);
      }
    });
    undo.className = "btn";
    row.append(undo);
    card.append(row);
  }
  card.append(el("p", `추신. ${latest.noticed}`, "letter-noticed"));
  card.append(el("p", `${josa(PETS[state.pet] ? PETS[state.pet].name : "펫", "이", "가")}`, "letter-sign"));
  box.append(card);
}

function renderOldLetters(older) {
  const old = $("#old-letters");
  old.hidden = !older.length;
  old.querySelector("ol").replaceChildren(...older.map((item) =>
    el("li", `${dayName(item.date)} ${SLOT_TIME[item.slot]}: ${item.plan}`)));
}

async function loadLetters(fromTimer = false) {
  const box = await api("/api/letters");
  const latest = box.letters[0];
  const isNew = latest && latest.id !== lastLetterId && !latest.read;
  if (fromTimer && isNew && "Notification" in window && Notification.permission === "granted") {
    new Notification("펫의 편지", { body: latest.plan });
  }
  if (!latest || latest.id !== lastLetterId || !fromTimer) renderLetters(box);
  lastLetterId = latest ? latest.id : null;
  document.title = box.unread ? `(${box.unread}) 나를 비추는 가상 펫` : "나를 비추는 가상 펫";
  return box;
}

function setupLetters() {
  const notify = $("#notify");
  notify.hidden = !("Notification" in window) || Notification.permission !== "default";
  notify.addEventListener("click", async () => {
    await Notification.requestPermission();
    notify.hidden = Notification.permission !== "default";
  });
  document.querySelectorAll("[data-checkin]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        await api("/api/checkin", { slot: button.dataset.checkin });
        await loadLetters();
      } catch (error) { showError(error); }
    });
  });
  // 편지를 펼쳐 보면 읽은 것으로 한다.
  $("#letterbox").addEventListener("click", () => {
    if ($("#unread").hidden) return;
    api("/api/letters/read", {}).then((box) => {
      $("#unread").hidden = true;
      document.title = "나를 비추는 가상 펫";
      $("#letter .letter")?.classList.remove("letter-new");
    }).catch(() => {});
  });
  loadLetters().then((box) => { if (box.seeking) waitForPet(null); }).catch(showError);
  setInterval(() => loadLetters(true).catch(() => {}), 60_000);
}

async function loadPatterns() {
  const box = $("#patterns");
  try {
    const [{ patterns }, , book, journal] = await Promise.all([
      api("/api/patterns"), loadRecords(), api("/api/notebook"), api("/api/journal")]);
    renderJournal(journal);
    renderNotebook(book);
    renderRecordsTable(state.records);
    $("#db-icon").innerHTML = draw("기본", "기쁨", "face");
    box.replaceChildren();
    if (!patterns.length) {
      box.append(el("h2", "반복한 모습"), el("p", "아직 알게 된 반복이 없어요. 같은 상황에서 같은 행동을 서로 다른 날 3번 적으면 여기에 보여요.", "sub"));
      return;
    }
    box.append(el("h2", "반복한 모습"));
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
  $("#flow-write").addEventListener("click", () => showTab("write"));
  $("#replay").addEventListener("click", playScenes);
  $("#wrong").addEventListener("click", deleteDiary);
  $("#to-reaction").addEventListener("click", () => {
    state.view = null;
    renderRoomView();
  });

  setupLetters();
  refreshRail();
  document.querySelectorAll(".view-tab").forEach((tab) => tab.addEventListener("click", () => showDbView(tab.dataset.view)));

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
