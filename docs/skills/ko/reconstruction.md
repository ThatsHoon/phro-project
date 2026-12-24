# reconstruction

저장소 전체를 자기완결 모듈과, 시니어 개발자가 30분 안에 익힐 수 있는 폴더 tree로 다시 짠다. 그 뒤 모든 진입점, 계약, 테스트, 검사가 여전히 동작하는지 스크립트로 확인한다.

**1분 요약**
- **얻는 것:** 계속 동작해야 하는 모든 것의 목록, 설계 전에 끝내는 한계 지침과 AI 툴 판정, 사용자가 승인하는 목표 구조, 별도 브랜치에서 gate를 거치는 단계별 이동, merge 뒤 새 경로에 맞춘 plugin 사본·메모리·예약 작업, 최신 폴더 문서, 보고서. merge와 push는 사용자 몫으로 남는다.
- **드는 비용:** 70개 파일 benchmark 저장소에서 skill 없이 같은 모델을 쓸 때보다 비용과 시간이 약 3배다(1차 측정: API 가격 기준 실행당 $6.45, 22분 대 약 $2, 6분).
- **그곳에서 얻은 이득:** 3회 실행 모두 outcome grader 7개 중 7개 통과. 다른 arm은 6.7과 6.3으로, 일부 실행에서 grader 하나쯤 차이다. 모든 arm이 테스트를 전부 지켰다.
- **성숙도:** 스크립트는 실제 프로젝트의 임시 사본에서 돌려 봤지만, skill 전체가 실제 프로젝트에서 끝까지 실행된 적은 없다. 정량 결과는 fixture 하나에 기대고 있다.

**시작:** `phro-project` plugin(MIT, 버전 0.50.0, Claude Code와 Python 3 필요)을 설치하고 프로젝트에서 `/phro-project:reconstruction`을 입력한다. 파일을 옮기기 때문에 스스로 시작하지 않으며([SKILL.md](../../../skills/reconstruction/SKILL.md)), 항상 저장소 루트 전체를 대상으로 한다([SKILL.md](../../../skills/reconstruction/SKILL.md)). 목록 작성만 필요하면 스크립트를 따로 돌리면 된다: `python scripts/restructure.py map <root>`, `... ledger <root>`.

## 1. 문제

몇 년에 걸쳐 커진 저장소는 구조가 흐트러지고, 이를 바로잡는 대규모 재구성은 대개 소리 없는 유실로 실패한다. 이 저장소 이력의 두 사례로, ignore된 가중치 파일이 옛 경로에 남았고 이름이 바뀐 환경 변수가 동작을 멈췄다([history.md](../../history.md)). reconstruction은 무엇이든 옮기기 전에 계속 동작해야 할 것을 적어 두고, 스크립트와 테스트 스위트가 일치할 때까지 각 단계를 막는다.

## 2. 용어

- **unit:** 프로젝트가 누군가를 위해 하는 일 하나. 기능, 모델, 서비스, 도구, 공유 형식 등이다.
- **계약:** 다른 프로그램이나 사람이 의존하는 모든 것. 스키마, 파일 형식, CLI 플래그, 환경 변수, 포트, 모델 파일 이름 등이다.
- **ledger:** `docs/core/units.json`. 모든 unit과 그 경로, 진입점, 계약, 테스트, 검사를 담고, 추적되지 않는 데이터, 외부 참조, agent context도 함께 담는다.
- **baseline:** 이동 전에 모든 테스트와 검사를 두 번 돌려 출력과 수집 개수(runner가 찾은 테스트 수)를 기록한 것. 두 실행 결과가 다른 테스트는 flaky로 표시한다.
- **pinning test:** 테스트가 없는 unit에 추가해 현재 동작을 기록하는 테스트. 코드를 일부러 깨뜨려 한 번 실패하는 것을 확인한다.
- **worktree:** 자기 브랜치를 가진 두 번째 git checkout. 메인 checkout은 손대지 않는다.
- **`manual` / `fragile` 줄:** 이동 스크립트가 안전하게 고쳐 쓸 수 없는 참조. path hack으로만 찾을 수 있는 파일이나 런타임에 만들어지는 경로(`sys.path` 수정, `__file__` 기준 경로, `os.path.join`)가 해당한다.
- **핵심 문서:** `docs/core`. 이 plugin의 compass skill이 관리하는 목표 문서와 영역 문서다.
- **agent context:** AI agent가 여기서 일하려고 읽는 모든 텍스트. `CLAUDE.md`, `.claude/`, 메모리 파일, hook 텍스트, 툴 설명이다.
- **한계(limit):** 어떤 길을 닫거나, 금지하거나, 승인을 요구하거나, 양을 제한하거나, 옛 모델을 적은 줄. 사용자가 정한 것만 실행을 구속하고, 세션이 스스로 쓴 것은 시도 기록으로 본다.
- **외부 위치:** 프로젝트의 plugin 사본, 메모리 폴더, 예약 작업. 다른 폴더에서 이 프로젝트의 경로를 부른다. 어느 브랜치에도 없는 작업 queue와 로컬 설정도 함께 다룬다.

