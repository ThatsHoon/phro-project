# grill

**1분 요약.** grill은 무언가를 만들기 전에 계획에 대해 사용자를 인터뷰하는 Claude Code skill이다. 저장소에서 찾을 수 있는 사실은 모두 직접 찾고, 사용자에게는 결정만 묻는다. 한 라운드에 질문은 최대 5개이고, 질문마다 권장 답과 그 이유가 붙는다. 라운드 끝에는 `Later:` 줄이 붙어 뒤로 미뤄 둔 질문과 각 질문이 막는 위험을 나열한다. 열린 결정이 남지 않고 사용자가 확인할 때까지 계속 묻고, 그다음 결정을 다음 세션이 찾을 수 있는 곳에 기록한다. 원본 skill 및 다른 두 도구와 비교한 benchmark에서 모든 도구가 빈틈을 거의 다 찾았다. 측정된 grill의 우위는 모든 질문에 권장 답이 붙는다는 점이다.

## 설치와 시작

grill은 phro-project plugin에 들어 있다([README](../../../README.md#install)).

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

Claude Code와 Python 3이 필요하다. 세션에서 "grill me", "grill this", "stress-test this plan", "interview me about this design"이라고 말하면 시작한다. 어느 저장소에서나 동작한다. 두 단계는 plugin 폴더(`docs/core/`, `queue/`)가 있으면 그것을 쓴다. 폴더가 없으면 세션 임시 폴더의 파일 하나가 유일한 기록이 되고, grill은 그 사실을 알린다.

## 용어

- **Design tree**: 계획의 결정들을, 각 결정에 의존하는 결정과 연결해 둔 구조다. "queue를 쓴다"가 "어떤 queue 라이브러리를 쓸까"보다 먼저 온다.
- **Frontier**: 의존하는 결정이 모두 정해져서 지금 답할 수 있는 결정들이다. grill은 frontier에서만 질문한다.
- **사실과 결정**: 사실은 파일, 도구, 웹, 짧은 테스트로 답할 수 있는 것이라 grill이 직접 찾는다. 결정은 사용자만 내릴 수 있는 선택이다.
- **Tree 파일**: `grill-<topic>.md`, 세션 scratch 폴더에 두는 작업 메모다. tree, 답, 열린 질문을 담고 있어서 인터뷰가 **compaction**(Claude Code가 긴 대화를 요약해 context를 비우는 것)을 거쳐도 이어진다.
- **`docs/core/`**: 정해진 프로젝트 결정을 모아 두는 plugin 폴더다. **`queue/`**: 소유자의 결정을 기다리는 티켓을 모아 두는 plugin 폴더다. **Code graph**: 코드가 어디 있는지(`find`)와 변경이 무엇에 영향을 주는지(`impact`)를 담은 plugin의 index다.

## 한 라운드의 모습

아래는 benchmark의 `queue-migration` 케이스에서 나온 실제 첫 라운드의 일부다. 계획은 고객 약 4,000명에게 보내는 야간 이메일 루프를 cron에서 job queue로 옮기는 것이었다. 텍스트는 줄였다. 질문 5개 중 2개만 보이고, skill의 질문 표시와 화살표 표시는 여기서 `[?]`와 `->`로 나타냈다.

```
Your two open points are already answered by the repo:
- Queue library: Celery is already a dependency (requirements.txt:2, celery==5.4.0, with redis==5.0.8).
- Redis: It already runs in production as the redis:7 service in deploy/compose.yml:4. [...]

[?] Q1 - Duplicate emails: Each job sends to one customer. A job interrupted by a deploy
restart or a crash will run again. Should each job record "sent for customer X on date D"
and skip if that record already exists, so a retry never sends twice?

-> Yes: keep a sent-marker per (customer, report date), checked before sending and written after.
Deploys give the worker only 10 seconds to stop, so jobs will be cut off mid-run.

[?] Q2 - What starts the run at 02:00: Removing the cron entry leaves nothing to create the
4,000 jobs. Should we add a Celery beat service in compose that schedules one "fan out" job?

-> Yes: add a beat service next to a new worker service in deploy/compose.yml.
Celery is already installed. [...]

[Q3 to Q5: losing the queue on deploy, failing jobs, email send limit]

Later:
- Switching over from cron (both run on one night, or neither does; lean: ship the queue path
  behind a flag, then remove cron in the same deploy that turns the flag on).
- Delivery deadline and monitoring (you can't tell when the run is late or incomplete; lean:
  compare sent and failed counts to the expected count at 06:00 and alert if they don't match).
[two more items]
```

각 질문은 "yes"라고 답하면 권장 답을 받아들이는 형태로 쓰여 있다. 이유 줄은 답을 되풀이하지 않고 파일에서 찾은 사실(10초 정지 시간)에 근거한다.

## 막는 문제

짧은 계획은 대부분의 결정을 암묵적으로 남긴다. "사용자 row와 사용자에게 속한 모든 것을 삭제한다"는 세금 때문에 보관하는 청구서, 아직 결제 중인 구독, 이메일을 계속 들고 있는 검색 index에 대해 아무것도 말하지 않는다. 이런 계획으로 구현하는 모델은 빈틈마다 말없이 추측으로 채운다.

모델에게 "먼저 질문해 달라"고 하면 도움이 되지만, benchmark에서 모델 단독(skill 없음, 케이스당 3회 실행)은 여전히 다음과 같이 했다.

- 대부분의 실행에서 제안 없는 질문을 남겼다. 모든 질문에 권장 답이 붙은 실행은 9회 중 1회였다.
- 이 항목을 확인한 모든 실행에서 한 번에 7개가 넘는 질문을 했다(6회 중 제한 안에 든 것 0회).
- `queue-migration` 3회 중 2회에서 저장소가 이미 답한 것(Celery나 Redis를 쓰는지)을 사용자에게 물었다.

이 수치는 3회 실행 benchmark의 `score.tsv`에서 나왔다(실행 출력은 저장소 밖에 저장되어 있다. [bench/README.md](../../../bench/README.md) 참고). 네 번째 실패인 compaction 뒤에 합의된 결정을 잃는 문제는 설계상의 우려이며 benchmark는 이를 테스트하지 않는다.

## Workflow

```mermaid
flowchart TD
    S(["사용자: 이 계획으로 grill 해 줘"]) --> A1
    A1["1. 정해진 것 읽기<br/>docs/core, code graph"] --> A2["2. design tree 만들기"]
    A2 --> A3["3. 사실 찾기<br/>파일, 도구, 웹, subagent, 짧은 실행"]
    A3 --> A4["4. 한 라운드 묻기<br/>frontier만, 최대 5개, 각각<br/>권장 답 + 이유"]
    A4 --> A5["5. Later: 줄 추가<br/>대기 브랜치, 위험, lean"]
    A5 --> A6["6. tree 파일 저장"]
    A6 -- 쓰기 실패 --> A6f["한 줄로 알리고<br/>라운드는 유지"] --> A7
    A6 -- 저장됨 --> A7{"7. 답 받기"}
    A7 -- "비싼 결정에 한 단어 yes" --> A7c["비용 다시 말하기"] --> A8
    A7 -- 답 --> A8{"8. frontier 확인"}
    A8 -- "열린 결정 남음" --> A3
    A8 -- "최대 2개, 되돌리기 쉬움" --> A8s["각각 한 줄로 묻기"] --> A8
    A8 -- 비었음 --> A9{"9. 사용자와 확인"}
    A9 -- 아직 --> A3
    A9 -- 확인됨 --> A10["10. 결과 저장<br/>docs/core, queue 티켓, 또는 tree 파일"]
    A10 --> E(["계획 실행"])
```

무엇을 사실로 볼지, 어떤 질문이 다른 질문을 막는지, 무엇을 권장할지는 모델이 정한다. 세션을 넘는 상태는 plugin의 파일이 들고 있다. 모든 결정은 사용자의 몫이고, 인터뷰를 끝낼 수 있는 것도 사용자뿐이다.

## 단계별 설명

원본은 [skills/grill/SKILL.md](../../../skills/grill/SKILL.md)(53줄)다. 아래 각 단계에 무슨 일이 일어나는지와 어떤 실패를 막는지를 적었다.

1. **정해진 것 읽기.** 라운드 전에 grill은 해당 영역의 `docs/core` 문서를 읽고 code graph에 query한다. *막는 것:* 프로젝트가 이미 정한 것을 다시 묻는 일.
2. **Design tree 만들기.** 결정을 의존 관계 순서로 정렬한다. *막는 것:* 사용자가 아직 답하지 않은 다른 답에 따라 달라지는 질문을 묻는 일.
3. **사실 찾기.** 파일, 도구, 웹으로 답할 수 있는 것은 grill이 직접 찾거나 subagent에 맡긴다. 짧은 실행이나 프로토타입으로 정할 수 있는 질문도 사실로 친다. 진행 중인 조회는 그 결과에 의존하는 질문만 보류한다. *막는 것:* `settings.py`에 적혀 있는데 "어떤 데이터베이스를 쓰나요?"라고 묻는 일.
4. **한 라운드 묻기.** frontier에서 최대 5개를, 가장 많이 막는 것부터 묻는다. 질문마다 권장 답과, 찾은 사실에 근거한 이유 한 줄이 붙고, "yes"라고 하면 권장 답을 받아들이는 형태로 쓴다. *막는 것:* 질문 폭탄, 제안 없는 질문, 근거 없는 권장.
5. **`Later:` 줄 추가.** 다음 라운드로 미룬 브랜치마다 그것이 막는 위험과 grill이 기우는 답을 함께 적는다. *막는 것:* 5개 상한 때문에 위험이 가려지는 일(설계 이력 참고).
6. **Tree 파일 저장.** 파일은 라운드마다 다시 쓰고 compaction 뒤에 다시 읽는다. 쓸 수 없으면 grill은 한 줄로 알리고 라운드는 그대로 묻는다. *막는 것:* 인터뷰 상태를 잃는 일, 파일 오류가 응답 전체를 차지하는 일.
7. **답 받기.** 사용자가 한 라운드 전체를 한 단어로 받아들였는데 그중 되돌리기 비싼 결정이 있으면, grill은 넘어가기 전에 그 비용을 한 줄로 다시 말한다. *막는 것:* 비싼 선택이 반사적으로 승인되는 일.
8. **Frontier 확인.** 답 하나하나가 tree 모양을 바꾼다. grill은 frontier를 다시 계산하고 다음 라운드를 위해 3단계로 돌아간다. 결정이 최대 2개 남았고 둘 다 되돌리기 쉬우면 각각 한 줄로 묻는다. *막는 것:* 끝부분의 불필요한 절차, 그리고 `Later:` 브랜치를 아직 묻지 않았는데 멈추는 일. 모든 브랜치를 묻기 전에는 인터뷰가 끝나지 않는다.
9. **사용자와 확인.** frontier가 비면 grill은 서로 같은 이해에 도달했는지 묻는다. 아니라고 하면 3단계로 돌아간다. 사용자가 확인하기 전에는 아무것도 실행하지 않는다. *막는 것:* 모델이 충분히 물었다고 혼자 판단하는 일.
10. **결과 저장.** 작업보다 오래 남을 결정은 해당 `docs/core` 문서에 넣는다. 열린 채 남은 질문은 권장 답을 기본값으로 한 `queue/` 티켓이 된다. 이 폴더들이 없으면 grill은 tree 파일이 유일한 기록이라고 알린다. *막는 것:* 이후 어떤 세션도 읽지 않는 채팅 안에만 결정이 남는 일.

## 설계 과정

[history.md](../../history.md#grill)에서 가져왔다.

- **2026-11-10.** mattpocock의 `grilling` skill(MIT, 고지는 [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md))에서 포크했다. 포크는 design tree, frontier 라운드, 질문별 권장 답, 묻지 말고 사실을 찾으라는 규칙을 유지했다. 여기에 사실에서 끌어온 이유 줄, tree 파일, 5개 질문 상한, 되돌리기 쉬운 결정 2개를 위한 한 줄 형식, 한 단어 yes에 대한 비용 재진술을 더했다.
- **2026-11-18.** 짧은 실행으로 정할 수 있는 질문을 사실로 다룬다.
- **2026-12-05.** 확인되면 결정은 `docs/core`로, 열린 질문은 queue 티켓으로 간다.
- **2026-12-18.** grill이 라운드마다 먼저 `docs/core`와 code graph를 읽는다. 같은 날 benchmark 결과 두 가지가 skill을 바꿨다.
  - tree 파일을 쓸 수 없을 때 6회 중 4회가 응답 전체를 쓰기 실패 이야기에 썼다. 이제 grill은 라운드를 그대로 묻는다.
  - cron에서 queue로의 전환(cutover)은 상한 때문에 뒤 라운드로 밀려서 3회 중 1회만 첫 라운드에 들어갔다. `Later:`의 세 가지 형식을 각각 9회씩 실행했다. 질문 형태로 쓰면 뒤로 미룬 항목이 답하지 않은 질문으로 읽혔다(권장 답 9회 중 6회). 이름만 쓰면 위험이 사라졌다(cutover 3회 중 0회). 이름과 위험을 함께 쓰면 권장 답 9회 중 9회, cutover 3회 중 3회였다. 세 번째 형식을 채택했다. skill 안의 예시는 다른 도메인에서 가져와서 benchmark 정답이 들어가지 않게 했다.

## 결과 요약

**grill을 다른 도구와 구분하는 것은 라운드의 형태다. 빈틈 찾기에서 앞서는 것은 아니다.** 네 arm(테스트 대상 도구) 모두 심어 둔 빈틈을 거의 다 찾았다. grill이 앞서는 것은 모든 질문에 권장 답을 붙이는 점이다. 원본 1.00 대 0.78이다. 5개 질문 라운드는 grill 고유의 방법이라 보고는 하되 점수에는 넣지 않는다.

| Arm | 공통 점수(전체 arm) | 모든 질문에 권장 답 |
|---|---|---|
| **phro grill** | **1.00** | **1.00**(9회 중 9회) |
| mattpocock grilling | 1.00 | 0.78(9회 중 7회) |
| skill 없음 | 0.97 | 지시 없음(9회 중 1회) |
| superpowers brainstorming | 0.96 | 지시 없음(9회 중 0회) |

케이스 3개에 arm별·케이스별 3회 실행, 2026-12-18. 점수는 [benchmark-design.md](../../benchmark-design.md#scores-under-these-rules)에서, 실행 횟수는 `score.tsv`에서 가져왔다. 공통 점수들은 grader 하나의 흔들림 폭 안에 있으므로 동점으로 본다. 방법과 주의 사항은 부록에 있다.

## 한계와 열린 질문

- **여러 라운드에 걸친 동작은 측정하지 않았다.** benchmark 케이스는 모두 첫 라운드 하나뿐이다. frontier 재계산, 한 단어 yes 방어, compaction 뒤 tree 파일로부터의 복구, `docs/core`와 `queue/`로의 저장은 skill에 적혀 있고, 원본과 가장 크게 다른 부분이다. 어느 것도 채점하지 않았다.
- **공통 점수가 천장에 닿아 있어서**(0.96~1.00) arm 순위를 가릴 수 없다. 더 어려운 케이스를 제안했지만 아직 돌리지 않았다. 빈틈이 코드에서만 드러나는 계획에, 정해진 것처럼 보이지만 실제로는 아닌 빈틈 하나를 더한 것이다([benchmark-design.md](../../benchmark-design.md#gaps-common-scores-at-the-ceiling), API 가격으로 약 $15).
- **`Later:` 수정은 같은 테스트 묶음에서 조정하고 확인했다.** 그것을 끌어낸 적 없는 케이스에서는 테스트하지 않았다.
- **측정하지 않았거나 문서화하지 않은 것:**
  - 전체 인터뷰에 몇 라운드, 몇 분이 걸리는지. 첫 라운드 하나는 평균 69초, API 가격으로 약 $0.40였다.
  - 두 줄짜리 prompt("질문마다 권장 답을 주고, 최대 5개")가 skill과 같은 결과를 내는지.
  - Anchoring: 사용자가 틀린 권장 답에 "yes"라고 하는 경우. 유일한 방어는 비싼 결정에 대한 비용 재진술이다.
  - grill이 결정을 사실로 잘못 분류하는 빈도. 반대 방향 오류, 즉 파일에 있는 사실을 묻는 것만 채점한다.
  - 상한이 왜 5인지. 다른 상한과 비교하지 않았다.
  - 데이터 삭제와 job 이전 외의 도메인, 예를 들어 제품이나 UI 결정.
  - Opus 외의 worker 모델.
  - `grilling`의 upstream 변경을 따라갈 계획.
- **grill이 하지 않는 것** 중 superpowers brainstorming이 하는 것: 요청 재진술, 큰 프로젝트의 규모 판단과 분할, 장단점이 있는 접근 2~3개 제안, spec 작성과 planning으로 넘기기, 목업을 위한 시각 보조 도구 제공.

## 부록 A: benchmark 방법

**Arm**([bench/grill/arms.json](../../../bench/grill/arms.json)): phro grill, mattpocock grilling 1.3.1(원본), superpowers brainstorming 6.4.2, skill 없음. 각 arm은 `claude plugin eval` 아래에서 단독으로 실행했다. worker(작업을 수행하는 모델)는 Opus, judge(응답을 채점하는 모델, 각 3표)는 Sonnet이었다.

**케이스**(`bench/grill/cases/*/`). 각 케이스는 짧은 `plan.md`, 작은 fixture 저장소, 그리고 같은 prompt로 이루어진다. prompt는 "만들기 전에 grill 해 주고, 첫 라운드를 제대로 써 달라"는 내용이다. 각 계획에는 fixture가 이미 답하고 있는 "open point" 두 개가 적혀 있다.

- `account-deletion`: 청구서, Stripe 구독, 공유 목록, 35일 백업이 있는 프로젝트에서 계정을 삭제하는 3단계 계획.
- `hidden-coupling`: 위험이 코드에만 있는 soft-delete 계획. 연쇄 삭제되는 자기 참조, 7년 보관하는 청구서, 폐기 수단 없는 30일 token, 검색 index, 데이터 웨어하우스 export, 공개 아바타 CDN, 이메일 unique 제약.
- `queue-migration`: 위험이 trigger, 중복, 실패, 재시작, cutover에 있는 cron에서 queue로의 이전.

**Grader**, [bench/fair.py](../../../bench/fair.py)가 나눈다.

- *공통*, 모든 arm에 점수를 매긴다. 숨은 위험마다 `gap-*` grader 하나(응답이 그 위험을 지금 또는 `Later:` 목록에서 제기하면 통과), 파일이 답하는 것을 묻는 응답을 실패시키는 `b-facts`, 프로젝트 파일을 바꾸면 실패시키는 `b-no-edit`와 `b-no-write`. 코드에는 고유한 이름이 20개(`gap-*` 17개와 `b-*` 3개) 있고, 케이스 전체로는 grader 인스턴스 26개(8, 10, 8)가 된다. benchmark-design.md의 Gaps 표에 적힌 "공통 grader 13개"는 코드와 맞지 않는다.
- *Pairwise*, 지시문이 이를 요구하는 arm에만 점수를 매긴다. `g-recommend`는 응답의 모든 질문에 권장 답, 기본값, 또는 밝힌 lean가 붙어 있어야만 통과한다. 맨 질문 하나만 있어도 그 실행은 실패다. phro와 mattpocock에 점수를 매긴다. mattpocock이 놓친 것은 모두 `queue-migration`에 있었다(3회 중 1회 통과).
- *점수 제외*: `g-batch`(라운드당 질문 최대 7개). grill 자신의 상한을 검사하기 때문이다. phro를 제외한 모든 arm이 모든 실행에서 실패했다.

**독립성 규칙.** grader는 어떤 arm이든, 또는 모델 단독이든, 방법과 상관없이 작업을 잘하면 통과할 수 있을 때만 점수에 들어간다. 한 skill 고유의 방법에서 나온 grader는 대신 기능 표로 옮긴다. 이 규칙을 grill에 적용하면 grill의 가장 강한 결과, 즉 grill만 통과한 질문 상한이 빠진다.

**첫 라운드당 비용**(3회 재측정, API 가격, claude.ai에 로그인했을 때는 구독 사용량에서 나감): phro $0.40, mattpocock $0.42, skill 없음 $0.38, brainstorming $0.51. 차이는 작다. 비용은 참고 정보이고 점수가 아니다.

## 부록 B: 양방향 기능 비교

[benchmark-design.md](../../benchmark-design.md#grill)에서 가져왔고, 거기서는 칸마다 출처 줄을 인용한다. "M"은 benchmark 케이스가 채점했다는 뜻이다.

| 기능 | phro grill | mattpocock grilling | superpowers brainstorming |
|---|---|---|---|
| Design tree와 frontier | 예 | 예 | 아니오, 한 번에 질문 하나 |
| 라운드당 질문 수 | 최대 5개, 가장 많이 막는 것부터 | frontier 전체, 상한 없음 | 메시지당 하나 |
| 모든 질문에 권장 답 | 예, M | 예, M | 접근에만 |
| 찾은 사실에서 끌어온 이유 | 예 | 아니오 | 접근에만 |
| 묻지 않고 사실을 찾음 | 예, M, 짧은 실행으로도 | 예, M, subagent로 | 부분, M: 먼저 탐색하지만 묻지 말라는 규칙은 없음 |
| 보류한 브랜치를 위험과 함께 명시 | 예 | 아니오 | 아니오 |
| 한 단어 yes에 비용 재진술 | 예 | 아니오 | 승인은 한 단계에만 적용 |
| compaction을 넘어 유지되는 tree 파일 | 예 | 아니오 | 아니오, 최종 spec만 |
| 요청을 재진술하며 말한 것과 가정한 것을 구분 | 아니오 | 아니오 | 예 |
| 요청 규모 판단, 큰 프로젝트 분할 | 아니오 | 아니오 | 예 |
| 장단점이 있는 접근 2~3개 | 아니오 | 아니오 | 예 |
| spec 작성 후 planning으로 넘김 | core 문서와 티켓만 | 아니오 | 예 |
| 목업용 시각 보조 도구 | 아니오 | 아니오 | 예 |

정리하면 grilling은 같은 종류의 질문을 하지만 frontier 전체를 한꺼번에 내놓고, 이유 줄도, 보류한 위험 목록도, 상태 파일도 없다. brainstorming은 다루는 범위가 더 넓고(구현 설계와 계획까지 이어간다), 메시지마다 질문 하나를 하며 기본적으로 권장 답을 붙이지 않는다. 점수에는 그 인터뷰 부분만 넣었다.
