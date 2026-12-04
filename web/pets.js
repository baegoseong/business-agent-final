"use strict";

/* 펫 그림: 4마리 × 9자세 × 7표정과 그림일기의 겨울 배경. 자세와 표정은 같고 귀, 꼬리, 털색만 다르다. */

const PETS = {
  dog: { name: "강아지", fur: "#ffd79a", inner: "#c9854f", muzzle: "#fff3df" },
  cat: { name: "고양이", fur: "#ffbe6b", inner: "#ff8fa8", muzzle: "#fff3df" },
  rabbit: { name: "토끼", fur: "#ffffff", inner: "#ffb3c7", muzzle: "#ffffff" },
  bear: { name: "곰", fur: "#ce9c74", inner: "#f3cda8", muzzle: "#f8e4cc" },
};

const eye = (x, y = -5) => `
  <circle class="ink" cx="${x}" cy="${y}" r="5.5"/><circle class="glint" cx="${x + 2}" cy="${y - 2}" r="1.8"/>`;
const BLUSH = `<ellipse class="blush" cx="-29" cy="10" rx="7" ry="4"/><ellipse class="blush" cx="29" cy="10" rx="7" ry="4"/>`;

const FACES = {
  "기본": `${BLUSH}${eye(-16)}${eye(16)}
    <path class="line" d="M-7,16 Q0,22 7,16"/>`,
  "기쁨": `${BLUSH}
    <path class="line" d="M-23,-2 Q-16,-13 -9,-2"/><path class="line" d="M9,-2 Q16,-13 23,-2"/>
    <path class="mouth-open" d="M-12,13 Q0,34 12,13 Z"/>`,
  "편안": `${BLUSH}
    <path class="line" d="M-23,-6 Q-16,3 -9,-6"/><path class="line" d="M9,-6 Q16,3 23,-6"/>
    <path class="line" d="M-10,15 Q0,24 10,15"/>`,
  "불안": `
    <circle class="eye-white" cx="-16" cy="-5" r="9"/><circle class="eye-white" cx="16" cy="-5" r="9"/>
    <circle class="ink" cx="-16" cy="-5" r="2.5"/><circle class="ink" cx="16" cy="-5" r="2.5"/>
    <path class="line" d="M-14,19 q4,-7 9,0 t9,0 t9,0"/>
    <path class="water" d="M33,-28 q9,13 0,16 q-9,-3 0,-16 Z"/>`,
  "우울": `
    <path class="line" d="M-25,-12 L-11,-19"/><path class="line" d="M25,-12 L11,-19"/>
    ${eye(-16, -2)}${eye(16, -2)}
    <path class="line" d="M-10,23 Q0,13 10,23"/>
    <path class="water" d="M-19,5 q7,11 0,14 q-7,-3 0,-14 Z"/>`,
  "짜증": `
    <path class="line" d="M-26,-19 L-8,-11"/><path class="line" d="M26,-19 L8,-11"/>
    ${eye(-15, -2)}${eye(15, -2)}
    <path class="line" d="M-12,21 L-6,15 L0,21 L6,15 L12,21"/>
    <path class="anger" d="M26,-40 q6,6 0,12 M40,-40 q-6,6 0,12"/>`,
  "피곤": `
    <path class="ink" d="M-23,-5 a7,7 0 0 0 14,0 Z"/><path class="ink" d="M9,-5 a7,7 0 0 0 14,0 Z"/>
    <path class="line" d="M-25,-5 L-7,-5"/><path class="line" d="M7,-5 L25,-5"/>
    <path class="line" d="M-22,5 Q-16,9 -10,5"/><path class="line" d="M10,5 Q16,9 22,5"/>
    <ellipse class="mouth-open" cx="0" cy="21" rx="4.5" ry="6"/>`,
};

const both = (draw) => draw(-1) + draw(1);

// back은 머리 뒤에, front는 머리 앞에 그린다.
const EARS = {
  dog: {
    front: both((d) => `<ellipse class="inner" cx="${d * 42}" cy="-6" rx="14" ry="29" transform="rotate(${-d * 22} ${d * 42} -6)"/>`),
  },
  cat: {
    back: both((d) => `<path class="skin" d="M${d * 40},-14 L${d * 37},-57 L${d * 8},-40 Z"/>
      <path class="inner-flat" d="M${d * 34},-30 L${d * 34},-47 L${d * 19},-40 Z"/>`),
    front: both((d) => `<path class="line thin" d="M${d * 40},8 L${d * 57},5 M${d * 39},16 L${d * 55},19"/>`),
  },
  rabbit: {
    back: both((d) => `<g transform="rotate(${d * 11} ${d * 18} -62)">
      <ellipse class="skin" cx="${d * 18}" cy="-62" rx="13" ry="32"/>
      <ellipse class="inner-flat" cx="${d * 18}" cy="-62" rx="5" ry="22"/></g>`),
  },
  bear: {
    back: both((d) => `<circle class="skin" cx="${d * 33}" cy="-33" r="15"/>
      <circle class="inner-flat" cx="${d * 33}" cy="-33" r="7"/>`),
  },
};

