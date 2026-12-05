# code graph 인계 (2026-12-05)

phro-project 원본에 code graph 기능(`scripts/graph.py`)을 만든 세션의 인계 문서다. e-call 프로젝트의 세션이 이 기능을 실제 작업에 써 보면서 개선을 이어 가도록 쓴다.

## 1. 목표

- 프로젝트 작업을 이어 갈 때 두 질문에 싸게 답한다: 이 symbol을 고치면 무엇이 영향을 받는가(`impact`), 이 일을 하는 곳이 어디인가(`find`).
- graphify와 gortex의 장점만 가져온다. gortex에서는 exact 검색의 정확도와 짧은 응답을, graphify에서는 daemon 없는 구조, 문서 연결, community clustering, EXTRACTED/INFERRED 표시를 가져왔다.
- 기준은 token 효율, 연산 효율, AI 이해도다. graph 내용은 context에 미리 넣지 않는다. 모델이 조회할 때만 들어온다.

## 2. 지금 상태

| 항목 | 값 |
|---|---|
| main / origin | `bc8fa134` (push 완료, 2026-12-05) |
| 저장소 | `ThatsHoon/phro-project`, private으로 바꿈(2026-12-05) |
| 작업 브랜치 | `upgrade-uiux` = main |
| worktree | `C:/Users/hunje/phro-project/.claude/worktrees/upgrade-uiux` |
| plugin 버전 | 0.31.0 그대로(code graph는 버전을 올리지 않고 들어갔다) |
| 시험 | 123 files, 4055 tests, 0 failed (`bc8fa134`) |
| e-call 사본 | `C:/Users/hunje/phro-project_e-call`, 마지막 update는 `2029a906`까지라 graph.py가 아직 없다 |

## 3. 정해진 설계 (사용자 확정)

- 하는 일은 영향 조회와 개념 검색 둘이다. 시각화와 wiki 생성은 뺐고 community clustering은 남겼다.
- daemon 없음. checkout마다 SQLite 파일 하나를 사용자 cache 폴더(`%LOCALAPPDATA%/phro-project/graph`, 또는 `PHRO_GRAPH_DIR`)에 둔다. 저장소 안에는 아무것도 쓰지 않는다. 조회할 때 크기나 수정 시각이 바뀐 파일만 다시 index한다. LSP 보강은 포기했다.
- 상시 적용은 standing rule 한 줄과 조회 script다. SessionStart hook이 git checkout에서만 rule을 출력하고 background index를 띄운다. PreToolUse hook은 모델이 rule을 건너뛰는 것이 측정된 뒤에 추가한다.
- 문서는 LLM 없이 연결한다. heading은 section, backtick 안의 이름과 경로는 symbol이나 파일로 가는 link가 된다. Word, pdf, 한글 같은 문서는 plugin의 reader(`read.py convert`)로 text로 바꾼 뒤 같은 방식으로 읽는다. 변환은 background index에서만 하고 파일당 90초, 한 번에 180초까지다.
- parser는 Python이 `ast`, 그 밖(JS, TS, TSX, Go, Rust, Java)은 tree-sitter다. `graph.py setup`이 cache 옆 venv에 hash로 고정한 wheel을 설치한다.
- skill로 등록하지 않았다. 목록 비용과 호출 경쟁을 피하려는 것이다.
- 라이선스는 이 작업에서 따지지 않기로 했다(사용자 지시). REA와 rust-anything은 쓰지 않았다. 두 도구 모두 open source라 역공학이 필요 없었다.

## 4. 쓰는 법

`<copy>`는 프로젝트의 plugin 사본 폴더다. e-call에서는 `C:/Users/hunje/phro-project_e-call`.

```bash
python -I -X utf8 <copy>/scripts/graph.py impact <이름 | 경로::이름>
python -I -X utf8 <copy>/scripts/graph.py find "<이름 또는 단어들>"
python -I -X utf8 <copy>/scripts/graph.py status
python -I -X utf8 <copy>/scripts/graph.py index --full
python -I -X utf8 <copy>/scripts/graph.py setup
```

- exit code: 0 답함, 2 index가 아직 없음, 3 이름이 여러 symbol을 가리킴(후보를 출력), 4 일치 없음.
- 응답은 2,400자(약 600 token)에서 자른다.
- `impact`는 정의, subsystem, direct callers, 두 호출 거리까지의 범위, 닿는 test, 이름을 언급한 문서를 낸다. 이름만 맞은 caller에는 `(INFERRED: name match only)`가 붙는다.

## 5. 측정값

bench는 `C:/Users/hunje/research/graphify-vs-gortex/bench`에 있다. phro-project `2029a906` 사본(498 파일)과 query 20개(exact 이름 10, docstring을 바꿔 쓴 concept 10)이고, 정답 파일이 응답의 앞 5개 파일 안에 있는지를 센다.

| | exact 5위 안 | exact token 중앙값 | concept 5위 안 | concept token 중앙값 | index | 디스크 |
|---|---|---|---|---|---|---|
| graph.py | 10/10 | 132 | 8/10 | 300 | 9.9초 | 77 MB |
| gortex 0.64.12 | 10/10 | 282 | 7/10 | 2,558 | 31.9초 | 264 MB + daemon |
| graphify 0.9.126 (LLM 끔) | 10/10 | 1,832 | 4/10 | 1,864 | 54.3초 | 18.5 MB |
| grep | 8/10 | 305 | 2/10 | 416 | | |

