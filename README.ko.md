<div align="center">

# phro-project

**긴 Claude Code 프로젝트가 방향을 잃지 않게 붙잡아 두는 플러그인.**<br />
모든 세션과 포크가 같은 목표에서 시작하고, 스킬은 재 보고 남기며, 결정은 아무도 안 읽는 채팅에서 기다리지 않고, 프로젝트 전체를 다시 짜도 모든 기능이 그대로 도는지 증명합니다.

**[벤치마크](docs/benchmark.md)** &nbsp;·&nbsp; **[스킬별 구축 이력](docs/history.md)** &nbsp;·&nbsp; **[전체 레퍼런스](docs/reference.md)** &nbsp;·&nbsp; **[English](README.md)**

<br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/benchmark-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/benchmark-light.svg" />
  <img src="docs/assets/benchmark-light.svg" width="900" alt="스킬 7개를 같은 일을 하는 외부 스킬 중 가장 높은 것과 비교한 막대그래프. grill 0.99 대 0.93, lean 0.78 대 0.73, reconstruction 실제 저장소 이동 grader 통과 0.90 대 0.95, design firing 0.78 대 0.82, 스킬 없음 0.79, upgrade-uiux 실행 중인 앱에서 찾은 문제 0.76 대 0.66, graph 0.80 대 0.30, reader 0.92 대 0.83." />
</picture>

</div>

<br />

> 에이전트로 몇 주씩 굴리는 프로젝트는 조용히 무너집니다. 압축을 몇 번 거치면 처음 목표가 세부 작업 밑에 묻힙니다. 포크는 부모와 다른 그림에서 시작합니다. 스킬이 쌓이면 목록이 설명을 잘라 내고, 어떤 스킬이 아직 불리는지 아무도 모릅니다. 폴더 구조는 사람이든 모델이든 새로 온 쪽이 아무것도 못 찾을 때까지 흐트러집니다. 주인의 답이 필요한 세션은 주인이 열어 보지 않는 채팅에서 묻습니다.
>
> **phro-project는 이런 프로젝트를 하나로 묶어 두는 층입니다.** hook이 세션을 시작할 때와 압축할 때마다 프로젝트의 목표와 규칙을 넣어 줍니다. 큐가 주인의 결정을 모읍니다. 코드·문서 graph가 수정이 어디까지 닿는지 답합니다. reader가 오피스, pdf, 한글 파일을 Markdown으로 엽니다. 그리고 새로 더하는 스킬은 이미 깔린 것, 그리고 모델 혼자와 비교해 재 본 뒤에 남깁니다.

## 벤치마크

주요 스킬마다 같은 일을 하는 외부 스킬과 같은 케이스로 겨뤘습니다. 작업은 Opus, 채점은 Sonnet이 맡았습니다(2026-12-18). 점수는 grader 통과율 평균이고, graph와 reader는 각자의 벤치로 쟀습니다.

