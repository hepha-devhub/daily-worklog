"""Claude Code 대화 수집: ~/.claude/projects/*/*.jsonl"""
import re
import sys
from datetime import datetime
from pathlib import Path

from .common import add_session, modified_since, read_jsonl, to_local

DEFAULT_DIR = Path.home() / ".claude" / "projects"
TAG_BLOCK_RE = re.compile(r"<([a-zA-Z_-]+)[^>]*>.*?</\1>", re.DOTALL)


def is_human_prompt(o: dict) -> bool:
    """사람이 직접 보낸 프롬프트인지 (도구 결과 제외)."""
    origin = o.get("origin") or {}
    if origin.get("kind"):
        return origin["kind"] == "human"
    content = (o.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    return isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "text" for c in content)


def prompt_text(o: dict) -> str:
    """사용자 메시지에서 사람이 쓴 글만 꺼낸다 (IDE·시스템 태그 제거)."""
    content = (o.get("message") or {}).get("content")
    if isinstance(content, list):
        content = "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    return TAG_BLOCK_RE.sub("", content or "").strip()


def collect(claude_dir: Path, since: datetime, days: dict) -> int:
    if not claude_dir.is_dir():
        print(f"! Claude 기록 폴더가 없습니다: {claude_dir}", file=sys.stderr)
        return 0
    count = 0
    for file in claude_dir.glob("*/*.jsonl"):
        if not modified_since(file, since):
            continue
        title, cwd, prompts = "", "", []
        for o in read_jsonl(file):
            if o.get("type") == "ai-title" and o.get("aiTitle"):
                title = o["aiTitle"]
            if o.get("type") != "user" or o.get("isSidechain") or not o.get("timestamp"):
                continue
            if not is_human_prompt(o):
                continue
            cwd = o.get("cwd") or cwd
            try:
                prompts.append((to_local(o["timestamp"]), prompt_text(o)))
            except ValueError:
                continue
        topic = Path(cwd).name if cwd else file.parent.name
        count += add_session(days, since, file.stem, "claude", title, topic, prompts)
    return count
