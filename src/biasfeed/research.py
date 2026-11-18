"""Research ingestion and synthesis (spec: 4 stages) over the 29-source registry.
Stage 1 parse+tag, Stage 2 mechanism extraction, Stage 3 cross-source synthesis (confirm/contradict/novel), Stage 4 asset translation.
Never invents citations: every reference resolves to a stored document."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
import sqlite3
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .sources import ASSET_CLASSES, BY_ID, RegimeMode

LIB_PATH = Path(__file__).resolve().parents[2] / "config" / "mechanisms.yaml"
SCHEMA = """
CREATE TABLE IF NOT EXISTS research_doc(doc_id TEXT PRIMARY KEY, source_id INT, title TEXT, url TEXT, published TEXT, ingested_ts REAL,
  horizon TEXT, school TEXT, n_equations INT, n_tables INT, n_figures INT, body TEXT);
CREATE TABLE IF NOT EXISTS mechanism(doc_id TEXT, mech_id TEXT, direction INT, confidence REAL, extractor TEXT, PRIMARY KEY(doc_id, mech_id));
CREATE TABLE IF NOT EXISTS theme(theme_id TEXT PRIMARY KEY, first_seen TEXT, doc_id TEXT, kind TEXT);
CREATE TABLE IF NOT EXISTS research_alert(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, kind TEXT, mech_id TEXT, doc_id TEXT, detail_json TEXT);
"""
HALF_LIFE_DAYS = {"tactical": 42, "cyclical": 180, "secular": 1095}
HORIZON_W = {"tactical": 1.0, "cyclical": 0.8, "secular": 0.5}
SCHOOLS = {
    "New Keynesian": r"new keynesian|dsge|phillips curve|nominal rigidit|taylor rule|forward guidance",
    "Monetarist": r"monetarist|money supply|velocity of money|m2\b|quantity theory",
    "Fiscal Theory of the Price Level": r"fiscal theory|ftpl|fiscal dominance|government debt valuation",
    "Intermediary Asset Pricing": r"intermediar|dealer balance|leverage constraint|funding liquidity|margin constraint",
    "Post-Keynesian/Balance Sheet": r"post-keynesian|balance sheet recession|minsky|stock-flow|endogenous money",
}
PLUMBING = r"repo|reserves|dealer|basis|collateral|clearing|haircut|margin|settlement|funding|swap line|standing repo"
DOWN = r"\b(decline|declin|fall|fell|reduc|unwind|unwound|ease|eased|narrow|drawdown|lower|subsid|decreas|reverse|tapering)\w*"


def load_library(path: str | Path = LIB_PATH) -> dict:
    return yaml.safe_load(Path(path).read_text())["mechanisms"]


def doc_id(source_id: int, url: str) -> str:
    return hashlib.sha256(f"{source_id}|{url}".encode()).hexdigest()[:14]


@dataclass
class Document:
    source_id: int
    title: str
    url: str
    published: str  # YYYY-MM-DD
    text: str
    authors: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return doc_id(self.source_id, self.url)


@dataclass(frozen=True)
class Mechanism:
    mech_id: str
    direction: int  # +1 shock up/tightening, -1 shock reversing
    confidence: float
    extractor: str = "rules"


def ensure_schema(db: sqlite3.Connection) -> None:
    db.executescript(SCHEMA)


def pdf_text(path: str | Path) -> str:
    """Text from a PDF via poppler (pdftotext). Returns '' when unavailable; callers log it as a parse failure."""
    try:
        return subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, timeout=120, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


# ---------- stage 1 ----------
def tag_document(doc: Document) -> dict:
    src, t = BY_ID[doc.source_id], f"{doc.title} {doc.text}".lower()
    horizon = src.horizon
    if re.search(r"secular|demograph|long-run|long run|decades|trend growth|structural", t):
        horizon = "secular"
    elif re.search(r"business cycle|cyclical|next (?:year|18 months)", t):
        horizon = "cyclical"
    elif re.search(r"this week|high-frequency|recent weeks|last month|near-term", t):
        horizon = "tactical"
    scores = {k: len(re.findall(p, t)) for k, p in SCHOOLS.items()}
    school = max(scores, key=scores.get) if max(scores.values()) > 0 else src.school
    return {"horizon": horizon, "school": school,
            "n_equations": len(re.findall(r"\$[^$\n]{3,}\$|\\begin\{equation\}|\\\[", doc.text)),
            "n_tables": len(re.findall(r"\btable \d+", t)), "n_figures": len(re.findall(r"\b(?:figure|fig\.|chart) \d+", t))}


# ---------- stage 2 ----------
def extract_mechanisms(doc: Document, lib: dict | None = None) -> list[Mechanism]:
    lib = lib or load_library()
    text = f"{doc.title}. {doc.text}"
    out = []
    for mid, m in lib.items():
        hits = [mt for kw in m["kw"] for mt in re.finditer(kw, text, flags=re.I)]
        if not hits:
            continue
        down = up = 0
        for h in hits:
            ctx = text[max(0, h.start() - 60): h.end() + 60]
            down += bool(re.search(DOWN, ctx, flags=re.I))
            up += not re.search(DOWN, ctx, flags=re.I)
        direction = -1 if down > up else 1
        title_hit = any(re.search(kw, doc.title, flags=re.I) for kw in m["kw"])
        conf = min(1.0, 0.35 + 0.15 * min(len(hits), 4) + (0.2 if title_hit else 0.0))
        out.append(Mechanism(mid, direction, round(conf, 3)))
    return sorted(out, key=lambda x: -x.confidence)


def store_document(db: sqlite3.Connection, doc: Document, tags: dict, mechs: list[Mechanism], ingested: dt.datetime | None = None) -> bool:
    ensure_schema(db)
    ts = (ingested or dt.datetime.now(dt.timezone.utc)).timestamp()
    with db:
        cur = db.execute("INSERT OR IGNORE INTO research_doc VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                         (doc.id, doc.source_id, doc.title, doc.url, doc.published, ts, tags["horizon"], tags["school"],
                          tags["n_equations"], tags["n_tables"], tags["n_figures"], doc.text[:20000]))
        if cur.rowcount == 0:
            return False
        db.executemany("INSERT OR IGNORE INTO mechanism VALUES(?,?,?,?,?)", [(doc.id, m.mech_id, m.direction, m.confidence, m.extractor) for m in mechs])
    return True


# ---------- stage 3 ----------
def synthesize(db: sqlite3.Connection, doc: Document, mechs: list[Mechanism], lookback_days: int = 540, now: dt.datetime | None = None) -> dict:
    """Confirmation / contradiction / novelty versus the OTHER sources' prior mechanisms; writes alerts and themes."""
    ensure_schema(db)
    pub = dt.date.fromisoformat(doc.published)
    since = (pub - dt.timedelta(days=lookback_days)).isoformat()
    res = {"confirmations": [], "contradictions": [], "novel": [], "alerts": []}
    ts = (now or dt.datetime.now(dt.timezone.utc)).isoformat()
    for m in mechs:
        rows = db.execute("SELECT d.source_id, m.direction, d.doc_id FROM mechanism m JOIN research_doc d USING(doc_id) "
                          "WHERE m.mech_id=? AND d.source_id!=? AND d.published<=? AND d.published>=?", (m.mech_id, doc.source_id, doc.published, since)).fetchall()
        conf = {r[0] for r in rows if r[1] == m.direction}
        contra = {r[0] for r in rows if r[1] != m.direction}
        if conf:
            res["confirmations"].append({"mech": m.mech_id, "sources": sorted(conf)})
        if contra:
            res["contradictions"].append({"mech": m.mech_id, "sources": sorted(contra)})
            if len(conf) >= 2 or len(contra) >= 2:  # a prevailing thesis (>=2 sources) is being contradicted
                detail = {"new_source": doc.source_id, "contradicted_sources": sorted(contra), "prior_confirming_sources": sorted(conf)}
                res["alerts"].append({"kind": "regime_shift_narrative_fracture", "mech": m.mech_id, **detail})
                with db:
                    db.execute("INSERT INTO research_alert(ts,kind,mech_id,doc_id,detail_json) VALUES(?,?,?,?,?)",
                               (ts, "regime_shift_narrative_fracture", m.mech_id, doc.id, json.dumps(detail)))
        if not rows and not db.execute("SELECT 1 FROM theme WHERE theme_id=?", (m.mech_id,)).fetchone():
            res["novel"].append(m.mech_id)
            with db:
                db.execute("INSERT OR IGNORE INTO theme VALUES(?,?,?,?)", (m.mech_id, doc.published, doc.id, "first_sighting"))
    if not mechs:
        terms = Counter(re.findall(PLUMBING, f"{doc.title} {doc.text}".lower()))
        if sum(terms.values()) >= 3:
            tid = "unmapped_plumbing:" + "+".join(t for t, _ in terms.most_common(3))
            res["novel"].append(tid)
            with db:
                db.execute("INSERT OR IGNORE INTO theme VALUES(?,?,?,?)", (tid, doc.published, doc.id, "unmapped_plumbing"))
                db.execute("INSERT INTO research_alert(ts,kind,mech_id,doc_id,detail_json) VALUES(?,?,?,?,?)", (ts, "novel_mechanism", tid, doc.id, "{}"))
            res["alerts"].append({"kind": "novel_mechanism", "mech": tid})
    return res