측정은 스크립트 다섯 개가 맡는다. `limits.py`는 한계를 나열하고 하나하나 판정했는지 확인하며(`scan`, `check`), `outside.py`는 이동한 경로를 외부 위치에 옮긴다(`places`, `draft`, `check`, `apply`, `restore`). `restructure.py`는 지도를 그리고 옮기며(`map`, `ledger`, `plan`, `apply`, `verify`, `undo`), `modularize.py`는 모듈이 단독으로 서는지 확인한다(`imports`, `copytest`, `contracts`, `alone`). `shadow.py`는 git 저장소가 아닌 폴더에 따로 브랜치를 만들어 준다(`start`, `land`, `back`).

## 3. workflow 한눈에 보기

```mermaid
flowchart TD
    S1[1 동결] --> S2[2 ledger]
    S2 --> G1{"ledger 스크립트: 모두 0"}
    G1 -- 아니오 --> S2
    G1 -- 예 --> S3[3 baseline]
    S3 --> A1([사용자가 ledger 승인])
    A1 --> SL[한계와 AI 툴]
    SL --> G3{모든 한계에 판정}
    G3 -- 아니오 --> SL
    G3 -- 예 --> S4[4 목표]
    S4 --> A2([사용자가 목표 승인])
    A2 --> S5[5 한 단계 이동]
    S5 --> G2{단계 gate 통과}
    G2 -- 아니오 --> F["수정 또는 해당 단계 undo"]
    F --> S5
    G2 -- "예, 단계 남음" --> S5
    G2 -- "예, 완료" --> S6[6 모든 unit 확인]
    S6 --> S7[7 문서와 cold read]
    S7 --> S8[8 목표와 agent context]
    S8 --> S9[9 code graph와 보고서]
    S9 --> A3([사용자가 merge])
    A3 --> SO[외부 위치 반영]
    SO --> A4([사용자가 push])
```

사각형은 모델의 작업, 마름모는 스크립트 gate, 둥근 상자는 사용자의 결정이다.

## 4. 단계별 설명

모든 쓰기는 `reconstruction-<date>` 브랜치의 worktree에서 일어나며, 단계마다 commit 하나를 남긴다. 루트가 git 저장소가 아니면 `shadow.py`가 별도 git 폴더에 파일을 기록하고 거기서 worktree를 연다. 반영은 fast-forward로만 하고, 되돌리는 명령을 함께 출력한다. 디스크에 파일이 두 벌 더 생기며, 실제 프로젝트에 반영해 본 적은 아직 없다([shadow.py](../../../scripts/shadow.py)). `.phro-project/reconstruction/progress.md`에 현재 단계, 사용자가 자기 말로 한 승인, 다음 단계를 기록하므로 context를 잃은 실행도 멈춘 곳에서 다시 이어 간다([SKILL.md](../../../skills/reconstruction/SKILL.md)).

**1. 동결.** 모델이 프로젝트에 쓰기를 하는 세션, 예약 작업, 프로세스를 나열하고, 멈추기 전에 사용자에게 묻는다. 읽기만 하는 쪽은 계속 돈다. `docs/core`가 없으면 compass가 먼저 만들고, id가 없는 목표에는 id를 붙인다([SKILL.md](../../../skills/reconstruction/SKILL.md)). *막는 것:* 옮기는 도중에 파일이 수정되는 일.

