# 문서 reader

오피스, 한글, 레거시, e-book 파일을 로컬에서 Markdown으로 바꾸는 Read hook이다. Claude Code agent는 표와 구조가 살아 있는 상태로 이 파일들을 읽을 수 있고, 대개 token도 덜 든다.

**1분 요약**
- agent가 `.hwp`, `.docx`, `.xls`, `.pdf` 등 114개 확장자 중 하나에 `Read`를 호출한다. hook이 파일을 변환하고 결과를 cache에 넣은 뒤 Read가 그 Markdown을 가리키게 한다. 누구도 손으로 따로 호출할 필요가 없다.
- 읽기만 한다. 오피스 파일 편집과 생성은 Claude 내장 문서 skill이 맡고, 변환된 Read마다 맞는 skill 이름을 알려 준다.
- 공개 파일과 실제 파일 338개로 된 corpus에서 311개가 변환된다. 생성한 테스트 파일 13개(형식마다 하나, 내용을 미리 앎)에서 fidelity 평균은 0.92로, 형식별로 가장 좋은 다른 경로의 0.83보다 높다.
- 비용: Read 한 번에 Python 시작 한 번(중앙값 84 ms)이 들고, 문서를 읽지 않는 세션에서는 그 밖에 드는 것이 없다. 사용자의 동의 없이는 아무것도 설치하지 않는다.

## 설치와 요구 사항

- reader는 phro-project plugin의 일부다. `claude plugin marketplace add ThatsHoon/phro-project` 다음에 `claude plugin install phro-project@phro-project`을 실행한다([README](../../../README.md)). Claude Code와 Python 3이 필요하다. 코드가 `X | None` annotation을 쓰므로 실제로는 Python 3.10 이상이어야 한다.
- 지원하는 모든 형식은 Windows, macOS, Linux에서 Python 표준 라이브러리만으로 돈다.
- 선택 추가 기능은 묻지 않고 설치하지 않는다. pdf 표, 스캔, 양식을 더 잘 읽는 pypdfium2(`read.py setup`, 버전을 고정한 4.2 MB 다운로드를 plugin이 관리하는 venv에 설치)와, macOS와 Linux에서 metafile 그림을 그리는 image venv(`read.py setup --for image`)가 있다. Windows는 시스템의 GDI+로 그린다.
- OCR은 Windows OCR이나 이미 컴퓨터에 있는 Tesseract를 쓴다. 이를 위해 따로 설치하는 것은 없다.
- 특정 확장자에서 reader를 끄려면 `PHRO_READER_OFF=pdf,docx`를 설정한다. 그 파일들은 Claude 자체 Read로 돌아간다.

## 1. 문제

Claude Code의 `Read` 도구는 텍스트, 이미지, pdf를 다룬다. 그 밖의 문서는 세 가지 방식으로 실패한다.

1. **읽을 수 없다.** hwp, doc, xls, ppt, Visio, Access, Project 파일은 바이너리로 돌아온다. web fetch 도구만 가진 agent가 hwp 파일이 든 zip을 읽을 수 없다고 판정하고 넘어간 적도 있다.
2. **구조 없이 읽힌다.** 병합 셀, 변경 내용 추적, 발표자 노트, 메모, 차트, 다이어그램이 사라지거나 표가 흩어진 줄로 무너진다.
3. **token이 너무 많이 든다.** `Read`는 pdf 페이지마다 이미지와 텍스트 레이어를 함께 보내며, 텍스트 페이지 하나에 약 2,600 token이 든다.

### agent가 대신 받는 것

셀 하나가 아래로 두 행 병합된 한글(hwpx) 표는 다음과 같이 나온다. 표는 [`tests/test_reader_hwpx.py`](../../../tests/test_reader_hwpx.py)의 테스트 helper로 만들었고, 출력은 reader에서 그대로 받았다.

```
Item|Q1|Q2
-|-|-
Sales|120|135
||98|101|

Merged: A2:A3
```

