"use strict";

/* ---------- SVG 펫: 8자세 × 7표정 ---------- */

const FACES = {
  "기본": `
    <circle class="ink" cx="-16" cy="-4" r="4.5"/><circle class="ink" cx="16" cy="-4" r="4.5"/>
    <path class="line" d="M-7,15 Q0,20 7,15"/>`,
  "기쁨": `
    <path class="line" d="M-23,-2 Q-16,-13 -9,-2"/><path class="line" d="M9,-2 Q16,-13 23,-2"/>
    <path class="mouth-open" d="M-13,10 Q0,34 13,10 Z"/>
    <ellipse class="blush" cx="-28" cy="10" rx="7" ry="4"/><ellipse class="blush" cx="28" cy="10" rx="7" ry="4"/>`,
  "편안": `
    <path class="line" d="M-23,-6 Q-16,3 -9,-6"/><path class="line" d="M9,-6 Q16,3 23,-6"/>
    <path class="line" d="M-12,13 Q0,23 12,13"/>`,
  "불안": `
    <circle class="eye-white" cx="-16" cy="-5" r="9"/><circle class="eye-white" cx="16" cy="-5" r="9"/>
    <circle class="ink" cx="-16" cy="-5" r="2.5"/><circle class="ink" cx="16" cy="-5" r="2.5"/>
    <path class="line" d="M-14,18 q4,-7 9,0 t9,0 t9,0"/>
    <path class="water" d="M33,-28 q9,13 0,16 q-9,-3 0,-16 Z"/>`,
  "우울": `
    <path class="line" d="M-25,-9 L-10,-17"/><path class="line" d="M25,-9 L10,-17"/>
    <circle class="ink" cx="-16" cy="-1" r="4"/><circle class="ink" cx="16" cy="-1" r="4"/>
    <path class="line" d="M-11,22 Q0,11 11,22"/>
    <path class="water" d="M-18,5 q7,11 0,14 q-7,-3 0,-14 Z"/>`,
  "짜증": `
    <path class="line" d="M-26,-18 L-8,-9"/><path class="line" d="M26,-18 L8,-9"/>
    <circle class="ink" cx="-15" cy="-1" r="4"/><circle class="ink" cx="15" cy="-1" r="4"/>
    <path class="line" d="M-12,19 L-6,13 L0,19 L6,13 L12,19"/>
    <path class="anger" d="M26,-40 q6,6 0,12 M40,-40 q-6,6 0,12"/>`,
  "피곤": `
    <path class="ink" d="M-23,-5 a7,7 0 0 0 14,0 Z"/><path class="ink" d="M9,-5 a7,7 0 0 0 14,0 Z"/>
    <path class="line" d="M-25,-5 L-7,-5"/><path class="line" d="M7,-5 L25,-5"/>
    <path class="line" d="M-22,7 Q-16,11 -10,7"/><path class="line" d="M10,7 Q16,11 22,7"/>
    <ellipse class="mouth-open" cx="0" cy="20" rx="5" ry="7"/>`,
};

const head = (face, x, y, tilt = 0) => `
  <g transform="translate(${x},${y}) rotate(${tilt})">
    <path class="skin" d="M-38,-20 L-35,-55 L-10,-40 Z"/>
    <path class="skin" d="M38,-20 L35,-55 L10,-40 Z"/>
    <circle class="skin" r="44"/>
    ${face}
  </g>`;

const body = () => `<ellipse class="skin" cx="100" cy="146" rx="38" ry="32"/>`;
const foot = (x, y) => `<ellipse class="skin" cx="${x}" cy="${y}" rx="14" ry="8"/>`;
const feet = () => foot(80, 177) + foot(120, 177);
const limb = (d) => `<path class="limb-edge" d="${d}"/><path class="limb" d="${d}"/>`;
const shadow = () => `<ellipse class="shadow" cx="100" cy="184" rx="70" ry="8"/>`;
const bag = (x, kind) => `
  <path class="line" d="M${x + 7},150 q8,-18 16,0"/>
  <path class="${kind}" d="M${x},150 h30 l4,32 h-38 Z"/>`;

