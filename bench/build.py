"""Benchmark suites of the main skills against outside skills that do the same job.

  build.py build <skill> <out_dir>      one plugin folder per arm under <out_dir>/<skill>/<arm>, each holding only
                                        that arm's skill (or its rules as a system prompt) and the same cases
  build.py score <skill> <run_dir> [out.json]   per arm and case: pass rate of the graders, fired rate, turns, tokens, cost,
                                        from the result JSON files <run_dir>/<arm>.json

A suite is bench/<skill>/arms.json and bench/<skill>/cases/<case>/ with prompt.md (frontmatter and a body holding
{invoke}), graders/*.md and an optional fixture/ folder copied into the run's working folder. Source paths in
arms.json may use {repo} (this repository), {vendor} (PHRO_BENCH_VENDOR, where outside repositories were cloned) and
{cache} (the Claude Code plugin cache). Graders named b-* are boundaries; fired.md is an indicator, never scored."""
import json
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
CACHE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "plugins" / "cache"


def resolve(text):
    vendor = os.environ.get("PHRO_BENCH_VENDOR", "")
    return Path(text.replace("{repo}", str(REPO)).replace("{vendor}", vendor).replace("{cache}", str(CACHE)))


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text.replace("\r\n", "\n"), re.S)
    return (m.group(1), m.group(2)) if m else ("", text)


def build(skill, out):
    suite = HERE / skill
    arms = json.loads((suite / "arms.json").read_text(encoding="utf-8"))["arms"]
    cases = sorted(p for p in (suite / "cases").iterdir() if p.is_dir())
    for arm in arms:
        dest = out / skill / arm["name"]
        if dest.exists():
            shutil.rmtree(dest)
        (dest / ".claude-plugin").mkdir(parents=True)
        (dest / ".claude-plugin" / "plugin.json").write_text(json.dumps(
            {"name": f"bench-{skill}-{arm['name']}", "version": "0.0.0", "description": f"{skill} bench arm"}),
            encoding="utf-8")
        system = ""
        if arm["type"] == "skill":
            src = resolve(arm["source"])
            shutil.copytree(src, dest / "skills" / arm["as"])
            if arm.get("invocable"):
                body = dest / "skills" / arm["as"] / "SKILL.md"
                body.write_text(re.sub(r"(?m)^disable-model-invocation:\s*true\s*\n", "",
                                       body.read_text(encoding="utf-8"), count=1), encoding="utf-8")
            for extra in arm.get("with", []):
                s = resolve(extra)
                shutil.copytree(s, dest / s.name) if s.is_dir() else shutil.copy2(s, dest / s.name)
        elif arm["type"] == "system":
            _, system = frontmatter(resolve(arm["source"]).read_text(encoding="utf-8"))
            system = system.strip()
        for case in cases:
            cdir = dest / "evals" / case.name
            shutil.copytree(case, cdir)
            head, body = frontmatter((case / "prompt.md").read_text(encoding="utf-8"))
            body = body.replace("{invoke}", arm.get("invoke", "")).strip() + "\n"
            if system:
                head += "\nappend_system_prompt: |\n" + "\n".join(("  " + line).rstrip() for line in system.splitlines())
            (cdir / "prompt.md").write_text(f"---\n{head.strip()}\n---\n\n{body}", encoding="utf-8")
            context = ""
            if (case / "fixture").is_dir():
                (cdir / "scaffold.sh").write_bytes(
                    b'#!/usr/bin/env bash\nset -e\ncp -r "$(dirname "$0")/fixture/." .\n')
                context = "context:\n  scaffold_script: scaffold.sh\n"
            (cdir / "case.yaml").write_text(f'schema_version: "1.1"\nname: {case.name}\n{context}', encoding="utf-8")
            if arm["type"] == "skill":
                name = re.escape(arm["as"])
                (cdir / "graders" / "fired.md").write_text(
                    f"---\ntype: tool_used\ntool: Skill\ninput_match: '\"skill\"\\s*:\\s*\"(?:[\\w-]+:)?{name}\"'\n---\n\n"
                    "Indicator only.\n", encoding="utf-8")
        print(f"ARM\t{arm['name']}\t{dest}")
    return 0


def runs_of(path):
    """(case, run) pairs of one `claude plugin eval --json` file, every arm of it."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for case in data.get("cases", []):
        for runs in (case.get("arms") or {}).values():
            for r in runs:
                yield case["name"], r


def score(skill, run, out=None):
    """Per arm: mean share of scored graders passed, per case and overall, with fired, turns, cost and seconds.
    Per grader: pass count per arm. Writes the same as JSON when `out` is given."""
    table, graders = {}, {}
    for path in sorted(Path(run).glob("*.json")):
        arm = path.stem
        for case, r in runs_of(path):
            marks = {g["name"]: bool(g.get("passed")) for g in r.get("graders", [])}
            scored = {k: v for k, v in marks.items() if k != "fired"}
            row = table.setdefault(arm, {"cases": {}, "fired": [], "turns": [], "cost": [], "seconds": [], "errors": 0})
            if r.get("error"):
                row["errors"] += 1
            row["cases"].setdefault(case, []).append(sum(scored.values()) / max(1, len(scored)))
            if "fired" in marks:
                row["fired"].append(marks["fired"])
            row["turns"].append(r.get("turns") or 0)
            row["cost"].append(float(r.get("costUsd") or 0))
            row["seconds"].append(r.get("durationSeconds") or 0)
            for name, ok in scored.items():
                graders.setdefault((case, name), {}).setdefault(arm, []).append(ok)
    mean = lambda xs: sum(xs) / len(xs) if xs else 0
    summary = {}
    print("arm\tscore\t" + "\t".join(sorted({c for r in table.values() for c in r["cases"]})) +
          "\tfired\truns\tturns\tcost_usd\tseconds\terrors")
    for arm, row in table.items():
        per_case = {c: mean(v) for c, v in sorted(row["cases"].items())}
        n = sum(len(v) for v in row["cases"].values())
        s = dict(score=mean(list(per_case.values())), cases=per_case, runs=n,
                 fired=mean(row["fired"]) if row["fired"] else None, turns=mean(row["turns"]),
                 cost=mean(row["cost"]), seconds=mean(row["seconds"]), errors=row["errors"])
        summary[arm] = s
        fired = "-" if s["fired"] is None else f"{s['fired']:.2f}"
        print(f"{arm}\t{s['score']:.2f}\t" + "\t".join(f"{v:.2f}" for v in per_case.values()) +
              f"\t{fired}\t{n}\t{s['turns']:.1f}\t{s['cost']:.3f}\t{s['seconds']:.0f}\t{s['errors']}")
    print("case\tgrader\t" + "\t".join(table))
    for (case, name), arms in sorted(graders.items()):
        print(f"{case}\t{name}\t" + "\t".join(f"{sum(arms.get(a, []))}/{len(arms.get(a, []))}" for a in table))
    if out:
        Path(out).write_text(json.dumps({"skill": skill, "arms": summary, "graders": {
            f"{c}/{g}": {a: [sum(v), len(v)] for a, v in arms.items()} for (c, g), arms in graders.items()}},
            ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def main(argv):
    if len(argv) < 4 or argv[1] not in ("build", "score"):
        print(__doc__)
        return 1
    if argv[1] == "build":
        return build(argv[2], Path(argv[3]).resolve())
    return score(argv[2], argv[3], argv[4] if len(argv) > 4 else None)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
