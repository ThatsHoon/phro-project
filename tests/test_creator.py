import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/creator.py"
PY = [sys.executable, "-I", "-X", "utf8"]
GRADER = "import sys; t = open(sys.argv[1], encoding='utf-8').read(); print('PASS' if 'right' in t else 'FAIL\\tno right in it')"


def run(*args):
    done = subprocess.run([*PY, str(SCRIPT), *map(str, args)], capture_output=True, text=True, encoding="utf-8")
    assert "Traceback" not in done.stderr, done.stderr
    return done.returncode, done.stdout


def fresh(name="table-check", problem="표가 쪽 끝에서 잘린다"):
    root = Path(tempfile.mkdtemp())
    code, out = run("open", root, name, "--kind", "fact", "--problem", problem)
    assert code == 0 and "OPENED" in out, out
    return root, root / ".phro-project/creator" / name


def refuted(folder, first="HOLDS", second="WEAKENED"):
    (folder / "refute-1.md").write_text(f"found nothing\nVERDICT: {first}\n", encoding="utf-8")
    if second:
        (folder / "refute-2.md").write_text(f"**VERDICT: {second}**\n", encoding="utf-8")


def inputs(root):
    for name, text in (("good.txt", "right"), ("bad.txt", "broken"), ("same.txt", "right"), ("blind.txt", "right but broken")):
        (root / name).write_text(text, encoding="utf-8")


def status(folder):
    return json.loads((folder / "record.json").read_text(encoding="utf-8"))["status"]


def test_open_shows_earlier_dead_ends():
    root, folder = fresh()
    assert (folder.parent / ".gitignore").read_text(encoding="utf-8") == "*\n"
    with (folder / "notes.md").open("a", encoding="utf-8") as f:
        f.write("- rowspan 을 풀어도 그대로 잘린다\n")
    refuted(folder)
    closing = ("done", root, "table-check", "--not-built", "이미 줄고 있다", "--why", "faded", "--again-when", "표가 다시 늘 때")
    code, said = run(*closing)
    assert code == 1 and "BARE DEAD END\t- rowspan" in said and status(folder) == "open", said
    code, out = run("open", root, "table-split", "--kind", "ability", "--problem", "긴 표를 나누면 머리글이 없다")
    assert code == 0 and "dead end: - rowspan" in out and "forbids nothing" in out, out
    code, out = run("open", root, "audio", "--kind", "ability", "--problem", "음성 파일의 길이")
    assert code == 0 and "EARLIER" not in out, out
    assert run("open", root, "table-check", "--kind", "fact", "--problem", "다른 문제")[0] == 1
    code, out = run("open", root, "table-check")
    assert code == 0 and out.startswith("OPEN\ttable-check") and "rowspan" in out, out


def test_names_stay_inside_the_folder():
    root, _ = fresh()
    for name in ("../out", "a/b", "A b"):
        assert run("open", root, name, "--kind", "fact", "--problem", "x")[0] == 1
    assert run("changed", root, "nothing")[0] == 1


def test_changed_only_counts_a_different_output():
    root, folder = fresh()
    target = root / "out.txt"
    target.write_text("one\n", encoding="utf-8")
    show = [*PY, "-c", "print(open('out.txt', encoding='utf-8').read())"]
    assert run("changed", root, "table-check")[0] == 1
    code, out = run("changed", root, "table-check", "--before", "--", *show)
    assert code == 0 and "KEPT" in out, out
    code, out = run("changed", root, "table-check")
    assert code == 1 and out.startswith("SAME"), out
    target.write_text("two\n", encoding="utf-8")
    code, out = run("changed", root, "table-check")
    assert code == 0 and "-one" in out and "+two" in out, out
    assert [c["changed"] for c in json.loads((folder / "record.json").read_text(encoding="utf-8"))["changes"]] == [False, True]


def test_an_unstable_or_silent_command_is_refused():
    root, _ = fresh()
    for code_text, word in (("import time; print(time.time_ns())", "UNSTABLE"), ("pass", "SILENT")):
        code, out = run("changed", root, "table-check", "--before", "--", *PY, "-c", code_text)
        assert code == 1 and out.startswith(word), out


def test_done_runs_the_grader_itself():
    root, folder = fresh()
    inputs(root)
    grader = ["--", *PY, "-c", GRADER, "{input}"]
    good_bad = ["done", root, "table-check", "--good", "good.txt", "--bad", "bad.txt"]
    code, out = run(*good_bad, *grader)
    assert code == 1 and out.startswith("NOT REFUTED"), out
    refuted(folder, second=None)
    code, out = run(*good_bad, *grader)
    assert code == 1 and "refute-2.md" in out, out
    refuted(folder, second="REFUTED")
    code, out = run(*good_bad, *grader)
    assert code == 1 and out.startswith("REFUTED"), out
    refuted(folder)
    for args, word in (((*good_bad[:-1], "same.txt", *grader), "NOT BROKEN"),
                       ((*good_bad[:-1], "blind.txt", *grader), "NOT DONE"),
                       ((*good_bad[:4], "bad.txt", "--bad", "good.txt", *grader), "NOT DONE"),
                       ((*good_bad[:-1], "gone.txt", *grader), "NOT FOUND"),
                       ((*good_bad, "--", *PY, "-c", "raise SystemExit(1)", "{input}"), "GRADER BROKEN"),
                       ((*good_bad, "--", *PY, "-c", "print('PASS')"), "GRADER MISSING")):
        code, out = run(*args)
        assert code == 1 and word in out and status(folder) == "open", (word, out)
    code, out = run(*good_bad, *grader)
    assert code == 0 and "DONE\ttable-check" in out and status(folder) == "done", out
    assert run(*good_bad, *grader)[0] == 1


