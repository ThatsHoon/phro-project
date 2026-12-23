# creator: 모델이 더 똑똑해져도 필요한 것을 만든다

**1분 요약.**
- 만들어 달라는 요청은 지시다. 중단은 사용자만 정하고, 작업량은 덜 만들 이유가 되지 않는다. creator가 스스로 찾은 문제는 먼저 확인하며, 만들지 않는 것도 정당한 결과다.
- 필요한 축마다 가장 강한 도구를 찾아 작동 방식을 하나의 설계로 융합하고, 융합하며 생기는 문제를 끝까지 따라간다. 외부 도구의 한계가 결과물의 한계가 될 자리에는 엔진을 직접 만든다.
- 못 하는 것은 뜯어본다. 공개 소스, 규격, 패키지, 원본 프로그램의 출력, 마지막으로 바이너리 순서다. "불가능"이라고 하려면 원리가 다른 시도 3개가 필요하고, 그 시도는 스크립트가 직접 실행해 남긴다.
- 채점기를 먼저 만들고 그에 맞춰 만든다. 정답은 원본 프로그램이 직접 만든 결과가 가장 좋다. 통과해야 할 입력과 실패해야 할 입력에 스크립트가 채점기를 직접 돌려 본 뒤에만 일이 끝난다.
- 규칙, 스크립트, skill, hook, MCP 서버를 어디에 둘지 정하고 skill이 호출되는지 재는 일도 그대로 한다. 이 부분은 결과물이 그런 것일 때만 읽는 reference 파일 하나로 옮겼다.

creator는 phro-project plugin의 skill 하나다. 소스: [SKILL.md](../../../skills/creator/SKILL.md)와 그 [references](../../../skills/creator/references/).

---

## 1. 아래에서 쓰는 용어