const POSE_PARTS = {
  "기본": (face) => `
    ${shadow()}${feet()}${body()}
    ${limb("M70,134 L60,158")}${limb("M130,134 L140,158")}
    ${head(face, 100, 84)}`,
  "폰 보기": (face) => `
    ${shadow()}${feet()}${body()}
    ${head(face, 100, 82, 7)}
    <rect class="device" x="85" y="128" width="30" height="44" rx="5"/>
    <rect class="screen" x="89" y="133" width="22" height="32" rx="2"/>
    ${limb("M68,136 L84,156")}${limb("M132,136 L116,156")}`,
  "눕기·자기": (face) => `
    <rect class="mat" x="12" y="166" width="178" height="16" rx="8"/>
    <ellipse class="paper" cx="58" cy="158" rx="42" ry="12"/>
    <ellipse class="skin" cx="128" cy="147" rx="52" ry="22"/>
    <path class="cloth" d="M96,134 Q140,112 182,148 L184,168 L96,168 Z"/>
    ${head(face, 64, 116, -14)}
    <text class="zzz" x="122" y="88">Z</text><text class="zzz" x="142" y="70">z</text>
    <text class="zzz" x="158" y="55">z</text>`,
  "먹기": (face) => `
    ${shadow()}${feet()}${body()}
    ${head(face, 100, 80)}
    <circle class="food" cx="86" cy="150" r="10"/><circle class="food" cx="101" cy="147" r="12"/>
    <circle class="food" cx="116" cy="151" r="9"/>
    <path class="bowl" d="M70,152 h60 q-4,26 -30,26 q-26,0 -30,-26 Z"/>
    ${limb("M138,140 L146,118")}
    <path class="line" d="M146,118 L130,104"/><ellipse class="food" cx="127" cy="102" rx="7" ry="5"/>`,
  "공부": (face) => `
    ${shadow()}${body()}
    ${head(face, 100, 78)}
    <rect class="wood" x="24" y="154" width="152" height="11" rx="3"/>
    <rect class="wood" x="34" y="165" width="9" height="20"/><rect class="wood" x="157" y="165" width="9" height="20"/>
    <path class="paper" d="M62,154 L66,134 Q84,128 100,138 Q116,128 134,134 L138,154 Z"/>
    <path class="line" d="M100,138 L100,154 M73,141 h18 M72,147 h19 M109,141 h18 M109,147 h19"/>
    ${limb("M66,132 L52,150")}${limb("M134,132 L148,150")}
    <path class="line" d="M148,150 L164,122"/>`,
  "산책·운동": (face) => `
    ${shadow()}
    ${limb("M88,162 L62,180")}${limb("M112,162 L136,178")}
    ${body()}
    ${limb("M70,134 L46,120")}${limb("M130,138 L154,156")}
    ${head(face, 106, 82, 5)}
    <g transform="translate(106,82) rotate(5)"><path class="band" d="M-36,-26 Q0,-48 36,-26 L33,-18 Q0,-38 -33,-18 Z"/></g>
    <path class="line" d="M10,100 h28 M6,128 h24 M14,156 h30"/>`,
  "사람 만나기": (face) => `
    ${shadow()}
    <g transform="translate(-30,0)">
      ${feet()}${body()}
      ${limb("M70,134 L60,158")}${head(face, 100, 84)}${limb("M132,136 L162,108")}
    </g>
    <g class="friend" transform="translate(158,141) scale(0.55)">
      <ellipse class="skin" cx="0" cy="48" rx="34" ry="30"/>
      ${head(FACES["기쁨"], 0, -2, -8)}
    </g>
    <path class="band" d="M158,70 c-8,-12 -24,0 0,18 c24,-18 8,-30 0,-18 Z"/>`,
  "쇼핑": (face) => `
    ${shadow()}${feet()}${body()}
    ${head(face, 100, 82)}
    ${limb("M70,134 L44,148")}${limb("M130,134 L156,148")}
    ${bag(22, "bag-a")}${bag(148, "bag-b")}`,
};

