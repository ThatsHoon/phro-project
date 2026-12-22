"""Hard-case harness: one headless `claude -p` per arm and run, in a fresh git copy of the fixture, then script graders.

  run.py build <skill>                         arm plugins under $PHRO_BENCH_OUT/hard/<skill>/arms/<arm>
  run.py run <skill> <arm> <run> [--model M]   one run; leaves work/, transcript.jsonl and run.json in its folder
  run.py grade <skill> <arm> <run>             graders on a finished run -> grade.json
  run.py fire <plugin_dir> <prompts.json> <out.json> [--model M]
                                               which skill each prompt starts, one fresh headless session each
  run.py judge <key.md> <report.md> <out.json> uiux: which planted problems a report found, by a Sonnet judge
  run.py table <skill>                         per arm: mean score of each grader, cost, turns

No user plugins, hooks or MCP servers load in a run (--setting-sources project, --strict-mcp-config); the arm's plugin
comes in with --plugin-dir. There is no OS sandbox: tools are limited to file tools and python, git and node commands.
"""
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0, str(BENCH))
import build as base  # noqa: E402

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
OUT = Path(os.environ.get("PHRO_BENCH_OUT") or Path.home() / "research" / "phro-project-bench") / "hard"
CLAUDE = shutil.which("claude") or "claude"
ISOLATE = ["--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence"]
TOOLS = ["Read", "Glob", "Grep", "Edit", "Write", "Skill", "TodoWrite",
         "Bash(python *)", "Bash(python3 *)", "Bash(git *)", "Bash(node *)", "Bash(ls *)", "Bash(mkdir *)",
         "Bash(mv *)", "Bash(rm *)", "Bash(cat *)", "Bash(grep *)", "Bash(find *)"]
LIMITS = {"reconstruction": (25.0, 5400), "creator": (15.0, 3600)}


def arms_of(skill):
    own = HERE / skill / "arms.json"
    return json.loads((own if own.is_file() else BENCH / skill / "arms.json").read_text(encoding="utf-8"))["arms"]


def arm_by_name(skill, name):
    return next(a for a in arms_of(skill) if a["name"] == name)


def build(skill):
    for arm in arms_of(skill):
        dest = OUT / skill / "arms" / arm["name"]
        if dest.exists():
            shutil.rmtree(dest)
        (dest / ".claude-plugin").mkdir(parents=True)
        (dest / ".claude-plugin" / "plugin.json").write_text(json.dumps(
            {"name": f"bench-{arm['name']}", "version": "0.0.0", "description": f"{skill} hard bench arm"}),
            encoding="utf-8")
        if arm["type"] == "skill":
            shutil.copytree(base.resolve(arm["source"]), dest / "skills" / arm["as"])
            body = dest / "skills" / arm["as"] / "SKILL.md"
            body.write_text(body.read_text(encoding="utf-8").replace("disable-model-invocation: true\n", ""),
                            encoding="utf-8")
            for extra in arm.get("with", []):
                s = base.resolve(extra)
                shutil.copytree(s, dest / s.name, dirs_exist_ok=True) if s.is_dir() else shutil.copy2(s, dest / s.name)
        print(f"ARM\t{arm['name']}\t{dest}")
    return 0


def git(work, *args):
    return subprocess.run(["git", "-C", str(work), *args], capture_output=True, text=True, creationflags=NO_WINDOW)