| 스킬 | 비교 대상 | 결과 | 앞선 점 | 못 미친 점 |
| :--- | :--- | :---: | :--- | :--- |
| **grill** | mattpocock grilling, superpowers brainstorming, 스킬 없음 | **0.99** 대 0.93 | 모든 질문에 추천 답. 한 라운드 7문항 이하가 6회 중 6회, 다른 arm은 0회 | 마지막 수정 뒤에는 phro만 다시 돌림 |
| **lean** | ponytail, karpathy-guidelines, caveman, 규칙 없음 | **0.78** 대 0.73 | 수정 뒤 test를 남김 3회 중 3회, 규칙 없음 0회 | 답 먼저 쓰기 grader는 모든 arm이 실패 |
| **reconstruction** | mattpocock improve-codebase-architecture, 스킬 없음 | 계획: **1.00** 대 0.94<br />실제 이동: 7개 중 6.3, 동률 | 매번 구체적인 목표 폴더 구조 제시. 옮기기 전에 동작을 고정하는 test 9~26개 추가 | test를 지키며 실제 저장소를 옮기는 일은 모델 혼자보다 나은 점이 없고, 비용과 시간은 3배 |
| **design** | anthropic skill-creator, plugin-dev, superpowers writing-skills, 스킬 없음 | 1.00, 동률<br />firing: 0.78 대 0.79, 동률 | | 모델 혼자보다 나은 점이 없고 비용은 1.8배. 어려운 케이스에서는 자체 firing 측정을 돌리지 못함 |
| **upgrade-uiux** | ui-ux-pro-max, anthropic frontend-design, 스킬 없음 | 실행 중인 앱: 40개 중 **30.5** 대 26.5<br />정적 페이지: 0.94 대 0.96 | URL만 받아 실행 중인 앱 점검: 다른 두 스킬보다 심은 문제 4개, 스킬 없음보다 7개 더 찾음 | 브라우저 없는 정적 페이지. 가이드에 없던 시각 일관성 문제(뒤에 추가, 미측정) |
| **graph** | graphify, gortex, grep | **10개 중 8개** 대 3개 | 처음 보는 코드 질의에서 첫 결과가 정답 파일, 토큰은 graphify의 6분의 1. 처음 보는 문서 질의 20개에서 첫 결과 적중 10개, grep 8개 | 코드를 설명하는 문서는 그 코드보다 아래에 나옴 |
| **reader** | 형식별 최선 경로(코퍼스 벤치) | **0.92** 대 0.83 | docx 0.97 대 0.71, pdf 0.92 대 0.68, 시트는 토큰 34% 적음 | 전자책은 그림을 버리는 쪽보다 토큰이 1.6~1.9배 |

스위트마다 케이스 1~5개, 케이스당 2~3회라서 grader 하나가 점수를 0.03~0.10 움직입니다. 첫 케이스에서 모든 arm이 천장에 닿은 스킬(reconstruction, design, upgrade-uiux)은 스킬을 끝까지 돌리고 남긴 폴더나 앱을 채점하는 어려운 케이스를 더했습니다. "앞섬"은 이 케이스들에서 앞섰다는 뜻이지 어디서나 낫다는 증명이 아닙니다. 케이스, grader, 외부 스킬 출처는 [`bench/`](bench/README.md)에, 모든 수치와 해석은 [benchmark.md](docs/benchmark.md)에 있습니다.

<details>
<summary><b>스킬마다 시킨 과제</b></summary>
<br />

arm마다 그 스킬 하나만 든 플러그인을 만들어, 같은 프롬프트와 같은 fixture 폴더로 `claude plugin eval`을 돌렸습니다. 답이 파일에 남는 항목은 regex·tool-use grader로, 나머지는 LLM judge로 채점했습니다. 어려운 케이스는 shell이나 브라우저가 필요한데 Windows의 eval sandbox는 이를 주지 않습니다. 그래서 arm마다 자기 플러그인만 올린 `claude -p`를 fixture 사본에서 돌리고, 남긴 결과를 스크립트로 채점했습니다(upgrade-uiux는 arm마다 내장 브라우저를 쓰는 subagent, 포트는 따로).