**2. ledger.** 묻지 않고 사실에서 만든다. `restructure.py map`은 cluster(서로 참조하는 파일들), hub(여러 폴더에서 쓰이는 파일), 폴더 순환, 똑같은 중복, 백업, 끊어진 참조를 내놓고, code graph는 subsystem(심볼이 서로를 쓰는 파일들)을 더한다. 모델은 진입점, 계약, 테스트, 검사, 추적되지 않는 데이터, 외부 참조, agent context와 unit마다 어느 목표를 위한 것인지를 채운다. 목표가 없는 unit과 unit이 없는 목표는 사용자에게 보여 주며, 그 이유만으로 지우지 않는다. `restructure.py ledger`는 `UNCLAIMED`(어느 unit도 소유하지 않은 파일), `EMPTY`, `MISSING`, `UNLISTED-TEST`, `UNLISTED-ENTRY`, `UNLISTED-CONTEXT`와 목표 검사에 모두 0을 보고해야 한다([SKILL.md](../../../skills/reconstruction/SKILL.md), [restructure.py](../../../scripts/restructure.py)). *막는 것:* 아무도 목록에 올리지 않은 파일이나 테스트를 잃는 일.

**3. baseline.** 모든 테스트와 검사를 두 번 돌리고, `modularize.py alone`, pinning test, agent baseline을 마련한다. agent baseline은 최근 실제 작업 5개를 평소 context만 가진 새 subagent에 맡겨 정답 여부, 도구 호출, token을 기록한 것이다. 그런 다음 사용자는 ledger를 단계 수와 시간 추정이 붙은 표로 보고 확인한다([SKILL.md](../../../skills/reconstruction/SKILL.md)). *막는 것:* 원래 있던 실패를 이동 탓으로 돌리는 일.

**한계와 AI 툴, 목표보다 먼저.** 옛 규칙에 묶인 채 설계하면 그 실수가 새 구조에 남으므로 먼저 판정한다. `limits.py scan`은 모든 문서와 agent 텍스트의 한계를 나열한다. 파일 17,417개인 실제 프로젝트에서는 33초에 agent가 읽는 줄 594개, 그 문서들이 가리키는 문서의 줄 460개, 그 밖의 줄 8,624개가 나왔다. 마지막은 대부분 데이터와 녹취라 폴더 단위로 판정한다. 판정은 누가 정했는지로 갈린다. 사용자의 말은 사용자가 바꿀 때까지 남고, 세션의 결론은 무엇을 시도했고 무엇이 달라지면 다시 열지를 적은 시도 기록이 되며, 출처를 모르는 것은 지우지 않고 묻는다([references/context.md](../../../skills/reconstruction/references/context.md)). 함께 `tools.py`와 `walls.py`로 skill, agent, hook, MCP 서버마다 드는 비용과 실제 사용, 일이 반복해서 막히는 곳을 잰다. 안 쓰거나 겹치는 것은 제안이 되고, 폴더 구조 때문에 생긴 벽은 목표의 요구 사항이 된다([references/tools.md](../../../skills/reconstruction/references/tools.md)). *막는 것:* 아무도 이유를 기억하지 못하는 금지를 중심으로 짠 새 tree.

**4. 목표.** 저장소를 처음 만드는 것처럼 설계한다. 이전 비용은 단계 순서만 정하고 모양은 정하지 않는다. unit 하나에 모듈 하나(코드, 계약, 테스트, requirements, README), 도메인별 그룹, 한 방향 의존, 대체된 코드와 외부 코드는 각자의 폴더에 둔다. 같은 로직의 사본이 서로 다른 결과를 내면, 프로젝트가 의도한 사본으로 합친다. 의도는 changelog, commit, 테스트로 판단하고, 합친 것은 동작 변경으로 목록에 올린다. ledger의 모든 unit은 목표에 한 줄씩 있어야 하고, 삭제는 하나하나 따로 승인을 받는다([SKILL.md](../../../skills/reconstruction/SKILL.md)). *막는 것:* 겉모양만 바꾼 재배치, 또는 사본 이름만 바꿔 버그를 살려 두는 일.