병합된 값은 한 번만 쓰고, 가려진 셀은 비워 두며, `Merged:` 줄이 범위를 밝힌다. 행의 바깥쪽 파이프를 없애서 시트 token을 13.6% 줄였다. 빈 셀로 시작하는 행만은 예외로 바깥 파이프를 유지해서 계속 parse되게 한다. 같은 `.hwpx`는 zip archive라서 Claude 자체 Read로는 열리지 않는다. 그 밖의 출력 규칙은 이렇다. pdf 페이지는 각각 `## Page N`으로 시작하고, 연결된 도형은 Mermaid flowchart가 되며, 숨긴 시트, 슬라이드, 텍스트는 빼고 개수만 센다(`read.py convert <file> --hidden`으로 볼 수 있다).

## 2. 용어

- **PreToolUse hook:** Claude Code가 도구 호출 직전에 실행하는 명령. 호출을 허용하거나, 이유를 달아 거부하거나, 입력을 바꿔 쓸 수 있다.
- **Pick:** 형식마다 11월 bench에서 가장 높은 점수를 받은 경로. bench는 문서 엔진 약 11개와 Claude 자체 Read를 시험했다.
- **Fidelity:** 0에서 1 사이 값으로, 문서의 텍스트, 표, 구조가 얼마나 살아남는지를 나타낸다. 생성 파일에서는 미리 아는 내용과 대조해 잰다. 공개 파일과 실제 파일에서는 다른 엔진들이 합의한 결과와 대조해 잰다.
- **보정 token:** 한국어와 영어 텍스트, 표, 이미지, 스캔 페이지에 대해 실제 Claude 실행 결과로 보정한 token 추정값.
- **Document model:** 모든 parser가 만들어 내고 renderer 하나가 Markdown으로 바꾸는 단일 중간 형식(제목, 문단, 표, 셀, 숨김 run, 삽입).
- **dochan, kordoc, xberg, docling, anydoc:** reader가 코드 일부를 이식한 오픈소스 문서 변환기.

## 3. workflow 한눈에 보기

```mermaid
flowchart TD
    A[agent가 Read 호출] --> P1
    P1{"1 Fast path<br/>문서 확장자인가?"} -- 아니오 --> Z[Read를 그대로 실행]
    P1 -- 예 --> P2{"2 Gate<br/>실제 문서 파일인가?"}
    P2 -- "일반 텍스트, 위장 파일,<br/>또는 PHRO_READER_OFF" --> Z
    P2 -- "512 MiB 초과,<br/>또는 이전에 시간 초과" --> D["거부: 이유 + 다음 단계"]
    P2 -- 예 --> P3{"3 Cache hit?"}
    P3 -- 예 --> R["허용: Read를 out.md로 바꿈,<br/>context 한 줄 추가"]
    P3 -- 아니오 --> B{"5 hook 예산 55초 중<br/>5초 이상 남았나?"}
    B -- 아니오 --> D
    B -- 예 --> P4["4 자식 프로세스에서 변환<br/>parser -> document model -> renderer<br/>45초, 잘리면 부분 결과"]
    P4 -- 성공 --> S["out.md, asset, meta.json 저장"] --> R
    P4 -- "실패, pdf 아님" --> D
    P4 -- "실패, pdf" --> C["Claude 자체 Read가 pdf를 맡음"]
    U["7 read.py fetch url"] --> V["다운로드, zip 평탄하게 풀기,<br/>파일마다 변환"] --> W[Markdown 경로 출력] --> A
```

번호는 아래 각 부분과 맞춘 것이다. 6번은 허용 또는 거부 응답이다. 잘린 뒤 손으로 다시 하는 실행과, 그때 reader가 제안하는 15분짜리 background 실행은 hook 바깥에 있으므로 그림에서 뺐다.

## 4. 부분별 설명