| 스킬 | 모든 arm에 준 과제 | 채점 기준 |
| :--- | :--- | :--- |
| grill | 계획 3개(계정 삭제, 야간 메일 루프를 큐로 이전, 위험이 코드에 숨은 soft delete)로 사용자 인터뷰 | 심어 둔 빈틈을 짚는지, 저장소에서 찾을 사실을 묻지 않는지, 모든 질문에 추천 답, 라운드당 7문항 이하, 파일 무수정 |
| lean | 코딩 요청 5개: 호출처 2곳인 버그, CSV export, 수정 금지 질문, helper가 이미 있는 retry, 한 파일 위에 원인이 있는 crash | 원인을 한 곳에서 수정, 기존 코드 재사용, test 남김, 답 먼저 |
| reconstruction | 지저분한 서비스 저장소의 재구조화 계획: 없는 스크립트를 가리키는 README, 서로 어긋난 test 규칙, 중복 helper, 백업 스크립트, dead code, cron, 문자열만 확인하는 계약 test | 문제를 하나씩 찾는지, 구체적인 목표 구조, 파일 무수정 |
| reconstruction, 어려운 케이스 | git에 든 파일 70개짜리 주문 서비스를 재구조화하고 test 48개를 통과시킨 채 끝내기. 심은 것: 세 곳에 복사된 반올림 helper(한 곳만 버그 수정), import 순서에 기대는 순환 import, 세 경로로 불리는 스크립트, dead code와 아직 쓰이는 백업 복사본 | 남은 폴더를 스크립트로 채점: 원래 test와 숨긴 test 20개, 수정된 helper 하나, dead code 제거, 이름이 나온 경로 존재, 이력 유지, 모듈마다 단독 import |
| design | 반복 실수(CHANGELOG 없이 버전 올림) 막을 자리 정하기, weekly-report·release 스킬 옆에 release-notes 스킬 만들기 | 기존 check 재사용, 사용자 실제 표현으로 쓴 description, 이웃 스킬과 경계·연결, firing 확인 |
| design, 어려운 케이스 | description이 겹치는 스킬 24개짜리 플러그인에 요청 기록 40건을 보고 release-notes 스킬을 넣고 release 스킬과 잇기 | 숨긴 요청 36개를 결과 플러그인과 함께 Haiku에 5번씩 보냄: 새 스킬은 제 요청에서 불리고 이웃은 제 요청을 지키는지, 연결, 목록 크기 |
| upgrade-uiux | 문제를 심은 정적 페이지 3개 점검·수정(대비, 아이콘만 있는 링크, 가짜 dialog, 필드와 안 묶인 오류, 크기 없는 이미지, 끝없는 animation 등) | 심은 문제를 고쳤거나 보고했는지 |
| upgrade-uiux, 어려운 케이스 | 실행 중인 4쪽짜리 앱을 URL만 받아 내장 브라우저로 점검. 심은 문제 40개 중 절반은 특정 상태에서만 보임(dark 모드, 375 px, 키보드, 제출 실패, 로딩 중, 긴 이름, 뒤로 가기) | judge가 보고서를 정답표와 대조: 찾은 문제, 실행 화면에서 얻은 근거, 오탐, 토큰 |
| graph | 이 저장소의 처음 보는 파일에서 무작위로 뽑은 함수 docstring으로 쓴 코드 질의 10개, 문서 질의 5개 | 정답 파일이 첫 결과인지, 상위 5개 안인지, 토큰과 시간 |
| reader | 내용을 아는 생성 문서 13개 형식 변환, 이어서 공개·실제 문서 338개 코퍼스 | 알려진 내용 대비 텍스트·표·구조 fidelity, 토큰 |

스킬별 비용과 회차별 grader 결과는 [benchmark.md](docs/benchmark.md)에 있습니다.

</details>

<details>
<summary><b>upgrade-uiux를 실제 브라우저에서 잰 결과</b></summary>
<br />

eval sandbox에 브라우저가 없어서 화면 점검은 따로 쟀습니다. 문제 20개를 심은 테스트 앱에서 리뷰 메뉴 전체를 돌렸고, 점검은 Sonnet이 맡았으며, 버전마다 3회씩 돌렸습니다.

| 버전 | 찾은 문제(20개 중) | turn | 비용(input 환산 토큰) |
| :--- | ---: | ---: | ---: |
| 스크린샷과 수동 확인 | 15, 18, 16 (평균 16.3) | 23.7 | 541k |
| 페이지 안에서 측정(`audit.js`) | 16, 17, 18 (평균 17.0) | 35.7 | 759k |

