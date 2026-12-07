"""수집기 공통: 시각 변환, 날짜별 기록 틀, 대화 세션을 대시보드 항목으로 바꾸기."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

# "아직 이해하지 못했거나 해결되지 않은" 대화의 신호.
# 프롬프트 원문은 PC 안에서만 검사하고, 결과는 개수만 내보낸다.
CONFUSED_RE = re.compile(
    r"이해(가|를)?\s?(안|잘 안|못)|모르겠|잘 모르|헷갈|다시 설명|쉽게 설명|무슨\s?(뜻|말)|뭔\s?(뜻|말)|"
    r"그게 뭐|뭐야\s?\?|뭐지|왜 (이렇게|그런|안)|아직도|여전히|그대로(야|네|인)|안\s?돼|안\s?됨|오류 아냐|에러(가|나)|"
    r"don'?t (get|understand)|confus|what do you mean|still (not|doesn|fail|broken)|doesn'?t work",
    re.IGNORECASE)


def to_local(ts: str) -> datetime:
    """ISO 시각 문자열을 로컬 시각(시간대 정보 없음)으로 바꾼다."""
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().replace(tzinfo=None)


def day_of(days: dict, date: str) -> dict:
    """날짜별 기록 틀을 돌려준다 (없으면 만든다)."""
    return days.setdefault(date, {"chats": [], "commits": []})


def read_jsonl(path: Path) -> Iterator[dict]:
    """JSONL 파일을 한 줄씩 읽는다. 깨진 줄은 건너뛴다."""
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def modified_since(path: Path, since: datetime) -> bool:
    return datetime.fromtimestamp(path.stat().st_mtime) >= since


def add_session(days: dict, since: datetime, sid: str, source: str, title: str, topic: str, prompts: list) -> int:
    """대화 세션 하나(prompts = [(시각, 글)])를 날짜별 대화 항목으로 바꿔 넣는다.
    우선순위 판단용으로 세션 전체의 프롬프트 수, 이어진 날 수, 막힘 신호 수를 함께 담는다."""
    if not prompts:
        return 0
    prompts.sort(key=lambda p: p[0])
    all_days = sorted({t.strftime("%Y-%m-%d") for t, _ in prompts})
    last_confused = bool(CONFUSED_RE.search(prompts[-1][1]))
    per_day = {}
    for t, text in prompts:
        if t < since:
            continue
        d = per_day.setdefault(t.strftime("%Y-%m-%d"), {"first": t, "prompts": 0, "confused": 0})
        d["prompts"] += 1
        d["confused"] += 1 if CONFUSED_RE.search(text) else 0
    last_day = all_days[-1]
    for date, d in per_day.items():
        day_of(days, date)["chats"].append({
            "id": f"{source}:{sid}",
            "time": d["first"].strftime("%H:%M"),
            "title": title or "제목 없는 세션",
            "topic": topic,
            "source": source,
            "prompts": d["prompts"],                       # 그날 보낸 프롬프트 수
            "totalPrompts": len(prompts),                  # 세션 전체 프롬프트 수
            "dayIndex": all_days.index(date) + 1,          # 세션이 이어진 지 며칠째인지
            "activeDays": len(all_days),                   # 세션이 이어진 날 수
            "confused": d["confused"],                     # 그날 막힘 신호가 있던 프롬프트 수
            "endedConfused": last_confused and date == last_day,  # 막힘 신호로 끝난 세션인지
        })
    return len(per_day)
