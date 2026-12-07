"""git 커밋 수집과 커밋 유형 분류."""
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .common import day_of, to_local

TYPES = {"feat", "fix", "docs", "refactor", "test", "chore", "style", "perf", "build", "ci"}
SUBJECT_RE = re.compile(r"^(\w+)(\([^)]*\))?!?:\s*(.*)$")
# "feat:" 같은 접두어가 없을 때 메시지 낱말로 유형을 추정한다. 위에서부터 먼저 맞는 것을 쓴다.
KEYWORDS = [
    ("fix", r"fix|bug|hotfix|오류|버그|수정|고침|해결|에러"),
    ("test", r"test|테스트"),
    ("docs", r"docs?\b|readme|문서|주석|plan\.md|가이드"),
    ("refactor", r"refactor|cleanup|clean up|rename|리팩|정리|개선|분리|이동"),
    ("style", r"style|format|lint|스타일|포맷"),
    ("chore", r"chore|deps|bump|config|설정|의존성|빌드"),
    ("feat", r"feat|add|implement|create|support|new|추가|구현|연결|기능|도입|초안|생성|지원"),
]
KEYWORD_RES = [(t, re.compile(p, re.IGNORECASE)) for t, p in KEYWORDS]


def classify(subject: str, add: int, dele: int):
    """커밋 유형과 화면에 보일 메시지를 돌려준다."""
    m = SUBJECT_RE.match(subject)
    if m and m.group(1).lower() in TYPES:
        return m.group(1).lower(), m.group(3) or subject
    # "업무 정리 agent: 외부 API 연결"처럼 콜론 앞이 작업 이름이면 뒷부분만 본다
    body = subject.split(":", 1)[1] if ":" in subject else subject
    for ctype, rx in KEYWORD_RES:
        if rx.search(body):
            return ctype, subject
    # 낱말로도 모르면: 지운 줄 없이 추가만 했으면 새 작업(feat)으로 본다
    return ("feat" if add > 0 and dele == 0 else "etc"), subject


def git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stdout.strip()


def parse_numstat(lines: list):
    add = dele = 0
    for s in lines:
        cols = s.split("\t")
        if len(cols) >= 2:
            add += int(cols[0]) if cols[0].isdigit() else 0
            dele += int(cols[1]) if cols[1].isdigit() else 0
    return add, dele


def collect(repos: list, since: datetime, days: dict) -> int:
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
            log_args.append(f"--author={email}")  # 내 커밋만
        name = Path(top).name
        for rec in filter(None, git(repo, *log_args).split("\x1e")):
            head, *stat = rec.split("\n")
            parts = head.split("\x1f")
            if len(parts) < 3:
                continue
            short, iso, subject = parts[0], parts[1], parts[2]
            add, dele = parse_numstat(stat)
            ctype, message = classify(subject, add, dele)
            t = to_local(iso)
            day_of(days, t.strftime("%Y-%m-%d"))["commits"].append({
                "time": t.strftime("%H:%M"), "hash": short, "repo": name, "type": ctype,
                "message": message, "add": add, "del": dele,
            })
            count += 1
    return count