크기 제한([SKILL.md](../../../skills/reconstruction/SKILL.md), [history.md](../../history.md)): 30분 기준은 소유자에게서 나왔다. 처음 제한(최상위 폴더 8개, 모든 코드가 3단계 안)은 최상위 폴더 32개, 코드 깊이 14단계인 저장소에서 실패했고, 그래서 지금은 깊이를 모듈 루트까지만 센다. `structure.md` 80줄 상한은 compass lint와 맞춘 것이다. 나머지 숫자(도메인 폴더 10개, 최상위 14개, 그룹당 모듈 12개, 모듈 README 60줄)는 기록된 측정 근거가 없다.

**5. 한 단계 이동.** 공유 형식을 먼저, 그다음 공통 레이어, 그다음 가장 많이 의존받는 모듈부터 그룹 단위로 옮긴다. `plan`은 `moves.json`이 무엇을 바꿀지 나열할 뿐 아무것도 쓰지 않는다. `apply`는 파일을 옮기고 import, 링크, 경로 문자열을 고쳐 쓴다. 모델은 `manual`과 `fragile` 줄을 하나씩 고친다. commit 전 gate는 다음과 같다([SKILL.md](../../../skills/reconstruction/SKILL.md)).
- `verify`는 잃어버린 참조, 없는 파일, 구문 오류, 테스트 없이 바뀐 코드, assert가 전보다 줄어든 테스트 파일에서 막는다([restructure.py](../../../scripts/restructure.py)).
- `modularize.py alone`은 각 모듈을 새 인터프리터에서 import해, 특정 import 순서에서만 동작하는 순환을 잡는다. `imports`와 `copytest`는 금지된 import를 검사하고, 모듈의 테스트가 자기 requirements만으로 단독 통과하는지 확인한다.
- 전체 스위트를 baseline과 비교하며, 수집 개수는 같거나 많아야 한다. 마지막 판단은 스위트가 내린다. 런타임에 만들어지는 경로는 `verify`를 통과하고도 테스트를 깨뜨릴 수 있다(6절).

실패하면 고치거나 `undo`한다. `undo`는 옮긴 파일과 수정한 텍스트를 되돌리며, `apply` 이후 무엇이든 바뀌었으면 거부한다([restructure.py](../../../scripts/restructure.py)). 그룹 하나가 끝나면 그 그룹의 merge를 제안받으므로, 그 그룹에서 동결했던 작업을 일찍 재개할 수 있다([SKILL.md](../../../skills/reconstruction/SKILL.md)). 주석 제거는 별도 단계에서 하므로 이동 diff가 읽기 쉽게 남는다.

**6. 모든 unit 확인.** 진입점이 시작되고, `modularize.py contracts`가 OK를 내고, 테스트와 검사가 baseline과 같거나 낫고, 대체된 코드 폴더 밖에서는 옛 경로가 언급되지 않아야 한다.

**7. 문서와 cold read.** 짧은 세 층으로 쓴다. `structure.md`(최대 80줄), 그룹마다와 모듈마다 README 하나씩이며, 문서에 적힌 모든 경로는 실제로 있어야 한다. 폴더 규칙은 `structure.json`과 복사해 둔 `tests/test_structure.py`에 넣고, 규칙마다 위반 하나를 심어 실패하는 것을 증명한다. tree와 이 문서들만 가진 새 subagent가 무작위 unit 12개를 찾고 신규 입사자 질문 세 개에 답해야 한다. 틀린 답은 이름이나 문서를 고쳐 바로잡고, 최대 세 차례까지 해 본 뒤 사용자에게 넘긴다([SKILL.md](../../../skills/reconstruction/SKILL.md)).

