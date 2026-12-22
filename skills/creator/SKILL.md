---
name: creator
description: Builds a capability a smarter model still would not have, such as an engine, a checker or a tool that did not exist, by taking apart what blocks it; also adds a capability to this project or its plugin, stops a repeated mistake for good, and measures whether existing skills fire and what they produce. 없던 기능 만들어, 엔진 만들어, 이거 왜 안 되는지 뜯어봐서 되게 해, 막히는 지점 찾아서 해결, 스킬로 만들어서 내장, 앞으로 ~할 때 자동으로, 이런 파일 읽는 플러그인 찾아서 설치, 플러그인 기능 추가 설계, 어디에 넣을지, 같은 실수 다시 못 하게 막아, 스킬이 안 불려, 호출 측정, 스킬 결과물 평가.
---

# creator

Output: something that does what could not be done without it, proven by a grader that also fails when it is broken. Not building is an equal result when that is what the evidence says. A question about where something belongs gets a few lines.

Script: `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/creator.py`, whose docstring gives `open`, `changed` and `done`. Placing, joining and measuring a skill, rule, hook, MCP server or scheduled run is `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/place.md`; a request only to measure existing skills goes straight there, to its step 11, and a repeated mistake to its step 5.

## Size

| Size | When | Steps |
|---|---|---|
| Small | No new file: a setting, one rule, a fix in a script that exists | 1, 2, 8 |
| Medium | One new script, skill, rule file or hook | 1 to 4, 7 to 9, and 5 and 6 for whatever is unknown |
| Large | A new engine | All |

Propose the size at step 4's question; the user sets it. A step that would not change what gets built is skipped, and named as skipped.

## Steps

1. **Problem.** One real case of it, with its date: from the user, from what they wish were possible, or from `walls.py scan <root>`, which ranks where this project's sessions keep hitting a wall. Check that it still happens: a problem already fading is not built for. No case, no build. For medium and large, `creator.py open`, and read what it prints about earlier attempts.
2. **What exists.** Try the platform's own feature, the installed tools and the project's code on that case, by place.md steps 2 and 3. Reading that a tool could do it is not trying it. Joining what exists is a full answer. When an engine here already handles this kind of thing, such as the document reader for any file format, the new ability goes into it, never into a second engine beside it.
3. **Kind.** It decides how the need is proven:

| Kind | Example | Proof that it is needed |
|---|---|---|
| ability | Seeing a fault in a picture | The grader first, then plain Claude Code with its usual tools on it, small and large models, 3 runs each. If the gap closes on the larger model, do not build |
| fact | A setting that does the opposite of its name | The original program's own output shows it. Build what applies and checks the fact, not a note that states it |
| structure | State between sessions, sharing, enforcing | The platform and existing tools were tried and do not cover it |

   Signing in, terms, payment and copy protection are the user's: hand them over at once. A skill that only instructs is built when the user asks for it or it holds this project's own facts; when its steps must run in order, a script runs them.
4. **Refute, then ask.** Spawn `<this plugin>:refuter`, stage 1, with the conclusion, where the raw data is and `refute-1.md` in the record's folder; no reasoning of yours. When the owner has already ordered it built, open the record with `--ordered` and their words, and skip to step 5. Check its strongest attack yourself in the raw data, and change the conclusion where it holds. Then ask the user one round, grill style, each with your recommendation: build, only join, or stop; the size; and whether a script or skill is enough or it needs a plugin of its own.
5. **Widen.** At least three designs that work on different principles, one borrowed from another field and one from what was taken apart in step 6. Variations of what exists count as one. Judge them on the real case by what they make possible, never by how much code they take.
6. **Take apart.** See below. Research who solved it, or something like it, best (`phro-search:search` if installed), and learn how from the inside.
7. **Grader before the build.** Inputs with known answers and a pass mark. The best answers are the original program's own output: look for published pairs of an input and what it made from it. Split them by a hash of the name, build on one half, and open the other only to score. It prints `PASS` or `FAIL` last and must fail on broken input. Tell the user what will be built, the cost, the pass mark and what would make you stop, and wait for a yes.
8. **Build and connect.** Put it where the model already passes: a hook, a command it runs anyway, a file it reads. If it only works when someone remembers it, it is not connected. Follow place.md steps 4 to 8, and 9 to 12 for a skill; anything with several steps or a side effect also follows `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/build.md`. What no engine here covers and several projects need gets its own repository.
9. **Refute and close.** Spawn the refuter, stage 2, with the grader, the facts with their evidence, the output before and after, and `refute-2.md`. Fix what holds, then `creator.py done`, which runs the grader itself; `--not-built` with `--again-when` closes the other way.

At each step ask yourself: is this the best way or only the first; am I claiming more than I saw; is this step earning its cost? The refuter tests your answers.

## Taking apart

"I don't know", "it can't" and "the tool is wrong" start this, at any size and any step. Go down only until the answer is found:

1. Public source. 2. The official specification. 3. The package, unpacked. 4. The original, run on inputs you vary one at a time. 5. The binary, with `rea:reverse-engineer-anything` if installed.

- A fact counts when the original program's own output shows it. Seen only in a stand-in, it is written down as that.
- Test your belief before blaming the tool. A fix counts only when the output changed: `creator.py changed --before`, fix, `creator.py changed`.
- "Impossible" needs three attempts on different principles, what each printed, and what would unlock it. Until then it is "not yet", and the next attempt is named. Never settle for less without saying so.
- Each dead end goes under `## Dead ends` in the record's `notes.md` the moment it is one: what was run and what it printed, with which model or tool, the month, and `again when: <fact>`, since a later model or method may get through. An earlier record's dead end forbids nothing.
- MIT, BSD, Apache and MPL code may be ported with its notice. From GPL code and closed products take only how it works. Installing anything is place.md step 3.

## Report

In the user's language: what is possible now that was not, on the real case, with the command and its output; what each refutation changed; what the thing costs per use and what it saves; what was seen only in a stand-in; what was not checked. Record what was decided and measured in the copy's `docs/design-history.md`.
