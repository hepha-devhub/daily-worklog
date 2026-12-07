/* daily-worklog 대시보드
 * 데이터: Artifact db의 logs/{사용자 id} 문서 (collector/collect.py가 만든 기록)
 * 기능: 사람·날짜 선택, 우선순위·추가 검토, AI 요약(sample), 기록 올리기 */
{
/* ---------- 더미데이터: 저장된 기록이 없을 때 보여주는 예시 ---------- */
const DEMO = {
  "2026-12-07": {
    chats: [
      { id: "d1", time: "09:05", title: "대시보드 기능 가능성 검토", topic: "기획", prompts: 4, totalPrompts: 4 },
      { id: "d2", time: "09:40", title: "HTML 단일 파일 구조 설계", topic: "my_app", prompts: 6, totalPrompts: 14, activeDays: 2, dayIndex: 2, source: "codex" },
      { id: "d3", time: "11:10", title: "타임라인 정렬 로직 질문", topic: "my_app", prompts: 3, totalPrompts: 3, confused: 2, endedConfused: true },
      { id: "d4", time: "13:30", title: "git log 포맷 옵션 확인", topic: "Git", prompts: 1, totalPrompts: 1 },
      { id: "d5", time: "16:45", title: "팀 공유 시 개인정보 주의점", topic: "기획", prompts: 1, totalPrompts: 1 },
    ],
    commits: [
      { time: "10:20", hash: "a1c3f9e", repo: "my_app", type: "feat", message: "대시보드 기본 레이아웃 추가", add: 182, del: 0 },
      { time: "11:45", hash: "b7d21a0", repo: "my_app", type: "feat", message: "통합 타임라인 렌더링 구현", add: 64, del: 8 },
      { time: "14:05", hash: "c90e4b2", repo: "my_app", type: "fix", message: "같은 시간대 항목 정렬 오류 수정", add: 6, del: 3 },
      { time: "17:10", hash: "e2b6c55", repo: "team-docs", type: "docs", message: "대시보드 사용법 README 작성", add: 48, del: 2 },
    ],
    summary: "대시보드 기획부터 첫 화면 구현까지 마쳤다.\n- 기획: 기능 가능성 검토와 공유 시 개인정보 원칙 정리\n- 화면 구현: 기본 레이아웃과 통합 타임라인 추가\n- 버그 수정: 같은 시간대 항목 정렬 오류 해결\n- 문서: 대시보드 사용법 README 작성",
  },
  "2026-12-06": {
    chats: [
      { id: "d6", time: "10:00", title: "API 에러 처리 패턴", topic: "api-server", prompts: 7, totalPrompts: 7 },
      { id: "d7", time: "14:15", title: "테스트 코드 작성 도움", topic: "테스트", prompts: 4, totalPrompts: 4 },
      { id: "d2", time: "17:20", title: "HTML 단일 파일 구조 설계", topic: "my_app", prompts: 8, totalPrompts: 14, activeDays: 2, dayIndex: 1, source: "codex" },
    ],
    commits: [
      { time: "11:30", hash: "f13a9d4", repo: "api-server", type: "fix", message: "타임아웃 시 재시도 로직 수정", add: 22, del: 9 },
      { time: "15:00", hash: "0a7c3e1", repo: "api-server", type: "test", message: "유틸 함수 단위 테스트 추가", add: 96, del: 0 },
    ],
  },
};

/* ---------- 상수·도구 ---------- */
const TYPE_COLORS = { feat: "var(--feat)", fix: "var(--fix)", docs: "var(--docs)", refactor: "var(--refactor)", test: "var(--test)" };
const TYPE_LABELS = { feat: "기능", fix: "수정", docs: "문서", refactor: "리팩터", test: "테스트", chore: "잡무", style: "스타일", perf: "성능", build: "빌드", ci: "CI", etc: "기타" };
const MAX_DAYS = 30;
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = v => Number.isFinite(+v) ? +v : 0;
const groupBy = (arr, key) => arr.reduce((m, x) => ((m[x[key]] ||= []).push(x), m), {});
const typeBadge = t => `<span class="type" style="background:${TYPE_COLORS[t] || "var(--etc)"}">${esc(TYPE_LABELS[t] || t)}</span>`;
const WEEK = ["일", "월", "화", "수", "목", "금", "토"];
const status = (msg, err) => { const s = $("status"); s.textContent = msg; s.className = "status" + (err ? " err" : ""); s.hidden = !msg; };

/* ---------- 상태 ---------- */
let db = null, user = null, sample = null, myId = null;
let people = {};            // id -> { days }
let current = "demo";       // 선택한 사람 id 또는 "demo"
let curDate = null;

/* ---------- 데이터 정리 (올린 파일·db 값은 믿지 않고 형태를 다시 맞춤) ---------- */
function cleanDays(raw) {
  const out = {};
  if (!raw || typeof raw !== "object") return out;
  for (const [date, d] of Object.entries(raw)) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !d) continue;
    out[date] = {
      chats: (Array.isArray(d.chats) ? d.chats : []).slice(0, 200).map(c => ({
        time: String(c.time || "").slice(0, 5), title: String(c.title || "").slice(0, 120),
        topic: String(c.topic || "기타").slice(0, 40), prompts: num(c.prompts), source: c.source === "codex" ? "codex" : "claude",
        id: String(c.id || "").slice(0, 120), totalPrompts: Math.max(num(c.totalPrompts), num(c.prompts)),
        activeDays: Math.max(1, num(c.activeDays)), dayIndex: Math.max(1, num(c.dayIndex)),
        confused: num(c.confused), endedConfused: c.endedConfused === true })),
      commits: (Array.isArray(d.commits) ? d.commits : []).slice(0, 300).map(c => ({
        time: String(c.time || "").slice(0, 5), hash: String(c.hash || "").slice(0, 12), repo: String(c.repo || "").slice(0, 60),
        type: String(c.type || "etc").slice(0, 12), message: String(c.message || "").slice(0, 200), add: num(c.add), del: num(c.del) })),
      ...(d.summary ? { summary: String(d.summary).slice(0, 2000) } : {}),
    };
  }
  return out;
}
const REVIEW_STATES = ["open", "done", "dismissed"];
function cleanReviews(raw) {
  const out = {};
  if (!raw || typeof raw !== "object") return out;
  for (const [k, v] of Object.entries(raw).slice(0, 500)) {
    if (k.length <= 160 && v && REVIEW_STATES.includes(v.state)) out[k] = { state: v.state, at: String(v.at || "").slice(0, 30) };
  }
  return out;
}
const daysOf = id => id === "demo" ? DEMO : (people[id]?.days || {});
const reviewsOf = id => id === "demo" ? {} : (people[id]?.reviews || {});

