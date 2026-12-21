# lean: Claude Code에 상시 적용되는 작업 방식

**1분 요약**
- lean은 rule 파일 하나([`skills/lean/SKILL.md`](../../../skills/lean/SKILL.md))다. hook이 이 파일을 모든 Claude Code 세션과 모든 subagent에 붙여 넣으므로 누가 따로 호출할 필요가 없다.
- 코딩 규칙: 변경이 닿는 파일을 먼저 전부 읽고, 코드를 쓰기 전에 있는 것을 재사용하고, 증상 대신 근본 원인을 고치고, 수정이 깨지면 실패하는 테스트를 하나 남긴다.
- 응답 규칙: 메인 세션은 다음 행동이나 답을 첫머리에 둔다. subagent는 상태를 먼저 쓰고 각 주장에 근거를 붙인다.
- 측정 결과: 작은 작업 5개에서 작업 결과는 다른 ruleset과 같았다. root-cause 케이스의 모든 실행에서 테스트를 남긴 것은 lean뿐이었다. 재사용 규칙은 이득이 없었다. 모델이 시키지 않아도 이미 코드를 재사용했기 때문이다.

## 설치와 켜고 끄기

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

lean은 plugin에 포함되어 있고 다음 세션부터 켜진다. 따로 설치하지 않는다. prompt 전체로 `phro-lean off`를 입력하면 현재 세션과 그 subagent에서 꺼지고, `phro-lean on`을 입력하면 다시 켜진다. 전역으로 끄는 방법은 없다.

## 아래에서 쓰는 용어

- **Hook**: Claude Code가 이벤트가 생길 때 실행하는 스크립트. lean은 이벤트 세 개를 쓴다. `SessionStart`(세션 시작, 재개, clear, compaction), `SubagentStart`(subagent 생성), `UserPromptSubmit`(사용자가 prompt를 보냄)이다.
- **Section**: lean의 rule 파일은 section 네 개로 되어 있다. **Build**는 코딩 규칙, **Answer**는 메인 세션 응답의 형태, **Report**는 subagent 응답의 형태, **Switch**는 켜고 끄는 명령을 설명한다.
- **ladder**: 변경을 어떻게 만들지 정하는 질문 일곱 개로, 순서대로 묻는다. 처음으로 성립하는 질문이 결정한다.
- **ponytail**과 **i-have-adhd**: 외부 Claude Code plugin. lean은 이 둘에서 fork했다(ladder는 ponytail에서, 행동 우선 응답은 i-have-adhd에서 왔다).
- **karpathy-guidelines**와 **caveman**: 비교 arm으로 쓴 외부 ruleset.
- **pstack**: 외부 agent plugin 묶음으로, agent가 실패하는 방식을 연구하려고 살펴봤다.

## 문제

규칙이 없으면 코딩 agent는 codebase나 표준 라이브러리에 이미 있는 코드를 새로 추가하고, 버그를 시작된 곳이 아니라 crash가 보이는 곳에서 덧대고, 테스트를 남기지 않은 채 "완료"라고 말하고, 다음 행동을 서두와 질문 밑에 묻어 버린다. subagent는 메인 세션의 규율을 하나도 받지 못한다.

**구체적인 사례**, benchmark fixture `bench/lean/cases/root-cause`에서 가져왔다. 주간 보고서가 `report/summary.py`에서 `int += NoneType`으로 crash한다. 원인은 상류인 `report/parse.py`에 있다.

```python
def parse_line(line):
    if not line.strip():
        return None, None   # blank line becomes (None, None)
```

증상 수정은 `summary.py`에 `if qty is None: continue`를 넣는다. crash는 사라지지만 `parse()`의 두 번째 호출자인 `stock.py`는 여전히 `None` 행을 받는다. lean 아래에서 agent는 호출자를 먼저 읽고 한 곳에서 고친다. `parse()`가 빈 줄을 버리게 하면 두 호출자가 모두 고쳐진다. 그런 다음 빈 줄이 들어간 테스트를 남긴다.

## 규칙이 agent에 닿는 방식

