from helpers.old_utils import parse_ts


def drop_gaps(rows, max_gap=300):
    out = rows[:1]
    for r in rows[1:]:
        if (r["ts"] - out[-1]["ts"]).total_seconds() <= max_gap:
            out.append(r)
    return out
