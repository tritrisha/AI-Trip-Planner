"""Short-lived, account-scoped cache for validated AI schedules."""
import hashlib
import json
import logging
import re
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
from math import isfinite, sqrt
from threading import Lock
from time import monotonic

from .retrieval import model

TTL_SECONDS = 900
MAX_ENTRIES = 128
MIN_SIMILARITY = 0.97
EXACT_ONLY = re.compile(
    r"\d|\b(?:no|not|never|avoid|without|except|only|skip|exclude|instead|must|before|after)\b",
    re.IGNORECASE,
)
logger = logging.getLogger("uvicorn.error")


@dataclass
class CachedSchedule:
    expires_at: float
    vector: object
    schedule: list


class ScheduleCache:
    def __init__(self):
        self.entries = OrderedDict()
        self.lock = Lock()

    def probe(self, account_id, context, description):
        group = (account_id, self.digest(context))
        key = (*group, self.digest(description))
        now = monotonic()
        with self.lock:
            expired = [entry_key for entry_key, entry in self.entries.items() if entry.expires_at <= now]
            for entry_key in expired:
                del self.entries[entry_key]
            if key in self.entries:
                self.entries.move_to_end(key)
                return deepcopy(self.entries[key].schedule), key, None
            candidates = [(entry_key, entry) for entry_key, entry in self.entries.items()
                          if entry_key[:2] == group and entry.vector is not None]

        vector = None
        if not EXACT_ONLY.search(description):
            try:
                embedding = next(model().embed([description]))
                length = sqrt(float(embedding @ embedding))
                if length and isfinite(length):
                    vector = embedding / length
            except Exception as error:
                logger.info("Schedule cache embeddings unavailable (%s)", type(error).__name__)
        if vector is None:
            return None, key, None

        closest = max(candidates, key=lambda candidate: float(candidate[1].vector @ vector), default=None)
        if closest is not None and float(closest[1].vector @ vector) >= MIN_SIMILARITY:
            entry_key, entry = closest
            with self.lock:
                if self.entries.get(entry_key) is entry and entry.expires_at > monotonic():
                    self.entries.move_to_end(entry_key)
                    return deepcopy(entry.schedule), key, vector
        return None, key, vector

    def store(self, key, vector, schedule):
        with self.lock:
            self.entries[key] = CachedSchedule(monotonic() + TTL_SECONDS, vector, deepcopy(schedule))
            self.entries.move_to_end(key)
            while len(self.entries) > MAX_ENTRIES:
                self.entries.popitem(last=False)

    @staticmethod
    def digest(value):
        serialized = json.dumps(value, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(serialized.encode()).digest()


schedule_cache = ScheduleCache()
