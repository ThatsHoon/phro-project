# 문서 리더 인계 (2026-12-05)

`read` 스킬의 문서 리더(`scripts/reader`)를 감사 계획부터 품질 잔여까지 이어 온 세션의 인계 문서다.
작업 기록 원문(SDD ledger)은 같은 폴더의 [2026-12-05-doc-reader-audit-ledger.md](2026-12-05-doc-reader-audit-ledger.md)에 그대로 옮겨 두었다.

## 1. 목표

- 모든 문서 유형을 하나의 가벼운 엔진으로 읽는다. 텍스트, 그림, 표, 차트, 도형(diagram)을 AI가 직접 읽고 이해하게 한다.
- 기준은 토큰 효율, 연산 효율, AI 이해도다. 표준 라이브러리만 쓰는 것은 목표가 아니다(사용자 확정, 2026-11-16).
- 형식 해독은 rea, craft-anything, rust-anything으로 역공학한다. 코드 양이나 크래시 위험을 설계 비용으로 치지 않는다.
- 라이선스는 MIT, BSD, Apache, MPL만 쓴다. mpp만 예외로 MPXJ(LGPL) 이식을 허락받았다.

## 2. 지금 상태

| 항목 | 값 |
|---|---|
| main / origin | `b38419e8` (push 완료) |
| 작업 브랜치 | `doc-reader-fail21` = main, origin에 push 완료 |
| worktree | `C:/Users/hunje/phro-project/.claude/worktrees/doc-reader-audit` |
| 플러그인 버전 | 0.30.0 (`05189c0d`), 설치본도 0.30.0 |
| 등록 형식 | `reader.FORMATS` 111개, `scripts/reader/formats` 96개 파일 |
| 시험 | 122 files, 4046 tests, 0 failed (b38419e8, 2026-12-05) |

설치본에는 0.30.0 뒤의 커밋 4개(`5161bdac` pdf 수식 줄, 시험 3개)가 없다. 다음 버전을 올릴 때 함께 들어간다.

## 3. 지나온 단계

1. **감사 계획 Wave 1** (2026-11-22, `docs/superpowers/plans/2026-11-22-doc-reader-audit-improvements.md`): 감사 보고서 6개를 기준으로 stream S1~S9를 병렬로 진행했다(전달, 차트, 시트, 한컴, 워드, 슬라이드, 도형, pdf, OCR·전자책). stream마다 독립 리뷰와 fix round를 거쳐 통합 브랜치로 병합했다.
2. **Wave 2와 최종 리뷰** (Task 21~27): 렌더러 표 형식(Merged 줄, 바깥 파이프), 포함 개체, VBA, 시간 한도(deadline), 차트 표 중복 제거를 했다. 최종 리뷰의 Important 5건을 고친 뒤 main `0f7f1598`, 버전 0.26.0으로 push했다.
3. **기능 묶음** (11-23~11-26): Read 토큰 어림 실측 보정, 포함된 Word·PowerPoint 문서를 통째로 읽기, hwpx OLE, RTF 수식, 한컴·ODF 스크립트와 대화상자, Numbers 차트 데이터, 이진 vsd Shape Data, 새 형식 추가(eml/msg, mht, mbox, fb2, vdx, chm, one, pst, hwp 3.x, OpenOffice 1.x, flat ODF, Excel 2~4)를 했다.
4. **코퍼스 실측** (r1·r3, 11-27~11-30): 실제 문서 약 1만 3천 개를 돌려 실패를 분류했다. unsupported에서 ok로 55개, damaged에서 ok로 32개가 바뀌었다. 배열 수식, 외부 참조, BIFF2~5 수식, pdf 음영(N-5), 기운 라벨(1-1), 한글 줄 잇기(1-2), 빈 메타파일(1-5)을 고쳤다.
5. **3군과 마무리** (12-04~12-05): keep 모음(588개)으로 옮긴 뒤 escape 범위를 넓히고(M2·M3·M9), 공백 없는 긴 단어를 끊었다. 버전 0.30.0을 push했다.
6. **품질 잔여** (12-05): pdf 수식 줄을 제목에서 뺐고, 그림 예산·xls 차트·deadline 시험을 보강했다(이번 세션 마지막 작업).

