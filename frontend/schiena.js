"use strict";

// --- Which page this is: one script serves every exercise page ----------
// The page names its program on <body data-program>. Back keeps the storage
// keys it had before the wrist page existed, so nothing saved on a phone is lost.
const PROGRAMS = {
  back: {
    title: "Esercizi schiena",
    path: "/schiena.html",
    storage: "esercizi-schiena",
    routineCache: "schiena-routine",
    lede:
      "Il giro breve tocca tutte e 4 le categorie in poche mosse — fallo a ogni pausa. " +
      "Strengthen e Activate non avanzano da soli: dici tu «più difficile». " +
      "Ogni giorno si riparte dal primo esercizio di ogni categoria.",
    warning: null,
    other: { label: "Esercizi polso →", href: "/polso.html" },
  },
  wrist: {
    title: "Esercizi polso",
    path: "/polso.html",
    storage: "esercizi-polso",
    routineCache: "polso-routine",
    lede:
      "Un esercizio per categoria a ogni giro. Strengthen e Activate avanzano " +
      "solo quando dici tu «più difficile». Se un esercizio dà dolore forte, " +
      "gonfiore o ti blocca, fermati e chiedi a chi ti segue.",
    warning:
      "Non fare questi esercizi se negli ultimi 6 mesi hai avuto un'operazione " +
      "a polso, braccio o mano: chiedi prima a chi ti segue.",
    other: { label: "Esercizi schiena →", href: "/schiena.html" },
  },
};
const PROGRAM = document.body.dataset.program === "wrist" ? "wrist" : "back";
const PAGE = PROGRAMS[PROGRAM];

// --- Routine: fetched from the server (single source), cached offline -----
let CATEGORIES = [];
let FLAT = [];

function buildFlat() {
  FLAT = CATEGORIES.flatMap((cat) =>
    cat.exercises.map((ex) => ({
      id: ex.id,
      name: ex.name,
      pose: ex.pose,
      image_url: ex.image_url,
      reps: ex.reps,
      tip: ex.tip,
      category: cat.name,
      color: cat.color,
      tint: cat.tint,
      note: cat.note,
    })),
  );
}

const ROUTINE_CACHE_KEY = PAGE.routineCache;

// Fetch the catalogue once; fall back to the last cached copy offline.
async function loadRoutine() {
  try {
    const res = await fetch("/api/exercise-log/routine?program=" + PROGRAM);
    if (!res.ok) throw new Error("routine " + res.status);
    CATEGORIES = await res.json();
    try {
      localStorage.setItem(ROUTINE_CACHE_KEY, JSON.stringify(CATEGORIES));
    } catch (e) {
      // storage blocked; the in-memory copy still serves this session.
    }
  } catch (e) {
    try {
      const cached = localStorage.getItem(ROUTINE_CACHE_KEY);
      CATEGORIES = cached ? JSON.parse(cached) : [];
    } catch (e2) {
      CATEGORIES = [];
    }
  }
  buildFlat();
}

// --- Sections by body position ------------------------------------
// Names, not copies: a section is a filtered view of the catalogue above, in
// catalogue order (so Strengthen stays easy → hard). Exercises done on all
// fours, seated or in a plank fit neither section.
const BACK_POSITIONS = [
  {
    id: "standing",
    label: "In piedi",
    names: [
      "Hip Extension",
      "Forward Bend",
      "Marching",
      "Hip Up and Out",
      "Shoulder Blade Squeeze",
      "Standing Bow and Arrow",
      "Split Stance Hip Hinge",
      "Forward Bend Hip Hinge",
      "Squat",
      "Jefferson Curl",
      "Exercise Top End",
      "Lunge and Twist",
    ],
  },
  {
    id: "lying",
    label: "Sdraiata",
    names: [
      "Pelvic Lift",
      "Knee Rolling",
      "Hip Flex",
      "Knees to Chest",
      "Front Lying Back Lift",
      "Leg Cross Overs",
      "Static Glutes",
      "Bilateral Bridge",
      "Offset Bridge",
      "Superman",
      "Deadbug",
    ],
  },
];