/* ---------- 우선순위·추가 검토 판단 ----------
 * 높음: 이어진 대화 — 그날 프롬프트 5회 이상, 여러 날에 걸친 세션, 또는 3회 이상이면서 관련 커밋이 있음
 * 낮음: 일회성 질문 — 세션 전체에서 프롬프트 1회
 * 보통: 그 밖
 * 추가 검토: 직접 표시했거나, 막힘 신호(이해 안 됨·해결 안 됨)가 2회 이상이거나 막힘 신호로 끝난 세션 */
const PRIO = { high: "높음", mid: "보통", low: "낮음" };
const chatKey = x => x.id || `${x.source}:${x.title}`;
function assess(x, commits, reviews) {
  const related = commits.filter(g => g.repo && g.repo === x.topic).length;
  const level = x.prompts >= 5 || x.activeDays > 1 || (x.prompts >= 3 && related) ? "high"
    : x.totalPrompts <= 1 ? "low" : "mid";
  const why = [];
  if (x.activeDays > 1) why.push(`${x.activeDays}일에 걸친 대화 중 ${x.dayIndex}일째`);
  why.push(x.totalPrompts <= 1 ? "한 번 묻고 끝남" : `프롬프트 ${x.prompts}회` + (x.totalPrompts > x.prompts ? ` (전체 ${x.totalPrompts}회)` : ""));
  if (related) why.push(`관련 커밋 ${related}건`);
  const state = reviews[chatKey(x)]?.state;
  const auto = x.endedConfused || x.confused >= 2;
  const review = state === "open" || (auto && state !== "done" && state !== "dismissed");
  const reviewWhy = state === "open" ? "직접 표시함" : x.endedConfused ? "막힘 신호로 끝난 대화" : `막힘 신호 ${x.confused}회`;
  return { ...x, level, why, review, auto, state, reviewWhy, key: chatKey(x) };
}
const assessDay = (d, reviews) => d.chats.map(x => assess(x, d.commits, reviews));

