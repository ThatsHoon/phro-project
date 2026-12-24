# search

[English](../search.md)

조사 스킬 하나, `phro-project:search`다. 먼저 무엇이 필요한지 정하고 모드 하나를 돌린다. 2026-12-22까지는 별도 플러그인 phro-search(0.8.0)였다.

| 모드 | 쓰는 때 |
|---|---|
| dig | 낯선 분야를 원문까지 파고들 때 |
| report | 결정이 필요할 때. 핵심 주장은 독립된 검증자가 확인한다 |
| scan | 만들려는 것을 남들이 어떻게 만들었는지 GitHub 저장소를 넓게 볼 때 |
| pulse | 최근 N일의 반응과 소식 |
| docs | 라이브러리나 API의 동작을 문서와 소스로 확인할 때 |
| models | 공개 leaderboard에서 모델을 고를 때 |
| watch | 알고 있는 출처의 새 글 확인 |

## 작동 방식

1. **요구 파악.** 대화와 프로젝트를 읽고, 계획이 달라질 것만 묻고, 비용을 쓰기 전에 조사 계획을 보여 준다.
2. **조사.** `indexes.py`가 key 없이 쓰는 색인을 한꺼번에 찾아(OpenAlex, Crossref, Europe PMC, arXiv, GitHub, Hugging Face, Semantic Scholar는 API key가 있을 때만, 한국어는 AI Hub와 data.go.kr) 논문, 저장소, 모델, 데이터셋으로 합친다. 한 분야의 핵심이 논문이 아니라 데이터셋이나 도구인 때가 많아서다. 웹 도구만 가진 서브에이전트가 모으고, 원문은 메인 세션이 내려받아 `~/research/<topic>/sources/`에 둔다.
3. **확인.** 모든 주장은 보관한 원문의 줄이나 URL을 가리킨다. `report.py`가 인용문을 그 줄과 대조하고, `check.py`가 답의 형식을 본다.
4. **마무리.** 결과가 맞았는지 묻고 답을 기록한다.

creator처럼 다른 스킬이 brief를 넘기며 부르면 질문도 보고서도 없이 표를 돌려준다. 축마다 가장 강한 것, 작동 방식, 안을 볼 수 있는 곳, 사람들이 부딪힌 한계가 들어간다. 읽는 사람을 위한 부분을 빼서 scan의 agent 호출이 최대 13번에서 9번으로, 작은 조사는 3번으로 준다([called.md](../../../skills/search/references/called.md)).

## 필요한 것

Python 3.10 이상이 필요하고, Windows에서는 Git Bash도 필요하다(차단 hook이 `sh`로 돈다). 한글과 Office 문서(hwp, hwpx, docx, xlsx, pptx 등)는 이 플러그인의 reader가 읽으므로 따로 설치할 것이 없고, 원본과 Markdown을 함께 보관한다. PDF는 poppler, 스캔한 PDF는 tesseract, 영상 자막은 yt-dlp, scan 모드는 GitHub token이 있으면 더 잘 된다. 없으면 설치 명령을 알려 주고 계속한다. 자세한 표는 [영문 안내](../search.md#requirements)에 있다.

## 밖으로 나가면 안 되는 말

`~/.claude/phro-search/forbidden.txt`에 한 줄에 하나씩 적거나, 프로젝트 루트의 `.phro/project.json`에 `{"egress": {"forbidden_terms": [...]}}`로 적는다. 웹 검색과 fetch에 그 말이 있으면 hook이 막고, 스크립트도 스스로 확인한다. 확인하지 못해도 막는다.

이 차단은 이 플러그인이나 이것을 담은 프로젝트 사본이 켜진 세션에서만 작동한다. 그래서 phro-search는 모든 사본에 이 hook이 들어간 뒤에 끈다. 둘 다 켜 두면 `search`가 목록에 둘 보이고 hook이 두 번 돌 뿐이다.
