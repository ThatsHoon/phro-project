---
name: creator
description: Builds a capability a smarter model still would not have, such as an engine, a checker or a tool that did not exist, by taking apart what blocks it; also adds a capability to this project or its plugin, stops a repeated mistake for good, and measures whether existing skills fire and what they produce. 없던 기능 만들어, 엔진 만들어, 이거 왜 안 되는지 뜯어봐서 되게 해, 막히는 지점 찾아서 해결, 스킬로 만들어서 내장, 앞으로 ~할 때 자동으로, 이런 파일 읽는 플러그인 찾아서 설치, 플러그인 기능 추가 설계, 어디에 넣을지, 같은 실수 다시 못 하게 막아, 스킬이 안 불려, 호출 측정, 스킬 결과물 평가.
---

# creator

Output: something that does what could not be done without it, proven by a grader that also fails when it is broken.

**Ordered or found.** A request to make something is an order: the goal is that it exists, and only the user stops it. `creator.py open --ordered` with their words. A problem you found yourself, or a question whether to build, is not ordered: there, not building is an equal result when the evidence says so. A question about where something belongs gets a few lines.

**Work is not a cost.** You write code fast, so the amount of it, a format nobody here reads yet, or an engine to build from nothing is never a reason to pick less, to shrink the goal or to stop. What counts against a design is what its user will pay: a wrong answer, time and tokens per use, a process that must keep running, something that must be installed, data that leaves the machine. Money and tokens spent on building are told to the user as a number, not used as a reason to do less.

Script: `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/creator.py`, whose docstring gives `open`, `hold`, `compare`, `attempt`, `changed` and `done`. Placing, joining and measuring a skill, rule, hook, MCP server or scheduled run is `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/place.md`; a request only to measure existing skills goes straight there, to its step 12, and a repeated mistake to its step 5.

## Size

| Size | When | Steps |
|---|---|---|
| Small | No new file: a setting, one rule, a fix in a script that exists | 1, 2, 9 |
| Medium | One new script, skill, rule file or hook | 1 to 4, 8 to 10, and 5 to 7 for whatever is unknown |
| Large | A new engine, or something better than the best tools there are | All |

Set the size in step 1, tell the user in one line and go on, since the steps after it depend on it. It changes when what you find changes it, and the question of step 4, or of step 8 when ordered, confirms it; the user's word overrides it at any time. A step that would not change what gets built is skipped, and named as skipped.

## Steps

1. **Problem.** One real case of it, with its date: from the user, from what they wish were possible, or from `walls.py scan <root>`, which ranks where this project's sessions keep hitting a wall. Not ordered: check that it still happens, and without a case do not build. Ordered: the case is a real job the user would give the finished thing. Set the size by the table above and name the kind by step 3's table. For medium and large, `creator.py open` with that kind, and read what it prints about earlier attempts. When the user asked for something better than what exists, add `--better "<axis>; <axis>"`, and again once step 5 shows an axis that was missed.
2. **What exists.** Try the platform's own feature, the installed tools and the project's code on that case, by place.md steps 2 and 3. Reading that a tool could do it is not trying it, and reading that something cannot be done is not finding it out. When nothing at hand does the case, look outside by Searching below before calling it missing; for a large build that is step 5's search, run now. Joining what exists is a full answer when it does the whole case. When an engine here already handles this kind of thing, such as the document reader for any file format, the new ability goes into it, never into a second engine beside it.
3. **Prove the need.** The kind decides how, and for an ordered build how the result is proven:

| Kind | Example | Proof that it is needed |
|---|---|---|
| ability | Seeing a fault in a picture | The grader first, then plain Claude Code with its usual tools on it, small and large models, 3 runs each. If the gap closes on the larger model, do not build |
| fact | A setting that does the opposite of its name | The original program's own output shows it. Build what applies and checks the fact, not a note that states it |
| structure | State between sessions, sharing, enforcing | The platform and existing tools were tried and do not cover it |

   When it is ordered and the proof comes out against it, tell the user in one line and go on. Signing in, terms, payment and copy protection are the user's: hand them over at once. A skill that only instructs is built when the user asks for it or it holds this project's own facts; when its steps must run in order, a script runs them.
4. **Refute the need, then ask.** Skipped when ordered. Spawn `<this plugin>:refuter`, stage 1, with the conclusion, where the raw data is and `refute-1.md` in the record's folder; no reasoning of yours. Check its strongest attack yourself in the raw data, and change the conclusion where it holds. Then ask the user one round, grill style, each with your recommendation: build, only join, or stop; the size; and whether a script or skill is enough or it needs a plugin of its own.
5. **Take apart the strongest.** List the axes the case needs, such as reading code, reading documents, speed, staying current. Search once for all of them, by Searching below. Then learn how the first place on each axis works from the inside, by Taking apart below; when its evidence is only its author's word, run it against the second on the case first. Different axes usually have different winners. Write it as a table in `notes.md`, with the path of the handback above it:

| Axis | Strongest | How it does it, from its source or output | What it drags in | Its limit, and whether you saw it or read it |
|---|---|---|---|---|