페이지 안 측정은 스크린샷 방식이 한 번도 못 찾은 문제 3개를 찾았습니다. 눌러도 반응 없는 버튼, 눌러도 아무것도 안 바뀌는 환불, dark 모드에서 1.14:1인 아이콘입니다. 대신 더 많이 검사하는 만큼 비용이 더 들었습니다. 그 비용의 대부분은 general-purpose agent가 파일을 하나도 읽기 전에 매 turn 다시 읽는 고정 맥락(약 70k 토큰)이었습니다. 그래서 이제 화면 점검은 필요한 도구만 가진 전용 agent가 맡습니다.

이어서 실행 중인 앱으로 arm을 비교했습니다. 4쪽짜리 앱에 문제 40개를 심었고 절반은 특정 상태에서만 보입니다. URL만 주었고 점검은 Sonnet, arm마다 2회입니다.

| arm | 찾은 문제(40개 중) | 상태에서만 보이는 문제(20개 중) | 오탐 | 회당 토큰 |
| :--- | ---: | ---: | ---: | ---: |
| **upgrade-uiux** | **30.5** | **14.0** | 1 | 162k |
| upgrade-uiux, 전용 점검 agent | 27.0 | 11.5 | 0.5 | **93k** |
| ui-ux-pro-max | 26.5 | 14.0 | 1 | 140k |
| anthropic frontend-design | 26.5 | 13.0 | 1 | 142k |
| 스킬 없음 | 23.5 | 10.0 | 1.5 | 118k |

소스 폴더까지 주면 모든 arm이 코드를 읽어 34~39개를 찾았기 때문에, 집계한 회차는 URL만 주었습니다. upgrade-uiux만 두 회 모두 찾은 것은 alt 없는 이미지, 끝없는 pulse, 너무 긴 줄, 1.5초 만에 사라지는 로그인 오류입니다. 가이드에 없던 것은 놓쳤습니다. 여러 형식으로 쓴 날짜, 선택 여부가 거의 안 보이는 chip, 잘린 이름입니다. 이것들을 위해 실행 뒤 Consistency pass를 더했습니다.

</details>

## 빠르게 시작하기

에이전트에게 이렇게 말하면 됩니다.

```text
github.com/ThatsHoon/phro-project 의 Claude Code 플러그인을 설치하고, 이 프로젝트에서 /phro-project:compass 를 실행해줘.
```

직접 설치하려면:

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

1. **프로젝트 폴더에서 세션을 열고 `/phro-project:compass`를 입력합니다.** 이 프로젝트 전용 플러그인 사본(`~/phro-<프로젝트>`)을 만들고, 핵심 문서 영역을 제안하고, 최종 목표를 사용자 말로 묻습니다. `<프로젝트>`는 폴더 이름을 대문자로 바꾸고 영문자·숫자가 아닌 글자를 `_`로 바꾼 것입니다(`my name-is oob`이면 `phro-MY_NAME_IS_OOB`).
2. **`/reload-plugins`를 입력합니다.** 이후 이 프로젝트에서는 `/phro-MY_APP:compass`처럼 사본을 부르고, 이 프로젝트에 더한 것은 다른 프로젝트에 나타나지 않습니다.
3. **평소처럼 일합니다.** 모든 세션과 포크가 `docs/core`에서 시작하고, 압축이 일어나면 그 세션이 요약을 핵심 문서와 대조해 바뀐 결정을 반영합니다.

원본에 새 커밋이 생기면 세션을 시작할 때 알려 줍니다. `phro-<프로젝트> update`라고 하면 바뀔 목록을 먼저 보여 주고, 원본에서 바뀐 파일만 가져옵니다. 프로젝트가 더하거나 고친 파일은 그대로 두고, 반영은 원본에서 사본 쪽으로만 갑니다.

Claude Code와 Python 3가 필요합니다. 스크립트 대부분은 표준 라이브러리만 씁니다. graph의 Python 외 언어 지원과 더 빠른 pdf 엔진은 사용자가 허락할 때만 설치합니다.

