# 코드·문서 graph (`scripts/graph.py`)

**1분 요약.**
- checkout 하나에 대한 로컬 index다. 모든 함수·클래스·메서드, 그것을 호출하는 곳, 그것에 닿는 테스트, 그것을 언급하는 문서 섹션을 담는다.
- 에이전트가 원래 grep으로 찾던 질문에 명령 두 개가 답한다. `impact <name or path>`는 이 변경이 무엇에 닿는지, `find "<words>"`는 이 일이 어디서 처리되거나 결정되는지를 알려 준다. 답 하나는 약 600 token으로 잘린다.
- Claude Code hook을 통해 에이전트에 전달된다. 세션 시작 때 짧은 규칙 하나, 그리고 호출자가 있는 symbol 안쪽을 고치는 edit 직전에 메모 하나, 그리고 찾던 symbol의 정의나 호출 위치를 놓친 grep 직후에 메모 하나를 보낸다.
- 측정한 것은 검색뿐이다. 처음 보는 코드 query 10개에서 정답 파일을 1위에 올린 횟수가 8번이었고, graphify는 3번, grep은 1번이었다. 이것이 있을 때 에이전트가 호출자를 덜 깨뜨리는지는 측정하지 않았다.

**아래에서 쓰는 용어.**
- *Claude Code plugin*: Claude Code가 불러오는 skill·스크립트·hook 묶음. 이 graph는 phro-project plugin의 일부다.
- *Hook*: Claude Code가 이벤트(세션 시작, subagent 시작, tool 호출 전)에 실행하는 명령. 출력한 내용이 에이전트의 context에 들어간다.
- *Standing rule*: 세션 시작 hook이 출력하는 문단 하나. 에이전트에게 언제 `impact`와 `find`를 실행할지 알려 준다.
- *Symbol*: 함수, 클래스 또는 메서드. *Section*: 문서 heading과 그 아래 본문.
- *EXTRACTED / INFERRED edge*: 소스에 명시된 연결(import, 로컬 정의, `self.x()`)과 이름이 같다는 것만으로 추정한 연결의 구분.
- *Subsystem*: 서로 호출하는 코드 파일들의 묶음. clustering으로 찾는다.
- *Gone path*: 문서가 (backtick이나 링크로) 가리키지만 디스크에 없는 경로.

**쓰지 말아야 할 때.** 파일 하나짜리 작은 프로젝트, Python·JavaScript·TypeScript·Go·Rust·Java·Kotlin 외의 언어로 된 코드베이스, language server 수준의 resolution이나 자동 refactoring이 필요한 경우다. 이런 경우는 gortex가 더 넓게 다룬다(정성 비교 참고).

## 1. 사용법

```bash
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

설치 후에는 세션 시작 hook이 백그라운드에서 index를 만든다. Python은 따로 필요한 것이 없다. 나머지 여섯 언어는 `graph.py setup`을 한 번 실행한다. tree-sitter와 grammar 여섯 개를 담은 별도 venv를 만들며, hash로 고정하고 wheel로만 설치한다([`requirements-graph.txt`](../../../scripts/requirements-graph.txt)).

스크립트는 명령줄을 갖춘 일반 Python이므로 Claude Code 밖에서도 동작한다.

```bash
python -I -X utf8 <plugin>/scripts/graph.py impact dangling              # a symbol
python -I -X utf8 <plugin>/scripts/graph.py impact docs/benchmark.md     # a document
python -I -X utf8 <plugin>/scripts/graph.py find "derive the decryption key of an encrypted Office file"
python -I -X utf8 <plugin>/scripts/graph.py status                       # what the index holds
```

**에이전트가 보는 것.** 이 저장소에서 실제로 나온 출력이다(2026-12-21, `setup`을 기다리는 Python 외 파일 13개에 대한 끝부분 메모는 뺐다).

```text
$ graph.py impact dangling
scripts/graph.py:1086  function dangling  [subsystem: scripts/reader (__init__), 34 files]
direct callers: 2 in code, 0 in tests, all listed
  scripts/graph.py:1164  file_impact
  scripts/graph.py:1364  before_doc_edit
indirect (up to 2 calls away): 2 symbols in 1 files: scripts/graph.py
tests that reach it: none found
documents: 2 name it, 6 name its file
  docs/history.md:134  Main skills > reconstruction  (INFERRED)
  skills/reconstruction/SKILL.md:106  reconstruction > 6. Development documents  (INFERRED)
  README.md:30  phro-project > Skills
  docs/reference.md:557  Reference > Code graph