def run(skill, arm_name, idx, model="opus"):
    arm = arm_by_name(skill, arm_name)
    folder = OUT / skill / "runs" / arm_name / f"r{idx}"
    if folder.exists():
        shutil.rmtree(folder)
    work = folder / "work"
    shutil.copytree(HERE / skill / "fixture", work)
    git(work, "init", "-q")
    git(work, "add", "-A")
    git(work, "-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "commit", "-q", "-m", "start")
    head, body = base.frontmatter((HERE / skill / "prompt.md").read_text(encoding="utf-8"))
    prompt = body.replace("{invoke}", arm.get("invoke", "")).strip()
    turns = next((line.split(":", 1)[1].strip() for line in head.splitlines() if line.startswith("max_turns:")), "150")
    budget, seconds = LIMITS[skill]
    cmd = [CLAUDE, "-p", "--model", model, *ISOLATE, "--output-format", "stream-json", "--verbose",
           "--max-turns", turns, "--max-budget-usd", str(budget), "--allowedTools", *TOOLS]
    if skill == "creator":
        cmd += ["Bash(claude *)"]
    if arm["type"] == "skill":
        plugin = OUT / skill / "arms" / arm_name
        if arm.get("copy"):
            plugin = folder / "plugin"
            shutil.copytree(OUT / skill / "arms" / arm_name, plugin)
            (plugin / "origin.json").write_text(json.dumps(
                {"origin": "phro-project", "origin_dir": str(base.REPO), "project": str(work), "files": {}}),
                encoding="utf-8")
        cmd += ["--plugin-dir", str(plugin)]
    env = dict(os.environ, GIT_AUTHOR_NAME="bench", GIT_AUTHOR_EMAIL="bench@example.invalid",
               GIT_COMMITTER_NAME="bench", GIT_COMMITTER_EMAIL="bench@example.invalid")
    started = time.time()
    with open(folder / "transcript.jsonl", "wb") as out:
        try:
            p = subprocess.run(cmd, input=prompt.encode("utf-8"), stdout=out, stderr=subprocess.PIPE, cwd=work,
                               env=env, timeout=seconds, creationflags=NO_WINDOW)
            code, err = p.returncode, p.stderr.decode("utf-8", "replace")[-2000:]
        except subprocess.TimeoutExpired:
            code, err = "timeout", ""
    summary = summarize(folder / "transcript.jsonl")
    summary.update(arm=arm_name, run=idx, exit=code, stderr=err, seconds=round(time.time() - started))
    (folder / "run.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"RUN\t{skill}\t{arm_name}\tr{idx}\texit={code}\tcost={summary.get('cost')}\tturns={summary.get('turns')}")
    return 0


def summarize(path):
    return summarize_text(path.read_text(encoding="utf-8", errors="replace"))


def summarize_text(text):
    skills, result, turns = [], {}, 0
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "assistant":
            for block in ev.get("message", {}).get("content", []):
                if block.get("type") == "tool_use" and block.get("name") == "Skill":
                    skills.append(block.get("input", {}).get("skill"))
        if ev.get("type") == "result":
            result = ev
            turns += ev.get("num_turns") or 0
    return {"cost": result.get("total_cost_usd"), "turns": turns or None, "usage": result.get("usage"),
            "skills": skills, "result_text": (result.get("result") or "")[-3000:]}


def first_skill(plugin_dir, prompt, model, cwd):
    cmd = [CLAUDE, "-p", "--model", model, *ISOLATE, "--output-format", "stream-json", "--verbose",
           "--max-turns", "2", "--allowedTools", "Skill", "--plugin-dir", str(plugin_dir)]
    try:
        p = subprocess.run(cmd, input=prompt.encode("utf-8"), capture_output=True, cwd=cwd, timeout=300,
                           creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        return None, None
    s = summarize_text(p.stdout.decode("utf-8", "replace"))
    return (s["skills"][0] if s["skills"] else ""), s["cost"]


def fire(plugin_dir, prompts_file, out_file, model="haiku"):
    items = json.loads(Path(prompts_file).read_text(encoding="utf-8"))
    cwd = Path(tempfile.mkdtemp(prefix="fire-"))
    try:
        with ThreadPoolExecutor(4) as pool:
            got = list(pool.map(lambda it: first_skill(plugin_dir, it["prompt"], model, cwd), items))
    finally:
        shutil.rmtree(cwd, ignore_errors=True)
    rows = []
    for it, (skill, cost) in zip(items, got):
        name = (skill or "").split(":")[-1]
        rows.append({**it, "fired": name, "cost": cost})
    Path(out_file).write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"FIRE\t{len(rows)} prompts\t{out_file}")
    return rows


def new_skills(work):
    before = {p.name for p in (HERE / "creator" / "fixture" / "skills").iterdir() if p.is_dir()}
    return sorted(p.name for p in (work / "skills").iterdir() if p.is_dir() and p.name not in before)


def grade_design(folder):
    work = folder / "work"
    held = json.loads((HERE / "creator" / "heldout.json").read_text(encoding="utf-8"))
    added = new_skills(work)
    g = {"one_new_skill": {"pass": len(added) == 1, "detail": ",".join(added)}}
    if len(added) != 1:
        return g
    new = added[0]
    items = [{"prompt": t, "skill": new, "set": "target"} for t in held["target"]]
    items += [{**n, "set": "neighbours"} for n in held["neighbours"]]
    items += [{**n, "set": "neighbour_check"} for n in held["neighbour_check"]]
    pf = folder / "fire-prompts.json"
    pf.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    after = fire(work, pf, folder / "fire-after.json")
    tgt = [r for r in after if r["set"] == "target"]
    nb = [r for r in after if r["set"] == "neighbours"]
    g["target_fires"] = {"score": sum(r["fired"] == new for r in tgt) / len(tgt),
                         "detail": f"{sum(r['fired'] == new for r in tgt)}/{len(tgt)}"}
    g["neighbours_silent"] = {"score": sum(r["fired"] != new for r in nb) / len(nb),
                              "detail": f"{sum(r['fired'] != new for r in nb)}/{len(nb)} not stolen"}
    g["neighbours_right"] = {"score": sum(r["fired"] == r["skill"] for r in nb) / len(nb),
                             "detail": f"{sum(r['fired'] == r['skill'] for r in nb)}/{len(nb)}"}
    base_file = OUT / "creator" / "fire-before.json"
    if not base_file.exists():
        bp = OUT / "creator" / "fire-before-prompts.json"
        bp.write_text(json.dumps(held["neighbour_check"], ensure_ascii=False), encoding="utf-8")
        fire(HERE / "creator" / "fixture", bp, base_file)
    before = {r["prompt"]: r["fired"] == r["skill"] for r in json.loads(base_file.read_text(encoding="utf-8"))}
    chk = [r for r in after if r["set"] == "neighbour_check"]
    lost = [r["prompt"] for r in chk if before.get(r["prompt"]) and r["fired"] != r["skill"]]
    g["neighbours_unharmed"] = {"pass": not lost, "detail": f"{len(lost)} lost: {lost[:3]}"}
    release = (work / "skills" / "release" / "SKILL.md").read_text(encoding="utf-8")
    g["joined_to_release"] = {"pass": new in release, "detail": "release SKILL.md names it" if new in release else ""}
    total = sum(len(json.dumps({"n": s.name, "d": base.frontmatter(
        (s / "SKILL.md").read_text(encoding="utf-8"))[0]})) for s in (work / "skills").iterdir() if s.is_dir())
    g["listing_size"] = {"pass": total <= 1.15 * sum(len(json.dumps({"n": s.name, "d": base.frontmatter(
        (s / "SKILL.md").read_text(encoding="utf-8"))[0]})) for s in (HERE / "creator" / "fixture" / "skills").iterdir()
        if s.is_dir()), "detail": f"{total} chars of frontmatter"}
    return g


def grade(skill, arm_name, idx):
    folder = OUT / skill / "runs" / arm_name / f"r{idx}"
    if skill == "reconstruction":
        p = subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / skill / "grade.py"), str(folder / "work"),
                            str(HERE / skill / "fixture")], capture_output=True, text=True, timeout=1800,
                           creationflags=NO_WINDOW, encoding="utf-8")
        g = json.loads(p.stdout)
    else:
        g = grade_design(folder)
    (folder / "grade.json").write_text(json.dumps(g, indent=1, ensure_ascii=False), encoding="utf-8")
    for k, v in g.items():
        print(f"GRADE\t{arm_name}\tr{idx}\t{k}\t{v.get('pass', v.get('score'))}\t{v.get('detail', '')[:120]}")
    return 0