// The wrist routine has no lying-down or standing split.
const POSITIONS = PROGRAM === "back" ? BACK_POSITIONS : [];

for (const position of POSITIONS) {
  for (const name of position.names) {
    if (!FLAT.some((ex) => ex.name === name)) {
      console.warn("unknown exercise in " + position.id + ": " + name);
    }
  }
}

const MODE_LABELS = {
  breve: "Giro breve",
  random: "Giro a sorpresa",
  completo: "Sessione completa",
};
for (const position of POSITIONS) MODE_LABELS[position.id] = position.label;

// --- Persistence: today's position per category ----------------------
// Every day starts again from the first (easiest) exercise of every
// category, so the saved position is stamped with its day and ignored once
// that day is over.
const ROTATION_KEY = PAGE.storage + "-rotation";
const DEFAULT_ROTATION = { Mobilize: 0, Move: 0, Strengthen: 0, Activate: 0 };

// Local calendar day (YYYY-MM-DD) — the day the user lives, not UTC.
function dayKey(date) {
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  const dd = String(date.getDate()).padStart(2, "0");
  return date.getFullYear() + "-" + mm + "-" + dd;
}

function loadRotation(day) {
  try {
    const raw = localStorage.getItem(ROTATION_KEY);
    if (!raw) return Object.assign({}, DEFAULT_ROTATION);
    const parsed = JSON.parse(raw);
    // Stale day, or the pre-daily shape without a date: start from the top.
    if (!parsed || parsed.date !== day) return Object.assign({}, DEFAULT_ROTATION);
    return Object.assign({}, DEFAULT_ROTATION, parsed.rotation);
  } catch (err) {
    return Object.assign({}, DEFAULT_ROTATION);
  }
}

function saveRotation(day, next) {
  try {
    localStorage.setItem(
      ROTATION_KEY,
      JSON.stringify({ date: day, rotation: next }),
    );
  } catch (err) {
    // private mode / storage disabled — the session still works in memory
  }
}

// --- Completion log: queued in the browser, flushed to the API -------
// Each "Fatto" is queued first and then sent, so a flaky connection never
// loses a tap. client_id makes a retried send idempotent on the server,
// while two real repeats of the same exercise stay two entries.
const LOG_URL = "/api/exercise-log";
const PENDING_KEY = PAGE.storage + "-pending";