```

INFERRED 두 줄은 이 함수를 가리키지 않고 "dangling"이라는 단어만 쓴 문서다. 이 표시는 에이전트에게 그 줄을 추정으로 다루라고 알려 준다.

```text
$ graph.py find "derive the decryption key of an encrypted Office file"
scripts/reader/pdfnative/crypto.py:31  class StandardSecurityHandler  - Key derivation and per-object decryption.
scripts/reader/formats/xls_crypt.py:102  function decrypt  - The stream decrypted with `password`, or None when it does not verify. ...
scripts/reader/pdfnative/crypto.py:1  file crypto  - The pdf standard security handler: RC4 and AES decryption ...
```

문서에 `impact`를 실행하면 그 문서가 가리키는 코드와 문서, 그 문서로 링크하는 문서, 그리고 gone path를 나열한다. `docs/core/`(plugin이 핵심 목표·아키텍처 문서를 두는 폴더)가 있는 프로젝트에서는 `find`가 query 단어를 모두 담은 핵심 섹션을 `area:` 줄로 먼저 보여 줄 수 있다. 이 저장소에는 `docs/core/`가 없어 예시는 싣지 않았다.

위 실행에서 이 저장소(코드 파일 426개, 문서 301개)의 index를 만드는 데 18.9초가 걸렸고 디스크 54.1 MB를 썼다.

## 2. 문제

함수를 고치라는 요청을 받은 에이전트는 다른 호출자, 그 함수를 고정하는 테스트, 그것을 설명하는 설계 메모를 보지 못한 채 고친다. 수정은 로컬에서 통과하지만 두 파일 떨어진 곳을 깨뜨리거나, 이미 사라진 코드를 설명하는 spec을 남긴다.

정확한 이름으로 grep하면 주석과 같은 이름의 다른 symbol까지 포함해 문자열이 일치하는 곳이 모두 나오고, 에이전트는 그것을 전부 읽는다. 개념으로 찾으려면 맞는 단어를 알아야 한다. 처음 보는 개념 query 10개에서 정답 파일을 1위에 올린 것은 한 번뿐이었다(6절). 또 문서 섹션이 어떤 코드를 말하는지 알려 주지 못한다.

## 3. Workflow 한눈에 보기

```mermaid
flowchart TD
    subgraph AUTO["자동 (hook과 백그라운드)"]
        S1["1. Index<br/>checkout마다 SQLite 파일 하나,<br/>query마다 먼저 갱신"]
        S2["2. Edge와 subsystem<br/>EXTRACTED / INFERRED"]
        S3["3. 문서 링크<br/>섹션, 이름, 링크"]
        S4["4. Standing rule<br/>세션 시작"]
        S1 --> S2 --> S3
    end
    subgraph AGENT["에이전트가 선택"]
        S5["5. Query<br/>impact와 find"]
        S6["6. Edit hook<br/>에이전트가 Edit 호출 시 실행"]
    end
    S4 --> S5
    S3 --> S5
    S3 --> S6
    S5 --> OUT["에이전트가 지목된 호출자,<br/>테스트, 섹션을 읽고 수정"]
    S6 --> OUT
