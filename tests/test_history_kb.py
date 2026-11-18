import pytest

from biasfeed import history as H
from biasfeed import kb


def test_episodes_file_integrity():
    lib = H.load()
    assert set(lib["stages"]) == {"displacement", "boom", "euphoria", "distress", "panic"}
    ids = [e["id"] for e in lib["episodes"]]
    assert len(ids) == len(set(ids)) >= 10 and {"ltcm_1998", "gfc_2008", "south_sea_1720", "tulip_1636", "us_1929"} <= set(ids)
    for e in lib["episodes"]:
        assert set(e["features"]) == set(H.FEATURES) and all(0 <= v <= 3 for v in e["features"].values()), e["id"]
        assert set(e["books"]) <= set(H.BOOKS) and e["lesson"] and e["years"]
    ltcm = next(e for e in lib["episodes"] if e["id"] == "ltcm_1998")
    assert ltcm["features"]["leverage"] == 3.0 and any("3.65 billion" in c for c in ltcm["checked"]) and any("September 23, 1998" in c for c in ltcm["checked"])
    gfc = next(e for e in lib["episodes"] if e["id"] == "gfc_2008")
    assert any("September 15, 2008" in c for c in gfc["checked"]) and any("$85 billion" in c for c in gfc["checked"])


def test_fragility_index_bounds_missing_and_monotonic():
    calm = {f: 0.0 for f in H.FEATURES}
    hot = {f: 3.0 for f in H.FEATURES}
    assert H.fragility_index(calm)["index"] == 0.0 and H.fragility_index(hot)["index"] == pytest.approx(1.0)
    mid = H.fragility_index({**calm, "leverage": 3.0})
    assert 0 < mid["index"] < H.fragility_index({**calm, "leverage": 3.0, "credit_growth": 3.0})["index"]
    part = H.fragility_index({"leverage": 3.0})
    assert part["index"] == pytest.approx(1.0) and "valuation" in part["missing"] and part["coverage"] == pytest.approx(0.20)
    assert H.fragility_index({"leverage": 99})["index"] == pytest.approx(1.0)  # clipped


def test_stage_classification():
    assert H.classify_stage(0.2, 0.0) == "none" and H.classify_stage(0.2, 0.0, displacement=True) == "displacement"
    assert H.classify_stage(0.45, 1.0) == "boom" and H.classify_stage(0.7, 2.5) == "euphoria"
    assert H.classify_stage(0.7, 2.5, drawdown_pct=8) == "distress" and H.classify_stage(0.7, 2.5, funding_stress="watch") == "distress"
    assert H.classify_stage(0.3, 0.0, drawdown_pct=20) == "panic" and H.classify_stage(0.1, 0.0, funding_stress="stress") == "panic"


def test_analogs_pick_the_right_episode():
    lib = H.load()
    ltcm = next(e for e in lib["episodes"] if e["id"] == "ltcm_1998")["features"]
    tulip = next(e for e in lib["episodes"] if e["id"] == "tulip_1636")["features"]
    assert H.analog_episodes(ltcm, 1, lib)[0]["id"] == "ltcm_1998" and H.analog_episodes(tulip, 1, lib)[0]["id"] == "tulip_1636"
    a = H.analog_episodes(ltcm, 3, lib)
    assert [x["distance"] for x in a] == sorted(x["distance"] for x in a) and 0 < a[0]["similarity"] <= 1 and a[0]["verified_facts"]
    assert H.analog_episodes({"leverage": 3.0, "valuation": 1.0}, 3, lib) == []  # too few shared features to compare


def test_history_context_only_when_fragile():
    calm = {f: 0.2 for f in H.FEATURES}
    assert H.history_context(calm, "none") is None
    ctx = H.history_context({f: 2.6 for f in H.FEATURES}, "euphoria")
    assert ctx and "poor timing" in ctx["text"] and ctx["refs"] and ctx["stage"] == "euphoria" and ctx["fragility"] > 0.8


PAGES = ["CHAPTER 1\nLeverage and liquidity were the story. " + "alpha " * 650 + "\f" + "Chapter 2\nThe lender of last resort stabilizes panic. " + "beta " * 650]


def test_kb_chunking_retrieval_and_citations():
    db = kb.connect(":memory:")
    n = kb.ingest_text(db, "LOW", "\f".join(PAGES))
    assert n >= 2
    r = kb.retrieve(db, "lender of last resort panic")
    assert r and r[0]["book"] == "LOW" and r[0]["chapter"] == "2" and r[0]["ref"].startswith("[LOW ch.2")
    assert kb.retrieve(db, "") == [] and kb.retrieve(db, "xyzzy plugh") == []
    assert kb.retrieve(db, "leverage liquidity", book="KIN") == []
    assert kb.ingest_text(db, "LOW", "\f".join(PAGES)) == n  # re-ingest replaces, no duplicates
    with pytest.raises(ValueError):
        kb.ingest_text(db, "ZZZ", "x")


def test_chunk_overlap_and_chapter_tracking():
    ch = kb.chunk_pages(["Chapter 1\n" + " ".join(f"w{i}" for i in range(1300))], size=600, overlap=80)
    assert [len(c[0].split()) for c in ch][:2] == [600, 600] and ch[0][1] == "1"
    assert set(ch[0][0].split()[-80:]) & set(ch[1][0].split()[:80])  # overlap carried


def test_paraphrase_guard_flags_copying_only():
    src = "The lender of last resort must act decisively to stop the panic from spreading across the financial system today."
    copied = "In our view the lender of last resort must act decisively to stop the panic from spreading far."
    assert kb.verbatim_overlap(copied, [src]) != []
    assert kb.verbatim_overlap("Central banks should step in quickly so that a run does not become systemic.", [src]) == []
    assert kb.verbatim_overlap(src, [src], n=50) == []  # shorter than n words: no n-grams
