import csv
import os
import sys


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def reconcile(data_dir):
    orders = {row["order_id"] for row in read_rows(os.path.join(data_dir, "orders.csv"))}
    skus = {row["sku"] for row in read_rows(os.path.join(data_dir, "products.csv"))}
    lines = read_rows(os.path.join(data_dir, "order_lines.csv"))
    problems = []
    with_lines = set()
    for row in lines:
        with_lines.add(row["order_id"])
        if row["order_id"] not in orders:
            problems.append("line for unknown order %s" % row["order_id"])
        if row["sku"] not in skus:
            problems.append("unknown sku %s in order %s" % (row["sku"], row["order_id"]))
        if int(row["qty"]) <= 0:
            problems.append("non-positive qty in order %s" % row["order_id"])
    for order_id in sorted(orders - with_lines):
        problems.append("order %s has no lines" % order_id)
    return problems


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data_dir = argv[0] if argv else "data"
    problems = reconcile(data_dir)
    for problem in problems:
        print(problem)
    print("%d problem(s)" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
