"""Read-only optional topics. No server, model, or synchronization code."""
from pathlib import Path
from datetime import date
from uuid import UUID
import json, re
from .semantic import REVIEW, decision, load_review, turns
from .frustration import positive_keys, review_digest
MAX_BYTES = 4_000_000
TYPES = {"订阅", "充值", "直接扣费", "余额消费", "退款"}


def validate(rows):
    if not isinstance(rows, list):
        raise ValueError
    ids = set()
    for r in rows:
        if not isinstance(r, dict) or set(r) != {"date", "agent", "type", "currency", "cents", "id"}:
            raise ValueError
        if any(not isinstance(v, str) for k, v in r.items() if k != "cents"):
            raise ValueError
        d, name, code, uid = r["date"], r["agent"], r["currency"], r["id"]
        if d != "待确认":
            if not re.fullmatch(r"(20[0-9]{2}|2100)-[0-9]{2}(-[0-9]{2})?", d):
                raise ValueError
            date.fromisoformat(d + "-01" if len(d) == 7 else d)
        if not 1 <= len(name) <= 48 or name != name.strip() or name[0] in "=+@-" or not name.isprintable():
            raise ValueError
        if code not in {"CNY", "USD", "HKD", "EUR", "GBP", "JPY", "SGD", "TWD"} or r["type"] not in TYPES:
            raise ValueError
        if type(r["cents"]) is not int or not 0 < r["cents"] < 10**11 or (code == "JPY" and r["cents"] % 100):
            raise ValueError
        if str(UUID(uid)) != uid.lower() or uid.lower() in ids:
            raise ValueError
        ids.add(uid.lower())
    raw = (json.dumps(rows, ensure_ascii=False, indent=2) + "\n").encode()
    if len(raw) > MAX_BYTES:
        raise ValueError
    return raw


def local_wechat(path):
    """Read only the reviewed aggregate outside Git. Never open a WeChat database."""
    if path.resolve() != path:
        raise ValueError("unexpected_link")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 16384:
        raise ValueError("invalid_snapshot")
    obj = json.loads(path.read_bytes())
    if not isinstance(obj, dict) or set(obj) != {"through", "months"}:
        raise ValueError("invalid_snapshot")
    end = date.fromisoformat(obj["through"])
    rows = obj["months"]
    if end.isoformat() != obj["through"] or not isinstance(rows, list) or len(rows) != end.month:
        raise ValueError("invalid_months")
    for i, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or set(row) != {"month", "direct", "group", "agent"}
                or type(row["month"]) is not int or row["month"] != i):
            raise ValueError("invalid_month")
        for source in ("direct", "group", "agent"):
            metrics = row[source]
            if (not isinstance(metrics, dict) or set(metrics) != {"messages", "chars", "han"}
                    or any(type(n) is not int or not 0 <= n < 2**53 for n in metrics.values())
                    or max(metrics["messages"], metrics["han"]) > metrics["chars"]):
                raise ValueError("invalid_counts")
    return json.dumps(obj, separators=(",", ":")).encode()


def read_json(path, limit=MAX_BYTES):
    if path.resolve() != path or not path.is_file() or path.stat().st_size > limit:
        raise ValueError("unsafe or missing file")
    return json.loads(path.read_bytes())


def reviewed_snapshot(path, rows, evidence):
    """Only matches to an existing review digest and surviving exact turns can reveal text."""
    obj = read_json(path, 64_000_000)
    for event in obj["events"]:
        event.pop("keywords", None)
        if event.get("provisional") or event["level"] not in (1, 2, 3):
            raise ValueError("unreviewed")
    if not evidence or evidence.resolve() != evidence or not evidence.is_file():
        return obj
    if obj.get("review_digest") != review_digest(evidence):
        return obj
    review = load_review(evidence)
    keys = positive_keys(review)
    if sorted(i for e in obj["events"] for i in e["positions"]) != list(range(len(keys))):
        raise ValueError("invalid positions")
    phrases = {t.key: decision(t, review[t.key])[-1].strip(" .,!?。;:，、")
               for t in turns(rows) if review.get(t.key)}
    for e in obj["events"]:
        e["keywords"] = [phrases[keys[i]] for i in e["positions"] if keys[i] in phrases]
    return obj


def expenses(path, year):
    """Match dashboard rounding in cents, skipping undated rows and prepaid consumption."""
    rows = read_json(path)
    validate(rows)
    assets = Path(__file__).resolve().parents[2] / "assets"
    rates = read_json(assets / "rates.json")
    labels = {v["name"] for v in read_json(assets / "agents.json").values()} | {"OpenAI", "DeepSeek", "Gemini", "火山引擎"}
    monthly, agents = [None] * 12, {}
    deposit = estimated = 0
    for r in rows:
        if not r["date"].startswith(f"{year}-"):
            continue
        cents = r["cents"]
        if r["currency"] != "CNY":
            end = rates["asOf"][:7]
            ym = r["date"][:7]
            estimated += ym > end
            quote = rates["months"][min(ym, end)][rates["codes"].index(r["currency"])]
            if not quote:
                raise ValueError("missing rate")
            cents = (cents * quote + rates["scale"] // 2) // rates["scale"]
        if r["type"] == "充值":
            deposit += cents
        if r["type"] == "退款":
            cents = -cents
        if r["type"] == "余额消费":
            cents = 0
        label = r["agent"] if r["agent"] in labels else "其他"
        idx = int(r["date"][5:7]) - 1
        monthly[idx] = (monthly[idx] or 0) + cents
        agents[label] = agents.get(label, 0) + cents
    if agents:
        return dict(cash=sum(agents.values()), deposit=deposit, monthly=monthly,
                    agents=agents, estimated=estimated, missing=0)