def ingest_document(db: sqlite3.Connection, doc: Document, lib: dict | None = None, now: dt.datetime | None = None) -> dict | None:
    """Full pipeline for one document. Idempotent: a document already stored returns None."""
    tags = tag_document(doc)
    mechs = extract_mechanisms(doc, lib)
    if not store_document(db, doc, tags, mechs, now):
        return None
    return {"doc_id": doc.id, "tags": tags, "mechanisms": [m.mech_id for m in mechs], **synthesize(db, doc, mechs, now=now)}


def related_docs(db: sqlite3.Connection, doc_id_: str, k: int = 5) -> list[tuple[str, float]]:
    """TF-IDF cosine over stored titles+bodies (other sources only) for the evidence matrix."""
    rows = db.execute("SELECT doc_id, source_id, title || ' ' || body FROM research_doc").fetchall()
    tok = lambda s: re.findall(r"[a-z][a-z-]{2,}", s.lower())  # noqa: E731
    docs = {r[0]: Counter(tok(r[2])) for r in rows}
    src = {r[0]: r[1] for r in rows}
    if doc_id_ not in docs:
        return []
    df = Counter(t for c in docs.values() for t in c)
    n = len(docs)
    vec = lambda c: {t: (1 + math.log(f)) * math.log((1 + n) / (1 + df[t])) for t, f in c.items()}  # noqa: E731
    v0 = vec(docs[doc_id_])
    n0 = math.sqrt(sum(x * x for x in v0.values())) or 1.0
    out = []
    for d, c in docs.items():
        if d == doc_id_ or src[d] == src[doc_id_]:
            continue
        v = vec(c)
        dot = sum(x * v.get(t, 0.0) for t, x in v0.items())
        out.append((d, dot / (n0 * (math.sqrt(sum(x * x for x in v.values())) or 1.0))))
    return sorted(out, key=lambda t: -t[1])[:k]


