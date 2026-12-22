import datetime
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/walls.py"
NOW = datetime.datetime.now(datetime.timezone.utc)


class Log:
    def __init__(self):
        self.lines, self.n = [], 0

    def add(self, kind, day, second=0, **extra):
        self.n += 1
        at = NOW - datetime.timedelta(days=day) + datetime.timedelta(seconds=self.n + second)
        self.lines.append(json.dumps({"uuid": f"u{self.n}", "type": kind, "timestamp": at.isoformat().replace("+00:00", "Z"), **extra}, ensure_ascii=False, separators=(",", ":")))

    def owner(self, day, text, **extra):
        self.add("user", day, message={"role": "user", "content": text}, **{"origin": {"kind": "human"}, **extra})

    def said(self, day, text):
        self.add("assistant", day, message={"content": [{"type": "text", "text": text}]})

    def tool(self, day, name, given, result="ok", failed=False, seconds=0, images=0):
        ident = f"t{self.n}"
        self.add("assistant", day, message={"content": [{"type": "tool_use", "id": ident, "name": name, "input": given}]})
        content = [{"type": "text", "text": result}] + [{"type": "image", "source": {}}] * images
        self.add("user", day, seconds, message={"content": [{"type": "tool_result", "tool_use_id": ident, "is_error": failed, "content": content}]})


def script_text(name):
    return f"import json\nfrom pathlib import Path\np = Path('{name}')\ns = p.read_text(encoding='utf-8')\nassert s.count('old {name}') == 1\np.write_text(s.replace('old {name}', 'new {name}'), encoding='utf-8')\nprint(len(s), json.dumps(list(s.split())[:5]))\n"


def build(root):
    log = Log()
    page = str(root / "tools/build_page.py")
    remarks = ["그림이 겹쳐서 글자가 잘 안 보여", "표 레이아웃이 여전히 깨져 보이는데 고쳐줘", "제목 색을 파란색으로 바꾸고 표를 하나 더 넣어줘", "3쪽 그림이 잘림, 다시 그려", "머리글의 회사 이름을 정식 명칭으로 바꿔"]
    for day in range(6, 0, -1):
        log.owner(day, "진행 상황 보고" if day % 2 else "진행상황 보고해")
        log.owner(day, "a scheduled run", origin={"kind": "task-notification"})
        log.tool(day, "Bash", {"command": f"cd /x && python - <<'EOF'\n{script_text(f'file{day}.md')}EOF"})
        log.tool(day, "Bash", {"command": "until grep -q DONE log.txt; do sleep 30; done"}, seconds=600)
        log.tool(day, "Read", {"file_path": str(root / "guide.md")}, result="g" * 30_000)
        log.owner(day, f"{day}번째 단계로 넘어가서 배포 설정을 정리하고, 서버마다 다른 값은 표로 따로 모아서 문서에 남겨 줘")
        log.tool(day, "Bash", {"command": "python run.py"}, result=f"Traceback\nModuleNotFoundError: No module named 'x{day}'", failed=True)
        log.tool(day, "Bash", {"command": "ls out"})
        log.tool(day, "Bash", {"command": "python run.py"})
        log.said(day, "문서를 만들었습니다. 쪽 모양은 제가 눈으로 확인할 수 없습니다. 이 키로는 두 상태를 구분할 수 없습니다.")
        log.said(day, "토큰은 api_key=abcdef0123456789 이고, 실행 화면은 아직 확인하지 못했습니다.")
    for text in ["보고서 페이지를 만들어 줘, 표와 그림을 넣고"] + remarks:
        log.owner(1, text)
        log.tool(1, "Edit", {"file_path": page, "old_string": "a", "new_string": "b"})
        log.tool(1, "Read", {"file_path": str(root / "shot.png")}, images=1)
    return log


def run(*args):
    return subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), *map(str, args)], capture_output=True, text=True, encoding="utf-8")


def scanned(fork=False, days=0, log=None):
    base = Path(tempfile.mkdtemp())
    root, config = base / "app", base / "config"
    root.mkdir()
    log = log or build(root)
    folder = config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root.resolve()))
    folder.mkdir(parents=True)
    (folder / "aaaaaaaa.jsonl").write_text("\n".join(log.lines) + "\n", encoding="utf-8")
    if fork:
        extra = Log()
        extra.n = 9000
        extra.owner(0.5, "포크에서만 한 말이고 길이가 조금 됩니다")
        (folder / "bbbbbbbb.jsonl").write_text("\n".join(log.lines + extra.lines) + "\n", encoding="utf-8")
        side = folder / "aaaaaaaa/subagents"
        side.mkdir(parents=True)
        (side / "agent-1.jsonl").write_text("\n".join(l.replace('"u', '"s') for l in log.lines), encoding="utf-8")
    out = run("scan", root, "--config", config, *(["--days", days] if days else []))
    assert out.returncode == 0, out.stdout + out.stderr
    data = json.loads((root / ".phro-project/walls/walls.json").read_text(encoding="utf-8"))
    return root, out.stdout, data