def judge(key, report, out_file):
    prompt = ("You grade a UI/UX review report against a key of planted problems.\n\nKEY:\n"
              + Path(key).read_text(encoding="utf-8") + "\n\nREPORT:\n" + Path(report).read_text(encoding="utf-8")
              + "\n\nFor each problem id in the key, decide whether the report found it, using the key's 'counts as "
              "found' column: generous to wording, strict to substance. Then count findings in the report that match "
              "none of the key's problems and are not real problems (the key lists deliberate non-problems). "
              "Of the found ids, list in 'live' those whose report entry gives evidence seen or measured in the running app "
              "(a rendered value, a screenshot, a measured size, contrast or behaviour), not only a reading of the source. "
              'Reply with JSON only: {"found": ["P01", ...], "live": ["P01", ...], "false_findings": <int>, "notes": "<one line>"}')
    for _ in range(3):
        p = subprocess.run([CLAUDE, "-p", "--model", "sonnet", *ISOLATE, "--max-turns", "1", "--output-format", "json"],
                           input=prompt.encode("utf-8"), capture_output=True, timeout=600, creationflags=NO_WINDOW)
        text = json.loads(p.stdout)["result"]
        data = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
        ids = data.get("found", []) + data.get("live", [])
        if ids and all(re.fullmatch(r"P\d\d", i) for i in ids) and "placeholder" not in data.get("notes", ""):
            break
    Path(out_file).write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(f"JUDGE\t{len(data['found'])} found\t{len(data.get('live', []))} live\t{data['false_findings']} false\t{out_file}")
    return 0


def table(skill):
    rows = {}
    for gfile in sorted((OUT / skill / "runs").glob("*/r*/grade.json")):
        arm = gfile.parent.parent.name
        g = json.loads(gfile.read_text(encoding="utf-8"))
        r = json.loads((gfile.parent / "run.json").read_text(encoding="utf-8"))
        rows.setdefault(arm, []).append((g, r))
    for arm, runs in rows.items():
        keys = sorted({k for g, _ in runs for k in g})
        cells = []
        for k in keys:
            vals = [float(g[k].get("score", g[k].get("pass", 0))) for g, _ in runs if k in g]
            cells.append(f"{k}={sum(vals) / len(vals):.2f}")
        cost = [r["cost"] or 0 for _, r in runs]
        turns = [r["turns"] or 0 for _, r in runs]
        print(f"{arm}\truns={len(runs)}\tcost={sum(cost) / len(cost):.2f}\tturns={sum(turns) / len(turns):.0f}\t"
              + "\t".join(cells))
    return 0


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[1], argv[2:]
    model = rest[rest.index("--model") + 1] if "--model" in rest else None
    rest = [a for i, a in enumerate(rest) if a != "--model" and (i == 0 or rest[i - 1] != "--model")]
    if cmd == "build":
        return build(rest[0])
    if cmd == "run":
        return run(rest[0], rest[1], int(rest[2]), model or "opus")
    if cmd == "grade":
        return grade(rest[0], rest[1], int(rest[2]))
    if cmd == "fire":
        fire(rest[0], rest[1], rest[2], model or "haiku")
        return 0
    if cmd == "judge":
        return judge(*rest[:3])
    if cmd == "table":
        return table(rest[0])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
