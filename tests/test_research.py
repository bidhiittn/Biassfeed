import datetime as dt
import json

from biasfeed import asset_report as AR
from biasfeed import audit, research
from biasfeed.connectors import research as RC
from biasfeed.snapshot import connect
from biasfeed.sources import BY_ID, PRIMARY, REGIME_BOOST, SOURCES, by_category, regime_modes

D = dt.date


def doc(sid, title, text, pub, url=None):
    return research.Document(sid, title, url or f"https://x/{sid}/{abs(hash(title)) % 99999}", pub, text)


def test_registry_has_all_29_sources_with_required_structure():
    assert [s.id for s in SOURCES] == list(range(1, 30))
    assert {c: len(v) for c, v in by_category().items()} == {"A": 10, "B": 7, "C": 9, "D": 3}
    assert len(BY_ID[29].subsources) == 4 and any("Bridgewater" in x for x in BY_ID[29].subsources)
    assert all(s.cadence_days > 0 and s.url.startswith("https://") and not s.verified for s in SOURCES)
    assert all(BY_ID[i] for ids in PRIMARY.values() for i in ids)
    assert all(BY_ID[i] for ids in REGIME_BOOST.values() for i in ids)
    assert all(s.issn for s in SOURCES if s.kind == "crossref") and BY_ID[1].weight("rates") == 1.0 and BY_ID[1].weight("fx") == 0.4


def test_library_is_well_formed():
    lib = research.load_library()
    assert len(lib) >= 20
    for k, m in lib.items():
        assert m["kw"] and m["channels"] and m["falsify"] and set(m["impacts"]) <= {"rates", "fx", "equities", "credit", "commodities", "vol_liq"}, k
        assert all(-1 <= v <= 1 for v in m["impacts"].values())


def test_stage1_tagging():
    t = research.tag_document(doc(1, "Reserves and QT", "We study secular demographic change. Table 1 and Figure 2. $y_t = a + b x_t$ and a dsge model with a phillips curve.", "2026-01-05"))
    assert t["horizon"] == "secular" and t["school"] == "New Keynesian" and (t["n_equations"], t["n_tables"], t["n_figures"]) == (1, 1, 1)
    assert research.tag_document(doc(3, "Repo update", "Recent weeks saw repo spikes.", "2026-01-05"))["horizon"] == "tactical"
    assert research.tag_document(doc(7, "x", "plain text", "2026-01-05"))["horizon"] == BY_ID[7].horizon


def test_stage2_mechanism_extraction_and_direction():
    m = {x.mech_id: x for x in research.extract_mechanisms(doc(1, "TGA rebuild drains reserves", "The treasury general account rebuild after the debt ceiling will drain reserves; quantitative tightening continues.", "2026-02-01"))}
    assert m["tga_rebuild"].direction == 1 and m["tga_rebuild"].confidence > 0.5 and "qt_runoff" in m
    rev = {x.mech_id: x for x in research.extract_mechanisms(doc(3, "x", "A sharp decline in the term premium followed easing of funding pressure.", "2026-02-01"))}
    assert rev["term_premium_up"].direction == -1
    assert research.extract_mechanisms(doc(5, "Cats", "A paper about cats and dogs.", "2026-02-01")) == []


def test_stage3_confirmation_contradiction_novel_and_alerts():
    db = connect()
    r1 = research.ingest_document(db, doc(1, "Term premium rises", "The term premium rose as duration supply increased.", "2026-01-10"))
    assert "term_premium_up" in r1["novel"] and not r1["alerts"]  # first sighting creates a theme node
    research.ingest_document(db, doc(3, "Term premium again", "A higher term premium reflects supply.", "2026-01-20"))
    r3 = research.ingest_document(db, doc(7, "More on term premium", "The term premium increased further.", "2026-02-01"))
    assert r3["confirmations"][0]["sources"] == [1, 3] and not r3["contradictions"]
    r4 = research.ingest_document(db, doc(11, "Term premium collapses", "We document a sharp decline in the term premium.", "2026-02-15"))
    assert r4["contradictions"] and any(a["kind"] == "regime_shift_narrative_fracture" for a in r4["alerts"])
    assert db.execute("SELECT COUNT(*) FROM research_alert WHERE kind='regime_shift_narrative_fracture'").fetchone()[0] == 1
    assert research.ingest_document(db, doc(1, "Term premium rises", "x", "2026-01-10", url=db.execute("SELECT url FROM research_doc LIMIT 1").fetchone()[0])) is None  # idempotent
    u = research.ingest_document(db, doc(28, "Plumbing note", "Repo and reserves and dealer funding and collateral and margin stress.", "2026-02-20"))
    assert u["novel"] and u["novel"][0].startswith("unmapped_plumbing") and any(a["kind"] == "novel_mechanism" for a in u["alerts"])


def seeded(db):
    for sid, title, text, pub in [
        (1, "Reserve scarcity and the TGA", "Treasury general account rebuild and reserve scarcity raise funding risk.", "2026-03-01"),
        (4, "Dealer intermediation capacity", "Dealer balance sheet constraints and the supplementary leverage ratio limit intermediation.", "2026-03-05"),
        (28, "Basis trade leverage", "Hedge fund basis trade leverage is high; margin shocks can force sales.", "2026-03-06"),
        (7, "Dollar funding", "The cross-currency basis widened as offshore dollar funding costs rose.", "2026-03-07"),
        (13, "Productivity", "Productivity growth from ai adoption may lift margins.", "2026-03-08")]:
        research.ingest_document(db, doc(sid, title, text, pub))