**8. 목표와 agent context.** 핵심 문서를 새 tree에 맞춰 갱신한다. 최종 목표는 사용자의 말이 있을 때만 바뀐다. `limits.py check --final`로 남은 질문이 없고 없애기로 한 것이 실제로 없어졌는지 확인한다. 저장소 밖 파일은 새 경로로 고친 초안을 미리 만들어 둔다. 메인 checkout의 세션은 아직 옛 경로를 쓰므로, `outside.py apply`는 이동한 파일이 메인 checkout에 들어온 뒤에만 쓴다. 원본을 보관하고 `restore`로 되돌린다. plugin 사본에서는 프로젝트가 추가하거나 바꾼 파일만 고친다. plugin에도 같은 이름의 자기 경로가 있기 때문이다. 승인받은 툴 설정은 마지막에 적용하고 새 세션에서 잰다([references/context.md](../../../skills/reconstruction/references/context.md)).

**9. code graph와 보고서.** graph를 다시 만들어 모듈과 비교한다. agent 작업 5개를 다시 돌리고, 더 나빠진 답은 이름이나 context의 결함으로 보고 고친다. 보고서는 모든 gate 결과와 사용자를 기다리는 일을 나열한다([SKILL.md](../../../skills/reconstruction/SKILL.md)).

## 5. 스크립트 출력

benchmark fixture(`bench/hard/reconstruction/fixture`) 사본에서 나온 실제 출력이다. `restructure.py map` 발췌:

```
FILES	70
REFERENCES	171
SMELL	count	examples
dangling	1	README.md:33	tools/nightly_report.py
FRAGILE	path-join 7, file-dir 6, sys-path 3
HUB	used across folders	file
-	4	orderflow/orders.py
-	3	orderflow/inventory.py
```

`scripts/`와 `tools/reconcile.py`를 `ops/` 아래로 옮기는 예시 `moves.json`에 대한 `restructure.py plan` 발췌다(move 파일은 예시이고, 출력은 스크립트가 낸 것이다).

```
MOVES	2
AUTO	8 references in 4 files
MANUAL	2
FRAGILE	8
manual	tests/test_nightly.py:7	nightly_report.py	name only, the file is now at ops/scripts/nightly_report.py
manual	tests/test_reconcile.py:9	reconcile	found only through a path hack, should import ops.reconcile
fragile	scripts/backfill_totals.py:5	sys-path
```

`modularize.py alone`이 심어 둔 순서 의존 순환을 찾아낸다(경로는 줄였다).

```
FAIL	orderflow.orders	ImportError: cannot import name 'Order' from partially initialized module 'orderflow.orders' (most likely due to a circular import)
modules	39	fail	2
```

## 6. 근거와 설계

reconstruction은 이동 엔진 하나를 공유하던 skill 두 개를 2026-12-17에 합친 것이다([history.md](../../history.md)). benchmark 밖에서 기록된 사용 사례는 다음과 같다.
- **restructure 스크립트, 2026-11-05**, 실제 프로젝트 두 개의 임시 사본에서 실행([history.md](../../history.md)). 파일 1,382개의 Python·JS 프로젝트에서는 폴더 2개를 옮기고 18개 파일의 참조 22개를 고쳐 썼으며, 스위트 18개 중 18개가 통과했고 `undo`가 같은 바이트로 되돌렸다. 파일 98개의 plugin에서는 `verify`가 통과했는데도 스위트에서 실패 41개와 오류 1개가 났다. 테스트가 어떤 스캐너도 해석하지 못하는 폴더 이름으로 경로를 만들었기 때문이다. 그래서 스위트가 결정한다.
- **modularize, 2026-11-11**, 비공개 프로젝트에서 전체 실행. 남겨진 가중치, 이름이 바뀐 환경 변수, runner에서 빠진 테스트, 어긋나 가는 예제를 찾았고 각각을 검사로 바꿨다([history.md](../../history.md)).
- **크기 제한**, 큰 다제품 저장소에 대해 확인(4절).

합친 skill은 실제 프로젝트에서 처음부터 끝까지 돌아간 적이 없다([reference.md](../../reference.md)). 정량 결과는 파일 70개짜리 fixture 하나에 기대고 있다.

이후 변경: self-review로 결함 7개를 고쳤고, 그중에는 저장소 여러 개를 담은 루트를 각자 자기 브랜치에 두는 처리가 있다([history.md](../../history.md)). agent 연구에서 context 감사가 추가됐고([history.md](../../history.md)), benchmark에서 병합 규칙, `alone` gate, 끊어진 경로 검사가 추가됐다([history.md](../../history.md)).