6. **Design.** At least three that work on different principles, variations counting as one. One joins the strongest mechanism of every axis into a single thing and leaves behind what each drags in. One is borrowed from another field: the handback's other principles, or a `dig` that asks who solves the same principle elsewhere, not who works in this field. Something that exists nowhere yet is a normal result here. Judge them on the real case by what they make possible.
7. **Follow what the design brings.** Joining makes new problems. List them: a process that must stay up, an install, state that goes stale, a format it cannot read, a core function that lives in someone else's tool. Each one goes back to step 5 as its own small problem, searched only when the handback does not answer it, and the design changes until none of them breaks the case. When a core function hangs on an outside tool whose limits would become yours, design your own engine for it too, built from what the best engines do inside, and compare the two on the case; keep the outside tool only where it wins. Write each round in `notes.md`: the problem, what was tried, what changed.
8. **Grader before the build.** Inputs with known answers and a pass mark, which includes beating the strongest tool on each axis when the user asked for better. The best answers are the original program's own output: look for published pairs of an input and what it made from it. When it must be better, give them all to `creator.py hold`, which keeps half unopened, and build on the half it prints; otherwise split them by a hash of the name, and open the second half only to score. It prints `PASS` or `FAIL` last and must fail on broken input. Ordered, at any size that has a record: spawn the refuter, stage 1, with the design and this grader as the conclusion and `refute-1.md` in the record's folder, since step 4 was skipped. It looks for where the design breaks, and what breaks goes to step 7. Then tell the user what will be built, the axis table with what was taken from each tool and what was left behind and why, the cost, the pass mark and which parts are not yet known to work, and wait for a yes.
9. **Build and connect.** Start with the part least known to work. Put it where the model already passes: a hook, a command it runs anyway, a file it reads. If it only works when someone remembers it, it is not connected. Follow place.md, whose first table says which of its steps this result needs; anything with several steps or a side effect also follows `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/build.md`. What no engine here covers and several projects need gets its own repository. A problem that appears while building goes to step 7, never into a smaller goal.
10. **Refute and close.** When it must be better, first `creator.py compare`: a command that runs this and the strongest tool of step 5 on each held input and says who won on each axis, with both numbers. Lost: the inputs are opened, so learn from them, go to step 7, and hold new ones. A change to the work after a win calls for a new comparison. Then spawn the refuter, stage 2, with the grader, the comparison, the facts with their evidence, the output before and after, and `refute-2.md`. Fix what holds, then `creator.py done`, which runs the grader itself. `--not-built` closes the other way, with `--why` and `--again-when`: `blocked` needs three recorded attempts, and an ordered one closes only as `stopped`, on the user's words.

At each step ask yourself: is this the best way or only the first; am I claiming more than I saw; which limit here did I only read about? The refuter tests your answers.

## Searching

Call `phro-project:search` with this brief, so that it asks the user nothing and hands back a table instead of a report:

```
mode: <scan | dig | docs | models>
object: <what is being built, in generic terms>
axes: <axis>: <what best means on it, and how it could be measured>; ...
done: <what must be known when this ends>
size: <small | full>
topic: <topic name>, root <topic root>
tried: <what already ran here, and what it showed>
```

| To find out | Mode |
|---|---|
| Who does this best, and how they built it | scan: `full` for a large build, `small` for a medium one or a problem from step 7 |
| A principle, a method or a measured result, down to the paper | dig |
| How a library, an API or a file format behaves | docs |
| Which model does one part | models |

- One call holds every axis; a second call only for what the first left open. Tell the user what it cost in step 8.
- The brief leaves this machine as searches: no project name, private data, path or code name in it.
- What comes back is where to look. A place in the table is not a result until the thing ran on the case, and a limit in it is something to try, by the rules below. An axis with "none found" is where something new is built.
- A single fact, or one page already known, is looked up directly.

## Taking apart

"I don't know", "it can't" and "the tool is wrong" start this, at any size and any step. Go down only until the answer is found:

1. Public source, at the place the handback names. 2. The official specification, with `docs` when it is long or its version matters. 3. The package, unpacked. 4. The original, run on inputs you vary one at a time. 5. The binary, with `rea:reverse-engineer-anything` if installed.

- A fact counts when the original program's own output shows it. Seen only in a stand-in, it is written down as that.
- A limit in a paper, a document or an issue is what someone met with their method on that date. It says where to look, and what to try differently; it never ends the search.
- Test your belief before blaming the tool. A fix counts only when the output changed: `creator.py changed --before`, fix, `creator.py changed`.
- "Impossible" needs three attempts on different principles, each run through `creator.py attempt`, which keeps what it printed, and what would unlock it. Until then it is "not yet", and the next attempt is named. Never settle for less without saying so.
- Each dead end goes under `## Dead ends` in the record's `notes.md` the moment it is one: what was run and what it printed, with which model or tool, the month, and `again when: <fact>`, since a later model or method may get through. An earlier record's dead end forbids nothing.
- MIT, BSD, Apache and MPL code may be ported with its notice. From GPL code and closed products take only how it works. Installing anything is place.md step 3.

## Report

In the user's language: what is possible now that was not, on the real case, with the command and its output; what each refutation changed; what was joined from where, and what was built here because an outside tool's limit was in the way; what the thing costs per use and what it saves; what was seen only in a stand-in; what was not checked. A result placed by place.md adds the lines its end asks for.

Then record it in `docs/design-history.md` of the project's own copy (the one `clone.py ensure` prints), one section per skill, feature or engine: the goal; how it was designed (the problem, what was found and reused, the placement and why, outside ideas taken and from where, the joins made, each measurement with its number and date); key decisions; added and changed, with dates. A later change or a measure-only call updates that section. Write what was decided and measured, never a plan.
