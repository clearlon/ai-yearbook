"""Read only aggregate features for the report. Never serialize input rows."""
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
import json
import re

from agent_observatory import stats
from agent_observatory.sources import AGENT_SOURCES
from agent_observatory.usage import DAY_START, personal_prompts

ROOT = Path(__file__).resolve().parents[1]
ALIASES = {"kimi-code": "kimi", "claude-opus": "claude-code"}


def aggregate(rows, year, through, counts):
    first = date(year, 1, 1)
    days = [0] * ((through - first).days + 1)
    months = [Counter() for _ in range(12)]
    hours = [0] * 24
    lengths = [0] * 5
    moves, sources, endings = Counter(), Counter(), {}
    for dt, source, _, text in personal_prompts(rows, Counter()):
        if source not in AGENT_SOURCES:
            source = "unknown"
        agent = ALIASES.get(source, source)
        # As on the dashboard, the early hours of Jan 1 belong to the previous night.
        day = (dt - timedelta(hours=DAY_START)).date()
        if first <= day <= through and (day not in endings or (dt, agent) > endings[day]):
            endings[day] = dt, agent
        if not first <= dt.date() <= through:
            continue
        counts[source] += 1
        days[(dt.date() - first).days] += 1
        months[dt.month - 1][agent] += 1
        sources[agent] += 1
        hours[dt.hour] += 1
        lengths[sum(len(text) > n for n in (10, 40, 100, 300))] += 1
        move = next((k for k, _, regex in stats._MOVE_RULES if regex.search(text)), stats._MOVE_OTHER[0])
        moves[move] += 1
    if not sources:
        raise ValueError("所选年份没有可用的本人发言，请检查来源、时区和年份。")

    latest = [None] * 12
    night_agents = Counter()
    midnight = 0
    for day, (dt, agent) in endings.items():
        i = day.month - 1
        night_agents[agent] += 1
        midnight += dt.hour < DAY_START
        point = ((dt.hour - DAY_START) % 24 * 3600 + dt.minute * 60 + dt.second, dt, agent)
        if latest[i] is None or point > latest[i]:
            latest[i] = point
    last = max(filter(None, latest), default=None)
    return dict(year=year, through=through.isoformat(), days=days, months=months, hours=hours,
                lengths=lengths, moves=moves, sources=sources, midnight=midnight,
                nightAgents=night_agents, nightTimes=[p[0] if p else None for p in latest],
                latest=None if not last else dict(clock=last[1].strftime("%H:%M"),
                                                 day=last[1].date().isoformat(), agent=last[2]))


def comparison(snapshot, year):
    if not snapshot:
        return None
    obj = json.loads(snapshot)
    if date.fromisoformat(obj["through"]).year != year:
        return None
    rows = obj["months"]
    return dict(through=obj["through"], wx=[r["direct"]["messages"] + r["group"]["messages"]
                                          for r in rows], ai=[r["agent"]["messages"] for r in rows])


def reviewed(snapshot, year, quote=False):
    """Use only the published event totals and, if requested, verified short phrases."""
    n = sum(sum(counts.values()) for key, counts in snapshot["months"].items()
            if key.startswith(f"{year}-"))
    if not n:
        return None
    levels, phrases = Counter(), Counter()
    monthly = [0] * 12
    for event in snapshot["events"]:
        if not event["at"].startswith(f"{year}-"):
            continue
        levels[event["level"]] += 1
        monthly[int(event["at"][5:7]) - 1] += 1
        if quote:
            phrases.update(sorted({w for w in event.get("keywords", [])
                                   if re.fullmatch(r"[一-龥！？，。]{2,7}", w)}))
    top = max(phrases.values(), default=0)
    winners = [w for w in phrases if phrases[w] == top]
    return dict(n=n, byMonth=monthly, levels=[levels[i] for i in (1, 2, 3)],
                phrase=winners[0] if top >= 2 else "", tied=len(winners) > 1)