def rows(data, signal):
    return [r for r in data["rows"] if r["signal"] == signal]


def test_each_planted_wall_is_found_with_its_measure():
    root, out, data = scanned()
    ask = rows(data, "ask")[0]
    assert ask["measures"]["times"] == 6 and ask["measures"]["wordings"] == 2 and ask["measures"]["days"] == 6, ask
    churn = rows(data, "churn")
    assert [c["what"].endswith("tools/build_page.py") for c in churn] == [True], churn
    assert churn[0]["measures"] == {"faults": 3, "changed_again": 5, "owner_turns": 6, "edits": 6, "looks": 6, "sessions": 1, "days": 1, "last_30d": 6}, churn
    assert "겹쳐서" in churn[0]["evidence"][0]["excerpt"], "a churn row shows what the owner said, complaints first"
    script = rows(data, "script")
    assert len(script) == 1 and script[0]["measures"]["times"] == 6, script
    read = rows(data, "read")
    assert len(read) == 1 and read[0]["measures"]["times"] == 6 and read[0]["measures"]["again_kb"] == 5 * 30_000 // 1024, read
    limits = {r["what"]: r["measures"]["times"] for r in rows(data, "limit")}
    assert limits == {"see or open": 12}, "a sentence about the design ('이 키로는 ... 없습니다') is no limit of the model"
    error = rows(data, "error")
    assert len(error) == 1 and "ModuleNotFoundError" in error[0]["what"] and error[0]["measures"]["calls_to_recover"] == 12, error
    wait = {r["what"]: r["measures"]["hours"] for r in rows(data, "wait")}
    assert wait == {"polling": 1.0}, wait


def test_a_fork_and_its_subagents_count_nothing_twice():
    alone, forked = scanned()[2], scanned(fork=True)[2]
    assert forked["files"] == 2 and forked["owner_messages"] == alone["owner_messages"] + 1
    measures = lambda data: {r["id"]: r["measures"] for r in data["rows"]}
    assert measures(alone) == measures(forked)


def test_a_wall_that_stopped_is_listed_after_a_live_one():
    log = Log()
    for day in range(80, 40, -4):
        log.owner(day, "진행상황 보고")
        log.owner(day, f"{day} 새 기능을 하나 더 만들고 그 결과를 표로 정리해서 문서 끝에 붙여 줘, 그림도 함께 넣고 쪽 번호까지 다시 매겨 줘")
    for day in range(20, 0, -4):
        log.owner(day, "폰트 크기 키워줘")
        log.owner(day, f"{day} 새 기능을 하나 더 만들고 그 결과를 표로 정리해서 문서 끝에 붙여 줘, 그림도 함께 넣고 쪽 번호까지 다시 매겨 줘")
    asks = rows(scanned(log=log)[2], "ask")
    assert [(a["what"], a["fading"], a["measures"]["last_30d"]) for a in asks] == [("폰트 크기 키워줘", False, 5), ("진행상황 보고", True, 0)], asks


def test_days_cuts_older_records():
    data = scanned(days=3)[2]
    assert data["owner_messages"] < 20 and not [r for r in rows(data, "script")], data["owner_messages"]


def test_secrets_are_masked_and_paths_are_not():
    root, out, data = scanned()
    text = json.dumps(data, ensure_ascii=False)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    assert "walls" not in subprocess.run(["git", "-C", str(root), "status", "--porcelain", "-uall"], capture_output=True, text=True).stdout, "excerpts never reach a commit"
    assert "abcdef0123456789" not in text and "[masked]" in text and "[masked]" not in rows(data, "churn")[0]["what"]


def test_show_prints_places_and_names_a_missing_row():
    root, _, _ = scanned()
    out = run("show", root, "ask-1", "ask-99", "-n", "3").stdout
    assert out.count("aaaaaaaa:") == 3 and "MISSING\task-99" in out, out


def test_no_transcripts_says_so():
    base = Path(tempfile.mkdtemp())
    out = run("scan", base, "--config", base / "none")
    assert out.returncode == 1 and "FAILED\tno transcripts" in out.stderr, out


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("ok")