def test_not_built_is_a_result_and_is_shown_next_time():
    root, folder = fresh()
    assert run("done", root, "table-check", "--not-built", "이미 줄고 있다")[0] == 1
    refuted(folder, second=None)
    code, out = run("done", root, "table-check", "--not-built", "이미 줄고 있다")
    assert code == 1 and "NO CONDITION" in out and status(folder) == "open", out
    with (folder / "notes.md").open("a", encoding="utf-8") as f:
        f.write("- rowspan 을 풀었다: 그대로 잘린다\n  Sonnet 4.6, 2026-03, 재검토 조건: 파서가 바뀔 때\n")
    closing = ("done", root, "table-check", "--not-built", "이미 줄고 있다", "--again-when", "표가 다시 늘 때")
    code, out = run(*closing)
    assert code == 1 and "NO KIND" in out and status(folder) == "open", out
    code, out = run(*closing, "--why", "faded")
    assert code == 0 and status(folder) == "not built", out
    code, out = run("open", root, "table-board", "--kind", "structure", "--problem", "표 현황판")
    assert "NOT BUILT\ttable-check" in out and "이미 줄고 있다 (again when: 표가 다시 늘 때)" in out and "파서가 바뀔 때" in out, out


def ordered():
    root = Path(tempfile.mkdtemp())
    run("open", root, "reader-gap", "--kind", "fact", "--problem", "읽기 결함", "--ordered", "reader를 고도화해")
    return root, root / ".phro-project/creator/reader-gap"


def tried(root, name, approach, text="아직 안 됨", again="새 버전"):
    return run("attempt", root, name, "--approach", approach, "--by", "python 3.12", "--again-when", again, "--", *PY, "-c", f"print({text!r})")


def test_an_order_from_the_owner_still_has_its_design_refuted():
    root, folder = ordered()
    inputs(root)
    args = ["done", root, "reader-gap", "--good", "good.txt", "--bad", "bad.txt", "--", *PY, "-c", GRADER, "{input}"]
    code, out = run(*args)
    assert code == 1 and "refute-1.md" in out, out
    refuted(folder)
    code, out = run(*args)
    assert code == 0 and "reader를 고도화해" in out, out


def test_better_than_what_exists_needs_a_comparison_won_on_unopened_inputs():
    root, folder = ordered()
    inputs(root)
    refuted(folder)
    code, out = run("open", root, "reader-gap", "--better", "Speed; reading order")
    assert code == 0 and "must be better on: speed; reading order" in out, out
    closing = ["done", root, "reader-gap", "--good", "good.txt", "--bad", "bad.txt", "--", *PY, "-c", GRADER, "{input}"]
    code, out = run(*closing)
    assert code == 1 and out.startswith("NOT COMPARED") and status(folder) == "open", out

    def judge(order, speed="WIN"):
        return ("compare", root, "reader-gap", "--against", "other 2.1", "--", *PY, "-c",
                f"print('{speed}\\tspeed\\t1 ms, 2 ms'); print({order!r})", "{input}")

    def batch(tag, count=6):
        names = [f"{tag}{n}.txt" for n in range(count)]
        for name in names:
            (root / name).write_text(name, encoding="utf-8")
        return run("hold", root, "reader-gap", *names)

    win = "WIN\treading order\t9, 7"
    assert run(*judge(win))[1].startswith("NOT HELD")
    assert batch("few", 5)[1].startswith("TOO FEW")
    code, out = batch("a")
    assert code == 0 and out.count("BUILD ON") == 3 and "HELD\t3 of 6" in out, out
    assert run("hold", root, "reader-gap", *[f"a{n}.txt" for n in range(6)])[1].startswith("KNOWN")
    assert run(*judge("no line for it"))[1].startswith("COMPARISON BROKEN")
    code, out = run(*judge("LOSE\treading order\t7, 9"))
    assert code == 1 and "BETTER\tspeed\t3 won" in out and "NOT BETTER\treading order\t0 won, 0 even, 3 lost" in out, out
    assert run(*closing)[1].startswith("NOT WON") and status(folder) == "open"
    assert run(*judge(win))[1].startswith("NOT HELD")
    batch("b")
    held = [Path(h["input"]).name for h in json.loads((folder / "record.json").read_text(encoding="utf-8"))["held"] if not h["opened"]]
    assert len(held) == 3 and all(n.startswith("b") for n in held), held
    code, out = run(*judge(win))
    assert code == 0 and "NOT" not in out, out
    code, out = run(*closing)
    assert code == 0 and "better than other 2.1 on: speed; reading order" in out and status(folder) == "done", out


