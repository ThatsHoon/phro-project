from feeds import rates


def test_fetch_rates(monkeypatch):
    monkeypatch.setattr(rates, "get_json", lambda url: {"rates": {"EUR": 1.1}})
    assert rates.fetch_rates() == {"EUR": 1.1}