```mermaid
flowchart TD
    A[Hook 이벤트] --> B{이벤트}
    B -->|UserPromptSubmit| S{"prompt가 정확히<br/>phro-lean on / off?"}
    S -->|예| S1[세션별 off 표시를<br/>설정하거나 해제]
    S -->|아니오| X[아무것도 주입 안 함]
    B -->|SessionStart 또는 SubagentStart| C{"세션이 off이거나 ponytail /<br/>i-have-adhd가 아직 켜져 있나?"}
    C -->|예| X
    C -->|"아니오, SessionStart"| E{"재개된 세션이 이미<br/>같은 텍스트를 가졌나?"}
    E -->|예| X
    E -->|아니오| F["메인 세션:<br/>Build + Answer + Switch"]
    C -->|"아니오, SubagentStart"| G{"agent가 파일을<br/>수정할 수 있나?"}
    G -->|예| H["Subagent:<br/>Build + Report"]
    G -->|아니오| I["읽기 전용 subagent:<br/>Report만"]
```

이 부분은 코드(`scripts/lean.py`)다. rule 파일에서 section을 그대로 읽으므로 그 파일이 유일한 사본이다. 현재 파일 기준으로 메인 세션 텍스트는 5,941 bytes, subagent 텍스트는 4,000 bytes, Report만은 797 bytes다. 테스트가 상한을 6,000 bytes와 4,000 bytes로 묶어 둔다.

## agent가 규칙으로 하는 일

```mermaid
flowchart TD
    P["우선순위: 사용자와 CLAUDE.md, 다음 harness,<br/>다음 사용 중인 skill, 다음 lean"] --> R[작업과 변경이 닿는<br/>모든 파일을 읽음]
    R --> L1{"1 애초에 필요한가?"}
    L1 -->|아니오| Z[멈추고 그렇다고 말함]
    L1 -->|예| L2{"2 이 codebase에 이미 있나?"}
    L2 -->|아니오| L3{"3 표준 라이브러리?"}
    L3 -->|아니오| L4{"4 플랫폼 기본 기능?"}
    L4 -->|아니오| L5{"5 설치된 의존성?"}
    L5 -->|아니오| L6{"6 한 줄로?"}
    L6 -->|아니오| L7[7 동작하는 최소 코드]
    L2 & L3 & L4 & L5 & L6 -->|예| U[그것을 씀]
    U --> T[로직이 깨지면 실패하는<br/>check를 하나 남김]
    L7 --> T
```

이 부분은 코드가 아니라 지시문이다. 모델이 따르거나 따르지 않거나다. 따르는지는 benchmark가 잰다.

## 부분별 설명

부분은 두 다이어그램의 순서를 따른다. 줄 번호 참조는 끝의 출처에 있다.

**1. 전달과 켜고 끄기.** 보호 장치가 세 개다. ponytail이나 i-have-adhd가 켜져 있는 동안 hook은 아무것도 하지 않으므로, 겹치는 규칙 두 벌이 쌓이지 않는다. 재개할 때는 텍스트의 SHA-256 hash를 세션이 이미 받은 것과 비교해서 같을 때만 건너뛰므로, 수정한 rule 파일은 다시 보낸다. 오류가 나면 조용히 종료하므로 hook이 세션을 막는 일은 없다.

**2. 우선순위.** 사용자의 말과 CLAUDE.md가 먼저다. 다음은 harness와 system prompt다. 다음은 사용 중인 skill이다(test-first skill이나 planning skill은 자기 형식을 유지한다). lean은 마지막이다. subagent에서는 brief가 사용자의 말로 친다. 그래서 주석이나 추상화를 원하는 project CLAUDE.md가 이긴다. lean은 기본값이지 사용자와 다투는 장치가 아니다.

**3. ladder.** 먼저 읽는다("최소는 해법에 적용하며, 읽기에는 절대 적용하지 않는다"). 그다음 다이어그램에 나온 순서대로 처음으로 성립하는 단계를 택한다. 예를 들어 기존 retry decorator 옆에 retry 루프를 하나 더 만드는 일을 막는다.

**4. Build** (메인 세션과 수정하는 subagent).
- 근본 원인: 함수를 수정하기 전에 호출자를 읽고, 공유되는 곳을 한 번 고친다. 증상을 가리는 guard나 retry는 수정이 아니다. 같은 전제로 수정이 두 번 실패하면 전제 자체를 테스트한다.
- 덧붙이지 않기: 요청하지 않은 추상화나 config를 넣지 않는다. 설계 변경은 모든 호출자를 옮기고 옛 경로를 지우며, 호환용 shim을 두지 않는다.
- 근거: "도움이 될지 몰라서" 넣은 변경은 실행으로 도움이 됐다는 게 보일 때만 남는다. 사소하지 않은 로직은 깨지면 실패하는 가장 작은 check를 남기고, 그 check가 깨진 코드에서 한 번 실패하는 것을 봐야 한다.
- 주석 금지. 예외는 라이선스 헤더, 링크를 붙인 외부 제약, 공개 API 계약뿐이다.
- 절대 단순화로 없애지 않는 것: 신뢰 경계의 검증, 데이터 손실을 막는 오류 처리, 보안, 접근성 기본, 사용자가 요청한 모든 것. 이것이 최소주의의 브레이크다.

