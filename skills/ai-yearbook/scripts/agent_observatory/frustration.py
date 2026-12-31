from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from itertools import groupby

from .semantic import REVIEW, decision, load_review, turns
from .usage import BEIJING, personal_prompts

def _without_replays(prompts):
    """Only suppress matches within a burst corroborated by another older session."""
    prior = defaultdict(set)
    for (dt, source), items in groupby(prompts, key=lambda p: p[:2]):
        batches = defaultdict(list)
        for item in items:
            row = item[2]
            batches[row.get("machine_id"), row.get("conversation_id")].append(item)
        for session, batch in batches.items():
            distinct = {p[3] for p in batch}
            repeated = set()
            if session[1] and len(distinct) >= 5:
                overlap = Counter(other for text in distinct for other in prior.get((source, text), ())
                                  if other != session)
                originals = {other for other, n in overlap.items() if n >= 5 and 2 * n >= len(distinct)}
                repeated = {text for text in distinct
                            if not originals.isdisjoint(prior.get((source, text), ()))}
            for item in batch:
                if item[3] not in repeated:
                    yield item
        # Other machines writing at this exact second cannot be the original session.
        for session, batch in batches.items():
            if session[1]:
                for item in batch:
                    prior[source, item[3]].add(session)


def distinct_prompts(rows):
    """Share the exact same population and denominator with offline analysis."""
    seen = set()
    prompts = sorted(personal_prompts(rows, Counter()), key=lambda x: (x[0], x[1], x[3]))
    for dt, source, row, text in _without_replays(prompts):
        # Long prompts copied to another session can carry the replay time.
        key = (source, dt.date() if len(text) >= 80 else dt, text)
        if key in seen:
            continue
        seen.add(key)
        yield dt, source, row, text


def positive_keys(review):
    return sorted(key for key, value in review.items() if value is not None)


def review_digest(path):
    # A checkout may use CRLF. The lookup must work across machines.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