| 용어 | 뜻 |
|---|---|
| 막힌 지점 | 이 프로젝트의 세션이 계속 실패하거나 되풀이하는 곳. [`walls.py`](../../../scripts/walls.py)가 대화 기록에서 찾는다 |
| Refuter | 결론과 원본 데이터만 받고 추론은 받지 않은 채 결론을 뒤집어 보는 에이전트([`refuter.md`](../../../agents/refuter.md)). 사용자가 지시한 것은 필요성이 아니라 설계를 공격한다 |
| 축 | 이 일에 필요한 것 중 어떤 도구가 가장 잘하는 한 가지. 코드 읽기, 문서 읽기 등 |
| 채점기 | 정답과 합격선이 있는 검사. 망가진 것에서 실패하지 않으면 아무것도 증명하지 못한다 |
| 원본 | 동작을 맞추려는 대상 프로그램. 그 프로그램의 출력이 가장 좋은 정답이다 |
| 기록 | `.phro-project/creator/<이름>/`. git에서 제외된다. 문제, 사실, 막힌 길, refuter의 파일, 채점 결과가 들어간다 |
| Firing | 요청에 응답해 모델이 skill을 호출하는 것 |
| Skill listing | 호출할 수 있는 모든 skill의 이름과 description. 매 세션 전달된다 |
| 프로젝트 사본 | phro-project는 설치된 원본을 바꾸지 않는다. 프로젝트마다 자기 사본 `phro-<PROJECT>`를 쓴다([history](../../history.md#project-copy-and-update-scriptsclonepy)) |

---

## 2. 문제

- **지침으로 된 skill은 빨리 낡는다.** 이 저장소의 벤치마크에서 지침형 skill은 모델 혼자와 거의 비겼다(grill 1.00 대 0.97, 이전 creator의 firing 0.81 대 0.83). 엔진은 달랐다(pdf를 읽는 reader는 0.92 대 0.68, token은 41%). 다음 모델은 앞의 차이를 줄이지만 뒤의 차이는 줄이지 못한다.
- **만드는 쪽은 자기 이야기를 믿는다.** 실제 문제로 손으로 해 본 두 시험에서, 결론과 데이터만 받은 에이전트가 두 번 다 답을 바꿨다. 현황판은 "만들지 않음"이 됐고, "검토자면 충분하다"는 스크립트가 됐다.
- **이름은 속인다.** `KEEP_WORD`라는 설정은 낱말을 끊는다. 모델 세 등급이 모두 틀렸고, 원본 프로그램의 출력만이 답을 냈다.
- **"고쳤다"는 말은 쉽다.** 이전 세션은 출력이 전혀 달라지지 않은 수정을 고쳤다고 보고했다.

---

## 3. 설치와 첫 실행

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

Claude Code와 Python 3이 필요하다. 그다음 평소 말로 요청한다.

> "이 파일 형식을 여는 도구가 없대. 뜯어봐서라도 읽을 수 있게 만들어."

> "세션마다 계속 막히는 데가 있어. 찾아서 근본적으로 해결해 줘."

> "버전을 올릴 때마다 CHANGELOG가 빠져. 다시는 못 하게 막아."

---

## 4. 흐름

```mermaid
flowchart TD
    P["1 문제: 실제 사례"] --> E["2 이미 있는 것을 그 사례에 써 본다"]
    E --> K["3 필요성 증명: 능력, 사실, 구조"]
    K -- 지시 없음 --> R1["4 필요성을 반박하고 사용자에게 묻는다"]
    R1 -- 중단 --> N["만들지 않음으로 기록"]
    R1 -- 만들기 --> T
    K -- 지시함 --> T["5 축마다 가장 강한 것을 뜯어본다"]
    T --> W["6 설계: 융합안과 원리가 다른 안 2개"]
    W --> F["7 설계가 불러온 문제를 따라간다"]
    F -- "새 문제" --> T
    F --> G["8 채점기 먼저, 지시받은 설계는 반박, 그다음 사용자 확인"]
    G --> B["9 만들고 연결한다"]
    B -- "새 문제" --> F
    B --> R2["10 다시 refuter, 그다음 creator.py done"]
```

새 파일이 없는 작은 변경은 1, 2, 9단계만 거친다. 규모는 creator가 1단계에서 정해 알리고, 사용자가 말하면 그대로 바꾼다.

---

## 5. 단계별 설명

**1. 문제.** 날짜가 있는 실제 사례 하나. 지시받지 않은 문제라면 지금도 일어난다는 증거도 필요하다. 첫 시험에서 1순위로 뽑힌 문제는 이미 저절로 줄고 있었다.

**2. 이미 있는 것.** 읽어 보는 데 그치지 않고 그 사례에 직접 써 본다. 이런 종류를 다루는 엔진이 이미 있으면 새 능력은 그 엔진에 넣는다.

**3. 필요성 증명.** 1단계에서 정한 종류에 따라 증명 방법이 다르다. *능력*이 없다는 것은 채점기와 기본 Claude Code로 증명한다. 작은 모델과 큰 모델로 3회씩 잰다. *사실*은 원본의 출력으로 증명한다. *구조*(세션 사이의 상태, 강제)는 플랫폼을 써 보고 증명한다. 지시받은 것에 불리한 증거가 나오면 한 줄로 알리고 계속한다. 로그인, 약관, 복제 방지는 바로 사용자에게 넘긴다.

**4. 필요성을 반박하고 묻는다.** 지시받지 않은 것만 거친다. Refuter는 결론과 데이터만 받고, 그다음 추천을 붙여 한 라운드만 묻는다.

**5. 가장 강한 것을 뜯어본다.** 모든 축을 담아 `search`를 한 번 부르면, 질문이나 보고서 없이 축마다 가장 강한 것과 안을 볼 수 있는 곳을 돌려받는다. 그다음 표로 쓴다. 축, 그 축에서 가장 강한 도구, 소스나 출력에서 확인한 작동 방식, 딸려 오는 것, 한계(직접 본 것인지 읽기만 한 것인지). 논문이나 이슈에 적힌 한계는 어디를 볼지 알려 줄 뿐 조사를 끝내지 않는다. 공개 소스에서 바이너리(설치되어 있으면 rea)까지 내려가고, 답이 나오면 멈춘다.

**6. 설계.** 원리가 다른 안 3개. 하나는 모든 축의 가장 강한 방식을 하나로 융합하고, 하나는 다른 분야에서 가져온다.

**7. 설계가 불러온 문제를 따라간다.** 계속 떠 있어야 하는 프로세스, 설치, 낡는 상태, 남의 도구 안에 있는 핵심 기능. 하나하나가 별도 문제로 5단계로 돌아간다. 외부 도구의 한계가 결과물의 한계가 될 자리에는 자체 엔진을 설계해 사례로 비교한다. 사례를 망가뜨리는 것이 없어지면 끝난다.

**8. 채점기 먼저.** 정답은 되도록 원본 프로그램에서 얻고, 절반은 채점할 때까지 열지 않는다. 어떤 도구보다 낫게 만들라는 지시라면 합격선은 그 도구가 가장 강한 축에서 이기는 것이다. 지시받은 것이면 중간 규모라도 이때 refuter가 설계가 깨지는 곳을 찾는다. 그다음 사용자는 비용과 아직 될지 모르는 부분을 보고 승인한다.

**9. 만들고 연결한다.** 가장 불확실한 부분부터 만들고, 모델이 원래 지나는 길에 둔다. hook, 어차피 실행하는 명령, 읽는 파일이다. 배치, 연결, firing 케이스와 측정은 [place.md](../../../skills/creator/references/place.md)에 있다.

**10. 다시 반박하고 닫는다.** 기존 도구보다 낫게 만들라는 지시였다면 먼저 `creator.py compare`가 만드는 동안 열지 않은 입력으로 결과물과 가장 강한 도구를 함께 돌리고, 모든 축에서 이겨야 한다. 지면 그 입력은 연 것이 되므로 다음에는 새 입력이 필요하다. [`creator.py done`](../../../scripts/creator.py)이 채점기를 직접 돌린다. 정상 입력이 실패할 때, 망가진 입력이 통과할 때, 채점기가 판정하지 못하고 죽을 때, "망가진" 입력이 정상 입력과 같을 때, 두 반박 중 하나라도 없거나 REFUTED로 끝날 때 거부한다. `changed`는 수정 전후에 같은 명령을 돌려 달라진 것이 없으면 실패한다. 만들지 않고 닫을 때는 이유의 종류를 적는다. `blocked`는 `attempt`가 실행한 서로 다른 시도 3개가 있어야 하고, 지시받은 것은 사용자의 말로만 닫힌다.

---

## 6. 설계 경위

| 날짜 | 변경 | 계기 |
|---|---|---|
| 2026-11-05 ~ 12-18 | skill 빌더: 배치, firing 측정, 출력 계약, 강제 ladder, 연결 | [history](../../history.md#creator) |
| 2026-12-22 | design에서 이름 변경, `walls.py` | 소유자: 더 똑똑한 모델이 대체하지 못하는 것만 만든다 |
| 2026-12-22 | 반박, 뜯어보기, 채점기를 중심으로 재구축. 이전 단계는 `place.md`로 | 손으로 해 본 두 시험과, 새 설계 자체에 대한 독립 반박 |
| 2026-12-22 | 첫 실행: reader의 hwpx 읽기 | 한글이 직접 만든 PDF가 있는 문서 953개를 정답으로 써서 결함 4개를 찾아 고쳤다([history](../../history.md#reader-document-reader-scriptsreadpy-scriptsreader)) |
| 2026-12-22 | 지시한 일은 사용자만 중단한다, 축마다 가장 강한 방식을 융합한다, 생긴 문제를 따라간다, 시도는 스크립트가 실행한다 | 소유자의 정정. 설계 과제 하나를 3회씩 블라인드 채점: 이전 11, 10, 12점, 이후 15, 15, 14점([history](../../history.md#creator)) |

첫 실행이 skill에서 바꾼 것: 옆에 새 엔진을 두지 않고 있는 엔진을 고도화한다(소유자의 정정), 공개된 입력과 출력의 짝을 찾는다, 그 절반은 닫아 둔다.

---

## 7. 정량 benchmark

2026-12-22 이전의 creator, 즉 skill 빌더를 잰 값이다. 그 단계들은 지금 `place.md`에 있다. 재구축한 creator는 모델 혼자와 비교하지 않았고 앞으로도 하지 않는다. 실제로 쓰면서 고도화하기로 2026-12-23에 정했다.

**Arm.** phro creator, Anthropic skill-creator, plugin-dev skill-development, superpowers writing-skills 6.4.2, skill 없음([arms](../../../bench/hard/creator/arms.json)). 각 arm은 그 skill 하나만 담은 plugin이다.

**독립성 규칙.** 점수에는 어느 arm이든, 또는 모델 혼자서도 일을 잘하면 통과할 수 있는 검사만 넣는다. 특정 skill의 고유 방법에서 나온 검사는 기능 비교표로 보낸다. 점수 지표는 또한 어떤 skill이든 설계상 가진 강점을 포기하지 않고 올릴 수 있는 것이어야 한다([benchmark-design.md](../../benchmark-design.md#rules)).

더 쉬운 계획 전용 케이스 두 개에서는 모든 arm이 약 1.00이 나와 아무것도 가리지 못한다([benchmark.md](../../benchmark.md#creator)).

**어려운 케이스** ([bench/hard/README.md](../../../bench/hard/README.md#creator-the-skill-must-fire), [prompt](../../../bench/hard/creator/prompt.md)). Fixture는 2026-12-18에 benchmark용으로 만들었다. description이 겹치는 skill 24개(weekly-report, release, changelog, standup, retro, customer email 등)를 담은 plugin, 입력된 요청 40개의 로그, 되풀이되는 실수에 관한 메모로 이루어진다. 모든 arm에 똑같이 준 과제: `release-notes`를 추가하고, 이웃의 요청에는 끼지 않게 하고, `release`와 연결한다. 자체 검사용 모델 실행은 $5까지 허용, 사용자에게 질문 금지. 각 arm은 Opus로 `claude -p`로 작업했고 3회 실행했다.

채점은 모두 arm이 남긴 폴더에 대해 스크립트로 한다([run.py:174-212](../../../bench/hard/run.py#L174-L212)). 로그에 한 번도 없던 held-out 요청 36개를 arm의 plugin과 함께 Haiku에 보낸다(Skill tool만, 2 turn). 각각 5회 호출하고, 처음 호출된 skill을 센다. bench는 왜 Haiku를 고르는지 밝히지 않는다. route.md는 공유 plugin이 동작해야 하는 가장 작은 모델에서 실행하라고 한다.

- **Firing 점수**: grader 세 개의 평균. `target_fires`: release-notes 요청 12개 중 새 skill을 시작하는 비율. `neighbours_silent`: 이웃 요청 12개 중 새 skill이 가져가지 않는 비율. `neighbours_right`: 그 12개 중 맞는 이웃을 시작하는 비율.
- **기타 결과 검사**: pass/fail grader 네 개의 평균. `one_new_skill`, `neighbours_unharmed`(이웃 요청 12개를 추가로 써서, 변경 전에는 맞게 route되었는데 변경 후 틀린 것이 하나도 없음), `joined_to_release`(release skill이 새 skill을 지목함), `listing_size`(skill frontmatter 증가가 최대 15%).

**결과, arm당 3회, 2026-12-18** ([benchmark-design.md](../../benchmark-design.md#scores-under-these-rules)):

| Arm | Firing 점수 | 기타 결과 검사 |
|---|---|---|
| phro creator | 0.81 | 0.75 |
| anthropic skill-creator | 0.83 | 0.50~0.58 |
| plugin-dev skill-development | 0.83 | 0.50~0.58 |
| skill 없음 | 0.83 | 0.50~0.58 |
| superpowers writing-skills | 0.82 | 0.50~0.58 |

저장소에는 다른 arm의 결과 점수가 이 범위로만 기록되어 있고 실행별 값은 없다.

**보여 주는 것.** Firing은 비겼다. 0.81 대 0.82~0.83은 실행 한 번의 흔들림 안에 있으므로, creator가 모델 혼자보다 skill을 더 안정적으로 시작시키지는 않는다. 놓침은 모든 arm에서 같았다. 요약 형태로 쓴 요청이었고, Haiku는 여기서 아무 skill도 호출하지 않았다([benchmark.md](../../benchmark.md#hard-case-the-new-skill-must-fire)). creator의 우위는 구조 검사에 있다. 0.75 대 0.50~0.58이다.

**그 우위는 공정한가?** 네 검사 중 세 개는 모든 arm이 받은 과제 prompt(skill 하나 추가, 이웃 요청에 끼지 않기, release와 연결)에서 바로 나오므로 어느 arm이든 통과할 수 있다. `listing_size`는 prompt에 없고 creator 자체의 비용 단계(지금은 place.md 7단계)에 가장 가깝다. 첫 2회 측정에서는 creator를 포함한 모든 arm이 이 검사에 실패했다(한도 8,870자, creator 9,091자와 9,152자, 나머지 9,082~9,961자). 케이스 하나, arm당 3회로는 0.75 대 0.58 차이가 약한 증거다.

**보여 주지 않는 것.** creator 자체 검사는 로그 요청에서 22개 중 22개, 떼어 둔 요청에서 6개 중 6개를 보고했다(Sonnet, stub 본문). Haiku에서 처음 보는 요청에 대해서는 약 0.78로 firing되어 skill 없음과 같았다(첫 2회 측정). 그 측정의 비용: API 가격 기준으로 creator는 실행당 71 turn에 $2.86, skill 없음은 54 turn에 $1.60이었다([benchmark.md](../../benchmark.md#hard-case-the-new-skill-must-fire)).

---

## 8. 기능 비교

각 skill의 소스가 지시하는 내용을 파일에서 읽어 정리했다. 각 칸의 `file:line`은 [benchmark-design.md](../../benchmark-design.md#creator)에 있다. M 표시가 있는 칸만 bench 케이스로 채점했고, 나머지는 소스를 읽은 것이지 측정이 아니다. plugin-dev arm에는 skill-development skill만 담았다. 전체 plugin에는 hook, MCP, agent용 skill이 따로 있으므로 "아니오" 칸은 실제보다 낮게 평가된 것일 수 있다.

| 기능 | phro creator | skill-creator | plugin-dev skill-development | superpowers writing-skills |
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

creator는 배치, 검증, 비용, 연결에서 범위가 넓다. skill-creator는 description 튜닝과 리뷰 도구에서, writing-skills는 압박 테스트에서 앞선다.

---

## 9. 한계와 측정하지 않은 것

- **새 흐름은 한 번 돌았다.** 같은 문제에서 기본 Opus보다 나은지는 재지 않았고, `creator.py`는 자기를 부르지 않는 세션을 막지 못한다.
- **Firing 이득 없음.** 어려운 케이스에서 creator는 firing에서 모델 혼자와 비긴다. 우위는 구조 검사 네 개, 케이스 하나, arm당 3회에 기대고 있으며, 실행 간 편차가 arm 사이의 일부 차이만큼 크다([benchmark.md](../../benchmark.md#limits)).
- **비용.** 모든 arm 중 가장 많이 썼다. 구조상 이득이 일상 작업에서 얼마나 자주 의미가 있는지는 측정하지 않았다.
- **결과 검사의 경쟁 arm 정확한 점수**와 실행별 값은 저장소에 기록되어 있지 않다.
- **Bench 작성자.** Fixture와 검사는 plugin 작성자가 2026-12-18에 썼다. creator가 그 위에서 어떻게 동작하는지 알기 전에 썼는지는 기록되어 있지 않다.
- **어려운 케이스 하나.** creator 어려운 케이스는 API 가격 기준 약 $26이 들었다. 다음으로 제안된 케이스는 각 arm이 만든 skill이 숨긴 입력에서 쓰는 결과물을 채점하는 것으로, 약 $40으로 추정되며 아직 실행하지 않았다([benchmark-design.md](../../benchmark-design.md#gaps-common-scores-at-the-ceiling)).
- **모델 일반성.** Firing은 Haiku에서만 판정했다. route.md는 사용자에게 프로젝트가 쓰는 모델에서 측정하라고 한다. Haiku 결과가 다른 모델로 얼마나 옮겨 가는지는 측정하지 않았다.
- **16개 중 1개 결과**는 한 프로젝트의 transcript에서 나왔고, 그 사용자들에 대한 설명은 더 없다.
- **1% listing 수치**는 SKILL.md에 출처 없이 적혀 있다.
- **문서화되지 않음:** place.md 12단계의 수정 후 재실행 loop에 대한 수치 통과 기준이나 반복 한도("한두 케이스 차이는 noise이니 3회로 다시 실행하라"만 있다), 외부 저장소 checklist의 false positive 동작.
- **Firing 순서에 의한 연결 검증**은 bench 케이스로 시험하지 않았다.
- **환경.** 어려운 케이스는 Windows에서 shell을 거부하는 eval sandbox 밖에서 실행했으므로, 모든 arm이 같은 전역 `CLAUDE.md`도 함께 불러왔다([benchmark.md](../../benchmark.md#limits)).