const limb = (d) => `<path class="limb-edge" d="${d}"/><path class="limb" d="${d}"/>`;

const TAILS = {
  dog: limb("M132,152 Q162,146 160,126"),
  cat: limb("M130,164 Q176,168 168,124"),
  rabbit: `<circle class="skin" cx="137" cy="163" r="12"/>`,
  bear: `<circle class="skin" cx="136" cy="164" r="9"/>`,
};

const petStyle = (kind) => `--fur:${PETS[kind].fur};--inner:${PETS[kind].inner};--muzzle:${PETS[kind].muzzle}`;

// 겨울이라 목도리를 두른다.
const SCARF = `<path class="scarf" d="M-31,33 Q0,50 31,33 L33,45 Q0,64 -33,45 Z"/>
  <path class="scarf" d="M13,51 l6,22 l13,-3 l-7,-23 Z"/>`;

const head = (kind, face, x, y, tilt = 0, scarf = true) => `
  <g transform="translate(${x},${y}) rotate(${tilt})">
    ${EARS[kind].back || ""}
    <circle class="skin" r="44"/>
    <ellipse class="muzzle" cx="0" cy="14" rx="20" ry="15"/>
    ${EARS[kind].front || ""}
    <ellipse class="ink" cx="0" cy="6" rx="4.5" ry="3.2"/>
    ${face}
    ${scarf ? SCARF : ""}
  </g>`;

const body = (kind) => `${TAILS[kind]}<ellipse class="skin" cx="100" cy="146" rx="38" ry="32"/>`;
const foot = (x, y) => `<ellipse class="skin" cx="${x}" cy="${y}" rx="14" ry="8"/>`;
const feet = () => foot(80, 177) + foot(120, 177);
const shadow = () => `<ellipse class="shadow" cx="100" cy="184" rx="70" ry="8"/>`;
const bag = (x, kind) => `
  <path class="line" d="M${x + 7},150 q8,-18 16,0"/>
  <path class="${kind}" d="M${x},150 h30 l4,32 h-38 Z"/>`;

const POSE_PARTS = {
  "기본": (kind, face) => `
    ${shadow()}${feet()}${body(kind)}
    ${limb("M70,134 L60,158")}${limb("M130,134 L140,158")}
    ${head(kind, face, 100, 84)}`,
  "폰 보기": (kind, face) => `
    ${shadow()}${feet()}${body(kind)}
    ${head(kind, face, 100, 82, 7)}
    <rect class="device" x="85" y="128" width="30" height="44" rx="5"/>
    <rect class="screen" x="89" y="133" width="22" height="32" rx="2"/>
    ${limb("M68,136 L84,156")}${limb("M132,136 L116,156")}`,
  "눕기·자기": (kind, face) => `
    <rect class="mat" x="12" y="166" width="178" height="16" rx="8"/>
    <ellipse class="paper" cx="58" cy="158" rx="42" ry="12"/>
    <ellipse class="skin" cx="128" cy="147" rx="52" ry="22"/>
    <path class="cloth" d="M96,134 Q140,112 182,148 L184,168 L96,168 Z"/>
    ${head(kind, face, 64, 116, -14, false)}
    <text class="zzz" x="126" y="88">Z</text><text class="zzz" x="146" y="70">z</text>
    <text class="zzz" x="162" y="55">z</text>`,
  "먹기": (kind, face) => `
    ${shadow()}${feet()}${body(kind)}
    ${head(kind, face, 100, 80)}
    <circle class="food" cx="86" cy="150" r="10"/><circle class="food" cx="101" cy="147" r="12"/>
    <circle class="food" cx="116" cy="151" r="9"/>
    <path class="bowl" d="M70,152 h60 q-4,26 -30,26 q-26,0 -30,-26 Z"/>
    ${limb("M138,140 L148,118")}
    <path class="line" d="M148,118 L134,106"/><ellipse class="food" cx="131" cy="104" rx="7" ry="5"/>`,
  "공부": (kind, face) => `
    ${shadow()}${body(kind)}
    ${head(kind, face, 100, 78)}
    <rect class="wood" x="24" y="154" width="152" height="11" rx="3"/>
    <rect class="wood" x="34" y="165" width="9" height="20"/><rect class="wood" x="157" y="165" width="9" height="20"/>
    <path class="paper" d="M62,154 L66,134 Q84,128 100,138 Q116,128 134,134 L138,154 Z"/>
    <path class="line" d="M100,138 L100,154 M73,141 h18 M72,147 h19 M109,141 h18 M109,147 h19"/>
    ${limb("M66,132 L52,150")}${limb("M134,132 L148,150")}
    <path class="line" d="M148,150 L164,122"/>`,
  "산책·운동": (kind, face) => `
    ${shadow()}
    ${limb("M88,162 L62,180")}${limb("M112,162 L136,178")}
    ${body(kind)}
    ${limb("M70,134 L46,120")}${limb("M130,138 L154,156")}
    ${head(kind, face, 106, 82, 5)}
    <g transform="translate(106,82) rotate(5)"><path class="band" d="M-36,-26 Q0,-48 36,-26 L33,-18 Q0,-38 -33,-18 Z"/></g>
    <path class="line" d="M10,100 h28 M6,128 h24 M14,156 h30"/>`,
  "사람 만나기": (kind, face) => {
    const friend = kind === "dog" ? "cat" : "dog";
    return `
    ${shadow()}
    <g transform="translate(-30,0)">
      ${feet()}${body(kind)}
      ${limb("M70,134 L60,158")}${head(kind, face, 100, 84)}${limb("M132,136 L162,108")}
    </g>
    <g style="${petStyle(friend)}" transform="translate(158,141) scale(0.55)">
      <ellipse class="skin" cx="0" cy="48" rx="34" ry="30"/>
      ${head(friend, FACES["기쁨"], 0, -2, -8)}
    </g>
    <path class="bag-a" d="M166,52 c-8,-12 -24,0 0,18 c24,-18 8,-30 0,-18 Z"/>`;
  },
  "쇼핑": (kind, face) => `
    ${shadow()}${feet()}${body(kind)}
    ${head(kind, face, 100, 82)}
    ${limb("M70,134 L44,148")}${limb("M130,134 L156,148")}
    ${bag(22, "bag-a")}${bag(148, "bag-b")}`,
  "청소·정리": (kind, face) => `
    ${shadow()}${feet()}${body(kind)}
    ${head(kind, face, 92, 82, -5)}
    <path class="stick" d="M112,108 L160,164"/>
    <path class="broom" d="M153,160 L169,150 L188,180 L156,187 Z"/>
    <path class="line" d="M163,170 L166,182 M171,166 L178,179"/>
    ${limb("M70,136 L118,116")}${limb("M128,140 L137,137")}
    <circle class="dust" cx="146" cy="180" r="4"/><circle class="dust" cx="136" cy="173" r="3"/>
    <circle class="dust" cx="130" cy="183" r="2.5"/>`,
};

