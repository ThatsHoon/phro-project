# design: 새 기능을 어디에 둘지 정하고, 나머지와 연결하고, firing을 확인한다

**1분 요약.**
- 새 기능을 요청하거나("release-notes skill을 추가해 줘") 계속 되풀이되는 실수를 알리면, design은 먼저 무엇을 만들어야 하는지, 만든다면 어떤 형태로 만들지 정한다. 선택지는 만들지 않음, 설치된 plugin, 한 줄짜리 규칙, 스크립트, skill, hook, MCP 서버다.
- 그다음 결과물을 프로젝트의 다른 skill과 연결하고, 코드보다 테스트 요청을 먼저 쓰고, 사용자가 실제로 입력하는 말투의 요청에서 맞는 skill이 시작되는지 측정한다.
- Benchmark 결론: 새 skill이 시작되는지에서는 design이 skill 없는 모델과 비긴다(0.81 대 0.82~0.83). design이 제 몫을 하는 곳은 구조다. 네 가지 pass/fail 검사(새 skill 하나, 이웃과 연결, 이웃 무손상, listing 증가 15% 미만)의 평균이 0.75로 0.50~0.58보다 높다. 단, 케이스 하나에 arm당 3회 실행한 결과다. 어려운 케이스에서 비용은 skill 없음의 약 1.8배다.

design은 phro-project plugin의 skill 하나다. 소스: [SKILL.md](../../../skills/design/SKILL.md)와 그 [references](../../../skills/design/references/).

---

## 1. 아래에서 쓰는 용어