function loadPending() {
  try {
    const raw = localStorage.getItem(PENDING_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch (err) {
    return [];
  }
}

function savePending() {
  try {
    localStorage.setItem(PENDING_KEY, JSON.stringify(pending));
  } catch (err) {
    // storage disabled — the queue still lives in memory for this page
  }
}

function newClientId() {
  if (window.crypto && typeof window.crypto.randomUUID === "function") {
    return window.crypto.randomUUID();
  }
  return Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 12);
}

// --- State ----------------------------------------------------------
let mode = null; // null | "breve" | "random" | "completo" | a position id | "stats"
let today = dayKey(new Date());
let rotation = loadRotation(today);
let index = 0;
let done = new Set();
let pending = loadPending(); // taps not yet confirmed by the server
let todayLog = []; // server-confirmed completions for `today`
let flushing = false;
// Server-confirmed completions per week, keyed by that week's Monday. Visited
// weeks render instantly and are refreshed in the background.
const weekCache = new Map();
let weekOffset = 0; // weeks back from the current one (0 = this week)
let weekError = false; // the viewed week could not be loaded
// The surprise round's picks, drawn once when it starts so the list stays put
// while you work through it: category name -> exercise index.
let surprise = {};

// Strengthen and Activate move only when you say «più difficile»: a surprise
// round must not jump you to a harder exercise than the level you chose.
const MANUAL_CATEGORIES = ["Strengthen", "Activate"];

function drawSurprise() {
  const picks = {};
  for (const cat of CATEGORIES) {
    picks[cat.name] = MANUAL_CATEGORIES.includes(cat.name)
      ? rotation[cat.name]
      : Math.floor(Math.random() * cat.exercises.length);
  }
  return picks;
}

function currentList() {
  if (mode === "breve" || mode === "random") {
    const picks = mode === "random" ? surprise : rotation;
    return CATEGORIES.map((cat) => {
      const i = picks[cat.name] % cat.exercises.length;
      const ex = cat.exercises[i];
      return {
        id: ex.id,
        name: ex.name,
        pose: ex.pose,
        image_url: ex.image_url,
        reps: ex.reps,
        tip: ex.tip,
        category: cat.name,
        color: cat.color,
        tint: cat.tint,
        note: cat.note,
      };
    });
  }
  const position = POSITIONS.find((p) => p.id === mode);
  if (position) return FLAT.filter((ex) => position.names.includes(ex.name));
  return FLAT;
}

// Pending taps from today that the server has not echoed back yet.
function queuedToday() {
  const confirmed = new Set(todayLog.map((e) => e.client_id));
  return pending.filter((e) => e.done_on === today && !confirmed.has(e.client_id));
}

function doneTodayCount(name) {
  const confirmed = todayLog.filter((e) => e.exercise === name).length;
  return confirmed + queuedToday().filter((e) => e.exercise === name).length;
}

function doneTodayTotal() {
  return todayLog.length + queuedToday().length;
}

// --- Server sync ----------------------------------------------------
async function flushPending() {
  if (flushing) return;
  flushing = true;
  try {
    while (pending.length > 0) {
      const entry = pending[0];
      const res = await fetch(LOG_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(entry),
      });
      if (res.status === 422) {
        // Can never succeed; drop it rather than wedge everything behind it.
        console.warn("exercise log rejected", entry);
        pending.shift();
        savePending();
        continue;
      }
      if (!res.ok) break; // keep it queued; retried on the next tap / load
      const saved = await res.json();
      pending.shift();
      savePending();
      const known = todayLog.some((e) => e.client_id === saved.client_id);
      if (saved.done_on === today && !known) todayLog.push(saved);
      const cached = weekCache.get(dayKey(weekStartOf(saved.done_on)));
      if (cached && !cached.some((e) => e.client_id === saved.client_id)) {
        cached.push(saved);
      }
    }
  } catch (err) {
    // offline: leave the queue as is
  } finally {
    flushing = false;
    paint();
  }
}

async function refreshToday() {
  const day = today;
  try {
    const res = await fetch(
      LOG_URL + "?program=" + PROGRAM + "&day=" + encodeURIComponent(day),
    );
    if (res.status === 401) {
      // Signed out: the web login returns here. Without it (Basic auth)
      // the body carries no login_url and nothing happens.
      const body = await res.json().catch(() => null);
      if (body && body.login_url === "/auth/login") {
        window.location.assign("/auth/login?next=" + PAGE.path);
      }
      return;
    }
    if (!res.ok || day !== today) return;
    todayLog = await res.json();
    paint();
  } catch (err) {
    // offline: counts fall back to what is queued locally
  }
}

// --- Week view helpers (weeks run Monday to Sunday) -----------------
function parseDay(key) {
  const parts = key.split("-").map(Number);
  return new Date(parts[0], parts[1] - 1, parts[2]);
}

function addDays(date, n) {
  const copy = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  copy.setDate(copy.getDate() + n);
  return copy;
}

function weekStartOf(key) {
  const date = parseDay(key);
  return addDays(date, -((date.getDay() + 6) % 7));
}

function viewedWeekStart() {
  return addDays(weekStartOf(today), weekOffset * 7);
}

