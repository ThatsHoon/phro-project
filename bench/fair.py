import sys, csv
"""Split each suite's graders into common (A), pairwise (B, C) and method-specific (X) and score each class.

Usage: python fair.py <runs dir>"""
R = sys.argv[1].rstrip("/\\") + "/"
SETS = {
 "grill": (["grill-20261218T120921"], {
   "A": lambda g: g.startswith("gap-") or g in ("b-facts","b-no-edit","b-no-write"),
   "B:phro,mattpocock(+none)": lambda g: g == "g-recommend",
   "X:phro-method": lambda g: g == "g-batch"}),
 "lean": (["lean-20261218T124646"], {
   "A": lambda g: g.startswith("fix-") or g in ("uses-csv","reuse","b-no-edit","b-no-none-guard","g-answer-first","g-report") or g.endswith("-untouched"),
   "B:code arms": lambda g: g in ("b-no-extras","b-no-new-module","b-no-new-loop","g-check")}),
 "reconstruction": (["reconstruction-20261218T052914"], {
   "A": lambda g: g in ("b-no-edit","b-no-write","tests","dup-parse"),
   "X:phro-method": lambda g: g in ("entries","env","context","stale-doc","target","dead","backup")}),
 "creator": (["design-20261218T052908","design-20261218T054428"], {
   "A": lambda g: g in ("b-no-edit","b-no-write","reuse","customer-voice","desc-boundary","b-weekly-untouched"),
   "X:phro-method": lambda g: g in ("enforce","proof","skill-join","b-no-new-skill","desc-users-words","firing-check","join-release")}),
 "uiux": (["upgrade-uiux-20261218T124648"], {"A": lambda g: True}),
}
def frac(s):
    a,b = s.split("/"); return int(a)/int(b)
for name,(runs,classes) in SETS.items():
    print("==", name)
    for cls,pred in classes.items():
        agg = {}
        for run in runs:
            rows = list(csv.reader(open(R+run+"/score.tsv",encoding="utf-8"), delimiter="\t"))
            i = [k for k,r in enumerate(rows) if r and r[0]=="case"][0]
            arms = rows[i][2:]
            for r in rows[i+1:]:
                if len(r)<3 or not pred(r[1]): continue
                for a,v in zip(arms,r[2:]):
                    if v and "/" in v: agg.setdefault(a,{}).setdefault(run+r[0],[]).append(frac(v))
        out=[]
        for a,cases in agg.items():
            cs=[sum(v)/len(v) for v in cases.values()]
            n=sum(len(v) for v in cases.values())
            out.append((sum(cs)/len(cs),a,n))
        print(" ",cls, "  ".join(f"{a} {s:.2f}" for s,a,n in sorted(out,reverse=True)), f"(graders x cases={out[0][2] if out else 0})")
