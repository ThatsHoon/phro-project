# Menu

Ask with `AskUserQuestion`, every question `multiSelect: true` unless marked single. Labels go to the user as written here. A question the user's typed arguments already answer is not asked.

## Round 1: which skills

One call, four questions. An unanswered question, or "없음" typed under Other, selects nothing from it.

| Header | Question | Options (label → skill) |
| --- | --- | --- |
| 기반 리뷰 | 어떤 기반 리뷰를 돌릴까요? | 통합 리뷰 (7개 도메인 전부) → `better-interface` · 접근성 → `better-accessibility` · 레이아웃 → `better-layout` · 문구 → `better-writing` |
| 시각 리뷰 | 어떤 시각 리뷰를 돌릴까요? | typography → `better-typography` · 색 → `better-colors` · UI polish → `better-ui` · 모션 → `better-motion` |
| 컴포넌트 | 컴포넌트 하나에 어떤 작업을 할까요? | 디자인대로 구현 → `build-design` · variant 비교 → `variant` · 스트레스 테스트 → `break` · 상태별 작업대 → `state-machine` |
| 그 밖 | 그 밖에 무엇을 돌릴까요? (내 작업 방식 개선 `upskill`은 Other에 upskill 입력) | 모든 화면 폭 점검·수정 → `viewport-audit` · 변경분 리뷰 (브랜치·PR) → `interface-review` · 남의 UI 분석 → `explain-interface` · 자리 비운 동안 개선 → `afk` |

`통합 리뷰` selects all seven domains with every item, so their item questions in round 2 are skipped. `upskill` has no option of its own, since four options are the most a question holds and it is the one skill that does not look at the interface; "upskill" typed under Other selects it.

## Round 2: which items in each selected skill

Open the round with this single-select question, alone in its call, whenever a selected skill has a multi-select row below:

| Header | Question | Options |
| --- | --- | --- |
| 항목 범위 | 고른 스킬에서 어떤 항목을 볼까요? | 전체 선택 (고른 스킬의 모든 항목) · 스킬별로 고르기 |

`전체 선택` takes every item of every selected skill and skips the multi-select questions below. The single-select questions and `수정 범위` are still asked.

With `스킬별로 고르기`: one question per selected skill, up to four questions a call, as many calls as it takes. All options checked, or none, means the whole skill. Each option maps to sections of `upstream/<skill>/guide.md` and the files beside it; only the mapped sections are applied and reported. A guide's sections before its first mapped rule, such as **Show the failure, not the difference** or **Measured, not estimated**, say what counts as a finding and apply to every item.

| Skill | Header | Options (label → what it covers) |
| --- | --- | --- |
| `better-accessibility` | 접근성 | 시맨틱·ARIA·이름 → Native elements first, Disabled means unavailable, Accessible names everywhere, Announce dynamic content, Alt text by purpose, Structure is navigation · 키보드·focus → Visible focus rings, Full keyboard support, Trap and restore focus · 폼·오류·hit area → Label and type every control, Errors that announce, Minimum hit area · 색 단서·모션·zoom → Pair color with a second cue, Honor prefers-reduced-motion, Nothing the user needs runs on a timer, Survive zoom and text resize |
| `better-layout` | 레이아웃 | 그룹핑·정렬 → Group with space, Keep controls distinct, Align to shared edges · 순서·주요 액션 → Order by importance, One primary action per view, Hint at hidden content · 간격·여백 → Borderless controls need more clearance, Inset buttons from the edges, Content bleeds, controls float · 반응형·RTL·확장 → Logical properties, Hold structure until it breaks, Say which children shrink, Plan for growth and clipping |
| `better-writing` | 문구 | 용어·voice → Inventory the existing strings first, One voice, Address the reader directly, Plain words, One capitalization policy · 버튼·링크·설정 → Build strings whole, Verb-first buttons, Links describe their destination, Settings describe the ON state · 오류·삭제 확인 → Errors say how to fix, Undo beats confirmation, destructive flows · empty state·status → Empty states point forward, Placeholders show an example, status copy, plurals, locale formatting |
| `better-typography` | typography | 폰트·type scale → Fewer fonts, Load the faces, Use a type scale, Heading sizes descend, Properties over raw tags · 간격·크기 → Line-height by role, Letter-spacing by size, Cap the measure, Size floors, Inputs at 16px, Trim text boxes · 줄바꿈·truncation → Wrap deliberately, Tabular numbers, Truncate with a way back · 문장부호·세부 → Natural case, typographic punctuation, Underlines, Font smoothing, Language and bidi, Decorative text in CSS, Keep useful text selectable |
| `better-colors` | 색 | 팔레트 구조·생성 → A system is ramps, Every step has a job, Hold the hue, palette files · 토큰 이름·역할 → Name primitives by hue, Use a token only in its role · 색 사용 → Match the project's color system, One color, one meaning, Fill exactly one action per view, gradients · contrast·포맷 → Measure the rendered pair, contrast and color-format files |
| `better-ui` | UI polish | radius·optical alignment → Outer radius equals inner plus padding, Align optically · shadow·border·이미지 → Shadows for elevation, Outline images · hover·overlay → Hover effects only on hover-capable pointers, Contain scroll inside overlays · 아이콘 → Match icon stroke to text weight, One SVG, recolored per state |
| `better-motion` | 모션 | 움직일지·값 → from How often it is seen through Press scales to 0.96 · enter·exit·아이콘 → Stagger, Exits, Skip state animations on first render, Cross-fade contextual icons · layout·height·drag → One layoutId, AnimatePresence mode, Measure the content, A drag ends where you decide · reduced-motion·성능 → Gate motion, Suppress transitions on theme switch, Transition only what changes, will-change, Load only the Motion features in use |
| `variant` | variant 축 | single. 스킬이 판단 · 구조·밀도 · 강조 (색) · type·voice |
| `break` | 시나리오 | 콘텐츠 길이·형태 · 수량 · 컨테이너·환경 · 상태. An axis still drops when its cue in `scenarios.md` fails. |
| `state-machine` | 상태 종류 | 데이터 · 계정 · 기능 |
| `interface-review` | 변경 범위 | single. 미커밋 변경 · 현재 브랜치 · PR · 마지막 commit |
| `explain-interface` | 분석 대상 | single. 사이트 전체 구조 · 특정 효과 하나 |
| `afk` | 개선 종류 | 수정·성능 · 디자인 polish·접근성 · 기능·콘텐츠 · 작업 도구 |
| `upskill` | 제안 종류 | check·hook · script·agent 문서 · skill · subagent·예약 실행 |

`build-design` and `viewport-audit` have no items.

When any review skill is selected (`better-*`, `interface-review`, `viewport-audit`), add one single-select question to this round:

| Header | Question | Options |
| --- | --- | --- |
| 수정 범위 | 찾은 문제를 어떻게 할까요? | 리포트만 · HIGH만 수정 · 전부 수정 |

For `viewport-audit`, `HIGH만 수정` means its broken findings only, and `리포트만` keeps its before screenshots and report and fixes nothing.

## Round 3: what is still missing

Ask in one plain message, only for what the arguments and the project do not answer: the URL or page for a review or `viewport-audit`, the one component for `variant`, `break` and `state-machine`, the Figma link or image for `build-design`, the PR number for `interface-review`, the URL or screenshot for `explain-interface`, the return time for `afk`.
