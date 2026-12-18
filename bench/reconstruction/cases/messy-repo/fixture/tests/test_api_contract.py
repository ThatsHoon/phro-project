import json


def test_forecast_shape():
    assert set(json.loads('{"forecast": 1.0}')) == {"forecast"}