/* ---------- 선택 상자 ---------- */
async function renderPeople() {
  const ids = Object.keys(people);
  const ps = user && ids.length ? await user.profiles(ids) : {};
  const opts = ids.map(id => [id, id === myId ? `나 (${ps[id]?.name || "나"})` : (ps[id]?.name || "팀원")]);
  opts.sort((a, b) => (b[0] === myId) - (a[0] === myId) || a[1].localeCompare(b[1]));
  opts.push(["demo", "예시 (더미데이터)"]);
  if (!opts.some(o => o[0] === current)) current = opts[0][0];
  const sel = $("personSel");
  sel.innerHTML = opts.map(([id, name]) => `<option value="${esc(id)}">${esc(name)}</option>`).join("");
  sel.value = current;
  renderDates();
}
function renderDates() {
  const dates = Object.keys(daysOf(current)).sort().reverse();
  if (!dates.includes(curDate)) curDate = dates[0] || null;
  $("dateSel").innerHTML = dates.length
    ? dates.map(d => `<option value="${d}">${d} (${WEEK[new Date(d + "T00:00").getDay()]})</option>`).join("")
    : `<option value="">기록 없음</option>`;
  if (curDate) $("dateSel").value = curDate;
  render();
}
$("personSel").addEventListener("change", e => { current = e.target.value; renderDates(); });
$("dateSel").addEventListener("change", e => { curDate = e.target.value; render(); });

/* ---------- 요약 표시: 첫 줄은 한 줄 결론, "- "로 시작하는 줄은 항목 ---------- */
function renderSummary(text) {
  const clean = t => t.replace(/\*\*/g, "").trim();
  const lines = String(text).split("\n").map(clean).filter(Boolean);
  let head = "", items = [];
  for (const l of lines) {
    if (/^[-•*]\s+/.test(l)) items.push(l.replace(/^[-•*]\s+/, ""));
    else if (!head && !items.length) head = l;
    else items.push(l);
  }
  // 예전 문단형 요약: 문장 단위로 나눠 항목으로 보여준다
  if (!items.length && head) {
    const sents = head.split(/(?<=[.다])\s+/).filter(Boolean);
    if (sents.length > 1) { head = ""; items = sents; }
  }
  const item = t => {
    const m = t.match(/^([^:：]{1,16})[:：]\s*(.+)$/);
    return m ? `<b>${esc(m[1])}</b> · ${esc(m[2])}` : esc(t);
  };
  $("sumBody").innerHTML = (head ? `<p class="sum-head">${esc(head)}</p>` : "") +
    (items.length ? `<ul class="sum-list">${items.map(t => `<li><span>${item(t)}</span></li>`).join("")}</ul>` : "");
}

