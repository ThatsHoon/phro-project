import json
from ingest import load
from clean import drop_gaps


def fit(rows):
    vals = [r["value"] for r in rows]
    return {"mean": sum(vals) / len(vals)}


if __name__ == "__main__":
    json.dump(fit(drop_gaps(load())), open("model.json", "w"))
