# daily-worklog

AI와 나눈 대화와 커밋에서 오늘 한 일을 자동으로 정리하는 대시보드입니다. Claude Code, Codex, git 기록을 모읍니다.

- **모으기**: Claude Code·Codex 대화 세션과 git 커밋을 날짜별로 모읍니다. 대화 원문은 모으지 않고 제목, 시각, 프롬프트 수만 담습니다.
- **우선순위**: 여러 번 이어진 대화는 높게, 한 번 묻고 끝난 질문은 낮게 매깁니다.
- **추가 검토**: 막힘 신호가 있었거나 직접 표시한 대화를 따로 모아 둡니다.
- **AI 요약**: 하루를 한 줄 결론과 항목 3~5개로 요약합니다.
- **팀 공유**: Claude Artifact로 올려 팀원끼리 서로의 기록을 봅니다.

## 구조

```
daily-worklog/
├── collector/             # 내 PC에서 돌리는 수집기 (Python 3.8+, 표준 라이브러리만 사용)
│   ├── collect.py         #   실행 진입점: 기록을 모아 daily-log.json을 만든다
│   └── worklog/
│       ├── common.py      #   시각 변환, 날짜별 기록 틀, 우선순위·막힘 신호 계산
│       ├── claude_code.py #   Claude Code 대화  (~/.claude/projects)
│       ├── codex.py       #   Codex 대화        (~/.codex/sessions)
│       ├── git_log.py     #   git 커밋과 커밋 유형 분류
│       └── archive.py     #   로컬 보관소(~/.daily-worklog) 저장, 업무 일지 Markdown
├── dashboard/             # Claude Artifact로 올리는 대시보드 (빌드 없음)
│   ├── index.html
│   ├── style.css
│   └── app.js
└── docs/
    └── plan.md            # 설계와 결정 사항
```

## 사용법

```bash
# 1. 최근 7일 기록 모으기 (저장소는 쉼표로 여러 개 지정 가능)
python collector/collect.py --days 7 --repos C:\work\repo1,C:\work\repo2

# 2. daily-log.json을 열어 공유해도 되는 내용인지 확인
# 3. 대시보드의 [내 기록 올리기]로 파일 올리기
```

| 옵션 | 설명 |
|---|---|
| `--days N` | 며칠 치를 모을지 (기본 7) |
| `--repos 경로,...` | 커밋을 모을 git 저장소 (기본: 현재 폴더). 저장소의 `user.email`로 내 커밋만 모읍니다 |
| `--out 파일` | 결과 파일 (기본 `daily-log.json`) |
| `--no-claude` / `--no-codex` / `--no-git` | 해당 기록을 모으지 않음 |
| `--archive-dir 폴더` / `--no-archive` | 로컬 보관소 위치 (기본 `~/.daily-worklog`) / 보관소에 쓰지 않음 |
| `--import-db 파일` | 수집은 하지 않고, db 문서에서 대시보드에서 만든 요약과 검토 상태만 보관소로 가져옴 |

## 로컬 보관소 (원본)

수집할 때마다 `~/.daily-worklog/`에 날짜별로 쌓입니다. 이 파일들이 원본이고, 지우지 않고 계속 쌓습니다.

```
~/.daily-worklog/
├── days/2026-12-07.json   # 그날 기록 원본 (대화·커밋·요약)
├── days/2026-12-07.md     # 사람이 읽는 업무 일지 (요약 → 추가 검토 → 우선순위별 대화 → 커밋)
└── reviews.json           # 추가 검토 상태
```

- 같은 날짜를 다시 수집하면 대화와 커밋은 새로 바뀌고, 요약은 대화·커밋 목록이 그대로일 때만 남습니다.
- 저장소 밖에 있어서 git에 올라가지 않습니다.

## 데이터 흐름

```
[각자 PC] collector/collect.py ──► ~/.daily-worklog/  (원본, 계속 쌓임)
   │                                  ▲ 요약·검토 상태 가져오기 (--import-db)
   ▼  [내 기록 올리기] 또는 Claude Code가 db에 저장
[Artifact db] logs/{사용자 id}: days(최근 30일) · reviews   (팀 공유용 사본)
   ▼
[dashboard] 사람·날짜 선택 → 우선순위 · 추가 검토 · AI 요약
```

## 개인정보

- 대화 원문은 PC 밖으로 나가지 않습니다. 막힘 신호도 PC 안에서 원문을 검사하고 **개수만** 올립니다.
- 올린 기록은 대시보드를 볼 수 있는 팀원 모두가 봅니다. 커밋 메시지와 저장소 이름에 민감한 내용이 없는지 확인하고 올리세요.
