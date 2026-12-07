"""Codex 대화 수집: ~/.codex/sessions/**/rollout-*.jsonl, 제목은 ~/.codex/session_index.jsonl"""
import sys
from datetime import datetime
from pathlib import Path

from .common import add_session, modified_since, read_jsonl, to_local

DEFAULT_DIR = Path.home() / ".codex"


def request_text(payload: dict) -> str:
    """사용자 메시지에서 사람이 쓴 요청만 꺼낸다. IDE 확장은 '## My request:' 뒤에 요청을 붙인다."""
    text = "\n".join(c.get("text", "") for c in payload.get("content", []) if isinstance(c, dict))
    if "## My request" in text:
        return text.split("## My request", 1)[1].split("\n", 1)[-1].strip()
    return "" if text.lstrip().startswith("<") else text.strip()


def load_titles(codex_dir: Path) -> dict:
    index = codex_dir / "session_index.jsonl"
    if not index.is_file():
        return {}
    return {o["id"]: o["thread_name"] for o in read_jsonl(index) if o.get("id") and o.get("thread_name")}


def collect(codex_dir: Path, since: datetime, days: dict) -> int:
    sessions = codex_dir / "sessions"
    if not sessions.is_dir():
        print(f"! Codex 기록 폴더가 없습니다: {sessions}", file=sys.stderr)
        return 0
    titles = load_titles(codex_dir)
    count = 0
    for file in sessions.rglob("*.jsonl"):
        if not modified_since(file, since):
            continue
        sid, cwd, prompts = "", "", []
        for o in read_jsonl(file):
            p = o.get("payload") or {}
            if o.get("type") == "session_meta":
                sid, cwd = p.get("id", ""), p.get("cwd", "")
                continue
            # 요청 글은 task_started 바로 뒤에 오므로, 글이 아직 없는 직전 턴에 붙인다
            if o.get("type") == "response_item" and p.get("type") == "message" and p.get("role") == "user":
                text = request_text(p)
                if text and prompts and not prompts[-1][1]:
                    prompts[-1] = (prompts[-1][0], text)
                continue
            # 사용자 턴 하나 = task_started 이벤트 하나
            if o.get("type") != "event_msg" or p.get("type") != "task_started" or not o.get("timestamp"):
                continue
            try:
                prompts.append((to_local(o["timestamp"]), ""))
            except ValueError:
                continue
        topic = Path(cwd).name if cwd else "codex"
        count += add_session(days, since, sid or file.stem, "codex", titles.get(sid, ""), topic, prompts)
    return count