def test_a_held_input_that_a_recorded_run_used_proves_nothing():
    root, folder = ordered()
    names = [f"c{n}.txt" for n in range(6)]
    for name in names:
        (root / name).write_text(name, encoding="utf-8")
    run("open", root, "reader-gap", "--better", "speed")
    run("hold", root, "reader-gap", *names)
    held = next(Path(h["input"]) for h in json.loads((folder / "record.json").read_text(encoding="utf-8"))["held"] if not h["opened"])
    run("attempt", root, "reader-gap", "--approach", "x", "--by", "y", "--again-when", "z", "--", *PY, "-c", "print(1)", held.name)
    compare = ("compare", root, "reader-gap", "--against", "other", "--", *PY, "-c", "print('WIN\\tspeed\\t1')", "{input}")
    assert run(*compare)[1].startswith("OPENED")
    held.write_text("changed", encoding="utf-8")
    assert run(*compare)[1].startswith(("NOT THE SAME", "OPENED"))


def test_only_the_owner_stops_what_they_ordered():
    root, folder = ordered()
    refuted(folder, second=None)
    for n in range(3):
        assert tried(root, "reader-gap", f"principle{n}", f"out {n}")[0] == 0
    closing = ("done", root, "reader-gap", "--not-built", "어렵다", "--again-when", "새 규격")
    for why in ("solved", "faded", "blocked"):
        code, out = run(*closing, "--why", why)
        assert code == 1 and out.startswith("ORDERED") and status(folder) == "open", (why, out)
    code, out = run(*closing, "--why", "stopped")
    assert code == 0 and status(folder) == "not built", out


def test_blocked_needs_three_different_attempts_that_ran():
    root, folder = fresh()
    refuted(folder, second=None)
    closing = ("done", root, "table-check", "--not-built", "못 푼다", "--why", "blocked", "--again-when", "새 규격")
    code, out = run(*closing)
    assert code == 1 and "NOT YET\t0 of 3" in out, out
    code, out = run("attempt", root, "table-check", "--approach", "문서에 안 된다고 나온다", "--by", "조사", "--again-when", "새 규격")
    assert code == 1 and out.startswith("NO COMMAND"), out
    assert "SILENT" in run("attempt", root, "table-check", "--approach", "x", "--by", "y", "--again-when", "z", "--", *PY, "-c", "pass")[1]
    assert "MISSING\t--again-when" in tried(root, "table-check", "공개 소스", again=" ")[1]
    for approach, text in (("공개 소스", "a"), ("공개 소스", "b"), ("소스 공개", "c"), ("규격 문서대로", "a")):
        assert tried(root, "table-check", approach, text)[0] == 0
    code, out = run(*closing)
    assert code == 1 and "NOT YET\t2 of 3" in out and status(folder) == "open", out
    assert "3 different of 3" in tried(root, "table-check", "원본 출력 비교", "d")[1]
    code, out = run(*closing)
    assert code == 0 and status(folder) == "not built", out
    code, out = run("open", root, "table-again", "--kind", "fact", "--problem", "표가 잘린다")
    assert "python 3.12: 원본 출력 비교 -> exit 0, d (again when: 새 버전)" in out, out


def test_the_steps_are_numbered_once_and_every_step_named_exists():
    skill = (ROOT / "skills/creator/SKILL.md").read_text(encoding="utf-8")
    refs = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "skills/creator/references").glob("*.md")}
    steps = {name: re.findall(r"(?m)^(\d+\w?)\. ", text) for name, text in (("SKILL", skill.split("## Searching")[0]), ("place", refs["place.md"]))}
    for name, found in steps.items():
        assert found == [str(i + 1) for i in range(len(found))], (name, found)
    for name, text in {"SKILL.md": skill, **refs}.items():
        for first, last in re.findall(r"place\.md`? steps? (\d+\w?)(?: (?:to|and) (\d+))?", text):
            assert first in steps["place"] and (not last or last in steps["place"]), (name, first, last)


def test_an_ordered_build_is_refuted_in_a_step_every_recorded_size_takes():
    """`done` wants refute-1 whatever the size, and an ordered build skips step 4."""
    skill = (ROOT / "skills/creator/SKILL.md").read_text(encoding="utf-8")
    medium = re.search(r"(?m)^\| Medium \|.*\| (\d+) to (\d+), (\d+) to (\d+),", skill)
    a, b, c, d = map(int, medium.groups())
    body = re.split(r"(?m)^(\d+)\. ", skill.split("## Searching")[0])
    ordered = [int(n) for n, text in zip(body[1::2], body[2::2]) if "refuter, stage 1" in text and "refute-1.md" in text and int(n) != 4]
    assert ordered and all(a <= n <= b or c <= n <= d for n in ordered), ordered