**1 hook 연결과 fast path** ([`read.py`](../../../scripts/read.py#L123), [`hooks.json`](../../../hooks/hooks.json)). `read.py hook`은 `Read`마다 실행된다. 무거운 것을 import하기 전에 이벤트에서 `file_path`를 찾고, 데이터만 담긴 표([`exts.py`](../../../scripts/reader/exts.py))와 확장자를 대조한다. 그 밖의 파일이면 바로 끝낸다. 20회 실행 중앙값은 84 ms다. *막는 것:* agent가 여는 모든 코드 파일마다 hook이 느려지는 일.

**2 Gate** ([`gate.py`](../../../scripts/reader/gate.py#L791)). gate는 경로를 확정하고, 문서 확장자만 달고 있는 파일은 그냥 통과시킨다. 일반 텍스트, 암호 키인 `.key`, Targa 이미지인 `.vst`가 그런 예다. 512 MiB를 넘는 파일과 이미 한 번 변환 시간을 넘긴 파일은 거부한다. *막는 것:* 바이너리 바이트가 모델에 들어가는 일, 같은 멈춤이 두 번 일어나는 일.

**3 Cache** ([`cache.py`](../../../scripts/reader/cache.py#L155)). key는 문서 바이트, reader 버전, reader 자체 소스의 digest, 사용 중인 pdf·그림·OCR 엔진을 해시한 값이다. 파일을 고치거나, reader를 업데이트하거나, OCR 엔진을 설치하면 변환을 새로 하므로 오래된 결과가 남지 않는다. hit이면 변환도 예산 확인도 필요 없다. *막는 것:* 같은 파일을 두 번 변환하는 일, 옛 코드가 만든 출력을 내주는 일.

**4 변환** ([`__init__.py`](../../../scripts/reader/__init__.py#L47), [`markdown.py`](../../../scripts/reader/markdown.py#L1453)). 변환은 자식 프로세스에서 돌기 때문에 crash가 나도 hook이 같이 죽지 않는다. 문서 확장자를 달았지만 첫 바이트로 보면 다른 것인 파일(SQLite cache, JPEG, 실행 파일, Office 잠금 파일)은 거부한다. 그다음 확장자에 맞는 parser를 호출한다. parser 모듈 30개가 111개 확장자를 맡는다.

| 계열 | agent가 받는 것 |
|---|---|
| 한글: hwp(HWP 5와 3.x), hwpx | 텍스트, 표, 주석, TeX로 바꾼 수식, 차트. 수식은 한글이 찍는 규칙대로 읽고(`4^n-1`은 4^(n-1)), 주석은 번호 앞 글자를 지키며(`[^문1]`), 바탕쪽 글은 머리말에 넣는다. 캡션에는 그 개체의 번호를 쓰고, 한글 전용 기호와 겹친 글자는 찍히는 모양대로 쓴다(`☑`, `[10]`). 배포용 문서는 파일에 든 키로 복호화한다. 암호와 DRM이 걸린 파일은 거부한다. |
| Office: docx, pptx, xlsx와 변형, 레거시 doc, xls, ppt, xlsb | 변경 내용 추적, 메모, 발표자 노트, TeX로 바꾼 수식, SmartArt 텍스트, 포함된 차트. 셀은 cache된 값을 보여 준다. |
| pdf | 표준 라이브러리 parser, 또는 설치되어 있으면 pypdfium2로 얻은 페이지별 텍스트. 스캔 페이지는 OCR(아래)을 거친다. |
| 그 밖의 형식: OpenDocument, Visio, Access, Publisher, Project, WordPerfect, iWork, DjVu, 메일 저장소, e-book | Access는 스키마와 저장된 SQL을 주며, SQL은 실행하지 않는다. Project는 작업, 리소스, 달력을 준다. Visio와 그 밖의 연결된 도형은 Mermaid가 된다. |
| 그림: WMF, EMF, PICT, WPG, TIFF | PNG 하나와 그림 안의 텍스트 |

칸 안의 표는 칸들이 앞 열부터 차 있으면 `a / b ; c / d`로 짧게 쓴다. 빈 칸이나 병합 때문에 값이 다른 열로 밀리면 표로 쓴다.

모든 parser가 같은 document model을 돌려주고, renderer 하나가 Markdown을 모두 쓴다. 그래서 표 모양, 병합 표기, 숨긴 내용 표시가 한곳에만 있다.

**OCR** ([`ocr_probe.py`](../../../scripts/reader/ocr_probe.py), [`ocr.py`](../../../scripts/reader/ocr.py)). probe는 ctypes로 프로세스 안에서 호출하는 Windows OCR과, PATH의 절대 경로 항목에 있거나 `PHRO_READER_TESSERACT`로 지정한 Tesseract를 찾는다. 파일만 확인하고 엔진을 띄우지는 않는다. 엔진이 하나라도 있으면 pdf나 그림 파일을 parse하는 동안, 그리고 다른 문서 안의 래스터 그림을 renderer가 처리하는 동안 OCR이 돈다([`__init__.py`](../../../scripts/reader/__init__.py#L132)). 페이지마다 결과를 *trusted*(텍스트만), *area*(텍스트와 의심스러운 박스를 잘라낸 이미지), *doubtful*(텍스트와 페이지 이미지)로 등급을 매긴다. 엔진이 없으면 스캔 페이지를 이미지로 링크해 Claude가 직접 보게 한다.

**5 시간 예산** ([`limits.py`](../../../scripts/reader/limits.py#L11)). 단계마다 상한이 있어서 어려운 파일 하나 때문에 agent가 멈추지 않는다.

| 단계 | 한도 | 다 쓰면 |
|---|---|---|
| Hook | 55초, `hooks.json`의 timeout 60초보다 짧게 | 5초 미만이 남으면 변환을 시작하지 않고 거부 |
| 변환 | 45초 | parser는 주어진 시간의 80%(36초), renderer는 91%(41초)에 멈춘다. 시간을 더 주면 pdf와 DjVu 페이지까지 그만큼 더 읽는다. 부분 결과에는 잘렸다는 사실과 나머지를 읽는 명령이 붙는다. |
| 손으로 실행 | 110초, 또는 `--seconds N` | reader가 15분짜리 background 실행을 제안 |
| 크기 | 입력 512 MiB, 출력 20 MB | 거부하고 더 작은 파일을 요청하라고 제안 |
| Read 크기 | Read 한 번에 20,000 token | Read에 줄 수 제한을 걸고 이어 읽을 offset을 알려 줌 |

**6 응답** ([`gate.py`](../../../scripts/reader/gate.py#L258)). 성공하면 hook이 Read를 `out.md`로 바꿔 쓴다. 600자 안팎으로 제한한 context 한 줄이 이 화면은 읽기 전용이라는 점, 편집용 skill 이름(`anthropic-skills:docx`, `:pptx`, `:xlsx`, `:pdf`), 그리고 잘렸거나 읽지 않았거나 깨졌을 수 있는 부분을 알린다. 실패하면 hook은 이유 하나와 다음 단계 하나를 달아 거부한다. 다음 단계는 손으로 다시 실행하기, 보호가 풀린 사본 요청하기, 지정한 skill 쓰기 중 하나다. 실패한 pdf는 대신 Claude 자체 Read로 넘어간다.

**검색** ([`grep.py`](../../../scripts/reader/grep.py)). `read.py grep "<regex>" <파일 또는 폴더>`는 모든 형식의 변환 결과를 검색해서 쪽이나 절, 줄 번호, 문장을 출력한다. *막는 것:* 문서에 질문이 생길 때마다 압축을 풀고 regex를 돌리는 스크립트를 새로 짜는 일. 실제 세션 한 달치에서 이렇게 문서를 연 명령이 244개, Read가 60번이었고, 그중 138개가 검색이었다.

**변경 비교** ([`changes.py`](../../../scripts/reader/changes.py)). `read.py diff <이전> <새 파일>`은 형식과 관계없이 두 문서를 변환된 텍스트로 비교한다. 제목별로 바뀐 줄은 바뀐 단어를 표시해서(`[-100-]{+200+}`), 추가·삭제·이동한 줄은 그대로 출력하고, 줄마다 Read용 줄 번호를 붙인다. 파일을 하나만 주면 git에 있는 이전 버전과 비교하고(`--rev`로 지정), git에 없으면 마지막으로 읽었을 때 남겨 둔 텍스트와 비교한다(`--last`). 문서 내용이 마지막 Read 때와 다르면 Read의 안내문이 그 사실과 명령을 알려 준다. *막는 것:* 숫자 세 개가 바뀐 개정본을 처음부터 다시 읽는 일.

**OCR 속도 조절** ([`ocr_room.py`](../../../scripts/reader/ocr_room.py)). 기본은 worker 4개다. 코어의 4분의 1 이상이 놀고 메모리가 남으면 16개까지 늘리고, 메모리가 모자라면 1개까지 줄인다. 페이지가 끝날 때마다 다시 확인하므로 PC가 하는 다른 일에 맞춰 바뀐다.

**거절된 Read** ([`gate.py`](../../../scripts/reader/gate.py), `refused`). Claude Code는 자체 바이너리 목록에 있는 docx, xlsx, pptx, odt, epub 등의 Read를 `PreToolUse` hook이 나서기 전에 거절한다. `PostToolBatch` hook이 그 거절을 받아 파일을 변환하고 Read할 Markdown을 알려 준다. *막는 것:* 가장 흔한 오피스 형식에서 자동 변환이 아예 돌지 않는 일. 직접 돌려 보고 찾기 전까지 실제로 그랬다.

**Shell 안내** ([`shell.py`](../../../scripts/reader/shell.py)). `Bash`나 `PowerShell` 명령이 자체 코드로 문서를 열면, hook이 세션마다 문서당 한 번 한 줄을 덧붙인다. 변환된 텍스트가 어디 있는지, 아직 없으면 변환하는 명령을 알려 준다. 명령은 그대로 실행된다. *막는 것:* agent가 같은 파일을 손으로 거듭 parsing하는 일. 한 프로젝트의 과거 명령 57,054개에 대 보니 hook이 나섰을 명령은 56개였고, 문서를 쓰는 명령 131개에는 나서지 않았다.

**7 fetch** ([`read.py`](../../../scripts/read.py#L381)). `read.py fetch <url>`은 URL 해시로 이름 붙인 cache 폴더에 최대 200 MB까지 다운로드한다. zip은 평탄하게 풀어서 어떤 member 경로도 폴더 밖으로 나가지 못하게 하고, 한국어 zip 이름은 cp949로 읽는다. 파일마다 별도 프로세스에서 변환한다. hook은 모든 세션과, fetch나 shell 실행이 가능한 모든 subagent에게 웹 문서를 읽을 수 없다고 판정하기 전에 `fetch`를 쓰라고 알린다.

## 5. 설계 결정

| 결정 | 근거 | 비용 |
|---|---|---|
| 엔진 하나를 감싸지 않고 형식마다 새로 만든다 | 11월 bench에서 모든 축에서 이긴 엔진이 한 형식에도 없었다 | 코드가 크다. reader 테스트 파일 111개로 품질을 지킨다 |
| permissive 라이선스 코드는 이식하고, GPL 코드는 지식을 얻는 데만 읽는다 | MIT, BSD, Apache, MPL 이식은 [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md)에 파일별로 출처를 밝혔다. 유일한 LGPL 이식인 MPXJ의 Project reader는 파일 4개로, LGPL-2.1 고지를 유지하고 교체 가능한 Python 소스로 배포한다. | 이식마다 commit에 고정되어 있어 각각 따로 관리해야 한다 |
| pdf를 페이지 이미지가 아닌 텍스트로 | 파일 26개에서 텍스트 비용은 Claude의 이미지+텍스트 읽기의 약 41%였다(보정 token 560,869 대 1,377,072) | 빽빽한 영어 페이지는 이득이 거의 없다 |
| 다이어그램을 Mermaid로 | 공개된 flowchart benchmark에서 한 모델이 이미지로는 76.61점, Mermaid 텍스트로는 82.04점을 받았다 | 끝이 떠 있는 연결선은 위치로 붙이고 추정이라고 표시한다 |
| 표준 라이브러리만 쓴다는 규칙 폐기(2026-11-14) | 기준이 token, 연산량, 모델 이해도로 바뀌었다 | 선택 venv가 생기며, 동의할 때만 설치한다 |

형식별 성공 기준은 fidelity가 pick보다 0.01 넘게 낮지 않고, token이 pick보다 5% 넘게 많지 않은 것이었다. 전체 기록은 [history.md](../../history.md)에 있다.

## 6. 정량 benchmark

**큰 corpus부터.** 공개 문서와 실제 문서 338개 중 311개가 변환된다. 나머지 27개 중 7개는 더 이상 컴퓨터에 없고, 하나는 암호화된 IRM pdf(권한 관리 문서로, 의도대로 거부)이며, 그 밖은 암호가 걸렸거나 거의 빈 테스트 파일이라 설계대로 거부되거나 빈 결과가 나온다. 이 corpus로 확장자별 실행을 해서 reader와 pick을 비교했다. 공개 파일에는 정답이 없으므로 여기서 fidelity는 다른 엔진들과의 일치도다([reference.md](../../reference.md#document-reader)).

| 확장자 | Reader | Pick | 기준 대비 판정 |
|---|---|---|---|
| docx | 0.832 | 0.625 | 통과 |
| pptx | 0.861 | 0.680 | 통과 |
| xlsx | 0.714 | 0.705 | 통과 |
| xlsm | 0.841 | 0.687 | 통과 |
| pages | 0.846 | 0.446 | 통과 |
| pdf | 0.916 | 0.839 | 미달: 빈 테스트 페이지 10개에서 아무것도 안 나옴 |
| azw3 | 0.930 | 0.868 | token만 미달(그림) |
| hwp | 0.695 | 0.706 | 미달: 셀 안 목록 항목을 항목으로 유지하는데, 비교 대상 둘은 이를 합침 |
| ods | 0.868 | 1.000 | 미달: 공개 파일 하나에서 비교 대상 간 일치도 기준 |

이 실행에서 11개 확장자가 통과했고, 16개가 미달했으며(대부분 pick이 버리는 그림 때문에 token만 미달), 3개는 비교할 다른 엔진이 없었다.

**생성 파일, 내용을 미리 앎.** 형식마다 생성 문서 하나씩, 13개 형식을 2026-12-18에 실행했다([benchmark.md](../../benchmark.md#reader)). 문서가 모두 13개뿐이므로 평균 0.92 대 0.83은 신뢰 구간이 아니라 경향으로 봐야 한다.

| 형식 | Pick | Pick fidelity | Pick token | Reader fidelity | Reader token |
|---|---|---|---|---|---|
| docx | Claude docx skill | 0.71 | 837 | 0.97 | 1,806 |
| doc | dochan | 0.87 | 1,732 | 0.97 | 1,822 |
| rtf | Claude docx skill | 0.95 | 2,056 | 0.97 | 2,109 |
| hwpx | dochan | 0.94 | 1,874 | 0.94 | 1,834 |
| odt | LibreOffice, 이어서 dochan | 0.95 | 1,839 | 0.97 | 1,808 |
| pptx | Claude pptx skill | 0.83 | 572 | 0.92 | 1,395 |
| ppt | dochan | 0.83 | 1,315 | 0.85 | 1,406 |
| odp | xberg | 0.74 | 994 | 0.85 | 1,395 |
| xlsx, xlsm, xls | Claude xlsx skill, xberg | 1.00 | 127,500 | 1.00 | 84,611 |
| pdf(텍스트 페이지) | Claude Read | 0.68 | 4,384 | 0.92 | 1,809 |
| epub | docling | 0.76 | 869 | 0.89 | 1,639 |
| mobi | calibre, 이어서 docling | 0.75 | 975 | 0.86 | 1,785 |
| azw3 | calibre, 이어서 docling | 0.76 | 1,074 | 0.89 | 1,755 |

**pick을 이렇게 고른 이유.** 각 pick은 11월 bench에서 해당 형식 최고 점수를 받은 경로일 뿐이다. pick이 Claude skill인 경우 bench는 그 skill 자체의 읽기 경로를 썼고, 이는 reader가 없는 agent가 실행할 경로다. 예를 들어 xlsx skill의 경로는 markitdown이다. 쓰기 도구는 쓰지 않았다. pdf는 agent가 기본으로 받는 것이 Claude Read이므로 그것과 비교했다.

**숫자가 보여 주는 것.** reader fidelity는 생성 형식 13개 모두에서 pick 이상이고, hwpx에서는 같다. 시트는 token을 34%, 텍스트 pdf 페이지는 59% 덜 쓴다. benchmark로 실제 버그도 하나 찾았다. rtf의 떠 있는 그림을 한 번도 읽지 않고 있었고, 이를 고치자 rtf fidelity가 0.87에서 0.97로 올랐다.

**숫자가 보여 주지 않는 것.** docx, pptx, e-book은 pick보다 token이 더 들고, e-book에서는 1.6~1.9배다. reader가 pick이 버리는 그림(책의 그림 하나에 640 token)과 구조를 유지하기 때문이다. pick 쪽에는 세션당 한 번 로드되는 skill의 SKILL.md가 들어가 있지 않다. 병합 셀 표는 docx, doc, odt, rtf에서 텍스트를 잃지 않았는데도 1보다 낮게 나온다. 정답이 병합된 값을 가려진 셀마다 반복하기 때문이다. 이 숫자를 내기 전에 scorer 결함 두 가지를 고쳤고, 둘 다 reader가 쓰는 표 스타일과 관련이 있었다. 바깥 파이프가 없는 표를 parse하지 못했고, token 계산기가 그런 표를 일반 문장으로 셈했다. corpus에 실제 문서가 들어 있어서 scorer와 가중치는 저장소 밖에 둔다.

## 7. 정성 비교

[benchmark-design.md](../../benchmark-design.md#reader)에서 가져왔다. `M`은 bench case로 채점했다는 뜻이다. docling 열은 실행 결과가 아니라 문서에서 가져왔다.

| 기능 | phro reader | Anthropic docx, pptx, xlsx, pdf skill | docling |
|---|---|---|---|
| docx, pptx, xlsx, pdf 읽기 | 예, M | 예 | 예 |
| 쓰기, 편집, 양식 채우기, 병합 | 아니오 | 예 | 아니오 |
| HWP와 HWPX | 예, M | 아니오 | 아니오 |
| 레거시와 그 밖의 형식(doc, epub, mobi) | 예, M | 일부 | 일부 |
| 변경 내용 추적 | 읽음 | 수정 표시를 씀 | 아니오 |
| OCR로 이미지 읽기 | 예, Windows OCR이나 Tesseract가 있을 때; 측정 안 함 | 일부 | 예 |
| 파일을 열면 스스로 시작 | 예, hook으로 | 모델이 skill을 고름 | 아니오 |
| 출력 크기 조절 | 예 | 아니오 | 아니오 |

OCR 행은 코드(4장)를 따른다. benchmark-design.md의 표에는 그 칸이 아직 "아니오"로 되어 있어 같은 수정이 필요하다.

## 8. 보안과 개인정보

- **잘못된 입력:** zip member는 합계 1 GiB, 그리고 1 MiB를 넘는 member는 확장 비율 200:1로 상한을 둔다. 중첩 깊이, compound file stream, 레코드, 시트 셀에도 모두 상한이 있다. 변환마다 deadline이 걸린 별도 프로세스에서 돈다.
- **능동 콘텐츠:** 문서 안의 어떤 것도 실행하지 않는다. VBA와 그 밖의 스크립트 소스는 본문이 아니라 asset 파일로 간다. Access query는 보여 주기만 하고 실행하지 않는다. pdfium에는 JavaScript 엔진이 없다.
- **Prompt injection:** 숨긴 텍스트, 시트, 슬라이드는 빼고 개수만 센다. 보이는 텍스트는 쓰인 그대로 agent에 전달되며, AI에게 지시하는 줄은 지우지 않고, 사용자의 말이 아니라 문서의 내용이라고 줄 번호와 함께 알려 준다.
- **Cache:** 변환된 텍스트는 Windows에서는 `%LOCALAPPDATA%\phro-project\reader\`, 그 밖에서는 `~/.cache/phro-project/reader/` 아래에 평문으로 저장된다. 30일 동안 쓰이지 않은 항목은 하루 최대 한 번 정리한다. 암호화는 없다.
- **fetch:** 코드는 URL에 host나 scheme 필터를 걸지 않는다. 고정된 일반 User-Agent를 보내고 다운로드를 200 MB로 제한한다.

## 9. 한계와 측정하지 않은 것

- **모델 기반 비교 없음.** 이 reader로 읽은 문서와 Anthropic skill로 읽은 문서에 대해 agent가 질문에 얼마나 잘 답하는지는 아무도 측정하지 않았다. 제안된 실행(arm 2개 × 파일 20개, API 가격으로 약 $8)은 아직 하지 않았다.
- **작은 생성 표본:** 형식마다 파일 하나다. 시트는 양쪽 모두 1.00이라 아무것도 가르지 못한다.
- **범위:** 114개 확장자 중 약 30개만 bench 결과가 있다. 나머지는 단위 테스트와 corpus 라운드에 기댄다.
- **문서화하지 않음:** pandoc과의 비교, fidelity 가중치, macOS와 Linux에서 OCR 없는 reader 품질, OCR 정확도, 느린 백신 검사 아래에서 84 ms fast path, e-book 그림을 빼는 옵션(그런 옵션은 없고, `PHRO_READER_OFF`는 확장자 단위로만 동작한다).
- **읽지 않음:** DRM Kindle 책, KFX와 Topaz, 폴더로 저장된 iWork 번들, Project의 view와 시간 단계별 데이터, 텍스트 레이어가 없는 DjVu 스캔. 형식과 관계없이 보호된 파일: 암호를 시도하지 않고 DRM을 제거하지 않는다. 이들의 계획은 10절에 있다.
- **OCR 속도 조절:** 다른 프로그램이 도는 14코어 노트북에서는 worker를 4개보다 늘려도 4개일 때와 속도가 같았다(같은 8페이지에 16~17초, 4개는 14~18초). 더 크거나 한가한 PC에서 빨라지는지는 재지 못했다.
- **비공개 corpus:** 비공개 문서 약 13,000개로 돌린 라운드에서 55개 파일이 미지원에서 정상으로, 32개가 손상에서 정상으로 바뀌었다. 전체 실패 수는 밝히지 않았고, 그 파일들은 다시 실행할 수 있도록 공유할 수 없다.

## 10. 추후 개선 작업: 아직 읽지 못하는 것

| 대상 | 현재 | 필요한 것 |
|---|---|---|
| 한컴 고유 바이너리 구조의 `.cell`, `.show` | 거부. Microsoft 형식으로 저장된 `.cell`, `.show`는 읽음 | 실제 샘플 파일을 모아 record 구조를 분석해야 함 |
| 텍스트 레이어가 없는 DjVu 스캔 | 텍스트 없는 페이지로 집계 | 페이지 이미지 디코더(JB2, IW44)를 만든 뒤 pdf 스캔과 같은 OCR로 연결 |
| 폴더로 저장된 iWork 문서 | 파일 하나로 저장된 형태만 읽음 | 지금은 파일만 받는 hook이 폴더를 문서 하나로 받게 하기 |
| 암호나 DRM이 걸린 파일 | 이유를 알리고 거부 | 암호: 채팅과 로그에 남지 않게 사용자가 입력할 방법. DRM은 방침상 풀지 않음 |

읽지만 검증이 부족한 것:

- **macOS와 Linux:** 두 OS용 분기가 있고 테스트는 대역으로 확인한다. 실제 기기에서 돌린 적은 없다.
- **`oxps`, `djvu`:** corpus에 문서가 몇 개뿐이다.
- **`.ppt` 매크로:** 읽지만 생성한 파일로만 테스트했다. corpus에 매크로가 든 프레젠테이션이 없다.
- **PDF 표:** 한 줄짜리 상자는 표가 아니라 텍스트나 제목으로 쓴다. [benchmark.md](../../benchmark.md) 참고.
