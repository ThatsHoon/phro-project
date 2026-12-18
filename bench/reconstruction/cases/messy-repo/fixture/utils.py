from datetime import datetime


def parse_ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")