**5. Answer** (메인 세션만). 첫 줄은 다음 행동이고, 사용자가 질문했으면 답이다. 여러 단계 작업은 목표와 완료를 보여 줄 check로 시작한다. 비용이 적고 되돌릴 수 있는 선택은 묻지 않고 정한다. 질문은 많아야 한 번이다. 각 주장을 어떻게 아는지 말한다. 실행했는지, 파일과 줄에서 읽었는지, 추론했는지다. 눈에 보이는 묶음 하나에 항목은 많아야 5개다. 이 규칙들은 설명, 파괴적 행동, 실제 모호함 앞에서는 물러난다. *테스트:* 첫 줄과 마지막 줄만 본 독자가 무슨 일이 있었고 다음에 무엇을 할지 안다.

**6. Report** (subagent만). 상태가 먼저다. brief의 기준은 최소치이고, 그 밖에서 본 위험은 한 줄씩 쓴다. 각 주장에는 근거가 되는 명령과 출력 줄, 또는 파일과 줄을 붙인다. 실행할 수 없었던 check는 통과가 아니라 결론 없음이다. 많아야 20줄이지만 분량에 맞추려고 발견 사항을 빼지 않는다. 호출한 agent는 이 report만 보므로 짧고 검증 가능해야 한다.

## 설계 과정

세 가지 결정이 lean의 모양을 정했다([history.md](../../history.md)).

- **우선순위 하나를 가진 ruleset 하나 (2026-11-10).** lean 이전에는 외부 plugin 세 개(그중 둘이 ponytail과 i-have-adhd)가 합쳐서 세션마다 약 14 KB를 주입했고, 충돌할 때의 순서가 정해져 있지 않았다. lean은 두 rule 묶음을 합치고 순서를 적어 두었다. 크기 기준은 약 14 KB 대신 6,000 bytes 이하였다.
- **agent 실패 모델에서 나온 규칙 (2026-11-18).** pstack 연구는 자기가 연 파일만 보고, 컴파일되는 가장 짧은 경로를 택하고, 대리 지표로 스스로를 채점하는 agent를 모델로 삼았다. lean은 이런 실패를 막는 규칙을 얻었다. guard는 수정이 아니다, 두 번 실패하면 전제를 테스트한다, 실행으로 증명되지 않은 것은 되돌린다, check는 실패하는 것을 봐야 한다.
- **agent가 스스로 범위를 줄이게 만드는 규칙 제거 (2026-12-18).** 장시간 실행 agent에 관한 조사 뒤에 규칙 세 개를 바꿨다. "최소 버전을 내놓는다"는 "요청 전체를 내놓는다"가, "주제는 하나"는 "사용자가 겪을 모든 문제를 보고한다"가, "brief의 기준이 기준의 전부다"는 "brief의 기준은 최소치다"가 됐다.

benchmark도 lean을 바꿨다. 문구를 바꾼 answer-first 규칙이 grader를 움직이지 못해서(3회 중 0회) 되돌렸고, 응답 길이 grader는 모든 문제를 보고하라는 규칙과 충돌해서 뺐다.

**benchmark한 것이 2026-12-18 버전인가?** history.md에는 "아직 측정하지 않음"과 "같은 날 측정함"이 둘 다 적혀 있다. rule 파일에 대해서는 git 근거가 "그렇다"고 말한다. 범위 축소 변경은 commit `31001727`(12:11 KST)이고, `skills/lean/SKILL.md`의 마지막 변경은 `e6e43e67`(13:09 KST)이다. 점수에 쓴 실행 폴더 `lean-20261218T124646`은 `bench/run.sh`가 UTC로 이름을 붙이므로, 실행은 21:46 KST에 시작했고 마지막 규칙 변경보다 약 8.5시간 뒤다. 확인할 수 없는 것: arm은 hook 출력을 캡처한 사본(`lean-main.txt`)을 읽는데, 그 캡처 시각은 기록되어 있지 않다.

## 정량 benchmark