```

규칙, edit 메모, grep 뒤의 메모를 빼면, 에이전트가 요청하기 전까지 graph에서 context에 들어가는 것은 없다.

## 4. 부분별 설명

소스: [`scripts/graph.py`](../../../scripts/graph.py)(함수 이름은 아래에 적었다), hook은 [`hooks/hooks.json`](../../../hooks/hooks.json).

**1. Index** (`refresh`, `listing`). 파일 목록을 git으로 얻으므로 무엇을 건너뛸지는 `.gitignore`가 정한다. symbol, import, use, edge, full-text 테이블을 사용자 cache 폴더의 SQLite 파일 하나에 저장하며, 파일은 checkout 경로의 hash로 구분한다. 저장소 안에는 아무것도 쓰지 않고 daemon도 돌지 않는다. query마다 먼저 크기나 수정 시각이 바뀐 파일만 다시 읽고 사라진 파일은 지우므로, 이름이 바뀐 파일은 삭제 하나와 새 파일 하나로 처리된다. 이미 지워진 코드에 대해 답하는 일을 *막는다*. 1.5 MB를 넘는 파일과 minify된 파일은 건너뛴다. git checkout이 아닌 폴더는 checkout인 것처럼 읽고, 그 안의 checkout도 각각 읽는다. 이런 폴더에 코드·문서 파일이 20,000개를 넘으면 "not one project"로 거부한다. git checkout에는 이런 상한이 없다.

**2. Edge와 subsystem** (`link`, `cluster`). edge는 `calls`, `uses`, `inherits`, `imports`, `mentions`이며 각각 EXTRACTED 또는 INFERRED로 표시된다. 타입을 모르는 receiver를 거친 호출은 이름 일치로 대신하고 INFERRED로 표시한다. 후보가 셋을 넘는 이름에는 edge를 아예 만들지 않는다. `run` 같은 흔한 이름이 저장소의 모든 `run`에 연결되어 진짜 호출자를 묻어 버리는 일을 *막는다*. Python 모듈과 class의 대문자 상수도 symbol이며, 한 줄에서 여러 개를 정의해도(`LOW_LIMIT, HIGH_LIMIT = 1, 9`) 각각 잡는다. subsystem은 코드 파일 사이의 EXTRACTED edge에 Louvain clustering(연결이 촘촘한 node끼리 묶는 표준 community detection 방법)을 적용해 얻는다. 각 subsystem의 라벨은 가장 흔한 폴더와 가장 많이 연결된 파일로 붙인다.

**3. 문서 링크** (`doc_extract`). Markdown heading마다 섹션 하나가 되고, 그 안의 backtick 이름이나 상대 링크는 그것이 가리키는 symbol 또는 파일로 가는 링크가 된다. Word와 pdf처럼 backtick이 없는 문서에서는 본문에 적힌 코드 파일 이름도 링크가 되고, 그런 파일 이름이 있는 문서라면 symbol 하나만 가진 식별자도 링크가 된다. 문서를 읽는 모델은 없다. reStructuredText, AsciiDoc, notebook, 산문 `.txt`도 읽는다. Office·pdf·한글 파일은 plugin의 문서 reader를 거치며, 백그라운드 index에서만 4개씩 동시에, 파일당 90초, 실행당 180초 안에서 처리한다. 남은 파일은 다음 실행을 기다리고, 답에 몇 개가 기다리는지 나온다. 변환한 텍스트는 reader cache에 남아 나중에 Read할 때 다시 쓴다. 3,000자를 넘는 섹션은 줄 번호가 있는 조각으로 나눠 저장하므로 본문 전체가 검색된다. 읽지 못한 문서는 `status`가 이유와 함께 보여 준다. 문서는 자신이 두 번 이상 가리키는 코드의 subsystem에 들어간다. 코드가 바뀌는 동안 그것을 가리키는 메모가 조용히 낡아 가는 일을 *막는다*.

**Grep 뒤의 메모** (`after_batch`). symbol 하나만 쓰는 이름을 grep했는데 결과에 정의나 호출 위치가 있는 파일이 빠졌으면 그 위치를 알려 준다. 모두 나왔으면 아무 말도 하지 않고, 이름마다 세션에 한 번만 말한다. 에이전트는 graph를 부르지 않고 grep을 쓴다. 규칙을 받은 세션 108개에서 grep은 1,211번, graph 명령은 4번이었다. 실제 세션 9개에서 grep한 이름 360개를 재생하면 182개에서 빠진 파일을 알려 줄 수 있었고, 그중 76개(42%)는 에이전트가 이후 15단계 안에 그 파일을 열었다. 무작위 파일은 2%였다. 검색 결과에 나온 코드와 언어가 다른 정의, 자기 파일에서만 쓰는 상수는 이름만 같은 것으로 보고 알리지 않는다. 저장된 실행 33회를 재생하면 메모 26개 중 12개가 빠지고, 그중 11개가 틀린 메모였다.

**복사본 메모** (`copies`). 에이전트가 코드 파일을 Read나 shell의 `cat`, `sed -n`, `head`, `tail`로 열거나, `diff`나 checksum으로 복사본을 비교하거나, `find` 결과로 받으면 프로젝트 안의 복사본과 각각 무엇이 다른지 알려 준다. 이름이 같고 20줄 이상이며 줄의 절반 이상이 같은 파일, 또는 이름이 같고 다른 언어로 쓰였으며 공통 이름이 3개 이상인 파일이 대상이다. 같은 두 폴더 사이에 그런 짝이 이미 있으면 공통 이름이 더 적어도 대상이 된다. 다른 줄이 30줄 이하면 줄 번호와 함께 그대로 보여 주고, 더 많으면 그 줄이 있는 함수 이름과 비교 명령을 보여 준다. 서로 같은 복사본은 한 항목으로 묶는다. 줄바꿈 차이는 비교에서 빼고, CRLF 때문에 `diff`에 모든 줄이 다르게 나올 때는 그 사실을 알려 준다. 수정할 때는 같은 글이 들어 있는 복사본을 알려 주고, `impact`도 복사본을 보여 준다. 복사본 넷 중 하나만 고치는 일을 *막는다*. 저장된 실행에서 에이전트는 이 관계를 직접 확인하느라 한 질문의 9회 동안 `diff`와 checksum을 55번 썼다. 처음 형태는 파일을 열 때만 나오고 다른 줄의 수만 알려 줬다. 33회를 재생하면 파일 100개를 알려 줬고, 그중 64개는 에이전트가 나중에 스스로 언급했다. 같은 방법으로 시험한 다른 메모 네 가지(연 코드를 언급한 문서, 연 문서로 링크한 문서, 같은 코드를 언급한 문서, 테스트)는 알려 준 것 중 8~38%만 쓰여서 넣지 않았다. 처음 형태를 모델로 3회 돌려 보니 도움이 된다는 근거는 나오지 않았다. 에이전트는 전과 같은 횟수로 복사본을 비교했다. 지금 형태는 그 질문의 저장된 실행 12회를 재생하면 7회는 첫 비교보다 먼저(전에는 4회), 3회는 첫 비교와 함께 나오고, 토큰은 1회에 약 2,000~3,000개 든다. 모델로 3회 돌려 보니 비교 명령이 1회 약 8번에서 1.7번으로 줄었다. 비용과 정답률은 나아지지 않았다([benchmark](../../benchmark.md)). Read, 검색, shell 호출이 있는 batch마다 graph 모듈을 읽어 약 0.1초가 더 든다.

**4. Standing rule** (`hook`). 세션 시작 때 프로세스 하나가 plugin의 hook을 실행하고(세션을 실패시키는 일은 없다), 백그라운드 index를 시작하고, 약 115 token(약 460 byte)의 규칙을 출력한다. 비교하자면 같은 세션 시작에서 최대 2,500자의 핵심 문서 index와 최대 6,000 byte의 코딩 규칙도 함께 들어간다([`../reference.md`](../../reference.md)). subagent에는 규칙을 넣지 않는다. owner의 세션에서 규칙을 받은 subagent 328개 중 `impact`를 쓴 것은 없고 `find`를 쓴 것은 2개였다.

**5. Query** (`impact`, `file_impact`, `find`).
- `impact <name | path::name>`: 정의와 subsystem, 코드와 테스트로 나눈 직접 호출자, 최대 두 단계 떨어진 호출자, 그것에 닿는 테스트, 그것을 언급하는 문서. 여러 symbol이 같은 이름을 쓰면 후보를 보여 주고 끝낸다.
- `impact <document | path::heading | code file>`: 문서가 가리키는 것, 그 문서로 링크하는 것, gone path. 코드 파일이면 그것을 import하는 곳.
- `find "<words>"`: 정확히 일치하는 symbol을 먼저 보여 주고, 이어서 full-text ranking(SQLite FTS5와 BM25, 이름에 가장 큰 가중치를 주고 그다음 docstring, 그다음 본문 단어와 경로)을 적용한다. 테스트와 문서는 코드보다 아래에 놓이고, 파일당 최대 두 건만 나온다. ASCII가 아닌 단어는 prefix로 일치시키므로 조사가 붙은 한국어 단어도 걸린다. 문서 줄에는 일치한 문장을 최대 160자로 보여 준다(`sentence`).
- 단어로 찾은 `find`에는 보여 준 8곳보다 순위가 낮은 파일을 최대 12개까지 `also:` 한 줄에 폴더별로 덧붙인다(`by_folder`). 정확한 이름으로 찾은 답은 짧게 둔다.
- 모든 답은 2,400자에서 잘린다. `also:` 줄은 그 뒤에 붙는다.

**6. Edit hook** (`before_edit`, `before_doc_edit`). Claude Code가 Edit을 실행하기 전에, hook이 바뀌는 텍스트를 감싸는 가장 안쪽 symbol을 찾아 호출자 최대 6개와 문서 섹션 최대 3개를 출력한다. 세션당 symbol마다 한 번이다. 문서를 고칠 때는 새 텍스트에 있는 gone path를 나열한다. 알릴 것이 없는 edit에서는 아무것도 출력하지 않는다. Edit이 아니라 shell 명령(스크립트, `sed -i`)으로 코드 파일을 고치면 명령이 끝난 뒤에 같은 메모를 띄운다(`command_notes`). index가 symbol마다 자기 텍스트의 digest를 저장하므로, 커밋 여부와 상관없이 내용이 바뀐 symbol을 알린다. 이름이 바뀌거나 지워진 symbol은 옛 이름이 아직 남은 곳과 함께 알린다. index가 아직 읽지 않은 변경이거나 세션의 마지막 확인 뒤에 생긴 변경이면 대상이다. 한 번에 메모 6개, 약 5초까지이며, 확인하지 못한 파일은 이름을 알리고 다음 명령 뒤에 확인한다. 파일 전체를 지우거나 옮긴 경우는 보지 못한다. 이름을 바꾼 명령이 `find`나 `impact`도 함께 실행한 경우도 새로 읽은 index에 옛 이름이 없어 보지 못한다. 복사본 메모는 마지막 커밋과 비교하므로 git이 있어야 한다. 규칙만으로는 막지 못한 실패를 *막는다*. 규칙은 13일 동안 모든 세션에 전달됐지만 만든 사람의 세션 말고는 `find`나 `impact`를 실행한 세션이 없었다([`../history.md`](../../history.md)). 이 메모는 에이전트가 행동하는 바로 그 순간에 호출자를 눈앞에 보여 준다. plugin의 `creator`, `grill`, `reconstruction` skill도 이것을 호출하지만, 그 skill 없이도 동작한다.

## 5. 설계 과정

- **출처.** gortex에서는 짧은 답을 주는 정확한 symbol 검색을 가져왔다. graphify에서는 daemon 없음, 문서 링크, community clustering, EXTRACTED/INFERRED 표시를 가져왔다. 자체적으로 더한 것은 모델 없는 개념 ranking과, 요청할 때만 비용을 내는 구조다.
- **Skill이 아니다.** listing 비용과 호출을 두고 다른 skill과 경쟁하는 일을 피하려고 skill 목록에서 뺐다.
- **2026-12-05.** 첫 버전과 edit hook.
- **2026-12-18.** shell이 있는 subagent도 규칙을 받게 했고, skill 세 개가 graph를 호출한다. graph가 문서도 다루느냐는 owner의 질문을 받고 문서를 정식 대상으로 올렸다(`impact`로 query 가능, edit 때 검사, subsystem에 배치). owner의 큰 프로젝트에서 문서 2,201개와 섹션 41,108개를 담았지만, `impact goals.md`는 `md`라는 이름의 symbol로 읽혔다.
- **측정이 주장을 바꿨다.** 처음의 paraphrase 점수는 그 query 자체에 맞춰 조정한 것이었으므로 held-out set을 새로 썼다. 초기의 "문서에서는 grep보다 나을 것이 없다"는 결론은 query 5개에 기댄 것이었고, 새 query 40개가 이를 뒤집었다. 그 뒤로는 held-out set을 이미 읽었기 때문에 문서 ranking을 손대지 않았다.

## 6. 정량 benchmark

**먼저 읽을 것.** 모든 결과는 검색 결과(정의한 파일이 답의 맨 위에 있는가)이며, 저장소 하나에서 set당 query 5~20개로 쟀다. query 10개짜리 점수는 query 하나에 10점씩 움직인다. 에이전트가 더 안전하게 수정하는지는 여기서 측정하지 않는다.

**Arm.** graph.py, LLM 없이 돌린 graphify 0.9.126, gortex 0.64.12, grep. file@1은 정의한 파일이 답의 1위라는 뜻이고, file@5는 상위 다섯 안에 있다는 뜻이다.

**첫 실행, 2026-12-05.** 이 저장소의 사본(파일 498개)에서 정확한 이름 10개와 docstring을 바꿔 쓴 query 10개를 file@5로 채점했다.

| 도구 | 정확한 이름 | 정확한 이름 token 중앙값 | Paraphrase | Paraphrase token 중앙값 | Index 시간 | 디스크 |
|---|---|---|---|---|---|---|
| graph.py | 10개 중 10 | 132 | 10개 중 8 | 300 | 9.9초 | 77 MB |
| gortex | 10개 중 10 | 282 | 10개 중 7 | 2,558 | 31.9초 | 264 MB와 daemon |
| graphify | 10개 중 10 | 1,832 | 10개 중 4 | 1,864 | 54.3초 | 18.5 MB |
| grep | 10개 중 8 | 305 | 10개 중 2 | 416 | | |

paraphrase에서 graph.py의 10개 중 8은 맞춰진 값이다. ranking 가중치를 바로 이 query 10개로 조정했다.

**Held-out 실행, 2026-12-18.** 앞선 query가 쓰지 않은 파일에서 무작위로 뽑은 함수의 docstring으로 쓴 코드 query 10개와, 답이 spec이나 plan인 문서 query 5개.

| 도구 | 코드 file@1 | 코드 file@5 | 문서 file@1 | 문서 file@5 | token 중앙값 | 초 중앙값 |
|---|---|---|---|---|---|---|
| graph.py | 10개 중 8 | 10개 중 9 | 5개 중 2 | 5개 중 3 | 300 | 0.6 |
| graphify | 10개 중 3 | 10개 중 4 | 5개 중 0 | 5개 중 0 | 1,900 | 2.2 |
| grep (query 단어) | 10개 중 1 | 10개 중 3 | 5개 중 1 | 5개 중 3 | 390 | 1.3 |
| gortex | 실행 못 함: 이 환경에서 daemon의 socket이 거부됨 | | | | | |

쉽게 말해, 맞춰진 10개 중 8은 처음 보는 query에서도 유지됐고, token 중앙값은 graphify의 약 6분의 1이었다(300 대 1,900).

**문서 query, 같은 날.** Markdown 파일 146개에서 무작위로 뽑은 섹션(seed 20261218)을 하나씩 다시 서술한 query 40개. 짝수 번은 조정용으로, 홀수 번은 held-out으로 두었고, 어떤 변경도 하기 전에 두 쪽 모두에서 ranking을 측정했다.

| 도구 | 조정용 file@1 | 조정용 file@5 | Held-out file@1 | Held-out file@5 | token 중앙값 |
|---|---|---|---|---|---|
| graph.py | 20개 중 12 | 20개 중 18 | 20개 중 10 | 20개 중 18 | 345 |
| grep (query 단어) | 20개 중 9 | 20개 중 16 | 20개 중 8 | 20개 중 15 | 430 |

쉽게 말해, 문서에서 grep보다 20개 중 2~3개 앞선다. held-out에서 놓친 것은 코드를 다룬 문서(parser plan, reader 설계)로, 이 경우 코드 자체가 1위에 온다.

**보여 주지 못하는 것.** query는 조정에서만 분리됐지, 코드를 아는 사람들에게서 분리된 것은 아니다. 파일에는 누가 썼는지 적혀 있지 않고, 다른 저장소의 query set도 없다. held-out 실행에 gortex가 빠졌다. 개념 단어 grep baseline은 개발자가 직접 칠 식별자 grep보다 약하다. 정확한 이름으로 한 grep은 첫 실행에만 있다(file@5에서 10개 중 8).

## 7. 정성 비교

[`../benchmark-design.md`](../../benchmark-design.md)의 기능 표에서 가져왔다("M"은 bench case가 채점했다는 뜻이다). 여기서 언어 수는 graph.py가 불러오는 것, 즉 Python과 tree-sitter grammar 여섯 개다.

| 기능 | phro graph | graphify | gortex |
|---|---|---|---|
| 파싱하는 언어 | 7 | 약 40 | 언어와 파일 형식 258개, 깊게 분석하는 것은 약 31개 |
| language server를 통한 resolution | 없음 | 없음 | 있음 |
| 문서를 그것이 가리키는 코드에 연결 | 있음, M | 일부: Markdown heading이 node이고, `# WHY:` 주석과 ADR·RFC 인용이 코드로 이어짐 | 일부: artifact로 선언한 파일, symbol에 붙인 메모 |
| graph 안의 Office·pdf 파일 | 있음, reader 경유, 모델 없음 | extra를 설치하면 docx, xlsx, pdf. 모델이 읽음 | 없음 |
| 이미지·동영상 | 없음 | 있음 | 없음 |
| Impact(변경이 닿는 범위) | 있음 | 있음 | 있음 |
| 코드 작성·refactoring | 없음 | 없음 | 있음 |
| 시각화 출력 | 없음 | 있음 | 없음 |
| MCP 서버 | 없음 | 있음 | 있음 |

