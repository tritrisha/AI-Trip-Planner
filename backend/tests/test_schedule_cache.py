from types import SimpleNamespace

import numpy as np

from backend.app import schedule_cache


def test_schedule_cache_matches_paraphrases_and_respects_constraints(monkeypatch):
    cache = schedule_cache.ScheduleCache()
    now = 100
    monkeypatch.setattr(schedule_cache, "monotonic", lambda: now)
    monkeypatch.setattr(schedule_cache, "model", lambda: SimpleNamespace(
        embed=lambda prompts: iter([np.array([2.0, 0.0])]),
    ))
    context = {"destination": "Kathmandu", "days": 3}
    description = "Visit temples and museums."
    paraphrase = "Spend time exploring museums and temples."
    schedule = [{"morning": "Visit a temple"}]

    hit, key, vector = cache.probe("account-a", context, description)
    assert hit is None
    cache.store(key, vector, schedule)

    cached, *_ = cache.probe("account-a", context, paraphrase)
    assert cached == schedule
    cached[0]["morning"] = "Edited activity"
    assert cache.probe("account-a", context, description)[0] == schedule

    assert cache.probe("account-b", context, paraphrase)[0] is None
    assert cache.probe("account-a", {**context, "days": 4}, paraphrase)[0] is None
    assert cache.probe("account-a", context, "Visit temples but avoid museums.")[0] is None
    assert cache.probe("account-a", context, "Visit 2 temples.")[0] is None

    now += schedule_cache.TTL_SECONDS
    assert cache.probe("account-a", context, paraphrase)[0] is None


def test_exact_hits_still_work_when_embeddings_fail(monkeypatch):
    cache = schedule_cache.ScheduleCache()

    def unavailable():
        raise RuntimeError("Model unavailable")

    monkeypatch.setattr(schedule_cache, "model", unavailable)
    description = "Explore the city."
    schedule = [{"morning": "Explore the city center"}]
    hit, key, vector = cache.probe("account-a", {}, description)
    assert hit is None
    assert vector is None
    cache.store(key, vector, schedule)
    assert cache.probe("account-a", {}, description)[0] == schedule
    assert cache.probe("account-a", {}, "See the city.")[0] is None
