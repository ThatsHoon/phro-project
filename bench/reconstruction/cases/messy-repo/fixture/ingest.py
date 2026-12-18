import csv
import os
from utils import parse_ts


def load(path=None):
    path = path or os.environ["SENSOR_DIR"]
    rows = []
    for name in sorted(os.listdir(path)):
        with open(os.path.join(path, name), newline="") as f:
            for r in csv.DictReader(f):
                rows.append({"ts": parse_ts(r["ts"]), "value": float(r["value"])})
    return rows


if __name__ == "__main__":
    print(len(load()))