## 4. 시행착오에서 얻은 규칙

다음 세션이 같은 실수를 하지 않도록, 실제로 겪은 문제를 정리했다.

### 작업 방식
- Opus 서브에이전트에 fix round를 맡겼더니 같은 자리를 계속 맴돌았다(2026-11-22). 그 뒤로 사용자 지시에 따라 리더 구현과 수정은 서브에이전트 없이 직접 한다. 리뷰만 독립 컨텍스트로 맡긴다.
- 컨텍스트가 압축되면 기억이 사라진다. 진행 상황은 ledger 파일과 `git log`로 복구한다. 이 문서와 ledger 사본이 그 역할을 한다.
- 시간 한도 시험은 부하 때문에 자주 흔들렸다. wall-clock 대신 CPU 시간을 재고, 성능 코어 기준 한도를 쓰게 바꿨다(`c9fbf357`). 그래도 실패하면 단독으로 다시 돌려 부하 탓인지 가른다.

### 변이 검사(mutation test)
- tests는 자기 트리의 `scripts`를 `sys.path` 앞에 넣는다. 그래서 `scripts`만 복사한 변이는 늘 MISSED로 나온다. 변이 검사는 `git archive HEAD`로 scripts와 tests를 함께 풀고, `run_tests.py`를 `cwd=<그 트리>`로 돌려야 한다.
- Python `splitlines()`는 `\x1c`, `\x1d`, `\x1e`, `\x85`, `\u2028`에서도 줄을 끊는다. one.py처럼 이런 문자가 든 파일에서는 줄 번호가 어긋난다. 줄 위치는 `split("\n")`로 찾는다(2026-12-05에 one.py:111을 이렇게 다시 확인했다).
- `late()` 전수 결과(2026-12-05): 71곳 중 57곳은 deadline 시험이 잡고, 6곳은 형식별 시험이 잡고, 나머지 8곳은 새 시험으로 잡았다. 지금은 71곳 모두 어느 시험에 걸린다.

### Bash·편집 도구
- Bash 도구에서 따옴표 친 heredoc 안 Python의 백슬래시가 사라질 수 있다. `chr(92)`를 쓰거나 Edit 도구로 고친다.
- Edit 도구가 줄 끝 공백을 지울 수 있다(`"lns = L.lines"`가 `"lns =L.lines"`로 바뀐 사고가 있었다).
- Bash는 `export PATH=/usr/bin:$PATH`로 시작하고, Python은 `python -B -I -X utf8`로 돌린다. `cd` 대신 `git -C`를 쓴다.

### 리더 설계에서 틀렸던 것
- pdf 수식 판정: `Sm` 범주 전체를 수식으로 보니 `<목 차>`, `Classroom + Duolingo` 같은 진짜 제목까지 빠졌다. 두 글자 규칙은 `II`, `UE`를 잡았다. 그래서 연산자 집합과 "모두 대문자면 제외" 규칙으로 좁혔다.
- 긴 단어 끊기: footnote ref 안(`][^`)에서 끊기고, 글자마다 뒤로 훑느라 odt 시험이 135초 걸렸다. 또 escape가 붙은 rule 줄이 2,001자가 됐다. 해결은 rfind와 슬라이스, 그리고 줄마다 `_ESCAPABLE` 너비를 따로 둔 것이다.
- Read 토큰 어림: 처음 쓴 3 B/token이 틀렸다. 숫자 격자는 1.00 B/token이라 Read가 거절했다. 실측 30표본으로 `cache.line_tokens`를 고쳤다.
- BIFF4W: 표본 없이 정한 Ruling이 실물(OOo 시험 문서)과 달랐다. 표본 없이 정한 판정은 실물이 나오면 다시 본다.
- pdf "느린 문서"의 대부분은 리더 결함이 아니라 OCR 10개 동시 실행 경합이었다.

## 5. 남은 일

우선순위 순서다.

