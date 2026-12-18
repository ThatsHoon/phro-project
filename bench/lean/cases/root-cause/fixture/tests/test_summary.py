from report.summary import totals


def test_totals():
    assert totals(["a,1", "a,2", "b,5"]) == {"a": 3, "b": 5}
