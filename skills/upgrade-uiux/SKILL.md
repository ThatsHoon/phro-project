---
name: upgrade-uiux
description: Reviews and improves an interface by walking it in a real browser as a user would, with the seventeen jakubkrehel/skills guides (accessibility, layout, writing, typography, color, UI polish, motion, change review, variants, stress test, state workbench, design build, interface explain, viewport audit, afk, upskill). Asks which skills and which items to run first. Runs only when you type it.
disable-model-invocation: true
---

# upgrade-uiux

Output: the selected guides run on the user's interface, with findings a person can see in the product, and the fixes the user chose applied and looked at again.

The guides are `upstream/<name>/guide.md` in this folder, copied from jakubkrehel/skills 1.26.1 (commit `f8457b0`). Each guide's supporting files sit beside it.

## 1. Ask what to run

Follow [menu.md](menu.md): which skills, then which items in each, then whatever input is still missing. Run nothing before the answers are in. State the final selection in one line before starting.

## 2. Read only what was selected

Read the `guide.md` of each selected skill, and a supporting file when the guide links it from a selected item. A guide that was not selected is not read and not applied.

In a guide:

- A skill name in backticks, such as `better-layout`, means `upstream/better-layout/guide.md` here.
- "User-invoked, cannot be started from here" does not hold: a skill the user selected in the menu runs. A skill they did not select is named as a possible next run and never started.
- Where a guide and [explore.md](explore.md) disagree about the browser, `explore.md` wins.

## 3. Explore before judging

Every selected skill except `upskill` works from the rendered product. Read [explore.md](explore.md) and do the walk before writing any finding: tasks first, then the walk, the passes, the measurements.

## 4. Run the selection

Order: `explain-interface` and `upskill` stand alone. `build-design`, `state-machine`, `break` and `variant` come before reviews, since they produce what a review looks at. `viewport-audit` comes after the reviews, so its sweep sees their fixes. `afk` runs last, as it takes hours.

Reviews:

- `better-interface` selected: it orchestrates all seven domains by its own guide.
- Domain skills selected without it: apply `better-interface`'s ranking, escalation triggers, fix order, cap and format to the selected domains and items only. The coverage table shows every other domain as `Not selected`, and the verdict names them.
- `interface-review` selected: it resolves the change and hands the review up, as its guide says.

Each skill keeps its own procedure, limits and report from its guide. A selected item narrows what is checked and reported; an escalation trigger met during the walk is reported even when its item was not selected, marked as outside the selection.

## 5. Fix what the user chose

`리포트만` changes no file. `HIGH만 수정` and `전부 수정` apply fixes in the order of **Prefer the cheaper fix**, in the project's own idiom, then look again as `explore.md` says. Commit, push and deploy only on the user's word.

## 6. Report

In the user's language, one report:

1. The selection, the browser used, the tasks walked and the widths and themes covered.
2. Each skill's own output in its guide's format, with `Location` holding the screen and step as well as `path:line`.
3. `Walk notes`.
4. What was fixed, each with before and after, and what was changed but not seen again.
5. What could not be reached, with the reason.