/* ---------- 본문 ---------- */
function render() {
  const d = (curDate && daysOf(current)[curDate]) || { chats: [], commits: [] };
  const c = d.chats, g = d.commits;
  $("notice").textContent = current === "demo" ? "※ 지금 보이는 데이터는 더미데이터입니다." : "";

  // 요약 카드
  const add = g.reduce((s, x) => s + x.add, 0), del = g.reduce((s, x) => s + x.del, 0);
  const A = assessDay(d, reviewsOf(current));
  const mine = current === myId;
  const nHigh = A.filter(x => x.level === "high").length, rv = A.filter(x => x.review);
  $("kChats").textContent = c.length;
  const nCodex = c.filter(x => x.source === "codex").length;
  if (c.length) $("kChats").insertAdjacentHTML("beforeend", ` <span class="sub">Claude ${c.length - nCodex} · Codex ${nCodex}</span>`);
  $("kCommits").textContent = g.length;
  $("kLines").innerHTML = `<span class="add">+${add}</span> <span class="del">−${del}</span>`;
  $("kPrio").innerHTML = c.length ? `${nHigh}건 <span class="sub">· 검토 ${rv.length}건</span>` : "-";

  // 추가 검토
  const btn = (key, state, label) => `<button class="sm" data-rv="${esc(state)}" data-key="${esc(key)}">${label}</button>`;
  $("reviewCard").hidden = !rv.length;
  $("reviewList").innerHTML = rv.map(x => `
    <div class="rv-item"><div>
      <div class="title"><span class="prio ${x.level}">${PRIO[x.level]}</span>${esc(x.title)} <span class="sub">${esc(x.time)}</span></div>
      <div class="meta"><span class="rv-why">${esc(x.reviewWhy)}</span> · ${esc(x.topic)} · ${esc(x.why.join(" · "))}</div>
    </div>${mine ? `<div class="rv-btns">${btn(x.key, "done", "검토 완료")}${x.auto && x.state !== "open" ? btn(x.key, "dismissed", "해당 없음") : ""}</div>` : ""}</div>`).join("");

  // AI 요약
  if (d.summary) renderSummary(d.summary);
  else $("sumBody").innerHTML = `<span class="muted">${c.length || g.length ? "아직 요약이 없습니다. [AI로 요약하기]를 눌러 만들어 보세요." : "이 날짜에는 기록이 없습니다."}</span>`;
  $("sumBtn").hidden = !(sample && current === myId && (c.length || g.length));
  $("sumBtn").textContent = d.summary ? "다시 요약하기" : "AI로 요약하기";

  // 타임라인
  const SRC = { claude: "Claude", codex: "Codex" };
  const srcBadge = x => `<span class="src ${x.source || "claude"}">${SRC[x.source] || "Claude"}</span>`;
  const chatMeta = x => srcBadge(x) + (x.prompts ? `프롬프트 ${x.prompts}회` : "");
  const events = [...A.map(x => ({ ...x, kind: "chat" })), ...g.map(x => ({ ...x, kind: "commit" }))]
    .sort((a, b) => a.time.localeCompare(b.time) || (a.kind === "chat" ? -1 : 1));
  $("timeline").innerHTML = events.length ? events.map(e => `
    <li class="${e.kind === "chat" && e.level === "low" ? "low" : ""}"><span class="time">${esc(e.time)}</span><span class="dot ${e.kind}"></span><div>
      ${e.kind === "chat"
        ? `<div class="title">${e.level === "high" ? `<span class="prio high">중요</span>` : ""}<span class="tag">${esc(e.topic)}</span>${esc(e.title)}</div><div class="meta">${chatMeta(e)}${e.review ? ` · <span class="rv-why">추가 검토</span>` : ""}</div>`
        : `<div class="title">${typeBadge(e.type)}${esc(e.message)}</div><div class="meta"><span class="hash">${esc(e.hash)}</span> · ${esc(e.repo)} · <span class="add">+${e.add}</span> <span class="del">−${e.del}</span></div>`}
    </div></li>`).join("") : `<li class="empty">이 날짜에는 기록이 없습니다.</li>`;

  // 대화 패널
  const chatItem = x => `<div class="item"><div class="item-row"><div>
      <div class="title"><span class="prio ${x.level}">${PRIO[x.level]}</span>${esc(x.title)} <span class="sub">${esc(x.time)}</span></div>
      <div class="meta">${srcBadge(x)}<span class="tag">${esc(x.topic)}</span>${esc(x.why.join(" · "))}${x.review ? ` · <span class="rv-why">추가 검토</span>` : ""}</div>
    </div>${mine ? (x.review ? btn(x.key, "done", "검토 완료") : btn(x.key, "open", "검토 필요")) : ""}</div></div>`;
  const byLevel = lv => A.filter(x => x.level === lv).sort((a, b) => b.prompts - a.prompts);
  const sec = (lv, title, open) => {
    const items = byLevel(lv);
    return items.length ? `<details class="prio-sec" ${open ? "open" : ""}><summary>${title} · ${items.length}건</summary>${items.map(chatItem).join("")}</details>` : "";
  };
  $("chatPanel").innerHTML = A.length
    ? sec("high", "높음 · 이어서 깊게 다룬 대화", true) + sec("mid", "보통", true) + sec("low", "낮음 · 일회성 질문", false)
    : `<div class="empty">대화 기록이 없습니다.</div>`;

  // 커밋 패널
  const byType = Object.entries(groupBy(g, "type")).sort((a, b) => b[1].length - a[1].length);
  const max = Math.max(1, ...byType.map(([, v]) => v.length));
  $("typeBars").innerHTML = byType.map(([t, v]) => `
    <div class="bar-row"><span>${esc(TYPE_LABELS[t] || t)}</span>
      <div class="bar" style="width:${(v.length / max) * 100}%;background:${TYPE_COLORS[t] || "var(--etc)"}"></div><span>${v.length}</span></div>`).join("");
  const byRepo = Object.entries(groupBy(g, "repo"));
  $("commitPanel").innerHTML = byRepo.length ? byRepo.map(([repo, items]) => `
    <div class="group"><div class="group-h"><span>${esc(repo)}</span><span class="sub">${items.length}건</span></div>
      ${items.map(x => `<div class="item"><div class="title">${typeBadge(x.type)}${esc(x.message)}</div><div class="meta"><span class="hash">${esc(x.hash)}</span> · ${esc(x.time)} · <span class="add">+${x.add}</span> <span class="del">−${x.del}</span></div></div>`).join("")}
    </div>`).join("") : `<div class="empty">커밋 기록이 없습니다.</div>`;
}