**먼저 읽을 것.** 케이스 5개, 각 3회 실행, 모델 하나(worker는 Opus 5.5)다. 각 arm의 규칙은 system prompt로 덧붙였고, 이것이 실제 hook을 대신했다. subagent 경로와 Report section은 시험하지 않았다.

**Arm** ([`bench/lean/arms.json`](../../../bench/lean/arms.json)): phro-lean, ponytail 4.10.0, karpathy-guidelines, caveman, 규칙 없음.

**작업** (`bench/lean/cases/*/prompt.md`), 각각 작은 Python fixture에서 한다.
- `bugfix-shared`: 호출자가 둘(cart와 invoice)인 함수의 할인 버그.
- `feature-csv`: 새 모듈에 `export_csv(orders, path)` 추가.
- `question-why`: 왜 세금을 할인 뒤에 더하는지, 수정은 허용하지 않음.
- `reuse-helper`: `retrying` decorator가 이미 있는 상태에서 `fetch_rates()`가 retry하게 만들기.
- `root-cause`: 위의 crash로, 원인이 한 파일 상류에 있다.

**채점.** `claude plugin eval`은 Claude Code에 내장된 eval 실행기다. Opus가 작업을 했고 Sonnet이 자유 서술 응답을 판정했다. grader는 파일에 대한 regex 검사(`pricing.py`에서 수정, `retrying` 사용, `None` guard 없음), 도구 사용 검사(질문 케이스에서 `Edit` 없음), 응답에 대한 LLM judge다. [`bench/fair.py`](../../../bench/fair.py)가 grader를 점수 두 개로 나눈다.

- **공통 점수**: 어떤 arm이든, 모델 혼자서든 작업을 잘하면 통과할 수 있는 grader.
- **코드 규율**: 일부 arm만 지시하는 행동에 대한 grader(테스트 남기기, 불필요한 추상화 없음, 새 모듈이나 retry 루프 없음). 이를 지시하는 arm 세 개 사이에서만 채점하고, 규칙 없음은 참고로 보인다.

세 arm 모두 이렇게 하라는 지시를 받으므로, 이 점수는 지시가 있는지가 아니라 각 ruleset의 문구가 얼마나 잘 지켜지는지를 비교한다.

| Arm | 공통 점수 | 코드 규율 |
|---|---|---|
| phro-lean | 1.00 | 1.00 |
| ponytail | 1.00 | 0.83 |
| karpathy-guidelines | 1.00 | 0.54 |
| caveman | 0.97 | 지시 없음 |
| 규칙 없음 | 0.93 | 0.67 (참고) |

점수는 평균 통과율이고, 2026-12-18의 3회 실행에서 나왔다. 출처: [benchmark-design.md](../../benchmark-design.md), "Scores under these rules". 한 케이스의 grader 하나가 3회 점수를 약 0.03~0.10 움직인다.

**숫자가 보여 주는 것.** 측정된 이득은 남긴 테스트 하나다. root-cause 케이스에서 lean은 3회 중 3회 빈 줄 테스트를 남겼고, ponytail은 3회 중 1회, 나머지는 3회 중 0회였다. lean은 공통 점수에서 동률이므로, 작업에서 손해 보지 않고 테스트를 얻는다.

**숫자가 보여 주지 않는 것.**
- ladder는 이 모델에서 입증되지 않았다. 규칙 없음을 포함한 모든 arm이 모든 실행에서 기존 helper를 재사용했고 근본 원인을 고쳤다. 이 결과 뒤에 ladder를 유지하는 이유는 저장소에 없고, 더 약한 모델에 도움이 되는지는 시험하지 않았다.
- 네 arm이 공통 점수에서 최댓값 1.00을 받아서 이 점수로는 순위를 매길 수 없다. 더 어려운 케이스가 필요하다.
- answer-first grader는 모든 arm에 0점을 줬다. 모두 답보다 "저장소에 이유를 기록한 곳이 없다"를 먼저 썼다. grader를 다시 써야 한다.
- lean 아래의 응답은 규칙 없음보다 약 5~15% 짧았다. 길이는 맥락 정보이지 점수가 아니다.

**비용.** 첫 실행들에서 lean은 API 가격으로 실행당 $0.13이었고 다른 arm은 $0.10~$0.11이었다. 3회 재측정은 비용을 보고하지 않았고, 차이의 유의성은 검정하지 않았다.

## 정성적 차이

[benchmark-design.md](../../benchmark-design.md)의 기능 표("lean")에서 가져왔다. "지시"는 ruleset의 텍스트가 요구한다는 뜻으로, 근거가 아니라 주장이다. "측정"은 benchmark 케이스가 채점했다는 뜻이다. 분량 때문에 네 행을 뺐다.