function petSvg(pose, expression) {
  const face = FACES[expression] || FACES["기본"];
  const draw = POSE_PARTS[pose] || POSE_PARTS["기본"];
  return `<svg viewBox="0 0 200 200" role="img">${draw(face)}</svg>`;
}

/* ---------- 공통 ---------- */

const $ = (selector) => document.querySelector(selector);
const state = { options: null, aiEnabled: false, saves: 0, telling: false };
const OFF_MESSAGE = "AI 설정이 없어 일기를 저장할 수 없어요. .env에 OPENROUTER_API_KEY와 OPENROUTER_MODEL(무료 :free 모델만)을 적고 서버를 다시 켜 주세요.";

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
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

function diaryCard(item, extra) {
  const card = el("div", null, "card");
  card.append(el("div", extra ? `${item.date} · ${extra}` : item.date, "date"));
  card.append(el("p", item.diary, "diary"));
  return card;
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
  const button = $("#tell");
  let label = "펫에게 들려주기";
  state.telling = true;
  updateTellButton();
  button.textContent = "펫이 읽는 중…";
  $("#diary").readOnly = true;
  setTellStatus("");
  try {
    const result = await api("/api/diaries", { diary: $("#diary").value, date: $("#date").value });
    if (result.saved) {
      state.saves += 1;
      $("#diary").value = "";
      $("#date").value = localToday();
      showTab("room");
      renderRoom(result);
      renderUnderstood(result.record);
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
    button.textContent = label;
    updateTellButton();
  }
}

/* ---------- 펫이 알아들은 내용 ---------- */

function renderUnderstood(record) {
  const box = $("#understood");
  box.replaceChildren();
  box.hidden = !record;
  if (!record) return;

  const parts = [
    record.situation,
    record.emotion || "감정은 아직 모름",
    record.action || "한 일은 없음",
    record.time_slot,
  ];
  box.append(el("div", `이렇게 알아들었어: ${parts.join(" · ")}`));
  if (record.reason) box.append(el("div", `이유: ${record.reason}`));
  if (record.planned) {
    box.append(el("div", `앞으로 있을 일로 적어 뒀어 (날짜 ${record.date}).`));
    if (record.date <= localToday()) {
      box.append(el("div", "날짜가 다르면 [틀렸어]를 누르고 날짜 칸을 바꿔 다시 들려줘.", "date"));
    }
  }
  const wrong = el("button", "틀렸어");
  wrong.type = "button";
  wrong.addEventListener("click", () => deleteRecord(record));
  box.append(wrong);
}

async function deleteRecord(record) {
  if (!window.confirm("이 기록을 지울까요? 쓴 글은 고칠 수 있게 돌려놓을게요.")) return;
  showError(null);
  try {
    await api("/api/records/delete", { record_id: record.id });
    resetRoom();
    $("#diary").value = record.diary;
    $("#date").value = record.date;
    updateTellButton();
    showTab("write");
    setTellStatus("지웠어. 조금 다르게 다시 들려줄래?");
  } catch (error) {
    showError(error);
  }
}

/* ---------- 펫 방 ---------- */

function resetRoom() {
  $("#choice").textContent = "";
  $("#bubble").textContent = "…";
  $("#pet").innerHTML = petSvg("기본", "기본");
  $("#question").replaceChildren();
  $("#evidence").replaceChildren();
  renderUnderstood(null);
}

function renderRoom(result) {
  const reaction = result.reaction;
  renderUnderstood(null);
  $("#choice").textContent = `펫의 선택: ${reaction.choice}`;
  $("#bubble").textContent = reaction.speech;
  $("#pet").innerHTML = petSvg(reaction.pose, reaction.expression);
  renderQuestion(reaction.question);

  const evidence = $("#evidence");
  evidence.replaceChildren();
  if (result.evidence.length) {
    evidence.append(el("h2", "근거가 된 일기"));
    result.evidence.forEach((item) => evidence.append(diaryCard(item)));
  }
}

function renderQuestion(question) {
  const box = $("#question");
  box.replaceChildren();
  if (!question) return;

  const send = async (path, body, thanks) => {
    showError(null);
    const controls = box.querySelectorAll("button, input");
    controls.forEach((c) => { c.disabled = true; });
    try {
      await api(path, body);
      box.replaceChildren();
      $("#bubble").textContent = thanks;
    } catch (error) {
      controls.forEach((c) => { c.disabled = false; });
      showError(error);
    }
  };
  const button = (label, onClick) => {
    const node = el("button", label);
    node.type = "button";
    node.addEventListener("click", onClick);
    return node;
  };

  if (question.kind === "prediction") {
    for (const answer of ["맞아", "아니야"]) {
      box.append(button(answer, () => send("/api/answers/prediction", {
        situation: question.situation,
        action: question.action,
        planned_record_id: question.planned_record_id,
        answer,
      }, "알려 줘서 고마워.")));
    }
    return;
  }

  // 되묻기: 글로 답하면 펫(AI)이 알아듣는다.
  const input = document.createElement("input");
  input.type = "text";
  input.placeholder = question.kind === "emotion" ? "어떤 기분이었는지 말해 줘" : "이유를 짧게 말해 줘";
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
        box.replaceChildren();
        $("#bubble").textContent = "말해 줘서 고마워.";
        if (!$("#understood").hidden) renderUnderstood(result.record);
        return;
      }
      $("#bubble").textContent = result.reason === "unclear"
        ? "음, 잘 모르겠어. 다른 말로 말해 줄래?"
        : "지금은 못 알아들었어. 다시 말해 줄래?";
    } catch (error) {
      showError(error);
    }
    input.disabled = false;
    reply.disabled = false;
  };
  const reply = button("답하기", submit);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) submit();
  });
  box.append(input, reply);
  if (question.kind === "emotion" && state.aiEnabled) {
    box.append(el("div", "기분을 알아들으려고 답한 글을 AI에게 보내요.", "hint"));
  }
}