앞서는 점: 문서와 Office 파일이 코드와 한 graph에 들어간다. edge에 신뢰 표시가 붙는다. daemon이 없다. 상시 비용은 규칙 하나다. 뒤처지는 점: 언어가 훨씬 적고, language server resolution이 없고, refactoring이 없고, 이미지가 없고, 모델용 시각화 출력이 없다(보드 페이지가 graph를 그리지만 사용자에게만 보인다).

## 8. 한계, 그리고 측정·문서화되지 않은 것

- **결과.** 규칙과 edit hook이 있는 에이전트가 호출자를 덜 깨뜨리거나 낡은 문서를 덜 남기는지는 아직 테스트하지 않았다. 이것이 가장 큰 미완의 측정이다.
- **사용량.** 13일 관찰이 몇 개 세션을 포함했는지, edit hook 뒤에 사용량이 바뀌었는지는 문서화되지 않았다.
- **Edit hook 비용.** 설계상 상한이 있지만(호출자 최대 6개, 섹션 최대 3개, 세션당 symbol마다 한 번), 얼마나 자주 실행되는지, INFERRED 줄이 얼마나 자주 잡음인지는 측정하지 않았다.
- **순 token.** 규칙의 비용(약 115 token)은 알지만, grep 후 읽기와 비교해 세션당 아끼는 token은 측정하지 않았다.
- **다른 저장소.** 만든 사람이 쓰지 않은 저장소, JavaScript·TypeScript·Go 코드, 열 배 큰 규모에 대한 수치는 없다.
- **Resolution.** 타입을 모르는 변수를 거친 호출은 INFERRED 이름 일치가 되거나, 후보가 셋을 넘으면 아무것도 되지 않는다. 생성된 코드도 minify되지 않았고 1.5 MB 이하면 index된다.
- **Subsystem 라벨.** 라벨은 폴더와 파일 이름에서 오므로 오해를 부를 수 있다. 위 예시에서 `graph.py`는 `scripts/reader (__init__)` 라벨의 subsystem에 들어가 있다. office 파일 변환에 reader를 부르기 때문이고, 라벨은 그룹 코드가 가장 많이 있는 폴더 이름을 딴다. 2026-12-21부터는 테스트 파일을 라벨 이름에서 뺀다. 그 전에는 테스트 파일 때문에 코드 그룹이 `tests (test_reader_gate)` 라벨을 받은 적이 있다. subsystem이 에이전트에 도움이 되는지는 측정하지 않았다.
- **Office·pdf.** Office·pdf 파일이 372개인 실제 프로젝트에서 백그라운드 index를 네 번 돌려 338개를 변환했다. 그중 코드 파일을 언급한 문서는 5개, 링크는 15개뿐이다. 실제 계약서, 보고서, 표준 문서는 함수가 아니라 제품을 말하므로, 이름만으로 코드와 이어지는 문서는 적다.
- **개인정보.** 스크립트는 네트워크 호출을 하지 않는다. index는 symbol 이름, docstring, symbol당 최대 80개의 본문 식별자, 섹션 텍스트를 사용자 cache에 저장한다. SQLite 3.43 이상에서는 full-text 테이블이 텍스트 사본을 두지 않는다. index되는 파일에 적힌 secret은 index된다.
- **Ranking 안정성.** BM25 가중치는 코드에 고정되어 있다. 다시 조정할 때 held-out 점수가 유지되는지 확인하는 절차는 문서화되지 않았다.
- **MCP와 플랫폼.** MCP 서버가 없는 이유는 문서화되지 않았다. 이력의 수정은 Windows와 Linux를 다루지만, 플랫폼별 테스트 매트릭스는 문서화되지 않았다.