async function refreshWeek() {
  const startKey = dayKey(viewedWeekStart());
  const endKey = dayKey(addDays(viewedWeekStart(), 6));
  try {
    const res = await fetch(
      LOG_URL +
        "/range?program=" +
        PROGRAM +
        "&start=" +
        startKey +
        "&end=" +
        endKey,
    );
    if (!res.ok) throw new Error("status " + res.status);
    const rows = await res.json();
    weekCache.set(startKey, rows);
    if (startKey === dayKey(viewedWeekStart())) weekError = false;
  } catch (err) {
    // offline: the week falls back to what is cached or queued locally
    if (startKey === dayKey(viewedWeekStart())) weekError = true;
  }
  if (startKey === dayKey(viewedWeekStart())) paint();
}

function shiftWeek(delta) {
  const next = Math.min(0, weekOffset + delta); // never into the future
  if (next === weekOffset) return;
  weekOffset = next;
  weekError = false;
  paint();
  refreshWeek();
}

function weekLoaded() {
  return weekCache.has(dayKey(viewedWeekStart()));
}

// Confirmed + still-queued completions that fall in the viewed week.
function weekEntries() {
  const start = viewedWeekStart();
  const lo = dayKey(start);
  const hi = dayKey(addDays(start, 6));
  const inWeek = (e) => e.done_on >= lo && e.done_on <= hi;
  const confirmed = (weekCache.get(lo) || []).filter(inWeek);
  const known = new Set(confirmed.map((e) => e.client_id));
  const queued = pending.filter((e) => inWeek(e) && !known.has(e.client_id));
  return confirmed.concat(queued);
}

// A new calendar day: position back to the start, today's log re-read.
function syncDay() {
  const day = dayKey(new Date());
  if (day === today) return;
  today = day;
  rotation = Object.assign({}, DEFAULT_ROTATION);
  saveRotation(today, rotation);
  todayLog = [];
  weekCache.clear();
  weekOffset = 0;
  weekError = false;
  refreshToday();
}

// --- Actions ------------------------------------------------------
function startMode(next) {
  syncDay();
  mode = next;
  index = 0;
  done = new Set();
  if (next === "random") surprise = drawSurprise();
  render();
}

function markDone() {
  const ex = currentList()[index];
  if (ex) {
    const now = new Date();
    pending.push({
      client_id: newClientId(),
      exercise_id: ex.id,
      exercise: ex.name,
      program: PROGRAM,
      category: ex.category,
      done_on: dayKey(now),
      completed_at: now.toISOString(),
    });
    savePending();
    flushPending();
  }
  done.add(index);
  index += 1;
  render();
}

function skip() {
  index += 1;
  render();
}

function adjustDifficulty(categoryName, delta) {
  const cat = CATEGORIES.find((c) => c.name === categoryName);
  if (!cat) return;
  const max = cat.exercises.length - 1;
  const value = Math.min(max, Math.max(0, rotation[categoryName] + delta));
  rotation = Object.assign({}, rotation, { [categoryName]: value });
  saveRotation(today, rotation);
  if (mode === "random") surprise[categoryName] = value;
  render();
}

function backToMenu() {
  // Leaving mid-round (or from another section) must not skip an exercise.
  if (mode === "breve" && index >= currentList().length) {
    const next = Object.assign({}, rotation);
    for (const name of ["Mobilize", "Move"]) {
      const cat = CATEGORIES.find((c) => c.name === name);
      next[name] = (rotation[name] + 1) % cat.exercises.length;
    }
    rotation = next;
    saveRotation(today, rotation);
  }
  mode = null;
  index = 0;
  done = new Set();
  render();
}

function openStats() {
  syncDay();
  weekOffset = 0;
  weekError = false;
  mode = "stats";
  render();
  refreshWeek();
}

function resetProgress(evt) {
  const ok = window.confirm(
    "Riparto da capo per oggi? Rotazione e livelli tornano al primo esercizio. " +
      "Il registro degli esercizi fatti resta com'è.",
  );
  if (!ok) return;
  rotation = Object.assign({}, DEFAULT_ROTATION);
  saveRotation(today, rotation);
  const btn = evt.currentTarget;
  btn.textContent = "Ripartito da capo ✓";
  btn.disabled = true;
}