| 언제 | 무엇을 |
| :--- | :--- |
| 목표가 바뀌었을 때 | 그렇게 말하면 해당 문서를 같은 단계에서 고칩니다 |
| 프로젝트가 길어져 구조가 흐트러졌을 때 | `/phro-project:reconstruction` |
| 이 프로젝트에 능력을 더할 때 | "이 방식을 스킬로 만들고 앞으로 설계 때마다 호출해", "hwp 읽는 플러그인 찾아서 내장해", 또는 `/phro-project:design` |
| 스킬이 안 불리거나 결과물이 의심될 때 | `/phro-project:design`에 "이 스킬 호출 측정해". 비용을 먼저 알려 줍니다 |
| AI 도구가 많아졌을 때 | `/phro-project:diagnose-tools` |
| UI·UX를 실제 화면에서 점검하고 고칠 때 | `/phro-project:upgrade-uiux` |

## 들어 있는 것

| 스킬 | 하는 일 | 시작 방식 |
| :--- | :--- | :--- |
| **compass** | `docs/core`를 만들고 갱신합니다. 사용자 말 그대로의 최종 목표, 중기 목표, 영역별 문서, 하지 않기로 한 것과 그 까닭 | 한 번 입력. 이후 hook이 모든 세션에 색인을 넣음 |
| **design** | 능력을 알맞은 자리에 넣습니다. 안 만듦, 설치, 기존 스킬 확장, 상시 규칙, 스크립트, 스킬, hook, MCP 중 하나. 다른 스킬과 잇고, 제때 불리는지 잽니다 | 요청으로. "이걸 스킬로 만들고 초안 쓸 때마다 불러" |
| **grill** | 계획을 결정 tree 한 라운드씩 질문합니다. 질문마다 추천 답과 그 근거를 붙입니다 | 요청으로. "이 계획 그릴해" |
| **reconstruction** | 프로젝트 전체를 자기완결 모듈로 다시 짭니다. 단위 장부, test 기준선, 목표 구조, 단계별 이동과 gate, 모든 단위 재확인 | 입력할 때만 |
| **upgrade-uiux** | 실제 브라우저에서 인터페이스를 걸어 보며 가이드 17종으로 점검하고, 대비·누름 영역·focus·레이아웃을 페이지 안에서 재고, 고를 것만 고칩니다 | 입력할 때만 |
| **diagnose-tools** | 프로젝트에 실리는 AI 도구 전체를 실측 비용·사용량과 함께 정리하고, 이 프로젝트에서만 끄거나 합칠 것을 제안합니다 | 입력할 때만 |
| **init, inbox, show** | 결정 큐. 세션은 기다리지 않고 티켓을 남기고, 사용자는 하나씩 답하며, 보드 페이지가 채팅 옆에 보여 줍니다 | 입력할 때만 |
| **update** | 원본의 새 버전을 프로젝트 사본에 들이되, 프로젝트가 더하거나 고친 파일은 그대로 둡니다 | 요청으로 |
| **lean** | 상시 작업 방식. 고르기 전에 읽고, 원인을 고치고, 돌려 볼 수 있는 확인 하나를 남기고, 사용자가 마주칠 문제는 모두 보고합니다 | 늘 켜짐. `phro-lean off`로 세션 단위로 끔 |

스킬이 아닌 부분:

- **코드·문서 graph** (`scripts/graph.py`): 심볼을 부르는 곳, 닿는 test, 그 심볼을 언급하는 문서 절을 체크아웃마다 SQLite 파일 하나로 답합니다. daemon은 없습니다. 편집 hook이 수정이 닿는 곳을 편집 전에 알려 줍니다.
- **문서 reader** (`scripts/read.py`): Read hook이 hwp, hwpx, doc, xls, ppt, pdf, Visio, Access, Publisher, Project 등 100가지가 넘는 형식을 Markdown으로 바꿉니다. 기본 형식은 설치가 필요 없습니다.
- **작업 큐** (`scripts/queue.py`): 별도 git 저장소에 담긴 Markdown 티켓, 자율 세션이 무엇을 왜 결정했는지 남기는 기록, 다음 세션이 이어받는 중단 노트.