/* 겨울 배경. 하늘(벽) 색은 그 장면의 감정이다. */
const SKY = {
  "기쁨": "#ffe9a0", "편안": "#c6eeda", "불안": "#e2d4ff", "우울": "#c3dafa",
  "짜증": "#ffcabf", "피곤": "#dfe2ee", "기본": "#d5eaf8",
};
const INDOOR = ["폰 보기", "눕기·자기", "먹기", "공부", "청소·정리"];

const flakes = (points) => points.map(([x, y], i) => (
  `<circle class="flake" cx="${x}" cy="${y}" r="${2.5 + (i % 2)}" style="animation-delay:-${((i * 7) % 32) / 10}s"/>`
)).join("");
const pine = (x, y, size) => (
  `<path class="pine" transform="translate(${x},${y}) scale(${size})" d="M0,-60 L20,-30 H8 L28,0 H-28 L-8,-30 H-20 Z"/>`
);

const BACKDROPS = {
  indoor: (sky) => `
    <rect x="-100" y="-22" width="400" height="224" fill="${sky}"/>
    <rect class="pane" x="-90" y="8" width="76" height="88" rx="8"/>
    ${pine(-66, 90, 0.7)}
    <path class="snow-flat" d="M-88,86 Q-52,74 -16,88 V94 H-88 Z"/>
    ${flakes([[-76, 22], [-58, 42], [-30, 20], [-24, 58], [-72, 60]])}
    <path class="line" d="M-52,8 v88 M-90,52 h76"/>
    <rect class="floor" x="-100" y="176" width="400" height="26"/>
    <path class="line" d="M-100,176 h400"/>`,
  outdoor: (sky) => `
    <rect x="-100" y="-22" width="400" height="224" fill="${sky}"/>
    ${pine(-58, 166, 1.2)}${pine(262, 158, 1.5)}${pine(236, 172, 0.8)}
    <path class="snow-flat" d="M-100,172 Q0,148 100,178 T300,166 V202 H-100 Z"/>
    ${flakes([[-72, 12], [-24, 52], [18, 2], [54, 30], [168, 8], [206, 62], [244, 22], [282, 72], [-86, 82], [132, -6]])}`,
};

// view: 없으면 펫만, "page"는 그림일기 그림, "card"는 작은 칸, "face"는 얼굴 단추.
function petSvg(pose, expression, kind, view) {
  const pet = PETS[kind] ? kind : "dog";
  const faceName = FACES[expression] ? expression : "기본";
  const poseName = POSE_PARTS[pose] ? pose : "기본";
  const boxes = {
    page: "-100 -22 400 224",
    card: "-8 -22 216 224",
    face: pet === "rabbit" ? "34 -14 132 144" : "42 24 116 116",
  };
  const backdrop = view === "page" || view === "card"
    ? BACKDROPS[INDOOR.includes(poseName) ? "indoor" : "outdoor"](SKY[faceName])
    : "";
  return `<svg viewBox="${boxes[view] || "0 -20 200 214"}" role="img" style="${petStyle(pet)}"
    aria-label="${PETS[pet].name}, ${poseName} 자세, ${faceName} 표정">${backdrop}${POSE_PARTS[poseName](pet, FACES[faceName])}</svg>`;
}