def test_stage4_signal_directions_weights_and_modes():
    db = connect()
    seeded(db)
    eq = research.research_signal(db, "equities", D(2026, 3, 10))
    vl = research.research_signal(db, "vol_liq", D(2026, 3, 10))
    assert eq.value < 0 and vl.value < eq.value and vl.n_sources >= 3 and eq.dominant_horizon in ("tactical", "cyclical", "secular")
    assert -1 <= eq.value <= 1 and 0 <= eq.conviction <= 100 and 0 <= eq.agreement <= 1
    boosted = research.research_signal(db, "vol_liq", D(2026, 3, 10), regime_modes(liquidity_stress=True))
    assert boosted.value <= vl.value  # liquidity-crisis sources elevated => more negative
    old = research.research_signal(db, "vol_liq", D(2027, 12, 1))
    assert abs(old.value) < abs(vl.value)  # decay
    assert research.research_signal(db, "vol_liq", D(2026, 1, 1)).contributions == []  # no look-ahead


def test_asset_report_schema_citations_and_no_hallucination():
    db = connect()
    empty = AR.build_asset_report(db, "equities", "US Equities", D(2026, 3, 10))
    assert empty["directional_bias"] == "NEUTRAL / CHOP" and empty["conviction"] == 0 and empty["evidence"] == [] and AR.validate_asset_report(empty, db) == []
    seeded(db)
    rep = AR.build_asset_report(db, "vol_liq", "VIX / liquidity", D(2026, 3, 10))
    assert rep["directional_bias"] in AR.BIAS_LEVELS and rep["evidence"] and rep["causal_chain"] and rep["falsification"]
    assert "->" in rep["causal_chain"][0]["mechanism"] and AR.validate_asset_report(rep, db) == []
    assert rep["dominant_horizon"].split(":")[0] in ("Tactical", "Cyclical", "Secular")
    bad = json.loads(json.dumps(rep))
    bad["evidence"][0]["title"] = "Invented Paper"
    bad["evidence"].append({**bad["evidence"][0], "doc_id": "nope"})
    assert any(f.startswith("unresolved_citation") for f in AR.validate_asset_report(bad, db))
    long = {**rep, "thesis": "A. B. C. D."}
    assert "thesis_too_long" in AR.validate_asset_report(long, db)
    assert AR.bias_label(0.6) == "STRONGLY BULLISH" and AR.bias_label(-0.2) == "BEARISH" and AR.bias_label(0.0) == "NEUTRAL / CHOP"


def test_related_docs_exclude_same_source():
    db = connect()
    seeded(db)
    d = db.execute("SELECT doc_id FROM research_doc WHERE source_id=4").fetchone()[0]
    rel = research.related_docs(db, d)
    assert rel and all(db.execute("SELECT source_id FROM research_doc WHERE doc_id=?", (x,)).fetchone()[0] != 4 for x, _ in rel)


RSS = b"""<?xml version="1.0"?><rss><channel><item><title>Reserves and repo</title><link>https://x/a</link><pubDate>Tue, 03 Mar 2026 10:00:00 GMT</pubDate><description>&lt;p&gt;Reserves fell.&lt;/p&gt;</description></item><item><title>No date</title><link>https://x/b</link></item></channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom item</title><link href="https://x/c"/><updated>2026-03-04T00:00:00Z</updated><summary>Sum</summary></entry></feed>"""
CROSS = json.dumps({"message": {"items": [{"title": ["Optimal rules"], "URL": "https://doi.org/1", "issued": {"date-parts": [[2026, 2]]}, "abstract": "<jats:p>Abs</jats:p>", "author": [{"given": "A", "family": "B"}]}, {"title": ["No url"]}]}}).encode()


def test_connectors_parse_all_formats():
    d = RC.parse_feed(RSS, BY_ID[3])
    assert len(d) == 1 and d[0].published == "2026-03-03" and d[0].text == "Reserves fell." and d[0].source_id == 3
    assert RC.parse_feed(ATOM, BY_ID[13])[0].url == "https://x/c"
    c = RC.parse_crossref(CROSS, BY_ID[18])
    assert len(c) == 1 and c[0].published == "2026-02-01" and c[0].authors == ("A B",)
    h = RC.parse_html_listing('<li>Mar 3, 2026 <a href="/p/1">A long enough title about reserves</a></li><a href="/x">short</a>', BY_ID[28], D(2026, 3, 9))
    assert len(h) == 1 and h[0].published == "2026-03-03" and h[0].url == "https://www.financialresearch.gov/p/1"
    assert RC.parse_source(BY_ID[3], RSS) and RC.parse_source(BY_ID[18], CROSS)


def test_weekly_audit_flags_gaps_and_breakage():
    db = connect()
    now = dt.datetime(2026, 3, 10, tzinfo=dt.timezone.utc)
    a0 = audit.weekly_audit(db, now)
    assert a0["sources"] == 29 and not a0["all_sources_covered"] and len(a0["never_ingested"]) == 29
    for s in SOURCES:
        db.execute("INSERT INTO ingest_log(source,ts,ok,n_rows,error) VALUES(?,?,?,?,?)", (f"research:{s.id}", now.isoformat(), 1, 0, None))
    assert audit.weekly_audit(db, now)["all_sources_covered"]
    for _ in range(3):
        db.execute("INSERT INTO ingest_log(source,ts,ok,n_rows,error) VALUES(?,?,?,?,?)", ("research:7", now.isoformat(), 0, 0, "Timeout"))
    a = audit.weekly_audit(db, now)
    assert a["broken"] == [7] and not a["all_sources_covered"]
    research.ingest_document(db, doc(3, "Old", "term premium", "2025-12-01"))
    assert 3 in audit.weekly_audit(db, now)["missed_drops"]
    seeded(db)
    assert audit.weekly_audit(db, now)["category_counts"]["A"] >= 2
