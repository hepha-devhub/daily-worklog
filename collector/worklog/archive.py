"""로컬 보관소: ~/.daily-worklog/ 에 날짜별 기록을 쌓는다. 이 파일들이 원본이고, Artifact db는 공유용 사본이다.

~/.daily-worklog/
├── days/2026-12-07.json   # 그날 기록 원본 (대화·커밋·요약)
├── days/2026-12-07.md     # 사람이 읽는 업무 일지
└── reviews.json           # 추가 검토 상태 (대시보드에서 누른 결과를 가져온 것)

로컬은 지우지 않고 계속 쌓는다. db는 최근 30일만 둔다.
"""
import json
from datetime import datetime
from pathlib import Path

DEFAULT_DIR = Path.home() / ".daily-worklog"
WEEK = "월화수목금토일"

# ---------- 우선순위 · 추가 검토 (dashboard/app.js 의 assess() 와 같은 기준) ----------
PRIO = {"high": "높음", "mid": "보통", "low": "낮음"}


def assess(chat: dict, commits: list, reviews: dict) -> dict:
    related = sum(1 for g in commits if g.get("repo") and g["repo"] == chat.get("topic"))
    prompts, total = chat.get("prompts", 0), max(chat.get("totalPrompts", 0), chat.get("prompts", 0))
    active, day_idx = max(1, chat.get("activeDays", 1)), max(1, chat.get("dayIndex", 1))
    if prompts >= 5 or active > 1 or (prompts >= 3 and related):
        level = "high"
    elif total <= 1:
        level = "low"
    else:
        level = "mid"
    why = []
    if active > 1:
        why.append(f"{active}일에 걸친 대화 중 {day_idx}일째")
    why.append("한 번 묻고 끝남" if total <= 1 else f"프롬프트 {prompts}회" + (f" (전체 {total}회)" if total > prompts else ""))
    if related:
        why.append(f"관련 커밋 {related}건")
    state = (reviews.get(chat.get("id", "")) or {}).get("state")
    auto = chat.get("endedConfused") or chat.get("confused", 0) >= 2
    review = state == "open" or (auto and state not in ("done", "dismissed"))
    review_why = "직접 표시함" if state == "open" else "막힘 신호로 끝난 대화" if chat.get("endedConfused") else f"막힘 신호 {chat.get('confused', 0)}회"
    return {**chat, "level": level, "why": why, "review": review, "reviewWhy": review_why}


# ---------- 읽기 · 쓰기 ----------
def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)  # 쓰다가 끊겨도 기존 파일이 깨지지 않게


def _fingerprint(day: dict):
    """요약이 낡았는지 판단하는 기준: 대화 세션 목록과 커밋 hash 목록."""
    return (sorted(c.get("id") or c.get("title", "") for c in day.get("chats", [])),
            sorted(g.get("hash", "") for g in day.get("commits", [])))


def load_reviews(root: Path = DEFAULT_DIR) -> dict:
    return _read_json(root / "reviews.json", {})


def save_days(days: dict, root: Path = DEFAULT_DIR) -> int:
    """수집한 날짜별 기록을 보관소에 쓴다. 기존 요약은 대화·커밋 목록이 그대로일 때만 남긴다."""
    reviews = load_reviews(root)
    for date, day in days.items():
        path = root / "days" / f"{date}.json"
        old = _read_json(path, {})
        rec = {"date": date, "chats": day["chats"], "commits": day["commits"]}
        if old.get("summary") and _fingerprint(old) == _fingerprint(rec):
            rec["summary"] = old["summary"]
        rec["updatedAt"] = datetime.now().astimezone().isoformat(timespec="seconds")
        _write_json(path, rec)
        write_markdown(rec, reviews, root)
    return len(days)


def import_from_db(doc: dict, root: Path = DEFAULT_DIR) -> int:
    """db 문서에서 대시보드에서 만든 것(요약, 검토 상태)을 보관소로 가져온다. 바뀐 날짜 수를 돌려준다."""
    changed = 0
    reviews = doc.get("reviews")
    if isinstance(reviews, dict):
        _write_json(root / "reviews.json", reviews)
    reviews = load_reviews(root)
    for date, day in (doc.get("days") or {}).items():
        path = root / "days" / f"{date}.json"
        rec = _read_json(path, None)
        if rec is None:
            continue
        summary = (day or {}).get("summary")
        # 요약은 지금 보관된 대화·커밋 목록으로 만든 것일 때만 가져온다
        if summary and summary != rec.get("summary") and _fingerprint(day) == _fingerprint(rec):
            rec["summary"] = summary
            _write_json(path, rec)
            changed += 1
        write_markdown(rec, reviews, root)
    return changed


# ---------- Markdown 일지 ----------
def write_markdown(rec: dict, reviews: dict, root: Path = DEFAULT_DIR) -> Path:
    date = rec["date"]
    wd = WEEK[datetime.strptime(date, "%Y-%m-%d").weekday()]
    chats = [assess(c, rec["commits"], reviews) for c in rec["chats"]]
    commits = rec["commits"]
    add, dele = sum(g.get("add", 0) for g in commits), sum(g.get("del", 0) for g in commits)
    src = lambda c: "Codex" if c.get("source") == "codex" else "Claude"

    out = [f"# {date} ({wd}) 업무 일지", ""]
    out.append(f"AI 대화 {len(chats)}건 · 중요 {sum(c['level'] == 'high' for c in chats)}건 · "
               f"추가 검토 {sum(c['review'] for c in chats)}건 · 커밋 {len(commits)}건 (+{add} / −{dele})")
    out.append("")

    out += ["## 요약", ""]
    if rec.get("summary"):
        lines = [l.strip() for l in rec["summary"].splitlines() if l.strip()]
        for i, l in enumerate(lines):
            out.append(f"**{l}**" if i == 0 and not l.startswith("-") else l if l.startswith("-") else f"- {l}")
    else:
        out.append("_아직 요약이 없습니다. 대시보드에서 [AI로 요약하기]를 누르면 다음 동기화 때 여기에 들어옵니다._")
    out.append("")

    rv = [c for c in chats if c["review"]]
    if rv:
        out += ["## 추가 검토", ""]
        out += [f"- [ ] {c['time']} **{c['title']}** ({src(c)} · {c['topic']}): {c['reviewWhy']}" for c in rv]
        out.append("")

    out += ["## AI 대화", ""]
    for lv in ("high", "mid", "low"):
        items = sorted((c for c in chats if c["level"] == lv), key=lambda c: -c.get("prompts", 0))
        if not items:
            continue
        out.append(f"### {PRIO[lv]}" + (" · 일회성 질문" if lv == "low" else " · 이어서 깊게 다룬 대화" if lv == "high" else ""))
        out += [f"- {c['time']} [{src(c)}] **{c['title']}** · {c['topic']} · {' · '.join(c['why'])}"
                + (" · ⚠ 추가 검토" if c["review"] else "") for c in items]
        out.append("")

    out += ["## 커밋", ""]
    out += [f"- {g['time']} `{g['hash']}` {g['type']} · {g['repo']} · {g['message']} (+{g['add']} / −{g['del']})"
            for g in commits] or ["_커밋이 없습니다._"]
    out.append("")

    path = root / "days" / f"{date}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    return path
