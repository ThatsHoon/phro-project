import csv
import json
import os

from orderflow import settings


def data_path(name):
    return os.path.join(settings.get("data_dir"), name)


def read_csv(name):
    with open(data_path(name), newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_json(name):
    with open(data_path(name), encoding="utf-8") as handle:
        return json.load(handle)