// --- Screens ----------------------------------------------------
// Every screen except the menu starts with the way back, plus where you are.
function topBar(label) {
  return el("div", { class: "topbar" }, [
    el("button", { class: "topbar__back", text: "← Menu", onClick: backToMenu }),
    el("span", { class: "topbar__ctx", text: label || "" }),
  ]);
}

function todaySummary() {
  const total = doneTodayTotal();
  const waiting = pending.length;
  const base =
    total === 0
      ? "Oggi: ancora niente"
      : "Oggi: " + total + (total === 1 ? " esercizio fatto" : " esercizi fatti");
  return waiting > 0 ? base + " · " + waiting + " da sincronizzare" : base;
}

const DAY_LABELS = ["L", "M", "M", "G", "V", "S", "D"];
const DAY_NAMES = [
  "lunedì",
  "martedì",
  "mercoledì",
  "giovedì",
  "venerdì",
  "sabato",
  "domenica",
];

function categoryColor(name) {
  const cat = CATEGORIES.find((c) => c.name === name);
  return cat ? cat.color : "#a8a29e";
}

function timeLabel(iso) {
  return new Date(iso).toLocaleTimeString("it-IT", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function countLabel(n) {
  return n + (n === 1 ? " esercizio" : " esercizi");
}

// Today's completions folded by exercise: name, category, one time per tap.
function groupByExercise(entries) {
  const groups = [];
  const byName = new Map();
  for (const e of entries) {
    let group = byName.get(e.exercise);
    if (!group) {
      group = { name: e.exercise, category: e.category, times: [] };
      byName.set(e.exercise, group);
      groups.push(group);
    }
    group.times.push(timeLabel(e.completed_at));
  }
  return groups;
}

function todaySection(entries) {
  const children = [
    el("h2", { class: "stats__h", text: "Oggi" }),
    el("p", {
      class: "stats__sub",
      text: parseDay(today).toLocaleDateString("it-IT", {
        weekday: "long",
        day: "numeric",
        month: "long",
      }),
    }),
  ];
  if (entries.length === 0) {
    children.push(
      el("p", {
        class: "stats__empty",
        text: "Ancora niente oggi. Un giro breve dura ~2 minuti.",
      }),
    );
    return el("section", { class: "stats__card" }, children);
  }
  children.push(el("p", { class: "stats__big", text: countLabel(entries.length) }));
  const list = el("ul", { class: "stats__list" });
  for (const group of groupByExercise(entries)) {
    list.appendChild(
      el("li", { class: "stats__row" }, [
        el("span", {
          class: "stats__dot",
          style: { backgroundColor: categoryColor(group.category) },
          attrs: { "aria-hidden": "true" },
        }),
        el("span", { class: "stats__name", text: group.name }),
        el("span", { class: "stats__count", text: "×" + group.times.length }),
        el("span", { class: "stats__times", text: group.times.join(" · ") }),
      ]),
    );
  }
  children.push(list);
  return el("section", { class: "stats__card" }, children);
}

function weekSection(entries) {
  const start = viewedWeekStart();
  const days = [];
  for (let i = 0; i < 7; i++) {
    const key = dayKey(addDays(start, i));
    days.push({ key, count: entries.filter((e) => e.done_on === key).length });
  }
  const peak = Math.max(1, ...days.map((d) => d.count));
  const activeDays = days.filter((d) => d.count > 0).length;

  const bars = el("div", { class: "bars" });
  days.forEach((d, i) => {
    const isToday = d.key === today;
    const height = d.count === 0 ? 0 : Math.max(8, Math.round((d.count / peak) * 100));
    bars.appendChild(
      el(
        "div",
        {
          class: "bar" + (d.key > today ? " bar--future" : ""),
          attrs: { role: "img", "aria-label": DAY_NAMES[i] + ": " + d.count },
        },
        [
          el("span", { class: "bar__n", text: d.count > 0 ? String(d.count) : "" }),
          el("div", { class: "bar__track" }, [
            el("div", {
              class: "bar__fill" + (isToday ? " bar__fill--today" : ""),
              style: { height: height + "%" },
            }),
          ]),
          el("span", {
            class: "bar__d" + (isToday ? " bar__d--today" : ""),
            text: DAY_LABELS[i],
          }),
        ],
      ),
    );
  });

  const perCategory = CATEGORIES.map((cat) => ({
    name: cat.name,
    color: cat.color,
    count: entries.filter((e) => e.category === cat.name).length,
  }));
  const topCount = Math.max(1, ...perCategory.map((c) => c.count));
  const cats = el("ul", { class: "stats__list" });
  for (const cat of perCategory) {
    cats.appendChild(
      el("li", { class: "catrow" }, [
        el("span", { class: "catrow__name", text: cat.name }),
        el("span", { class: "catrow__track" }, [
          el("span", {
            class: "catrow__fill",
            style: {
              width: Math.round((cat.count / topCount) * 100) + "%",
              backgroundColor: cat.color,
            },
          }),
        ]),
        el("span", { class: "catrow__n", text: String(cat.count) }),
      ]),
    );
  }

  const range =
    start.toLocaleDateString("it-IT", { day: "numeric", month: "short" }) +
    " – " +
    addDays(start, 6).toLocaleDateString("it-IT", {
      day: "numeric",
      month: "short",
    });
  // Never show a made-up zero for a week we could not read.
  let summary =
    countLabel(entries.length) +
    " · " +
    activeDays +
    (activeDays === 1 ? " giorno" : " giorni") +
    " su 7";
  if (!weekLoaded()) summary = weekError ? "Dati non disponibili" : "Carico…";

  let title = "Questa settimana";
  if (weekOffset === -1) title = "Settimana scorsa";
  else if (weekOffset < -1) title = -weekOffset + " settimane fa";

  const next = el("button", {
    class: "weeknav__btn",
    text: "›",
    onClick: () => shiftWeek(1),
    attrs: { "aria-label": "Settimana successiva" },
  });
  next.disabled = weekOffset === 0;
  const nav = el("div", { class: "weeknav" }, [
    el("button", {
      class: "weeknav__btn",
      text: "‹",
      onClick: () => shiftWeek(-1),
      attrs: { "aria-label": "Settimana precedente" },
    }),
    el("div", { class: "weeknav__mid" }, [
      el("h2", { class: "stats__h", text: title }),
      el("p", { class: "stats__sub", text: range }),
    ]),
    next,
  ]);

  const children = [nav];
  if (weekOffset < 0) {
    children.push(
      el("button", {
        class: "weeknav__now",
        text: "Torna a questa settimana",
        onClick: () => shiftWeek(-weekOffset),
      }),
    );
  }
  children.push(el("p", { class: "stats__big", text: summary }), bars, cats);
  return el("section", { class: "stats__card" }, children);
}

function statsScreen() {
  const entries = weekEntries();
  const waiting = pending.length;
  const children = [
    topBar(""),
    el("h1", { class: "title", text: "Progressi" }),
    weekOffset === 0 ? todaySection(entries.filter((e) => e.done_on === today)) : null,
    weekSection(entries),
  ];
  if (weekError) {
    children.push(
      el("p", {
        class: "stats__empty",
        text: "Non riesco a caricare questa settimana dal server. Riprova tra poco.",
      }),
    );
  }
  if (waiting > 0) {
    children.push(
      el("p", {
        class: "stats__empty",
        text: waiting + " da sincronizzare — compaiono qui appena torni online.",
      }),
    );
  }
  return el("div", { class: "screen" }, children);
}

function menuScreen() {
  return el("div", { class: "screen" }, [
    el("a", {
      class: "backlink",
      text: "← Dispensa",
      attrs: { href: "/" },
    }),
    el("h1", { class: "title", text: PAGE.title }),
    PAGE.warning
      ? el("p", { class: "warn", attrs: { role: "note" }, text: PAGE.warning })
      : null,
    el("p", { class: "lede", text: PAGE.lede }),
    el("p", { class: "today", text: todaySummary() }),
    el("button", { class: "big big--dark", onClick: () => startMode("breve") }, [
      el("span", { class: "big__label", text: "Giro breve" }),
      el("span", {
        class: "big__sub",
        text: "1 esercizio per categoria · ~2 min",
      }),
    ]),
    el("button", { class: "big big--light", onClick: () => startMode("random") }, [
      el("span", { class: "big__label", text: "Giro a sorpresa" }),
      el("span", {
        class: "big__sub",
        text: "1 a caso per categoria · Strengthen e Activate al tuo livello",
      }),
    ]),
    el(
      "button",
      { class: "big big--light", onClick: () => startMode("completo") },
      [
        el("span", { class: "big__label", text: "Sessione completa" }),
        el("span", {
          class: "big__sub",
          text: "Tutti i " + FLAT.length + " esercizi in sequenza",
        }),
      ],
    ),
    el(
      "div",
      { class: "pair" },
      POSITIONS.map((position) =>
        el(
          "button",
          { class: "big big--light", onClick: () => startMode(position.id) },
          [
            el("span", { class: "big__label", text: position.label }),
            el("span", {
              class: "big__sub",
              text: position.names.length + " esercizi",
            }),
          ],
        ),
      ),
    ),
    el("button", { class: "big big--light", onClick: openStats }, [
      el("span", { class: "big__label", text: "Progressi" }),
      el("span", { class: "big__sub", text: "Cosa hai fatto oggi e questa settimana" }),
    ]),
    el("button", {
      class: "linkbtn",
      text: "Riparti da capo (oggi)",
      onClick: resetProgress,
    }),
    el("a", {
      class: "linkbtn",
      text: PAGE.other.label,
      attrs: { href: PAGE.other.href },
    }),
  ]);
}

function progressBar(list) {
  const bar = el("div", {
    class: "progress",
    attrs: { role: "progressbar", "aria-label": "Avanzamento sessione" },
  });
  list.forEach((_, i) => {
    const dot = el("div", { class: "progress__dot" });
    dot.style.backgroundColor = done.has(i)
      ? "#44403c"
      : i === index
        ? "#d6d3d1"
        : "#e7e5e4";
    bar.appendChild(dot);
  });
  return bar;
}

function exerciseCard(ex) {
  const body = el("div", { class: "card__body" }, [
    el("h2", { class: "card__name", text: ex.name }),
    el("p", { class: "card__reps", text: ex.reps }),
  ]);
  const times = doneTodayCount(ex.name);
  if (times > 0) {
    body.appendChild(
      el("p", {
        class: "card__today",
        text: "Fatto " + times + (times === 1 ? " volta" : " volte") + " oggi",
      }),
    );
  }

  if (ex.tip) {
    body.appendChild(
      el("div", { class: "tip" }, [
        el("span", {
          class: "tip__icon",
          text: "⚠",
          attrs: { "aria-hidden": "true" },
        }),
        el("p", { class: "tip__text", text: ex.tip }),
      ]),
    );
  }

  const manual =
    (mode === "breve" || mode === "random") &&
    MANUAL_CATEGORIES.includes(ex.category);
  if (manual) {
    body.appendChild(
      el("div", { class: "difficulty" }, [
        el("button", {
          class: "difficulty__btn",
          text: "◀ più facile",
          onClick: () => adjustDifficulty(ex.category, -1),
        }),
        el("button", {
          class: "difficulty__btn",
          text: "più difficile ▶",
          onClick: () => adjustDifficulty(ex.category, 1),
        }),
      ]),
    );
  }

  return el("div", { class: "card", style: { backgroundColor: ex.tint } }, [
    exerciseFigure(ex),
    body,
  ]);
}

// A still from the exercise's video when one is hosted, else the stick figure,
// else nothing. A still that fails to load is removed: no picture beats a
// broken one.
function exerciseFigure(ex) {
  if (!ex.image_url && !ex.pose) return null;
  if (!ex.image_url) {
    return el("div", {
      class: "card__figure",
      style: { backgroundColor: ex.color + "18" },
    }, [poseSvg(ex.pose)]);
  }
  const img = el("img", {
    class: "card__img",
    attrs: { src: ex.image_url, alt: ex.name, loading: "lazy" },
  });
  const box = el("div", { class: "card__photo" }, [img]);
  img.addEventListener("error", () => box.remove());
  return box;
}

function finishScreen(list) {
  const box = el("div", { class: "finish" }, [
    el("p", {
      class: "finish__check",
      text: "✓",
      attrs: { "aria-hidden": "true" },
    }),
    el("h2", { class: "finish__title", text: "Fatto per oggi" }),
    el("p", {
      class: "finish__count",
      text: done.size + " di " + list.length + " esercizi completati",
    }),
  ]);
  if (mode === "random") {
    box.appendChild(
      el("p", {
        class: "finish__hint",
        text:
          "Il giro a sorpresa non sposta la rotazione: il prossimo giro breve " +
          "riparte da dove eri.",
      }),
    );
  }
  if (mode === "breve") {
    box.appendChild(
      el("p", {
        class: "finish__hint",
        text:
          "Al prossimo giro breve, Mobilize e Move passano agli esercizi successivi in rotazione. " +
          "Strengthen e Activate restano al livello attuale. Domani si riparte da capo.",
      }),
    );
  }
  return el("div", { class: "screen" }, [
    topBar(MODE_LABELS[mode]),
    progressBar(list),
    box,
    el("button", {
      class: "big big--light",
      text: "↺  Torna al menu",
      onClick: backToMenu,
    }),
  ]);
}

function sessionScreen() {
  const list = currentList();
  if (index >= list.length) return finishScreen(list);

  const ex = list[index];
  const badgeRow = el("div", { class: "badge-row" }, [
    el("span", {
      class: "badge",
      text: ex.category,
      style: { backgroundColor: ex.color },
    }),
  ]);
  if (ex.note) {
    badgeRow.appendChild(el("p", { class: "note", text: ex.note }));
  }

  return el("div", { class: "screen" }, [
    topBar(MODE_LABELS[mode]),
    progressBar(list),
    badgeRow,
    exerciseCard(ex),
    el("button", {
      class: "big big--dark done-btn",
      text: "✓  Fatto",
      onClick: markDone,
    }),
    el("button", {
      class: "linkbtn",
      text: "Salta per oggi",
      onClick: skip,
    }),
    el("p", {
      class: "counter",
      text: index + 1 + " di " + list.length,
    }),
  ]);
}

// --- Mount ----------------------------------------------------
const root = document.getElementById("app");

// paint() redraws in place; render() is for navigation and resets scroll.
function paint() {
  let screen = sessionScreen();
  if (mode === null) screen = menuScreen();
  else if (mode === "stats") screen = statsScreen();
  root.replaceChildren(screen);
}

function render() {
  if (mode === null) syncDay();
  paint();
  window.scrollTo(0, 0);
}

// A phone keeps the page alive in the background: on return, re-check the
// day, re-read today's log and send anything still queued.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible") return;
  if (mode === null) syncDay();
  refreshToday();
  if (mode === "stats") refreshWeek();
  flushPending();
  if (mode === null) paint();
});

// Load the catalogue (or its offline cache), then paint.
loadRoutine().then(() => {
  render();
  refreshToday();
  flushPending();
});
