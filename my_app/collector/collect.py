#!/usr/bin/env python3
"""
하루 업무 수집기

- Claude Code 대화 기록(~/.claude/projects/*/*.jsonl)에서 세션 제목, 시각, 프롬프트 수만 뽑는다. 원문은 넣지 않는다.
- Codex 대화 기록(~/.codex/sessions)에서 세션 제목, 시각, 프롬프트 수만 뽑는다.
- git 저장소에서 내 커밋(저장소의 user.email 기준)을 뽑는다.
결과 JSON을 대시보드의 [내 기록 올리기] 버튼으로 올린다.

사용법:
    python collect.py [--days 7] [--repos 경로1,경로2] [--out daily-log.json] [--no-claude] [--no-git]

Python 3.8 이상, 표준 라이브러리만 사용한다.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

TYPES = {"feat", "fix", "docs", "refactor", "test", "chore", "style", "perf", "build", "ci"}
SUBJECT_RE = re.compile(r"^(\w+)(\([^)]*\))?!?:\s*(.*)$")


def parse_args():
    p = argparse.ArgumentParser(description="Claude Code 대화와 git 커밋을 모아 대시보드용 JSON을 만든다.")
    p.add_argument("--days", type=int, default=7, help="며칠 치를 모을지 (기본 7)")
    p.add_argument("--repos", default=os.getcwd(), help="git 저장소 경로, 쉼표로 구분 (기본: 현재 폴더)")
    p.add_argument("--out", default="daily-log.json", help="결과 파일 (기본 daily-log.json)")
    p.add_argument("--claude-dir", default=str(Path.home() / ".claude" / "projects"), help="Claude Code 기록 폴더")
    p.add_argument("--codex-dir", default=str(Path.home() / ".codex"), help="Codex 기록 폴더")
    p.add_argument("--no-claude", action="store_true", help="Claude Code 대화 기록을 모으지 않음")
    p.add_argument("--no-codex", action="store_true", help="Codex 대화 기록을 모으지 않음")
    p.add_argument("--no-git", action="store_true", help="커밋 기록을 모으지 않음")
    return p.parse_args()


def to_local(ts: str) -> datetime:
    """ISO 시각 문자열을 로컬 시각(시간대 정보 없음)으로 바꾼다."""
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().replace(tzinfo=None)


def is_human_prompt(o: dict) -> bool:
    """사람이 직접 보낸 프롬프트인지 (도구 결과 제외)."""
    origin = o.get("origin") or {}
    if origin.get("kind"):
        return origin["kind"] == "human"
    content = (o.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    return isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "text" for c in content)


def collect_claude(claude_dir: Path, since: datetime, days: dict) -> int:
    if not claude_dir.is_dir():
        print(f"! Claude 기록 폴더가 없습니다: {claude_dir}", file=sys.stderr)
        return 0
    count = 0
    for file in claude_dir.glob("*/*.jsonl"):
        if datetime.fromtimestamp(file.stat().st_mtime) < since:
            continue
        title, cwd = "", ""
        per_day = {}  # date -> {"first": datetime, "prompts": n}
        with file.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("type") == "ai-title" and o.get("aiTitle"):
                    title = o["aiTitle"]
                if o.get("type") != "user" or o.get("isSidechain") or not o.get("timestamp"):
                    continue
                if not is_human_prompt(o):
                    continue
                cwd = o.get("cwd") or cwd
                try:
                    t = to_local(o["timestamp"])
                except ValueError:
                    continue
                if t < since:
                    continue
                d = per_day.setdefault(t.strftime("%Y-%m-%d"), {"first": t, "prompts": 0})
                d["first"] = min(d["first"], t)
                d["prompts"] += 1
        topic = Path(cwd).name if cwd else file.parent.name
        count += add_chats(days, per_day, title, topic, "claude")
    return count


def add_chats(days: dict, per_day: dict, title: str, topic: str, source: str) -> int:
    for date, d in per_day.items():
        days.setdefault(date, {"chats": [], "commits": []})["chats"].append({
            "time": d["first"].strftime("%H:%M"),
            "title": title or "제목 없는 세션",
            "topic": topic,
            "prompts": d["prompts"],
            "source": source,
        })
    return len(per_day)


def collect_codex(codex_dir: Path, since: datetime, days: dict) -> int:
    """Codex 대화: sessions/**/rollout-*.jsonl 에서 사용자 턴(task_started) 시각을, session_index.jsonl 에서 제목을 읽는다."""
    sessions = codex_dir / "sessions"
    if not sessions.is_dir():
        print(f"! Codex 기록 폴더가 없습니다: {sessions}", file=sys.stderr)
        return 0
    titles = {}
    index = codex_dir / "session_index.jsonl"
    if index.is_file():
        for line in index.open(encoding="utf-8", errors="replace"):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("id") and o.get("thread_name"):
                titles[o["id"]] = o["thread_name"]
    count = 0
    for file in sessions.rglob("*.jsonl"):
        if datetime.fromtimestamp(file.stat().st_mtime) < since:
            continue
        sid, cwd = "", ""
        per_day = {}
        with file.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                p = o.get("payload") or {}
                if o.get("type") == "session_meta":
                    sid, cwd = p.get("id", ""), p.get("cwd", "")
                    continue
                if o.get("type") != "event_msg" or p.get("type") != "task_started" or not o.get("timestamp"):
                    continue
                try:
                    t = to_local(o["timestamp"])
                except ValueError:
                    continue
                if t < since:
                    continue
                d = per_day.setdefault(t.strftime("%Y-%m-%d"), {"first": t, "prompts": 0})
                d["first"] = min(d["first"], t)
                d["prompts"] += 1
        topic = Path(cwd).name if cwd else "codex"
        count += add_chats(days, per_day, titles.get(sid, ""), topic, "codex")
    return count


def git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stdout.strip()


def collect_git(repos: list, since: datetime, days: dict) -> int:
    count = 0
    for repo in repos:
        try:
            top = git(repo, "rev-parse", "--show-toplevel")
        except (subprocess.CalledProcessError, FileNotFoundError):
            print(f"! git 저장소가 아닙니다: {repo}", file=sys.stderr)
            continue
        try:
            email = git(repo, "config", "user.email")
        except subprocess.CalledProcessError:
            email = ""
        log_args = ["log", "--all", "--no-merges", f"--since={since.isoformat()}", "--date=iso-strict",
                    "--pretty=format:%x1e%h%x1f%ad%x1f%s", "--numstat"]
        if email:
            log_args.append(f"--author={email}")
        name = Path(top).name
        for rec in filter(None, git(repo, *log_args).split("\x1e")):
            head, *stat = rec.split("\n")
            parts = head.split("\x1f")
            if len(parts) < 3:
                continue
            short, iso, subject = parts[0], parts[1], parts[2]
            add = dele = 0
            for s in stat:
                cols = s.split("\t")
                if len(cols) >= 2:
                    add += int(cols[0]) if cols[0].isdigit() else 0
                    dele += int(cols[1]) if cols[1].isdigit() else 0
            m = SUBJECT_RE.match(subject)
            ctype = m.group(1).lower() if m and m.group(1).lower() in TYPES else "etc"
            message = m.group(3) if ctype != "etc" and m.group(3) else subject
            t = to_local(iso)
            days.setdefault(t.strftime("%Y-%m-%d"), {"chats": [], "commits": []})["commits"].append({
                "time": t.strftime("%H:%M"), "hash": short, "repo": name, "type": ctype,
                "message": message, "add": add, "del": dele,
            })
            count += 1
    return count


def main():
    a = parse_args()
    n_days = max(1, a.days)
    since = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=n_days - 1)
    repos = [r.strip() for r in a.repos.split(",") if r.strip()]

    days = {}
    n_chats = 0 if a.no_claude else collect_claude(Path(a.claude_dir), since, days)
    n_codex = 0 if a.no_codex else collect_codex(Path(a.codex_dir), since, days)
    n_commits = 0 if a.no_git else collect_git(repos, since, days)
    for d in days.values():
        d["chats"].sort(key=lambda x: x["time"])
        d["commits"].sort(key=lambda x: x["time"])

    out = {"version": 1, "generatedAt": datetime.now(timezone.utc).isoformat(), "days": dict(sorted(days.items()))}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✔ {n_days}일 치 수집: Claude 대화 {n_chats}건, Codex 대화 {n_codex}건, 커밋 {n_commits}건 → {Path(a.out).resolve()}")
    print("  대시보드에서 [내 기록 올리기]로 이 파일을 선택하세요. 올리기 전에 내용을 한 번 확인하세요.")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