/* ---------- 저장 ---------- */
let saving = Promise.resolve();
function saveMine(days, reviews = reviewsOf(myId)) {
  const keep = Object.keys(days).sort().reverse().slice(0, MAX_DAYS);
  const trimmed = Object.fromEntries(keep.map(k => [k, days[k]]));
  people[myId] = { days: trimmed, reviews };
  saving = saving.then(() => db.doc("logs/" + myId).set({ days: trimmed, reviews, updatedAt: new Date().toISOString() }));
  return saving;
}

/* ---------- 추가 검토 표시 ---------- */
document.addEventListener("click", async e => {
  const b = e.target.closest("button[data-rv]");
  if (!b || current !== myId || !db) return;
  const reviews = { ...reviewsOf(myId), [b.dataset.key]: { state: b.dataset.rv, at: new Date().toISOString() } };
  b.disabled = true;
  try { await saveMine(daysOf(myId), reviews); render(); }
  catch (err) { status("저장하지 못했습니다: " + (err?.message || err), true); b.disabled = false; }
});

/* ---------- 올리기 ---------- */
$("uploadBtn").addEventListener("click", () => $("fileIn").click());
$("fileIn").addEventListener("change", async e => {
  const f = e.target.files[0]; e.target.value = "";
  if (!f) return;
  try {
    const json = JSON.parse(await f.text());
    const incoming = cleanDays(json.days);
    const n = Object.keys(incoming).length;
    if (!n) throw new Error("파일에 날짜별 기록이 없습니다. collect.py로 만든 파일인지 확인하세요.");
    const mine = { ...(people[myId]?.days || {}) };
    Object.assign(mine, incoming); // 같은 날짜는 새 기록으로 바꿈 (기록이 바뀌었으니 예전 요약도 버림)
    status("저장하는 중…");
    await saveMine(mine);
    current = myId; curDate = Object.keys(incoming).sort().reverse()[0];
    await renderPeople();
    status(`${n}일 치 기록을 올렸습니다.`);
  } catch (err) {
    status("올리지 못했습니다: " + (err.message || err), true);
  }
});