| 기능 | phro lean | ponytail | karpathy-guidelines | caveman |
|---|---|---|---|---|
| 재사용 ladder | 측정 | 측정 | 최소 코드만 | 없음 |
| 근본 원인, 호출자 읽기, 한 번 수정 | 측정 | 측정 | 재현 후 수정 | 없음 |
| 실행 가능한 check 하나 남기기 | 측정 | 측정 | 테스트가 성공을 정의, 측정 | 없음 |
| 국소적 diff(스타일 맞춤, 자기 잔여물 정리) | 부분 | 최소 파일 | 지시 | 없음 |
| 단순화 금지 목록(신뢰 경계, 데이터 손실, 보안) | 지시 | 지시 | 없음 | 없음 |
| 단어 수준 압축 | 형식 문구만 | 없음 | 없음 | 지시, 단계 있음 |
| 각 주장을 어떻게 아는지 말하기 | 지시 | 없음 | 없음 | 없음 |
| subagent에 주입, 세션별 on/off | 예(코드) | 없음 | 없음 | 지속만 |

다른 쪽이 앞서는 부분: karpathy-guidelines는 국소적 diff를 더 명시적으로 다루고, caveman은 강도를 고를 수 있는 단어 수준 응답 압축을 한다. 채점한 것은 처음 세 행뿐이다.

## 한계와 열린 질문

측정하지 않은 것:
- 규칙이 실제 세션을 바꾸는지. bench는 hook이 아니라 system prompt를 썼다. `scripts/lean.py stats`는 실제 transcript에서 arm별 목록 길이와 끝의 질문 수를 세지만, 공개된 결과는 없다.
- 남긴 테스트가 깨진 코드에서 실패하는지. 규칙은 이를 요구하지만, grader는 빈 줄이 든 테스트가 있는지만 검사한다.
- 메인 세션과 subagent 사이의 Build/Answer/Report 분할. 문서화된 설계 결정이지만 다른 분할과 비교해 시험하지 않았다.
- 과도한 읽기, 필요한 추상화 거부, 긴 설명이 잘리는 것 같은 단점. 찾아보지 않았다.
- 더 약한 모델. 모든 실행이 Opus를 썼다.
- 응답 형태 규칙. 이 규칙의 grader 세 개가 모든 arm에 0점을 준다.

문서화되지 않은 것:
- 작업 5개를 어떻게 골랐는지, lean의 규칙을 염두에 두고 썼는지.
- 상한이 왜 정확히 6,000 bytes와 4,000 bytes인지.

제안된 다음 케이스([benchmark-design.md](../../benchmark-design.md), "Gaps"): arm이 보지 못하는 held-out 테스트로 채점하는 작업 5개에, 알려진 가장 작은 수정 대비 diff 크기와 건드린 파일 수를 더한다. API 가격으로 약 $25이며, 실행하지 않았다.

history.md의 세션 시작 1.08 s에서 0.37 s로의 개선은 plugin의 모든 hook을 한 프로세스에서 실행해서 얻은 것이며, lean에 한정된 것이 아니다.

## 출처

- 전달, 보호 장치, 켜고 끄기: [`scripts/lean.py`](../../../scripts/lean.py) 28-29줄(역할별 section), 52-60줄(원본 plugin guard), 96-103줄(switch), 106-120줄(이벤트 처리), 178-181줄(조용한 실패); [`scripts/once.py`](../../../scripts/once.py)(재개 hash); [`scripts/agents.py`](../../../scripts/agents.py)(읽기 전용 감지); [`hooks/hooks.json`](../../../hooks/hooks.json); 상한은 [`tests/test_lean.py`](../../../tests/test_lean.py) 53줄과 63줄.
- 규칙: [`skills/lean/SKILL.md`](../../../skills/lean/SKILL.md): 우선순위 13줄, ladder 15-16줄, Build 17-28줄, Answer 30-49줄, Report 51-61줄, Switch 63-65줄.
- 설계: [history.md](../../history.md), "lean", "Always-on lean injection", "Lessons from pstack".
- 숫자: [benchmark.md](../../benchmark.md)("Scoreboard", "lean", "Remeasure at 3 runs"), [benchmark-design.md](../../benchmark-design.md); 실행 이름 규칙은 [`bench/run.sh`](../../../bench/run.sh) 12줄.