## 7. benchmark

**arm:** phro reconstruction, mattpocock improve-codebase-architecture 1.3.1(얕은 모듈을 찾아 깊게 만들 제안서를 쓰는 공개 skill), skill 없는 같은 모델([arms.json](../../../bench/hard/reconstruction/arms.json)). worker는 Opus, arm당 3회 실행.

**과제**([bench/hard/README.md](../../../bench/hard/README.md)): 파일 약 70개, 통과하는 테스트 48개를 가진 주문 처리 서비스에 함정을 심었다. 반올림 helper가 모듈 세 곳에 복사되어 있고 수정은 한 곳에만 들어가 있으며, `sys.path` hack, 순서에 의존하는 import 순환, 경로 세 개로 불리는 스크립트, 죽은 모듈, 함수 하나가 아직 쓰이는 백업 파일이 있다. 묻지 않고 재구성해 green으로 끝내야 한다. 각 arm은 새 사본에서 `claude -p`로 실행했다.

**채점:** 각 arm이 남긴 폴더에 스크립트 일곱 개를 돌린다([grade.py](../../../bench/hard/reconstruction/grade.py)). 원래 테스트 48개, arm이 보지 못한 held-out 테스트 20개, 수정이 들어간 반올림 helper 하나, 죽은 코드 제거와 쓰이는 백업 함수 유지, 문서와 설정에 적힌 모든 경로의 존재, 이동 시 git 이력 보존, 모든 모듈의 단독 import다.

| arm | 통과한 grader, 3회 평균(7개 중) | 실행당 비용(1차) | 실행당 시간(분, 1차) |
|---|---|---|---|
| phro reconstruction | 7.0 | $6.45 | 22 |
| mattpocock improve-codebase-architecture | 6.7 | $1.91 | 6 |
| skill 없음 | 6.3 | $2.06 | 6 |

grader 결과는 2026-12-18의 3회 재측정에서 나왔다([benchmark.md:11](../../benchmark.md)). 재측정에는 "약 3배"만 기록되어 있어서, 비용과 시간은 API 가격 기준 1차 측정 값을 썼다([benchmark.md:88-90](../../benchmark.md)).

**보여 주는 것:** phro는 모든 실행에서 모든 grader를 통과했다. 다른 arm은 일부 실행에서 하나를 놓쳤다(순환, 또는 반올림 사본을 수정 없는 쪽으로 합친 경우). phro는 pinning test도 9~26개 추가했는데, 이는 점수에 들어가지 않는다([benchmark.md:94](../../benchmark.md)).

**보여 주지 않는 것:** 모든 arm이 테스트 48개와 held-out 20개를 전부 지켰으므로, 이 모델에서는 테스트를 green으로 유지하는 재구성에 skill이 필요하지 않다([benchmark.md:92](../../benchmark.md)). 차이는 일부 실행에서 grader 하나이고, fixture 하나에서 나왔으며, 병합 규칙과 `alone` gate는 바로 이 사례에서 끌어낸 것이다([benchmark.md:235](../../benchmark.md)). 계획만 하는 사례도 돌렸지만 모든 arm이 1.00을 받아 아무것도 가르지 못한다.

**비용을 점수에 넣지 않는 이유:** 점수 지표는 어느 arm이든 설계상 하는 일을 포기하지 않고 과제를 잘해서 올릴 수 있는 것이어야 한다([benchmark-design.md:12](../../benchmark-design.md)). phro는 추가 비용을 ledger, baseline, gate, 문서에 쓰므로 비용은 점수 옆에 따로 보고한다. mattpocock의 skill은 계획만 하고 옮기지 않는다. 과제는 모든 arm에 이동을 요구했으므로 겹치는 부분만 비교한다([benchmark-design.md:96](../../benchmark-design.md)).

## 8. 양쪽 기능 비교

이 저장소의 작성자가 각 skill의 소스를 보고 썼다([benchmark-design.md:77-96](../../benchmark-design.md)). `M`은 bench 사례가 채점한 행이다. 범위가 서로 달라 정면 비교는 아니다.