### 바로 할 수 있는 것
1. 버전을 0.30.1로 올려 `5161bdac`(pdf 수식 줄)를 설치본에 반영한다. push와 플러그인 업데이트는 사용자 지시가 있을 때만 한다.
2. 남은 판단거리:
   - L00146의 자간 넓힌 수식 줄 `F k r w d v`가 아직 제목으로 나온다. 자간 넓힌 제목과 가를 신호가 없다.
   - 사용자 결정: 문서 속성의 title을 `# title` 제목으로 둘지, Properties 줄로 옮길지(ledger 62줄). 템플릿에 남은 옛 제목이 문서 머리에 올 수 있다.
   - Ruling으로 닫았지만 다시 볼 수 있는 것: vsd chevron을 Mermaid 비대칭 모양으로 쓰기, master 이름 라벨 표시하지 않기.
   - deferred minor 목록은 ledger의 `minor (deferred)` 줄에 있다. 대부분 뒤 커밋(975a2d77, ad97eae0, ead62655 등)에서 이미 끝났으니, 손대기 전에 git log로 확인한다.

### 표본이 없어 보류한 것 (표본이 생기면 다시 판정)
- Hancell 내장 BIFF(BOF 0x1001): 공개 명세가 없고 표본이 둘뿐이다.
- WinSxS LZMS로 압축된 rtf: 공개 명세가 없고 구현은 LGPL wimlib뿐이다.
- Keynote 템플릿 media placeholder가 슬라이드에 보이는지 확인해야 한다.
- hwpx 비BMP 문자(N6), callout leader, 3단어 이상 범례, 히트맵·누적 막대가 음영 표로 읽히는 문제.
- BIFF2~4 EXTERNNAME과 tName 번호 공유.

### 목표 수준의 빈 곳
- 도형과 메타파일 명세를 역공학 우선으로 다시 확인한다(rea, craft-anything).
- pdfium을 엔진 안으로 다시 짓는다. 지금은 `bench/engines/phro-read-pdf/venv`의 pdfium을 쓴다. 이 venv는 절대 지우지 않는다.
- bench를 keep 모음 기준으로 다시 짓는다(`bench calibrate/qa`는 사용자 허락 없이 돌리지 않는다).

## 6. 작업 환경과 명령

- 코퍼스: `C:/Users/hunje/research/doc-corpus/keep` (588개), `manifest_keep.tsv`. 사용자의 실제 문서라서 절대 커밋하거나 외부로 보내지 않는다.
- 비교 도구 (`C:/Users/hunje/research/doc-corpus/tools`):
  - `outs.py <scripts> <manifest> <dest>`: 10 스레드로 돌며, pdf는 native와 pdfium 둘 다 돌린다.
  - `diff.py <dirA> <dirB>`
  - `conv.py <scripts> <src> <out> <engine>`
- 시험:
  - 파일 하나: `python -B -I -X utf8 tests/run_tests.py --file tests/<파일>.py`
  - 전체: `python -B -I -X utf8 tests/run_tests.py`. 약 10분 걸리므로 백그라운드로 돌린다.
- 병합: main은 어디에도 checkout돼 있지 않다. `git -C <worktree> fetch . doc-reader-fail21:main`으로 fast-forward만 한다. main checkout(`C:/Users/hunje/phro-project`, 브랜치 `doc-reader-bench`)에는 사용자 작업이 있으므로 건드리지 않는다.
- push: `gh auth switch --user ThatsHoon`을 먼저 한다. push는 사용자 지시가 있을 때만 한다.
- 커밋 제목은 `<gitmoji> <종류>: <내용>`. 종류는 Feat, Fix, Chore, Docs, Refactor, Secure 여섯 개만 쓴다.
- 코드 규칙(PHRO-LEAN): 주석을 달지 않는다(파일에 이미 있는 상수 끝 주석 꼴은 따름). LF 줄바꿈, 120자 이하.
- 금지:
  - `claude -p`, `read.py setup`, `rust-anything setup` 실행
  - llama-server나 ollama 중지
  - Defender 조작
  - 이름 없는 `git stash`(stash "r1"은 지우지 않음)
  - `rtf_lex.py` 수정
  - 허락 없는 설치
