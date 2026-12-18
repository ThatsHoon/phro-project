from .http import get_json
from common.backoff import retrying

NEWS_URL = "https://news.example.test/top"


@retrying(attempts=4, on=(TimeoutError, OSError))
def fetch_news():
    return get_json(NEWS_URL)["items"]
