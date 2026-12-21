# upgrade-uiux

Reviews a web interface by walking it in a real browser as a user would, measuring each screen inside the page, and fixing only what the user picks.

**In one minute**
- You type the skill, answer a short menu (which guides, which items, report only or fix), and give a URL.
- A subagent walks the running app task by task, injects a measurement script (`audit.js`) into each screen, and checks widths, dark mode, keyboard, states and motion.
- Every finding must be seen in the browser or measured there; a guess from source code is not a finding.
- On one live test app with 40 planted problems it found 30.5 on average against 23.5 to 26.5 for the other arms, with two runs per arm and a run-to-run spread of up to 4. Read the caveats in [Benchmark](#5-benchmark).

**Install and start.** `claude plugin marketplace add ThatsHoon/phro-project`, then `claude plugin install phro-project@phro-project` ([README](../../README.md)). Needs Claude Code, Python 3 (for `serve.py`) and a browser tool: the desktop app's built-in browser by default, or Claude in Chrome. Start with `/phro-project:upgrade-uiux <url>`. It never starts by itself (`disable-model-invocation: true`, [SKILL.md](../../skills/upgrade-uiux/SKILL.md) line 4).

**Terms used below**
- **Guide:** a Markdown rule file for one area (accessibility, layout, color and so on). Seventeen are copied unchanged from the MIT-licensed jakubkrehel/skills 1.26.1 ([THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md)); this skill's browser rules live in [explore.md](../../skills/upgrade-uiux/explore.md).
- **Walker:** the subagent (`agents/uiux-walker.md`) that does the browser work, limited to file, shell and browser tools.
- **Pass:** one sweep over every screen reached, for one dimension (widths, theme, keyboard, and so on).
- **Evidence:** `seen` (step, width, theme), `measured` (value and how) or `source` (`path:line`).
- **Arm:** one contestant in a benchmark.

## 1. The problem

Many interface problems only exist in a state: dark mode, a 375 px phone, keyboard-only use, a failed submit, loading, a long name, going back to a filtered list. Reading code can predict some but not show them; one screenshot sees only the default state. A visual or behavioural finding needs `seen` or `measured`; a prediction from source is "a lead to go and look at" ([explore.md](../../skills/upgrade-uiux/explore.md) line 116).

## 2. Workflow

```mermaid
flowchart TD
    S1[1. Menu] --> S2[2. Hand off to walker]
    S2 --> S3[3. Read selected guides]
    S3 --> S4[4. Write user tasks]
    S4 --> S5[5. Walk and measure]
    S5 --> S6[6. Passes]
    S6 --> S7[7. Findings with evidence]
    S7 --> D{Fix scope from menu}
    D -->|fix HIGH or fix all| S8[8. Fix and re-check]
    D -->|report only| S9[9. Report]
    S8 --> S9
```

1. **Menu.** Which guides (four groups of four, `upskill` under Other), which items in each, report only or fix HIGH or fix all, then missing inputs such as the URL ([menu.md](../../skills/upgrade-uiux/menu.md) lines 5-58). Nothing runs before the answers. *Prevents:* a 17-guide flood and edits the user did not want.
2. **Hand off to walker.** Steps 3 to 9 go to one fresh walker, or `general-purpose` if that agent is unknown ([SKILL.md](../../skills/upgrade-uiux/SKILL.md) lines 17-27). Commits and deploys stay in the main session, on the user's word. *Prevents:* every browser call re-reading the whole conversation.
3. **Read selected guides.** Only those, plus files a selected item links (SKILL.md lines 35-43).
4. **Write user tasks.** Two to five things a person comes to do, from the product's own navigation and copy, before opening the page ([explore.md](../../skills/upgrade-uiux/explore.md) lines 54-56). *Prevents:* clicking every link and judging nothing a user does.
5. **Walk and measure.** Move only through what is on screen; at each step state the expectation, act, look, record. Friction is logged live: no or late feedback, a label that lies, layout jumps, lost place, dead ends (lines 58-71). On each new screen `__uiux.screen()` returns what changed, the audit and a focus walk in one call. *Prevents:* missing "Save does nothing".
6. **Passes.** Widths (320 to 1920, both sides of each breakpoint), emulated 200% zoom, light then dark, keyboard, control states, consistency of like values, slowed motion (lines 73-85). *Prevents:* a clean desktop review of an app that breaks at 375 px or in dark mode.
7. **Findings with evidence.** Reviews use the `better-interface` guide's HIGH/MEDIUM/LOW scale, escalation triggers (a control with no accessible name is HIGH on sight), cheaper-fix order and 15-finding cap ([better-interface/guide.md](../../skills/upgrade-uiux/upstream/better-interface/guide.md) lines 63-105). Guides that produce something (build from a design, variants, stress test, state workbench) run before reviews (SKILL.md lines 49-59). Findings are traced to `path:line`; `Not verified` only covers what the browser could not reach (explore.md lines 112-119).
8. **Fix and re-check.** Only if the menu asked. Cheapest fix first (delete, use the platform, reuse a token, correct the value, add), in the project's own style. Then the same step, width and theme, `audit('diff')`, a zoom, and the task walked again; an unchecked fix is reported "changed, not re-seen" (explore.md lines 121-123). *Prevents:* a fix that breaks the next screen.
9. **Report.** Coverage, findings, walk notes, before and after per fix, and what could not be reached (SKILL.md lines 65-73).

## 3. What the output looks like

The repository keeps no saved run report; run outputs stay outside it. What it holds:

**The finding format** the reviews use, with the guide's own example row ([review-format.md](../../skills/upgrade-uiux/upstream/better-interface/review-format.md)). This skill adds the screen and step to `Location`:

| Severity | Domain | Location | Before | After | Why |
| --- | --- | --- | --- | --- | --- |
| HIGH | Accessibility | `src/Dialog.tsx:42` | `<button><XIcon /></button>` | Add `aria-label="Close"` and hide the icon from the accessibility tree | The icon-only control has no accessible name |

The review ends with `Block` (a HIGH finding remains) or `Approve`.

**The shape of `audit()` lines**, from the code that builds them ([audit.js](../../skills/upgrade-uiux/audit.js)): a contrast failure is printed as `<text color> on rgb(r, g, b): <ratio>:1 <size>px e.g. <element>` (line 143, 4.5:1 threshold, 3:1 for large text); an image as `<element> <w>x<h>: no width/height or aspect-ratio (layout shift), no alt` (lines 178-186); hit areas under 24 px as `<element> <w>x<h>` (line 165). Other keys include `noName`, `placeholderOnly`, `focusRemoved`, `lineLength`, `animations` and `reducedMotionRule`. Two lists mark where only the eye decides: `contrastUnknown` (text over an image or gradient) and `blind` (canvas, video, iframes). Repeated lines print once with `xN`.

**Expected `change()` results** on the test fixture ([walk/README.md](../../bench/upgrade-uiux/walk/README.md)): a dead button gives `changed: false`; Save gives `ms` about 1500; an error below the fold gives `offscreen.below`.

**How the script gets into the page.** `serve.py` listens on 127.0.0.1:8737 and serves only `audit.js` and the width audit's `measure.js`; the page fetches it in one line, so the script is never typed out as output tokens. Behind a strict CSP it is pasted once. Page scripts only read, apart from slowing animations and freezing the width sweep, both undone by a reload. On a production host the walk only reads and navigates; a sign-in wall is reported, not worked around (explore.md lines 12-24).

## 4. How it was designed

- **Guides from upstream, browser rules added here.** The upstream guides treat a browser as optional. This skill added the menu, the walk, the evidence rules and the measurement script, and keeps the guides unchanged so a new release can be copied in; they went from 1.23.0 to 1.26.1 on 2026-12-18 ([history.md](../history.md)).
- **Numbers where a number can decide.** The idea of sending a look only where the screen changed came from walidboulanouar/freefall, a desktop voice agent. It became `audit.js`. Tests on a fixture app found thirteen ways `change()` misled (slow answers, feedback below the fold, spinners, a dead button counted as a change because focus moved), each fixed.
- **A narrow subagent for cost.** Every measured walk on a general-purpose subagent spent 70.5k tokens on its first turn before reading a file: its own tools and prompt, re-read every turn. An agent with only file, shell and browser tools starts at 5.4k. That produced the walker.

## 5. Benchmark

Arms: this skill; ui-ux-pro-max (a searchable database of styles, palettes, font pairings and UX rules); Anthropic's frontend-design (a bold aesthetic direction for building, with no review procedure); and no skill ([benchmark.md](../benchmark.md)).

### Live app (the case that tests the walk)

A four-page order dashboard on localhost with 40 planted problems: 20 visible on first load, 20 only in a state (dark mode, 375 px, keyboard, failed submit, loading, double click, long name, going back), plus eight decoys that look wrong but are fine. Same built-in browser and prompt for every arm: URL only, report only, Sonnet worker, two runs. A Sonnet judge matched reports to the key ([bench/hard/README.md](../../bench/hard/README.md)).

**Read this first:** two runs per arm, and runs of the same arm differed by up to 4 problems, as much as the gap between this skill and the other two skills. The result is one app, not a general ranking.

| Arm | Found of 40, mean (runs) | First-load of 20 | State-only of 20 | False findings | Tokens a run |
|---|---|---|---|---|---|
| upgrade-uiux, general-purpose subagent | 30.5 (29, 32) | 16.5 | 14.0 | 1 | 162k |
| upgrade-uiux, walker subagent | 27.0 (29, 25) | 15.5 | 11.5 | 0.5 | 93k |
| ui-ux-pro-max | 26.5 (26, 27) | 12.5 | 14.0 | 1 | 140k |
| anthropic frontend-design | 26.5 (27, 26) | 13.5 | 13.0 | 1 | 142k |
| no skill | 23.5 (23, 24) | 13.5 | 10.0 | 1.5 | 118k |

Within that caveat: the skill on a general agent found 7 more than no skill and 4 more than either other skill, and its lower run (29) beat both other skills' higher runs (27). In both runs it found four problems no-skill found in neither: images without alt text, an endless pulse with no reduced-motion rule, an over-long line, and a sign-in error that vanishes after 1.5 s.

**How independent is this case?** This repository's author wrote the key on 2026-12-18, after `audit.js` and the walker were committed that day (17:48 and 20:11 in git). Three of the four phro-only finds are lines `audit.js` prints by construction (`images` "no alt", `reducedMotionRule`, `lineLength`); the fourth matches the accessibility guide's "Nothing the user needs runs on a timer". So the case shows the measurement turning guide rules into findings a plain walk skips; it was not held out from the tool. The proposed held-out test is a second live app on another stack ([benchmark-design.md](../benchmark-design.md), Gaps).

A round that also gave the source folder became a code review (34 to 39 of 40 for every arm); what still differed was evidence from the running app: this skill 34 of its 35 findings, frontend-design 12 of 39, no skill 5 of 34.

### Static pages (a floor, not a decider)

Three single-file pages with planted defects (low contrast, a div posing as a dialog, an image without a size, missing labels and others), under `claude plugin eval`, Opus worker, Sonnet judge, three runs per arm. The sandbox has no browser, so the walk could not run.

| Arm | Common score |
|---|---|
| no skill | 1.00 |
| upgrade-uiux | 0.99 |
| ui-ux-pro-max | 0.96 |
| anthropic frontend-design | 0.94 |

"Common score" is the mean pass rate over graders any arm could pass by doing the task well. All arms sit near 1.00, and a score at the ceiling decides nothing (the project's rule 9), so this is a tie.

### Screenshot walk against audit.js walk

Three Sonnet walks per side on a smaller planted app, 20 scored problems ([bench/upgrade-uiux/walk](../../bench/upgrade-uiux/walk/README.md)):

| Walk | Found of 20, per run | Mean | Tokens (input-equivalent), mean | Mean turns |
|---|---|---|---|---|
| Before audit.js | 15, 18, 16 | 16.3 | 541k | 24 |
| With audit.js | 16, 17, 18 | 17.0 | 759k | 36 |

The ranges overlap and the new walk cost about 40% more, because it does more passes and so more turns; images were 1k to 3k tokens a run. This table does not show that `audit.js` finds more. What it shows is different problems found: a dead Choose button, a refund that changes nothing, a dark icon at 1.14:1, none of which an earlier run found.

### Scoring rules

The rules are this repository's own ([benchmark-design.md](../benchmark-design.md)). A metric is scored only if any skill could raise it without giving up what it does by design (rule 6), so cost is reported, not scored. Read plainly, that favours this skill: it used more tokens than every other arm except its walker variant.

## 6. Qualitative differences

Based on [benchmark-design.md](../benchmark-design.md). "Measured" means a bench case graded it; every other cell is what the skill's instructions say, not a test result. Competitor cells describe their docs as summarized there and were not re-checked here.

| Capability | upgrade-uiux | ui-ux-pro-max | frontend-design |
|---|---|---|---|
| Main job | review and fix a UI; also build from a design, variants | design, build and review guidance | build or reshape; no review procedure |
| Starts on its own, asks nothing | no: typed only, menu first | yes | yes |
| Reviews a running app in a browser | yes, measured | no | its own build, screenshots if possible |
| In-page measurement script | yes | no | no |
| Width, theme, zoom, keyboard, state passes | yes, measured | rules and checklist | named as a floor |
| Style, palette and font catalog | no | yes | no, avoids defaults on purpose |
| Writes design-system or token files | applies naming rules to existing code | yes | plan in prose |
| Aesthetic direction | three variants; reviews exclude taste | style by product type | yes, checked against the brief |
| Ranked findings, evidence, re-check after fix | yes, measured | priority by category | no |
| Branch or PR review, unattended run | yes | no | no |

Where the others are stronger: ui-ux-pro-max as a design source (catalogs, token files, stack detection), frontend-design at a distinctive look for a new build. The live case asked for a review, which is outside frontend-design's stated job.

## 7. Limits

**Measured weaknesses**
- Visual consistency: mixed date formats, a barely distinct selected filter chip and a cut name with no tooltip were missed in both runs, where no skill caught them in both. The Consistency pass added for them is not measured.
- Filters reset after going back to the list was missed by four of five arms in every run.
- The walker, the default path in `SKILL.md`, used 43% fewer tokens and found 3.5 fewer problems (headings, a generic settings error, the modal at 375 px, among others) than the same skill on a general agent.

**Not measured or not documented**
- Why the walker finds fewer: narrower tools or something else is not established.
- Judge reliability: graders were read against the evidence after each run, but there is no human re-grade or agreement rate.
- Precision on real, unplanted apps; the false-finding count rests on eight decoys.
- Wall time per walk. Cost is known only as tokens (93k to 162k a live walk) and, for the first static runs, about $0.57 a run at API prices. How "input-equivalent tokens" weights cached input is not defined.
- Whether fixes keep tests green: step 8 re-checks in the browser and the `afk` guide runs the project's tests before each commit, but no regression rate is measured.
- How much of a real app falls under `blind`; behaviour on non-English interfaces and unfamiliar frameworks; whether the menu is worth its cost against skills that start without asking.
- Upstream updates are manual; no tracking process after 1.26.1 is documented.
- `prefers-reduced-motion` is read from stylesheets, not switched; 200% zoom is emulated.