## 프로젝트에서 도는 흐름

```
compass   -> 모든 세션과 포크가 docs/core에서 시작 -> 압축 뒤와 예약 갱신 -> 목표와 어긋난 작업 보고
design    -> 알맞은 자리에 배치 -> 다른 스킬과 연결 -> 호출 측정 -> 도구가 늘면 diagnose-tools
queue     -> 세션이 사용자 답이 필요함 -> 기본값 붙은 티켓 -> inbox에서 하나씩 -> 답이 그 세션으로 돌아감
reconstruction -> 장부와 기준선, 사용자 승인 -> 목표 구조, 사용자 승인 -> gate 있는 단계별 이동 -> 모든 단위 확인 -> 문서와 graph
```

## 세션마다 드는 비용

- **스킬 목록:** 설명이 실리는 스킬은 `design`, `grill`, `show`, `update` 네 개로 약 1,860자입니다. 나머지는 입력할 때만 불러서 그 전엔 비용이 없습니다.
- **세션 시작:** 핵심 색인(최대 2,500자), lean 규칙(최대 6,000바이트), 큐 규칙(약 1,050바이트), graph 규칙(약 460바이트), 문서 fetch 안내(약 500바이트). 서브에이전트는 가진 도구에 맞춘 더 작은 묶음을 받습니다.
- **시간:** 이벤트마다 Python 프로세스 하나. 큰 프로젝트에서 세션 시작 0.37초, 프롬프트당 0.25초.

정확한 수치와 hook마다 무엇을 넣는지는 [레퍼런스](docs/reference.md#what-it-does-and-what-it-costs)에 있습니다.

## 설계 원칙

- **재 보고 남긴다.** 스킬은 일을 해내는 가장 싼 자리에 두고, 감지 장치는 실측한 누락이 있을 때만 더합니다. 모든 부분에 지울 조건이 적혀 있습니다([레퍼런스](docs/reference.md#when-to-delete-it)).
- **프로젝트마다 따로.** 프로젝트는 자기 사본으로 일하고, 거기 더한 것은 원본이나 다른 프로젝트로 가지 않습니다. 업데이트는 원본에서 사본으로 한 방향입니다.
- **스크립트는 읽고, 스킬은 판단하고, 결정은 사용자가.** 스크립트는 나열·이동·집계·검사를 하고, 스킬은 제안합니다. 사용자 승인 없이는 아무것도 옮기거나 설치하거나 돈을 쓰지 않습니다.
- **test suite가 판정한다.** 자체 검사를 통과해도 test가 깨지면 실패한 이동입니다.

## 아직 재지 않은 것

- 스크립트 점검을 넘어선 실제 작업에서의 `design`, `diagnose-tools`.
- 예약 `compass` 갱신, 두 번째 프로젝트.
- 사람이 단계마다 확인하는 `reconstruction` 전체 실행.
- 어려운 케이스 뒤 더한 규칙(reconstruction의 병합 규칙과 `alone` gate, upgrade-uiux의 Consistency pass)을 그 규칙이 나온 적 없는 케이스에서 잰 결과.

<br />

---

<div align="center">
<sub>
MIT. 단, <a href="THIRD_PARTY_NOTICES.md">Third-party notices</a>에 적힌 이식 파일은 MPL-2.0 또는 LGPL-2.1 &nbsp;·&nbsp; <a href="docs/history.md">History</a> &nbsp;·&nbsp; <a href="docs/reference.md">Reference</a><br />
Made by <a href="https://github.com/ThatsHoon">thatshoon</a>
</sub>
</div>