# ---------- stage 4 ----------
@dataclass
class Signal:
    asset_class: str
    value: float  # [-1, 1] price-bias
    conviction: float  # 0..100
    agreement: float
    dominant_horizon: str
    n_sources: int
    n_categories: int
    contributions: list[dict] = field(default_factory=list)


def research_signal(db: sqlite3.Connection, asset_class: str, asof: dt.date, modes: RegimeMode | None = None,
                    lookback_days: int = 730, lib: dict | None = None) -> Signal:
    assert asset_class in ASSET_CLASSES
    lib, modes = lib or load_library(), modes or RegimeMode()
    ensure_schema(db)
    rows = db.execute("SELECT d.doc_id, d.source_id, d.published, d.horizon, m.mech_id, m.direction, m.confidence FROM mechanism m "
                      "JOIN research_doc d USING(doc_id) WHERE d.published<=? AND d.published>=?",
                      (asof.isoformat(), (asof - dt.timedelta(days=lookback_days)).isoformat())).fetchall()
    latest: dict[tuple[int, str], tuple] = {}
    for r in rows:  # one voice per (source, mechanism): the most recent document
        k = (r[1], r[4])
        if k not in latest or r[2] > latest[k][2]:
            latest[k] = r
    contribs = []
    for (sid, mid), r in latest.items():
        imp = lib[mid]["impacts"].get(asset_class, 0.0)
        age = (asof - dt.date.fromisoformat(r[2])).days
        w = (BY_ID[sid].weight(asset_class) * modes.multiplier(sid) * HORIZON_W[r[3]] * 0.5 ** (age / HALF_LIFE_DAYS[r[3]]) * r[6])
        c = imp * r[5] * w
        if c != 0.0:
            contribs.append({"doc_id": r[0], "source_id": sid, "mech_id": mid, "contribution": c, "horizon": r[3], "weight": w, "direction": r[5]})
    total = sum(c["contribution"] for c in contribs)
    s = math.tanh(total / (1.0 + 0.15 * len(contribs)))  # breadth-normalized: 'strong' needs near-unanimous evidence
    mass = sum(abs(c["contribution"]) for c in contribs)
    sign = 1 if s > 0 else -1 if s < 0 else 0
    agree = sum(abs(c["contribution"]) for c in contribs if c["contribution"] * sign > 0) / mass if mass and sign else 0.0
    srcs = {c["source_id"] for c in contribs if c["contribution"] * sign > 0}
    cats = {BY_ID[i].category for i in srcs}
    hz = defaultdict(float)
    for c in contribs:
        hz[c["horizon"]] += abs(c["contribution"])
    dom = max(hz, key=hz.get) if hz else "cyclical"
    conv = 100 * max(0.0, min(1.0, abs(s) * agree * (0.4 + 0.6 * min(1.0, len(srcs) / 6)) * (0.6 + 0.4 * len(cats) / 4)))
    return Signal(asset_class, s, round(conv, 1), agree, dom, len(srcs), len(cats), sorted(contribs, key=lambda c: -abs(c["contribution"])))
