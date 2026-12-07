#!/usr/bin/env python3
"""
daily-worklog 수집기

Claude Code · Codex 대화 기록과 git 커밋을 모아 대시보드용 JSON(daily-log.json)을 만든다.
대화는 세션 제목, 시각, 프롬프트 수, 막힘 신호 개수만 담고 원문은 담지 않는다.

사용법:
    python collector/collect.py [--days 7] [--repos 경로1,경로2] [--out daily-log.json]
                                [--no-claude] [--no-codex] [--no-git]

Python 3.8 이상, 표준 라이브러리만 사용한다.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from worklog import claude_code, codex, git_log


def parse_args():
    p = argparse.ArgumentParser(description="AI 대화와 git 커밋을 모아 daily-worklog 대시보드용 JSON을 만든다.")
    p.add_argument("--days", type=int, default=7, help="며칠 치를 모을지 (기본 7)")
    p.add_argument("--repos", default=os.getcwd(), help="git 저장소 경로, 쉼표로 구분 (기본: 현재 폴더)")
    p.add_argument("--out", default="daily-log.json", help="결과 파일 (기본 daily-log.json)")
    p.add_argument("--claude-dir", default=str(claude_code.DEFAULT_DIR), help="Claude Code 기록 폴더")
    p.add_argument("--codex-dir", default=str(codex.DEFAULT_DIR), help="Codex 기록 폴더")
    p.add_argument("--no-claude", action="store_true", help="Claude Code 대화를 모으지 않음")
    p.add_argument("--no-codex", action="store_true", help="Codex 대화를 모으지 않음")
    p.add_argument("--no-git", action="store_true", help="커밋을 모으지 않음")
    return p.parse_args()


def main():
    a = parse_args()
    n_days = max(1, a.days)
    since = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=n_days - 1)
    repos = [r.strip() for r in a.repos.split(",") if r.strip()]

    days = {}
    n_claude = 0 if a.no_claude else claude_code.collect(Path(a.claude_dir), since, days)
    n_codex = 0 if a.no_codex else codex.collect(Path(a.codex_dir), since, days)
    n_commits = 0 if a.no_git else git_log.collect(repos, since, days)
    for d in days.values():
        d["chats"].sort(key=lambda x: x["time"])
        d["commits"].sort(key=lambda x: x["time"])

    out = {"version": 1, "generatedAt": datetime.now(timezone.utc).isoformat(), "days": dict(sorted(days.items()))}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✔ {n_days}일 치 수집: Claude 대화 {n_claude}건, Codex 대화 {n_codex}건, 커밋 {n_commits}건 → {Path(a.out).resolve()}")
    print("  대시보드에서 [내 기록 올리기]로 이 파일을 선택하세요. 올리기 전에 내용을 한 번 확인하세요.")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
