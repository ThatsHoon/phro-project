# upgrade-uiux

웹 인터페이스를 실제 브라우저에서 사용자처럼 돌아다니며 검토하고, 화면마다 페이지 안에서 측정한 뒤, 사용자가 고른 항목만 고친다.

**1분 요약**
- skill을 입력하고 짧은 메뉴(어떤 가이드, 어떤 항목, 보고만 할지 고칠지)에 답한 뒤 URL을 준다.
- subagent가 실행 중인 앱을 작업 단위로 돌아다니며 화면마다 측정 스크립트(`audit.js`)를 주입하고 너비, 다크 모드, 키보드, 상태, 모션을 점검한다.
- 모든 발견 사항은 브라우저에서 보았거나 브라우저에서 측정한 것이어야 한다. 소스 코드를 보고 짐작한 것은 발견 사항이 아니다.
- 40개 문제를 심어 둔 라이브 테스트 앱 하나에서 평균 30.5개를 찾았고, 다른 arm은 23.5~26.5개였다. arm마다 2회 실행했고 실행 간 편차는 최대 4개였다. [Benchmark](#5-benchmark)의 주의 사항을 함께 읽어야 한다.

**설치와 시작.** `claude plugin marketplace add ThatsHoon/phro-project` 다음에 `claude plugin install phro-project@phro-project`를 실행한다([README](../../../README.md)). Claude Code, Python 3(`serve.py`용), 브라우저 도구가 필요하다. 브라우저는 기본으로 데스크톱 앱의 내장 브라우저를 쓰고, Claude in Chrome도 쓸 수 있다. `/phro-project:upgrade-uiux <url>`로 시작한다. 스스로 시작하는 일은 없다(`disable-model-invocation: true`, [SKILL.md](../../../skills/upgrade-uiux/SKILL.md) 4행).

**아래에서 쓰는 용어**
- **가이드:** 한 영역(접근성, 레이아웃, 색 등)의 규칙을 담은 Markdown 파일. 17개는 MIT 라이선스인 jakubkrehel/skills 1.26.1에서 그대로 복사했다([THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md)). 이 skill의 브라우저 규칙은 [explore.md](../../../skills/upgrade-uiux/explore.md)에 있다.
- **Walker:** 브라우저 작업을 맡는 subagent(`agents/uiux-walker.md`). 파일, 셸, 브라우저 도구만 쓸 수 있다.
- **Pass:** 한 차원(너비, 테마, 키보드 등)에 대해 도달한 모든 화면을 한 번 훑는 것.
- **근거:** `seen`(단계, 너비, 테마), `measured`(값과 측정 방법), `source`(`path:line`).
- **Arm:** benchmark의 참가자 하나.

## 1. 문제

인터페이스 문제 중 상당수는 특정 상태에서만 나타난다. 다크 모드, 375 px 휴대폰, 키보드만 쓰는 경우, 제출 실패, 로딩, 긴 이름, 필터를 건 목록으로 돌아가기 같은 상태다. 코드를 읽으면 일부는 예측할 수 있지만 보여 주지는 못하고, 스크린샷 한 장은 기본 상태만 본다. 시각이나 동작에 관한 발견 사항에는 `seen`이나 `measured`가 있어야 하고, 소스에서 나온 예측은 "가서 확인해 볼 단서"일 뿐이다([explore.md](../../../skills/upgrade-uiux/explore.md) 116행).

## 2. Workflow

```mermaid
flowchart TD
    S1[1. 메뉴] --> S2[2. walker에 넘기기]
    S2 --> S3[3. 선택한 가이드 읽기]
    S3 --> S4[4. 사용자 작업 작성]
    S4 --> S5[5. 돌아다니며 측정]
    S5 --> S6[6. Pass]
    S6 --> S7[7. 근거 있는 발견 사항]
    S7 --> D{메뉴의 수정 범위}
    D -->|HIGH 수정 또는 전체 수정| S8[8. 수정과 재확인]
    D -->|보고만| S9[9. 보고]
    S8 --> S9
```

1. **메뉴.** 어떤 가이드를 쓸지(네 개씩 네 묶음, `upskill`은 Other 아래), 가이드마다 어떤 항목을 쓸지, 보고만 할지 HIGH만 고칠지 전부 고칠지를 묻고, 그다음 URL처럼 빠진 입력을 묻는다([menu.md](../../../skills/upgrade-uiux/menu.md) 5-58행). 답을 받기 전에는 아무것도 실행하지 않는다. *막는 것:* 가이드 17개가 한꺼번에 쏟아지는 것, 사용자가 원하지 않은 수정.
2. **walker에 넘기기.** 3~9단계는 새 walker 하나가 맡고, 그 agent를 모르면 `general-purpose`가 맡는다([SKILL.md](../../../skills/upgrade-uiux/SKILL.md) 17-27행). commit과 배포는 메인 세션에 남겨 두고 사용자가 말할 때만 한다. *막는 것:* 브라우저 호출마다 대화 전체를 다시 읽는 것.
3. **선택한 가이드 읽기.** 선택한 가이드와, 선택한 항목이 링크하는 파일만 읽는다(SKILL.md 35-43행).
4. **사용자 작업 작성.** 페이지를 열기 전에, 제품 자체의 내비게이션과 문구에서 사람이 하러 오는 일 2~5개를 적는다([explore.md](../../../skills/upgrade-uiux/explore.md) 54-56행). *막는 것:* 링크를 모두 누르면서 사용자가 실제로 하는 일은 하나도 판단하지 않는 것.
5. **돌아다니며 측정.** 화면에 보이는 것으로만 이동한다. 단계마다 기대를 밝히고, 행동하고, 보고, 기록한다. 마찰은 그 자리에서 기록한다. 피드백이 없거나 늦은 것, 실제와 다른 라벨, 레이아웃 튐, 위치를 잃는 것, 막다른 길이다(58-71행). 새 화면마다 `__uiux.screen()` 호출 한 번으로 바뀐 것, audit 결과, 포커스 이동 결과를 받는다. *막는 것:* "Save가 아무 일도 안 한다"를 놓치는 것.
6. **Pass.** 너비(320~1920, 각 breakpoint 양쪽), 200% 확대 에뮬레이션, 라이트 다음 다크, 키보드, 컨트롤 상태, 같은 종류 값의 일관성, 느리게 돌린 모션(73-85행). *막는 것:* 375 px나 다크 모드에서 깨지는 앱을 데스크톱에서만 보고 깨끗하다고 판단하는 것.
7. **근거 있는 발견 사항.** 리뷰는 `better-interface` 가이드의 HIGH/MEDIUM/LOW 척도, 격상 조건(접근 가능한 이름이 없는 컨트롤은 보는 즉시 HIGH), 저렴한 수정 순서, 발견 사항 15개 상한을 따른다([better-interface/guide.md](../../../skills/upgrade-uiux/upstream/better-interface/guide.md) 63-105행). 무언가를 만들어 내는 가이드(디자인에서 구현, 변형안, 스트레스 테스트, 상태 워크벤치)는 리뷰보다 먼저 실행한다(SKILL.md 49-59행). 발견 사항은 `path:line`까지 추적한다. `Not verified`는 브라우저가 닿지 못한 것에만 쓴다(explore.md 112-119행).
8. **수정과 재확인.** 메뉴에서 요청한 경우에만 한다. 가장 싼 수정부터(삭제, 플랫폼 기능 사용, 기존 token 재사용, 값 바로잡기, 추가) 프로젝트 자체 스타일로 고친다. 그다음 같은 단계, 너비, 테마에서 `audit('diff')`, 확대 확인을 하고 작업을 다시 돌아본다. 확인하지 않은 수정은 "바꿨으나 다시 보지 않음"으로 보고한다(explore.md 121-123행). *막는 것:* 수정이 다음 화면을 깨뜨리는 것.
9. **보고.** 커버리지, 발견 사항, 돌아다닌 기록, 수정별 전후, 도달하지 못한 것(SKILL.md 65-73행).

## 3. 출력 형태

저장소에는 저장된 실행 보고서가 없고, 실행 결과물은 저장소 밖에 둔다. 저장소에 있는 것은 다음과 같다.

리뷰가 쓰는 **발견 사항 형식**과 가이드 자체의 예시 행([review-format.md](../../../skills/upgrade-uiux/upstream/better-interface/review-format.md)). 이 skill은 `Location`에 화면과 단계를 덧붙인다.

| 심각도 | 영역 | Location | 전 | 후 | 이유 |
| --- | --- | --- | --- | --- | --- |
| HIGH | 접근성 | `src/Dialog.tsx:42` | `<button><XIcon /></button>` | `aria-label="Close"`를 추가하고 아이콘을 접근성 트리에서 숨긴다 | 아이콘만 있는 컨트롤에 접근 가능한 이름이 없다 |

리뷰는 `Block`(HIGH 발견 사항이 남음) 또는 `Approve`로 끝난다.

**`audit()` 출력 줄의 형태**는 그 줄을 만드는 코드([audit.js](../../../skills/upgrade-uiux/audit.js))에서 볼 수 있다. 대비 실패는 `<text color> on rgb(r, g, b): <ratio>:1 <size>px e.g. <element>`로 출력하고(143행, 기준 4.5:1, 큰 글자는 3:1), 이미지는 `<element> <w>x<h>: no width/height or aspect-ratio (layout shift), no alt`로 출력하며(178-186행), 24 px 미만 터치 영역은 `<element> <w>x<h>`로 출력한다(165행). 그 밖의 키로 `noName`, `placeholderOnly`, `focusRemoved`, `lineLength`, `animations`, `reducedMotionRule`이 있다. 눈으로만 판단할 수 있는 곳은 두 목록이 표시한다. `contrastUnknown`(이미지나 그라디언트 위의 텍스트)과 `blind`(canvas, video, iframe)다. 반복되는 줄은 한 번만 출력하고 `xN`을 붙인다.

테스트 fixture에서 **기대하는 `change()` 결과**([walk/README.md](../../../bench/upgrade-uiux/walk/README.md)): 죽은 버튼은 `changed: false`, Save는 `ms`가 약 1500, 스크롤 아래쪽에 뜨는 오류는 `offscreen.below`.

**스크립트가 페이지에 들어가는 방식.** `serve.py`는 127.0.0.1:8737에서 대기하며 `audit.js`와 너비 audit용 `measure.js`만 제공한다. 페이지가 한 줄로 이를 가져오므로 스크립트를 출력 token으로 써 내려갈 일이 없다. 엄격한 CSP가 걸려 있으면 한 번 붙여 넣는다. 페이지 스크립트는 읽기만 하며, 예외는 애니메이션을 느리게 하는 것과 너비 sweep을 고정하는 것인데 둘 다 새로고침하면 원래대로 돌아간다. 운영 호스트에서는 읽기와 이동만 하고, 로그인 벽은 우회하지 않고 보고한다(explore.md 12-24행).

## 4. 설계 과정

- **가이드는 upstream에서, 브라우저 규칙은 여기서 추가.** upstream 가이드는 브라우저를 선택 사항으로 다룬다. 이 skill은 메뉴, 돌아다니기, 근거 규칙, 측정 스크립트를 더했고, 새 릴리스를 그대로 복사해 올 수 있도록 가이드는 수정하지 않는다. 가이드는 2026-12-18에 1.23.0에서 1.26.1로 올라갔다([history.md](../../history.md)).
- **숫자로 판단할 수 있는 곳은 숫자로.** 화면이 바뀐 곳에만 시선을 보낸다는 아이디어는 데스크톱 음성 agent인 walidboulanouar/freefall에서 왔고, 이것이 `audit.js`가 되었다. fixture 앱 테스트에서 `change()`가 오판한 경우 13가지(느린 응답, 스크롤 아래쪽 피드백, 스피너, 포커스가 이동했다는 이유로 죽은 버튼을 변화로 센 것)를 찾았고 모두 고쳤다.
- **비용 때문에 좁은 subagent.** general-purpose subagent로 한 측정 walk는 모두 파일을 읽기도 전에 첫 턴에서 70.5k token을 썼다. 매 턴 다시 읽는 자체 도구와 prompt 때문이다. 파일, 셸, 브라우저 도구만 가진 agent는 5.4k에서 시작한다. 그래서 walker를 만들었다.

## 5. Benchmark

Arm: 이 skill, ui-ux-pro-max(스타일, 팔레트, 폰트 조합, UX 규칙을 검색할 수 있는 데이터베이스), Anthropic의 frontend-design(구현용 과감한 미적 방향 제시, 리뷰 절차는 없음), skill 없음([benchmark.md](../../benchmark.md)).

### 라이브 앱 (walk를 시험하는 케이스)

localhost의 4페이지짜리 주문 대시보드에 문제 40개를 심었다. 20개는 첫 로드에서 보이고, 20개는 특정 상태(다크 모드, 375 px, 키보드, 제출 실패, 로딩, 더블 클릭, 긴 이름, 뒤로 가기)에서만 보인다. 잘못돼 보이지만 실제로는 문제없는 decoy도 8개 넣었다. 모든 arm에 같은 내장 브라우저와 prompt를 썼다. URL만 주고, 보고만 하고, Sonnet worker로 2회 실행했다. Sonnet judge가 보고서를 정답표와 대조했다([bench/hard/README.md](../../../bench/hard/README.md)).

**먼저 읽을 것:** arm마다 2회만 실행했고, 같은 arm의 실행끼리 최대 4개까지 차이가 났다. 이는 이 skill과 다른 두 skill 사이의 차이와 같은 크기다. 결과는 앱 하나에 대한 것이지 일반적인 순위가 아니다.

| Arm | 40개 중 찾은 수, 평균 (실행별) | 첫 로드 20개 중 | 상태 전용 20개 중 | 잘못된 발견 | 실행당 token |
|---|---|---|---|---|---|
| upgrade-uiux, general-purpose subagent | 30.5 (29, 32) | 16.5 | 14.0 | 1 | 162k |
| upgrade-uiux, walker subagent | 27.0 (29, 25) | 15.5 | 11.5 | 0.5 | 93k |
| ui-ux-pro-max | 26.5 (26, 27) | 12.5 | 14.0 | 1 | 140k |
| anthropic frontend-design | 26.5 (27, 26) | 13.5 | 13.0 | 1 | 142k |
| skill 없음 | 23.5 (23, 24) | 13.5 | 10.0 | 1.5 | 118k |

이 주의 사항 안에서 보면, general agent에서 돌린 이 skill은 skill 없음보다 7개, 다른 두 skill보다 각각 4개 더 찾았고, 낮은 쪽 실행(29)도 다른 두 skill의 높은 쪽 실행(27)보다 많았다. 두 실행 모두에서 skill 없음이 어느 실행에서도 찾지 못한 문제 4개를 찾았다. alt 텍스트 없는 이미지, reduced-motion 규칙 없는 무한 pulse, 지나치게 긴 줄, 1.5초 뒤 사라지는 로그인 오류다.

**이 케이스는 얼마나 독립적인가?** 이 저장소 작성자가 2026-12-18에 정답표를 썼는데, 같은 날 `audit.js`와 walker가 commit된 뒤였다(git 기준 17:48과 20:11). phro만 찾은 4개 중 3개는 `audit.js`가 구조상 출력하는 줄이다(`images`의 "no alt", `reducedMotionRule`, `lineLength`). 네 번째는 접근성 가이드의 "Nothing the user needs runs on a timer"와 일치한다. 따라서 이 케이스는 측정이 가이드 규칙을 일반 walk가 건너뛰는 발견 사항으로 바꾼다는 것을 보여 줄 뿐이고, 도구에 대해 held-out은 아니었다. 제안된 held-out 테스트는 다른 스택의 두 번째 라이브 앱이다([benchmark-design.md](../../benchmark-design.md), Gaps).

소스 폴더도 함께 준 라운드는 코드 리뷰가 되었다(모든 arm이 40개 중 34~39개). 그래도 차이가 난 것은 실행 중인 앱에서 나온 근거였다. 이 skill은 발견 35개 중 34개, frontend-design은 39개 중 12개, skill 없음은 34개 중 5개였다.

### 정적 페이지 (하한선이지 결정 기준이 아님)

결함(낮은 대비, dialog인 척하는 div, 크기 없는 이미지, 빠진 라벨 등)을 심은 단일 파일 페이지 3개를 `claude plugin eval`로, Opus worker, Sonnet judge, arm마다 3회 실행했다. sandbox에 브라우저가 없어서 walk는 실행할 수 없었다.

| Arm | 공통 점수 |
|---|---|
| skill 없음 | 1.00 |
| upgrade-uiux | 0.99 |
| ui-ux-pro-max | 0.96 |
| anthropic frontend-design | 0.94 |

"공통 점수"는 어느 arm이든 작업을 잘하면 통과할 수 있는 grader들의 평균 통과율이다. 모든 arm이 1.00 근처에 있고, 상한에 붙은 점수는 아무것도 결정하지 못하므로(프로젝트 규칙 9) 이는 동률이다.

### 스크린샷 walk와 audit.js walk 비교

문제를 심은 더 작은 앱에서 쪽마다 Sonnet walk 3회, 채점 대상 문제 20개([bench/upgrade-uiux/walk](../../../bench/upgrade-uiux/walk/README.md)):

| Walk | 20개 중 찾은 수, 실행별 | 평균 | token(입력 환산), 평균 | 평균 턴 |
|---|---|---|---|---|
| audit.js 이전 | 15, 18, 16 | 16.3 | 541k | 24 |
| audit.js 사용 | 16, 17, 18 | 17.0 | 759k | 36 |

범위가 겹치고, 새 walk는 pass가 많아 턴도 많아지므로 비용이 약 40% 더 들었다. 이미지는 실행당 1k~3k token이었다. 이 표는 `audit.js`가 더 많이 찾는다는 것을 보여 주지 않는다. 보여 주는 것은 다른 문제를 찾았다는 점이다. 죽은 Choose 버튼, 아무것도 바꾸지 않는 환불, 1.14:1인 어두운 아이콘으로, 이전 실행에서는 어느 것도 찾지 못했다.

### 채점 규칙

규칙은 이 저장소 자체의 것이다([benchmark-design.md](../../benchmark-design.md)). 어떤 skill이든 설계상 하는 일을 포기하지 않고 올릴 수 있는 지표만 채점하므로(규칙 6), 비용은 채점하지 않고 보고만 한다. 솔직히 읽으면 이는 이 skill에 유리하다. 이 skill은 자신의 walker 변형을 뺀 다른 모든 arm보다 token을 많이 썼다.

## 6. 정성적 차이

[benchmark-design.md](../../benchmark-design.md)를 바탕으로 했다. "measured"는 bench 케이스에서 채점했다는 뜻이고, 나머지 칸은 모두 테스트 결과가 아니라 skill 지침에 적힌 내용이다. 경쟁 skill 칸은 그 문서에 요약된 대로 각 문서를 기술한 것이며 여기서 다시 확인하지 않았다.

| 기능 | upgrade-uiux | ui-ux-pro-max | frontend-design |
|---|---|---|---|
| 주 용도 | UI 리뷰와 수정, 디자인에서 구현, 변형안도 가능 | 디자인, 구현, 리뷰 지침 | 구현 또는 재구성, 리뷰 절차 없음 |
| 스스로 시작, 묻지 않음 | 아니오: 입력해야만 시작, 메뉴 먼저 | 예 | 예 |
| 실행 중인 앱을 브라우저에서 리뷰 | 예, measured | 아니오 | 자기가 만든 것만, 가능하면 스크린샷 |
| 페이지 내 측정 스크립트 | 예 | 아니오 | 아니오 |
| 너비, 테마, 확대, 키보드, 상태 pass | 예, measured | 규칙과 체크리스트 | 하한선으로 언급 |
| 스타일, 팔레트, 폰트 카탈로그 | 아니오 | 예 | 아니오, 일부러 기본값을 피함 |
| 디자인 시스템이나 token 파일 작성 | 기존 코드에 이름 규칙 적용 | 예 | 산문으로 된 계획 |
| 미적 방향 | 변형안 3개, 리뷰에서는 취향 제외 | 제품 유형별 스타일 | 예, brief와 대조 |
| 순위 매긴 발견 사항, 근거, 수정 후 재확인 | 예, measured | 범주별 우선순위 | 아니오 |
| 브랜치나 PR 리뷰, 무인 실행 | 예 | 아니오 | 아니오 |

다른 skill이 더 강한 곳: ui-ux-pro-max는 디자인 자료원(카탈로그, token 파일, 스택 감지)으로서, frontend-design은 새로 만들 때 독특한 외관에서 낫다. 라이브 케이스는 리뷰를 요청했고, 이는 frontend-design이 밝힌 용도 밖이다.

## 7. 한계

**측정된 약점**
- 시각적 일관성: 섞인 날짜 형식, 거의 구분되지 않는 선택된 필터 칩, 툴팁 없이 잘린 이름을 두 실행 모두에서 놓쳤고, skill 없음은 두 실행 모두에서 잡았다. 이를 위해 추가한 Consistency pass는 측정하지 않았다.
- 목록으로 돌아간 뒤 필터가 초기화되는 문제는 모든 실행에서 다섯 arm 중 넷이 놓쳤다.
- `SKILL.md`의 기본 경로인 walker는 같은 skill을 general agent에서 돌린 것보다 token을 43% 적게 쓰고 문제를 3.5개 적게 찾았다(제목, 일반적인 설정 오류, 375 px의 모달 등).

**측정하지 않았거나 문서화되지 않은 것**
- walker가 덜 찾는 이유: 도구가 좁아서인지 다른 원인인지 밝혀지지 않았다.
- judge 신뢰도: 실행마다 grader를 근거와 대조해 읽었지만 사람의 재채점이나 일치율은 없다.
- 문제를 심지 않은 실제 앱에서의 Precision. 잘못된 발견 수는 decoy 8개에 기대고 있다.
- walk당 소요 시간. 비용은 token(라이브 walk당 93k~162k)과, 첫 정적 실행의 경우 API 가격 기준 실행당 약 $0.57로만 알려져 있다. "입력 환산 token"이 cache된 입력에 어떤 가중치를 주는지는 정의되어 있지 않다.
- 수정 후에도 테스트가 통과하는지: 8단계는 브라우저에서 재확인하고 `afk` 가이드는 commit마다 프로젝트 테스트를 실행하지만, 회귀율은 측정하지 않았다.
- 실제 앱에서 `blind`에 해당하는 비율, 영어가 아닌 인터페이스와 낯선 프레임워크에서의 동작, 묻지 않고 시작하는 skill 대비 메뉴가 비용만큼의 가치가 있는지.
- upstream 업데이트는 수동이다. 1.26.1 이후의 추적 절차는 문서화되어 있지 않다.
- `prefers-reduced-motion`은 스타일시트에서 읽을 뿐 실제로 전환하지 않는다. 200% 확대는 에뮬레이션이다.