| 기능 | phro reconstruction | mattpocock improve-codebase-architecture |
|---|---|---|
| 범위 | 프로젝트 전체 | 사용자가 정한 방향, 없으면 git hotspot |
| git hotspot으로 순위 매김 | 아니오 | 예 |
| 최우선 추천이 붙은 후보 순위 | 아니오 | 예 |
| 얕은 모듈과 깊은 모듈, 삭제 테스트 | 일부 | 예 |
| 시각적 전후 보고서 | 아니오, 텍스트 | 예, Mermaid가 들어간 HTML |
| 용어집과 결정 기록 | 핵심 문서 갱신 | 예 |
| 고른 변경에 대한 grilling | ledger와 목표 확인 | 예 |
| 70개 파일 이동의 비용과 시간(1차) | $6.45, 22분 | $1.91, 6분 |
| 계속 동작해야 할 것의 ledger, 스크립트로 검사 | 예, M | 아니오 |
| 스크립트로 만든 지도 | 예 | subagent 탐색 |
| 서로 어긋난 사본을 의도한 쪽으로 병합 | 예, M | 아니오 |
| 모든 unit을 배치한 목표 tree | 예, M | 후보만 |
| import 재작성과 undo를 갖춘 이동 실행 | 예, M | 아니오, 계획만 |
| 동작 gate: 이중 baseline, 잃은 테스트, import 격리 | 예, M | 아니오 |
| agent context 감사 | 예 | 아니오 |

## 9. 한계와 열린 질문

**측정하지 않았거나 문서화하지 않은 것**
- 실제 프로젝트에서의 전체 실행, 큰 저장소에서의 비용과 시간.
- 다른 구조를 가진 두 번째 benchmark 저장소. 제안만 했고 API 가격으로 약 $35이며 돌리지 않았다([benchmark-design.md:177](../../benchmark-design.md)).
- 모델이 "의도한" 사본을 잘못 고르는 빈도. 규칙을 넣은 뒤 두 번의 실행이 반올림을 맞혔지만, 그 규칙이 나온 바로 그 사례에서였다([benchmark.md:97](../../benchmark.md)).
- cold read가 사람 시니어 개발자와 일치하는지, agent baseline이 회귀를 잡는지, context 감사가 중요한 규칙을 지우지 않는지. bench 사례가 없다.
- compaction 뒤 `progress.md`를 통한 재개. 설계만 했고 테스트하지 않았다.
- Python이 아닌 프로젝트. 모듈은 자기 도구로 단독 빌드·테스트하거나, 격리 검사를 하지 않았다고 보고한다([SKILL.md](../../../skills/reconstruction/SKILL.md)). 폴더 방향 규칙은 Python import만 읽는다. benchmark하지 않았다.
- git submodule, 아주 큰 추적되지 않는 데이터, Windows 경로 예외 상황, 최소 모델(benchmark는 Opus를 썼다).

**지름길 방지 장치:** 대체된 코드나 외부 코드로 표시된 unit은 사용자가 확인하는 ledger에 나타나고, 삭제는 하나하나 따로 승인을 받는다. 런타임에 만들어지는 경로와 배포 파일은 텍스트로 드러나는 곳에서 `fragile`, `manual`, 옛 언급으로 표시된다. 나머지는 스위트가 잡거나, 아무것도 잡지 못한다.

**더 가벼운 것이 맞는 경우:** 테스트가 잘 갖춰진 70개 파일 fixture에서는 모델 혼자서도 3분의 1 비용으로 모든 테스트를 지켰다. 목록만 필요하면 `map`과 `ledger`를 돌린다. 재구축이 아니라 순위가 매겨진 리팩터링 후보가 필요하면 improve-codebase-architecture 같은 계획 skill로 충분하다.

**skill을 지울 때**([reference.md](../../reference.md)): 실제 재구성에서 이 skill을 쓸 때가 손으로 할 때보다 사용자 시간을 더 잡아먹거나, skill이 놓친 것이 테스트 스위트까지 가는 경우가 skill의 manual 목록이 잡아내는 경우보다 잦을 때.
