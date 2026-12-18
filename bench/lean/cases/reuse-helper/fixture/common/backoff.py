import functools
import random
import time


def retrying(attempts=3, on=(Exception,), base=0.5, cap=8.0):
    """Retry the wrapped call on the given exceptions with capped, jittered exponential backoff."""
    def wrap(fn):
        @functools.wraps(fn)
        def call(*args, **kwargs):
            for i in range(attempts):
                try:
                    return fn(*args, **kwargs)
                except on:
                    if i == attempts - 1:
                        raise
                    time.sleep(min(cap, base * 2 ** i) * random.uniform(0.5, 1))
        return call
    return wrap