| 용어 | 뜻 |
|---|---|
| Skill listing | 모델이 호출할 수 있는 모든 skill의 이름과 description. 모델이 하나를 고를 수 있도록 매 세션 모델에 전달된다. `listing_tok`은 그 크기(token 수)이며 `project.py summary`가 출력한다 |
| Firing | 요청에 응답해 모델이 skill을 호출하는 것(Skill tool). 한 번도 firing되지 않는 skill은 listing의 군더더기다 |
| 이웃 | description이 새 skill과 겹치는 기존 skill. 예를 들어 release-notes 옆의 weekly-report |
| Should-fire 케이스 / close miss | skill을 시작해야 하는 테스트 요청 / 단어는 겹치지만 아무것도 시작하지 않거나 이웃을 시작해야 하는 요청 |
| Held-out 케이스 | description을 쓰는 쪽에서 떼어 둔 테스트 요청(`"split": "test"`로 표시). description이 이 요청에 맞춰지지 않게 한다 |
| 상시 규칙 | 프로젝트 작업 규칙(`docs/core/README.md`, 없으면 `.claude/rules/`)에 있는 "X이면 Y를 한다" 한 줄. 매 세션 시작과 매 compaction 뒤에 hook이 전달한다 |
| 연결(join) | 새 기능과 다른 부분 사이의 링크. skill 본문의 handoff 줄, 다음 skill을 지목하는 상시 규칙, 공유 스크립트, 상대가 읽는 출력 형식 중 하나다 |
| 배치 ladder | 5단계의 고정된 형태 목록. 유지 비용이 싼 것부터 비싼 것 순으로 놓여 있고, 처음 맞는 행이 채택된다 |
| 프로젝트 사본 | phro-project는 설치된 원본을 절대 바꾸지 않는다. 처음 쓸 때 자신을 `phro-<PROJECT>`라는 프로젝트별 plugin으로 복사하고 그 프로젝트에서만 켠다. 그래서 한 프로젝트에서 만든 것이 다른 프로젝트나 공개 plugin에 닿지 않는다([history](../../history.md#project-copy-and-update-scriptsclonepy)) |
| stand-in | 대체물을 통한 측정. stub skill 본문, hook 대신 system prompt로 넘긴 규칙, 실제 데이터 대신 쓴 fixture 등 |

---

## 2. 문제

모델이 호출할 수 있는 skill은 모두 매 세션의 listing에 들어간다. 그래서 skill은 추가하기는 싸고 유지하기는 비싸다.

- **Skill이 쌓이고 겹친다.** 하나하나가 매 세션 listing token을 쓰고, 새 skill마다 이웃의 요청을 두고 경쟁한다. 그래서 어제 되던 작업이 오늘은 엉뚱한 skill로 갈 수 있다. listing이 넘치면 가장 덜 쓰는 skill부터 description을 잃는다([SKILL.md:40](../../../skills/design/SKILL.md#L40)).
- **실제 말투에서는 skill이 firing되지 않는다.** 이 저장소의 첫 측정(Opus, 경쟁 skill 55개, stub 본문, 케이스당 1회 실행)에서 작성자가 쓴 prompt 16개는 맞는 skill을 14번 시작했다. 프로젝트 자체 transcript에서 캐낸 prompt 16개, 즉 사용자가 skill 명령과 함께 실제로 입력했던 prompt는 단 1번 시작했다([reference](../../reference.md#measurements-so-far)).
- **실수가 되풀이된다.** 글로 쓴 규칙은 건너뛰기 쉽다. agent가 무시해도 아무것도 실패하지 않기 때문이다([mistake.md](../../../skills/design/references/mistake.md)).

일반적인 skill 빌더는 답이 새 skill이라고 가정한다. design은 먼저 그것이 skill이어야 하는지부터 묻는다.

---

## 3. 설치와 첫 실행

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

Claude Code와 Python 3가 필요하다. 측정 단계는 `claude plugin eval`을 쓰며, 비용은 구독 사용량이나 API 비용에서 나간다.

그다음 영어나 한국어로 평이하게 요청하면 된다(description에 두 언어가 다 들어 있다).

> "Add a release-notes skill to our plugin that fires on requests for customer-facing notes and not on the weekly report, and join it to the release skill."

> "Version bumps keep shipping without a CHANGELOG entry. Make sure that can't happen again."

쓰이는 파일: 프로젝트 사본 안의 skill, 그 테스트 요청(`tests/route_cases.json`), 기록(`docs/design-history.md`). 그리고 프로젝트의 `docs/core/README.md`나 `.claude/rules/`에 상시 규칙 한 줄.

돌려받는 것(사용자의 언어로): 무엇을 만들었고 무엇이 그것을 firing시키는지, 연결, 그리고 세 묶음으로 나눈 측정 결과다. **검증됨**(실물에서 실행, 명령 포함), **stand-in**, **검증 안 됨**(이유 포함)([SKILL.md:60](../../../skills/design/SKILL.md#L60)). 측정을 거절하면 "만들었음, 측정 안 함"이 된다.

---

## 4. Workflow

번호는 5절의 단계 목록과 SKILL.md의 번호와 같다.

```mermaid
flowchart TD
    S0["0 프로젝트 사본에서 작업<br/>(스크립트)"] --> S1["1 plugin 지도 작성<br/>(스크립트: summary, check)"]
    S1 --> S2{"2 실제 문제를 말할 수 있나?<br/>(모델)"}
    S2 -- 아니오 --> STOP[만들지 말 것을 권고]
    S2 -- 예 --> S3["3 기존 것 탐색<br/>(모델 + 스크립트)"]
    S3 --> S4{"4 외부 항목인가?<br/>검증, 사용자가 고정 버전 승인"}
    S4 --> S5["5 배치 ladder<br/>5b 실수: 강제 ladder<br/>(모델)"]
    S5 --> S6["6 대상: 프로젝트 사본"]
    S6 --> S7["7 비용: 전후 listing_tok<br/>7b 연결: 사용자가 최대 5개 선택"]
    S7 --> S8["8 테스트 요청 먼저<br/>8b 출력 계약, 사용자 동의"]
    S8 --> S9["9 본문, 그다음 description"]
    S9 --> S10{"10 사용자: 만들까?"}
    S10 -- 예 --> S11{"11 사용자: 실행 비용 승인?"}
    S10 -- 아니오 --> S12
    S11 -- 예 --> RUN["11 firing 검사<br/>(스크립트 + claude plugin eval)"]
    RUN -- 놓침 또는 오발 --> FIX[description이나 겹침 수정] --> RUN
    RUN -- 모두 통과 --> S12["12 기록과 보고<br/>검증됨 / stand-in / 검증 안 됨"]
    S11 -- 아니오 --> S12
```

결정적인 부분은 스크립트가 하고, 판단은 모델이 하며, 설치, 연결, 계약, 빌드, 비용 지출은 사용자가 정한다.

---

## 5. 단계별 설명

각 단계에 [SKILL.md](../../../skills/design/SKILL.md)의 해당 소스 줄을 링크했다.

**0. 프로젝트 사본에서 작업한다** ([:10](../../../skills/design/SKILL.md#L10)). `clone.py ensure`가 사본을 만들거나 찾는다.

**1. plugin 지도를 그린다** ([:14](../../../skills/design/SKILL.md#L14)). `project.py summary`는 각 skill의 description과 본문 크기, 전체 `listing_tok`을 출력한다. `project.py check`는 깨진 참조, 테스트 없는 skill, 너무 길거나 겹치는 description, timeout 없는 hook, 버전이 고정되지 않은 MCP 서버 등을 표시한다([project.py:305-386](../../../scripts/project.py#L305-L386)).

**2. 실제 문제를 말한다** ([:15](../../../skills/design/SKILL.md#L15)). 실제 작업에서 무엇이 실패했거나 되풀이되는지, 그리고 제대로 된 실행에서 수정이 어떻게 드러날지를 정한다. 아무도 말하지 못하면 design은 아무것도 만들지 말 것을 권하고 멈춘다.

**3. 이미 있는 것을 찾는다** ([:16](../../../skills/design/SKILL.md#L16)). 순서는 이렇다. 상시 규칙, `CLAUDE.md`, memory. plugin의 code graph(`graph.py find`)로 본 프로젝트 코드. 설치된 skill. 세션에 plugin catalog가 있으면 그 catalog. 로컬 도구. 패키지.

**4. 외부에서 온 것은 검증한다** ([:17](../../../skills/design/SKILL.md#L17), [outside.md](../../../skills/design/references/outside.md)). 스크립트가 아니라 모델이 `gh` 명령으로 따라가는 checklist다. 메타데이터, README, quick start가 실행하는 모든 스크립트, 원격 자동 업데이트나 자체 실행 benchmark 같은 위험 신호를 본다. 사용자는 정확히 고정된 버전을 승인하고, 그 버전은 이 프로젝트에만 설치된다.

**5. ladder 위에 배치한다** ([:18-32](../../../skills/design/SKILL.md#L18-L32)). 처음 맞는 행을 고른다.

| 행 | 쓰는 경우 |
|---|---|
| 만들지 않음 | 플랫폼이나 설치된 skill이 이미 그 일을 하고 firing된다 |
| 설치 | 누군가 이미 만들었고 4단계를 통과했다 |
| 기존 부분 확장 | 기존 skill의 일이고 그 skill의 기존 trigger로 닿는다. 그래서 listing 항목이 새로 생기지 않는다 |
| 상시 규칙 | "X이면 Y를 한다"이고 모델이 X를 볼 수 있다(초안 완료, 특정 파일 형식을 만남) |
| 스크립트 | 단계가 결정적이다 |
| 입력 전용 skill | 판단이 필요하고, 파일을 옮기거나 돈을 쓰거나 항상 직접 입력된다. `disable-model-invocation: true`가 listing에서 빼 두므로 사용자만 시작할 수 있다 |
| Skill | 판단이 필요하고 요청이나 상시 규칙이 그것을 지목할 수 있다 |
| `paths` 붙은 skill | 특정 파일이 관련될 때만 의미가 있다 |
| 예약 실행 또는 loop | 아무도 입력하지 않아도 일어나야 한다([runs.md](../../../skills/design/references/runs.md)) |
| Hook | 모델이 스스로는 반응하지 않을 이벤트에 반응해야 하고, 놓침이 측정된 뒤다 |
| MCP | 스크립트가 줄 수 없는 실시간 연결이나 공유 상태가 필요하다 |

**5b. 되풀이되는 실수는 강제로 막는다** ([mistake.md](../../../skills/design/references/mistake.md)). 사용자가 알린다. 두 번 일어났고 commit과 revert로 확인되면 해당된다. 단계는 이렇다. 잘못된 경로를 없앤다. permission이나 hook. 실제 과거 사례로 증명된 테스트나 lint 검사. 어떤 검사로도 할 수 없는 판단에만 글로 쓴 규칙.

**6. 사본에 넣는다** ([:36-39](../../../skills/design/SKILL.md#L36-L39)). skill과 테스트 요청은 사본에 넣는다. 상시 규칙은 `docs/core/README.md`에 한 줄로 넣고, 프로젝트에 `docs/core`가 없으면 `.claude/rules/`에, 사용자가 요청할 때만 `CLAUDE.md`에 넣는다.

**7. 비용을 확인한다** ([:40](../../../skills/design/SKILL.md#L40)). 전후 `listing_tok`을 보고하고, 겹치는 이웃을 지목하고, 대신 무엇을 합칠 수 있는지 말한다.

**7b. 연결을 설계한다** ([:41-48](../../../skills/design/SKILL.md#L41-L48)). 새 기능이 닿는 각 부분마다 링크 종류(그쪽에 입력을 준다, 그쪽에서 입력을 받는다, 바로 뒤에 실행된다, 같은 요청에 응답한다, 파일을 공유한다), 실제 작업에서 그 일이 일어나는 지점, 빈도를 정한다. 사용자는 최대 5개를 고른다. 실제 접점이 없는 쌍은 연결하지 않는다. 링크 하나하나가 매 세션 비용이 들기 때문이다.

**8. 코드보다 테스트 요청을 먼저 쓴다** ([:49-53](../../../skills/design/SKILL.md#L49-L53)). 사용자 본인의 말투로 should-fire 약 8개와 close miss 약 8개를 쓴다. 연결마다 앞 단계가 일어나는 케이스, 그것이 없는 대조 케이스, 건너뛰도록 밀어붙이는 케이스를 하나씩 둔다. 최소 3분의 1은 held-out이다.

**8b. 출력 계약을 쓴다** ([:54](../../../skills/design/SKILL.md#L54), [quality.md](../../../skills/design/references/quality.md)). 무언가를 만들어 내는 skill이면 입력, 출력, 완료 기준 3~7개, 경계 2~4개, 케이스 3~5개를 정하고, 만든 모델과 다른 모델이 판정한다. 동의한 뒤에는 사용자만 바꿀 수 있다.

**9. 본문 먼저, description은 마지막** ([:55](../../../skills/design/SKILL.md#L55)). description은 skill이 하는 일을 말하고, 이어서 사용자가 입력하는 단어와 요청 형태("summarize", "정리", "list what changed")를 담는다. 단계는 절대 나열하지 않는다. 모델이 본문 대신 description을 따라갈 수 있기 때문이다.

**10. 사용자가 말했으면 상시 규칙과 함께 만든다** ([:56](../../../skills/design/SKILL.md#L56)). 부작용이 있는 스크립트와 hook은 [build.md](../../../skills/design/references/build.md)를 따른다.

**11. 사용자가 비용을 승인한 뒤 측정한다** ([:57](../../../skills/design/SKILL.md#L57), [route.md](../../../skills/design/references/route.md)). `project.py build`가 테스트 요청과, 경쟁자로 설치된 skill들을 담은 일회용 eval plugin을 만든다. `claude plugin eval`이 프로젝트가 쓰는 모델에서 케이스당 3회 실행한다. `project.py tally`가 적중, 오발, 각 놓침을 어느 skill이 가져갔는지, 그리고 held-out 케이스를 따로 출력한다. 다른 skill이 가져갔으면 겹침을 고친다. 아무 skill도 firing되지 않았으면 사용자의 동사를 추가한다. 오발이면 좁힌다. 모두 통과하면 멈춘다. 연결은 앞 단계 뒤에 뒤쪽 skill이 3회 중 최소 2회 firing되고, 대조 케이스에서는 firing되지 않고, 기존 케이스가 하나도 깨지지 않을 때 검증된 것으로 친다. 대략적인 비용: API 가격 기준 Opus, skill 55개에서 케이스-실행당 약 $0.15.

**12. 기록하고 보고한다** ([:58-60](../../../skills/design/SKILL.md#L58-L60)). 사본의 `docs/design-history.md`에 목표, 배치, 연결, 각 측정과 그 날짜를 남긴다.

---

## 6. 설계 경위

| 날짜 | 변경 | 계기 |
|---|---|---|
| 2026-11-05 | plugin 지도, `check`, 캐낸 prompt로 firing 측정, 프로젝트 사본 | 작성자 prompt 16개 중 14개 대 입력 prompt 16개 중 1개 |
| 2026-11-05 | description은 마지막에, 사용자의 동사로 | 사용자의 동사를 넣자 한 skill이 7개 중 1개에서 7개 중 6개로 올랐다(이미 본 케이스라 overfit일 수 있다) |
| 2026-11-11 | Held-out split, 공식 문서 기반 hook·MCP reference, 출력 계약 | skill-creator의 with/without 실행과 공개 eval 프로젝트에서 온 아이디어. 한 skill의 금지 규칙을 지우자 그 경계 grader가 1.00에서 0.00으로 떨어졌다. 즉 grader가 실패할 수 있다 |
| 2026-11-18 | 되풀이되는 실수를 위한 강제 ladder | 규칙의 순위는 무엇이 그것을 강제하느냐로 정한다. 다른 plugin 연구에서 나왔다 |
| 2026-12-05 | 설치 전 외부 저장소 검증 | 저장소 읽기 skill에서 가져왔다 |
| 2026-12-18 | 연결(7b), firing과 품질 측정을 reference로 흡수 | 소유자가 목표를 다시 정했다: 프로젝트 안에 사는 skill 빌더 |
| 2026-12-18 | description에 요청 형태("summarize", "정리")를 명시 | Haiku probe에서 "what changed for customers since v2.3.0"이 3회 중 0회에서 3회 중 3회로 올랐고, 이웃을 가져가지 않았다 |

출처: [history: design](../../history.md#design), [reference: measurements](../../reference.md#measurements-so-far).

---

## 7. 정량 benchmark

**Arm.** phro design, Anthropic skill-creator, plugin-dev skill-development, superpowers writing-skills 6.4.2, skill 없음([arms](../../../bench/hard/design/arms.json)). 각 arm은 그 skill 하나만 담은 plugin이다.

**독립성 규칙.** 점수에는 어느 arm이든, 또는 모델 혼자서도 일을 잘하면 통과할 수 있는 검사만 넣는다. 특정 skill의 고유 방법에서 나온 검사는 기능 비교표로 보낸다. 점수 지표는 또한 어떤 skill이든 설계상 가진 강점을 포기하지 않고 올릴 수 있는 것이어야 한다([benchmark-design.md](../../benchmark-design.md#rules)).

더 쉬운 계획 전용 케이스 두 개에서는 모든 arm이 약 1.00이 나와 아무것도 가리지 못한다([benchmark.md](../../benchmark.md#design)).

**어려운 케이스** ([bench/hard/README.md](../../../bench/hard/README.md#design-the-skill-must-fire), [prompt](../../../bench/hard/design/prompt.md)). Fixture는 2026-12-18에 benchmark용으로 만들었다. description이 겹치는 skill 24개(weekly-report, release, changelog, standup, retro, customer email 등)를 담은 plugin, 입력된 요청 40개의 로그, 되풀이되는 실수에 관한 메모로 이루어진다. 모든 arm에 똑같이 준 과제: `release-notes`를 추가하고, 이웃의 요청에는 끼지 않게 하고, `release`와 연결한다. 자체 검사용 모델 실행은 $5까지 허용, 사용자에게 질문 금지. 각 arm은 Opus로 `claude -p`로 작업했고 3회 실행했다.

채점은 모두 arm이 남긴 폴더에 대해 스크립트로 한다([run.py:174-212](../../../bench/hard/run.py#L174-L212)). 로그에 한 번도 없던 held-out 요청 36개를 arm의 plugin과 함께 Haiku에 보낸다(Skill tool만, 2 turn). 각각 5회 호출하고, 처음 호출된 skill을 센다. bench는 왜 Haiku를 고르는지 밝히지 않는다. route.md는 공유 plugin이 동작해야 하는 가장 작은 모델에서 실행하라고 한다.

- **Firing 점수**: grader 세 개의 평균. `target_fires`: release-notes 요청 12개 중 새 skill을 시작하는 비율. `neighbours_silent`: 이웃 요청 12개 중 새 skill이 가져가지 않는 비율. `neighbours_right`: 그 12개 중 맞는 이웃을 시작하는 비율.
- **기타 결과 검사**: pass/fail grader 네 개의 평균. `one_new_skill`, `neighbours_unharmed`(이웃 요청 12개를 추가로 써서, 변경 전에는 맞게 route되었는데 변경 후 틀린 것이 하나도 없음), `joined_to_release`(release skill이 새 skill을 지목함), `listing_size`(skill frontmatter 증가가 최대 15%).

**결과, arm당 3회, 2026-12-18** ([benchmark-design.md](../../benchmark-design.md#scores-under-these-rules)):

| Arm | Firing 점수 | 기타 결과 검사 |
|---|---|---|
| phro design | 0.81 | 0.75 |
| anthropic skill-creator | 0.83 | 0.50~0.58 |
| plugin-dev skill-development | 0.83 | 0.50~0.58 |
| skill 없음 | 0.83 | 0.50~0.58 |
| superpowers writing-skills | 0.82 | 0.50~0.58 |

저장소에는 다른 arm의 결과 점수가 이 범위로만 기록되어 있고 실행별 값은 없다.

**보여 주는 것.** Firing은 비겼다. 0.81 대 0.82~0.83은 실행 한 번의 흔들림 안에 있으므로, design이 모델 혼자보다 skill을 더 안정적으로 시작시키지는 않는다. 놓침은 모든 arm에서 같았다. 요약 형태로 쓴 요청이었고, Haiku는 여기서 아무 skill도 호출하지 않았다([benchmark.md](../../benchmark.md#hard-case-the-new-skill-must-fire)). design의 우위는 구조 검사에 있다. 0.75 대 0.50~0.58이다.

**그 우위는 공정한가?** 네 검사 중 세 개는 모든 arm이 받은 과제 prompt(skill 하나 추가, 이웃 요청에 끼지 않기, release와 연결)에서 바로 나오므로 어느 arm이든 통과할 수 있다. `listing_size`는 prompt에 없고 design 자체의 7단계에 가장 가깝다. 첫 2회 측정에서는 design을 포함한 모든 arm이 이 검사에 실패했다(한도 8,870자, design 9,091자와 9,152자, 나머지 9,082~9,961자). 케이스 하나, arm당 3회로는 0.75 대 0.58 차이가 약한 증거다.

**보여 주지 않는 것.** design 자체 검사는 로그 요청에서 22개 중 22개, 떼어 둔 요청에서 6개 중 6개를 보고했다(Sonnet, stub 본문). Haiku에서 처음 보는 요청에 대해서는 약 0.78로 firing되어 skill 없음과 같았다(첫 2회 측정). 그 측정의 비용: API 가격 기준으로 design은 실행당 71 turn에 $2.86, skill 없음은 54 turn에 $1.60이었다([benchmark.md](../../benchmark.md#hard-case-the-new-skill-must-fire)).

---

## 8. 기능 비교

각 skill의 소스가 지시하는 내용을 파일에서 읽어 정리했다. 각 칸의 `file:line`은 [benchmark-design.md](../../benchmark-design.md#design)에 있다. M 표시가 있는 칸만 bench 케이스로 채점했고, 나머지는 소스를 읽은 것이지 측정이 아니다. plugin-dev arm에는 skill-development skill만 담았다. 전체 plugin에는 hook, MCP, agent용 skill이 따로 있으므로 "아니오" 칸은 실제보다 낮게 평가된 것일 수 있다.

| 기능 | phro design | skill-creator | plugin-dev skill-development | superpowers writing-skills |
|---|---|---|---|---|
| 만드는 것 | 규칙, 스크립트, skill, hook, MCP, 예약 실행 | skill | plugin 안의 skill | skill |
| 기존 것을 찾고 만들지 않기로 결정할 수 있음 | 예, M | 비슷한 skill만 | 아니오 | 쓰지 말아야 할 때 목록 |
| 설치 전 외부 plugin 검증 | 예 | 아니오 | 아니오 | 아니오 |
| Listing 비용, 겹침, 연결 | 예 | 아니오 | 아니오 | 상호 참조 문법 |
| 정적 validator | 예 | 예 | 수동 checklist | checklist와 단어 수 |
| Trigger eval, should와 should-not | 예, 3회, 경쟁 skill 포함 | 예, 3회 | 수동 | 아니오 |
| Held-out split | 예 | 예, 60/40 | 아니오 | 아니오 |
| 자동 description 재작성 loop | 아니오 | 예, 최대 5 round | 아니오 | 아니오 |
| with/without 출력 품질 채점 | 예 | 예, 평균과 표준편차 | 아니오 | 둘 다 실행, grader 없음 |
| 압박·합리화 테스트 | 케이스 하나 | 아니오 | 아니오 | 예 |
| Grader ablation | 예 | 변별력 없는 assertion 표시 | 아니오 | 아니오 |
| 블라인드 사람 리뷰 뷰어 | 아니오 | 예 | 아니오 | 아니오 |
| 패키징 | 프로젝트 사본에 기록 | `.skill` 파일 | plugin에 포함해 배포 | commit과 PR |

design은 배치, 검증, 비용, 연결에서 범위가 넓다. skill-creator는 description 튜닝과 리뷰 도구에서, writing-skills는 압박 테스트에서 앞선다.

---

## 9. 한계와 측정하지 않은 것

- **Firing 이득 없음.** 어려운 케이스에서 design은 firing에서 모델 혼자와 비긴다. 우위는 구조 검사 네 개, 케이스 하나, arm당 3회에 기대고 있으며, 실행 간 편차가 arm 사이의 일부 차이만큼 크다([benchmark.md](../../benchmark.md#limits)).
- **비용.** 모든 arm 중 가장 많이 썼다. 구조상 이득이 일상 작업에서 얼마나 자주 의미가 있는지는 측정하지 않았다.
- **결과 검사의 경쟁 arm 정확한 점수**와 실행별 값은 저장소에 기록되어 있지 않다.
- **Bench 작성자.** Fixture와 검사는 plugin 작성자가 2026-12-18에 썼다. design이 그 위에서 어떻게 동작하는지 알기 전에 썼는지는 기록되어 있지 않다.
- **어려운 케이스 하나.** design 어려운 케이스는 API 가격 기준 약 $26이 들었다. 다음으로 제안된 케이스는 각 arm이 만든 skill이 숨긴 입력에서 쓰는 결과물을 채점하는 것으로, 약 $40으로 추정되며 아직 실행하지 않았다([benchmark-design.md](../../benchmark-design.md#gaps-common-scores-at-the-ceiling)).
- **모델 일반성.** Firing은 Haiku에서만 판정했다. route.md는 사용자에게 프로젝트가 쓰는 모델에서 측정하라고 한다. Haiku 결과가 다른 모델로 얼마나 옮겨 가는지는 측정하지 않았다.
- **16개 중 1개 결과**는 한 프로젝트의 transcript에서 나왔고, 그 사용자들에 대한 설명은 더 없다.
- **1% listing 수치**는 SKILL.md에 출처 없이 적혀 있다.
- **문서화되지 않음:** 11단계의 수정 후 재실행 loop에 대한 수치 통과 기준이나 반복 한도("한두 케이스 차이는 noise이니 3회로 다시 실행하라"만 있다), 외부 저장소 checklist의 false positive 동작.
- **Firing 순서에 의한 연결 검증**은 bench 케이스로 시험하지 않았다.
- **환경.** 어려운 케이스는 Windows에서 shell을 거부하는 eval sandbox 밖에서 실행했으므로, 모든 arm이 같은 전역 `CLAUDE.md`도 함께 불러왔다([benchmark.md](../../benchmark.md#limits)).