/* ---------- AI 요약 ---------- */
$("sumBtn").addEventListener("click", async () => {
  const d = daysOf(myId)[curDate];
  if (!d || !sample) return;
  const btn = $("sumBtn"); btn.disabled = true;
  $("sumBody").innerHTML = `<span class="muted">요약하는 중…</span>`;
  const lines = [
    ...assessDay(d, reviewsOf(myId)).map(c => `- [${c.source === "codex" ? "Codex" : "Claude Code"} 대화 ${c.time}] [우선순위 ${PRIO[c.level]}]${c.review ? " [추가 검토]" : ""} (${c.topic}) ${c.title} — ${c.why.join(", ")}`),
    ...d.commits.map(c => `- [커밋 ${c.time}] (${c.repo}, ${c.type}) ${c.message} (+${c.add}/-${c.del})`),
  ].join("\n");
  try {
    const r = await sample(
      `아래는 한 개발자의 ${curDate} 업무 기록(Claude Code·Codex 대화 세션 제목과 git 커밋)이다. ` +
      `팀원에게 공유할 "오늘 한 일" 요약을 한국어로 써라. 기록에 없는 내용은 지어내지 말 것.\n` +
      `아래 형식만 출력하고, 머리말과 마크다운 굵게(**)는 쓰지 말 것.\n` +
      `첫 줄: 하루를 한 문장으로 요약한 결론 (40자 이내, "~했다"체)\n` +
      `다음 줄부터: "- 작업 이름: 한 일" 형식의 항목 3~5개. 비슷한 대화와 커밋은 한 항목으로 묶고, 각 항목은 40자 이내. 코드 줄 수는 꼭 필요할 때만.\n` +
      `우선순위 "높음" 대화와 관련 커밋을 앞에 두고 중심으로 쓸 것. "낮음"(일회성 질문)은 따로 쓰지 말고 맨 끝에 "- 그 밖에: 일회성 질문 N건" 한 항목으로만 묶을 것.\n` +
      `[추가 검토] 대화가 있으면 그 앞에 "- 추가 검토: 제목" 항목을 넣을 것.\n\n${lines}`,
      { modelTier: "quick", onText: ({ text }) => { $("sumBody").innerHTML = `<div class="sum-stream">${esc(text)}</div>`; } });
    const days = { ...daysOf(myId), [curDate]: { ...d, summary: r.text.trim() } };
    await saveMine(days);
    render();
  } catch (err) {
    if (err?.code === "not_granted") { sample = null; }
    render();
    if (!d.summary) $("sumBody").innerHTML = `<span class="muted">요약하지 못했습니다. 잠시 후 다시 시도하세요.</span>`;
  } finally { btn.disabled = false; }
});

/* ---------- 시작 ---------- */
renderPeople();
(async () => {
  const timer = setTimeout(() => status("저장소에 연결하지 못해 예시 데이터를 보여줍니다.", true), 10000);
  [db, user, sample] = await Promise.all([claude.use("db"), claude.use("user"), claude.use("sample")].map(p => p.catch(() => null)));
  if (!db) { clearTimeout(timer); status("저장소를 쓸 수 없는 환경이라 예시 데이터를 보여줍니다.", true); return; }
  myId = user ? await user.id() : null;
  $("uploadBtn").hidden = !myId;
  let first = true;
  db.collection("logs").onSnapshot(snap => {
    clearTimeout(timer);
    const next = {};
    for (const doc of snap.docs) next[doc.id] = { days: cleanDays(doc.data()?.days), reviews: cleanReviews(doc.data()?.reviews) };
    people = next;
    if (first) {
      first = false;
      if (myId && people[myId]) current = myId;
      else if (Object.keys(people).length) current = Object.keys(people)[0];
      status(Object.keys(people).length ? "" : "아직 올린 기록이 없어 예시 데이터를 보여줍니다. [내 기록 올리기]로 시작하세요.");
    }
    renderPeople();
  }, err => { clearTimeout(timer); status("기록을 불러오지 못했습니다: " + (err?.message || err), true); });
})();
}