function renderPreview() {
  const preview = $("#preview");
  const section = (title, items) => {
    const grid = el("div", null, "preview-grid");
    items.forEach(([label, pose, expression]) => {
      const figure = document.createElement("figure");
      figure.innerHTML = petSvg(pose, expression);
      figure.classList.add("pet-stage");
      figure.append(el("figcaption", label));
      grid.append(figure);
    });
    preview.append(el("h2", title), grid);
  };
  section("자세 8가지", state.options.poses.map((pose) => [pose, pose, "기본"]));
  section("표정 7가지", state.options.expressions.map((face) => [face, "기본", face]));
  preview.hidden = false;
}

/* ---------- 펫이 아는 나 ---------- */

async function loadPatterns() {
  const box = $("#patterns");
  try {
    const { patterns } = await api("/api/patterns");
    box.replaceChildren();
    if (!patterns.length) {
      box.append(el("p", "아직 알게 된 반복이 없어요. 같은 상황에서 같은 행동을 서로 다른 날 3번 적으면 여기에 보여요.", "hint"));
      return;
    }
    patterns.forEach((pattern) => {
      box.append(el("h2", `${pattern.situation} → ${pattern.action} (서로 다른 ${pattern.days}일)`));
      pattern.evidence.forEach((item) => box.append(diaryCard(item, item.emotion)));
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
  $("#pet").innerHTML = petSvg("기본", "기본");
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
    const opened = await api("/api/open", {});
    if (state.saves === savesBefore) renderRoom(opened);
  } catch (error) {
    showError(error);
  }
}

start();