- 다시 재는 명령: `bench/venv/Scripts/python -X utf8 bench/measure_phro.py <graph.py 경로>`(`PHRO_GRAPH_DIR=bench/out/phro-graph`). callers 대조는 `bench/callers.py`이고 gortex daemon을 먼저 띄워야 한다. 지금 daemon은 내려 둔 상태다.
- concept 8/10은 ranking weight를 이 10개 query에 맞춘 값이다. 처음 보는 query로 다시 재야 한다.
- standing rule은 이 저장소 경로로 87 token이다. script 전체 경로가 rule에 들어가서다.
- query 한 번은 약 0.4초다(Python 시작 두 번 포함).

## 6. e-call에서 먼저 할 일

1. `phro-project_e-call update`를 돌려 `bc8fa134`를 받는다. `C:/Users/hunje/phro-project_e-call/scripts/graph.py`가 생겼는지 본다.
2. e-call에 Python 말고 다른 언어 코드가 있으면 `graph.py setup`을 한 번 돌린다. 설치는 사용자의 yes가 있어야 한다.
3. 새 세션을 열어 두 가지를 본다.
   - 시작할 때 "Code graph, ..."로 시작하는 rule이 들어오는가
   - 함수를 고치는 작업에서 모델이 고치기 전에 `impact <이름>`을 스스로 실행하는가
4. 실제 작업 중에 `find`와 `impact` 답이 틀리거나 빠진 사례를 모은다. 사례마다 query, 기대한 답, 실제 출력을 적는다. 이것이 다음 개선의 입력이다.

## 7. 고칠 때의 규칙

- 사본에서 고치지 않는다. 사본의 변경은 원본으로 돌아가지 않는다. 수정은 원본 worktree(`C:/Users/hunje/phro-project/.claude/worktrees/upgrade-uiux`, 또는 원본에서 새로 딴 worktree)에서 하고, commit과 push 뒤 e-call에서 `update`로 받는다.
- 원본의 메인 checkout(`C:/Users/hunje/phro-project`)은 주인의 작업이 있어 branch를 바꾸지 않는다. main은 worktree에서 ref만 fast-forward한다(`git push . <branch>:main`).
- commit 제목은 `<gitmoji 코드> <종류>: <내용>` 형식이고, push는 사용자 지시가 있을 때만 한다.
- 고친 뒤에는 `python -I -X utf8 tests/run_tests.py -k test_graph`를 돌리고, ranking을 건드렸으면 5절의 측정을 다시 돌려 기준(exact 10/10, concept 7/10 이상, token 중앙값이 gortex 이하)이 유지되는지 본다.
- hook은 세션을 깨뜨리면 안 된다. `graph.py hook`은 어떤 실패에도 exit 0으로 조용히 끝나야 한다.

## 8. 남은 구현

1. 실제 세션에서 rule이 지켜지는지 확인(6절 3번). 건너뛰는 것이 측정되면 PreToolUse hook을 추가한다.
2. 처음 보는 concept query로 재측정하고 weight(문서와 test 0.6배, 파일당 2줄, exact 뒤 추가 3줄)가 과적합인지 본다.
3. Go, Rust, Java를 실제 파일로 검증한다. parser 경로만 있고 돌려 본 적이 없다. TS는 `find`만 확인했고 TS symbol의 `impact`는 고친 뒤 다시 돌리지 않았다.
4. index 크기(498 파일에 77 MB)를 줄인다. 어느 table이 큰지 아직 재지 않았다.
5. rule의 87 token을 줄인다. script 경로가 길어서다.
6. plugin 버전을 올린다(지금 0.31.0).

## 9. 알려진 한계

- Python과 TS/JS만 import를 따라 호출을 EXTRACTED로 잇는다. 그 밖의 언어와, receiver의 type을 모르는 method 호출은 이름으로만 이어 INFERRED다. 같은 이름 후보가 3개를 넘으면 잇지 않는다.
- gortex와의 callers 대조는 gortex 응답 parsing이 불완전했다. gortex edge 목록에서 읽은 10건이 모두 우리 결과에 있고 우리 쪽에만 나온 것은 grep으로 실제 호출임을 확인했다는 데까지만 말할 수 있다.
- 변환이 필요한 문서는 background index가 돌기 전에는 검색에 나오지 않는다.
- 실제 docx는 1개로만 확인했다.

## 10. 파일

- `scripts/graph.py`: 엔진과 hook
- `scripts/requirements-graph.txt`: tree-sitter 0.25.2와 grammar 6개, hash 고정
- `hooks/hooks.json`: SessionStart에 `graph.py hook` 추가
- `tests/test_graph.py`: test 9개
- `README.md`: 상시 비용, Skeleton, Code graph section
- 조사와 측정 기록: `C:/Users/hunje/research/graphify-vs-gortex/`(`report-2026-12-05.md`, `measure-2026-12-05.md`, `bench/`)
