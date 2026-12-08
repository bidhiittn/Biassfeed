"""End-to-end pipeline: features -> engine -> evidence packet -> narrative -> validators -> publish -> grade -> calibrate.
Runs on any world exposing the SynthWorld interface (point-in-time access only)."""
from __future__ import annotations

import datetime as dt
import uuid

from . import contracts, grading, history, validators
from . import windows as W
from .analog import Analogs
from .calibration import Isotonic
from .cmecal import NY
from .engine import FeatureVector, run_engine
from .eventledger import EventLedger
from .ledger import Ledger
from .narrative import PILLAR_TAG, TemplateNarrative, _cap, _clause
from .priced import already_priced, driver_breakdown
from .scorecard import Scorecard
from .store import ReportStore
from .synth import INSTR, LEVELS

DISCLAIMER = ("Educational macro analysis; not investment advice. Futures involve substantial risk of loss; "
              "past performance is not indicative of future results.")


def _at(d: dt.date, h: int, m: int = 0) -> dt.datetime:
    return dt.datetime.combine(d, dt.time(h, m), tzinfo=NY)


class Pipeline:
    def __init__(self, world, store: ReportStore | None = None, ledger: Ledger | None = None, narrator=None,
                 cfg: dict | None = None, model_id: str = "champion", shadow: bool = False, fallback=None, analyst=None, kb=None):
        self.w, self.cal = world, world.cal
        self.cfg = cfg or world.cfg
        self.store = store or ReportStore()
        self.led = ledger or Ledger()
        self.narr = narrator or TemplateNarrative()
        self.fallback = fallback or TemplateNarrative()
        self.model_id, self.shadow = model_id, int(shadow)
        self.kb = kb  # optional sqlite connection from kb.connect(): retrieval of doctrine chunks (paraphrase-only)
        self.analyst = analyst  # optional AnalysisService: adversarial counter-case + post-mortems
        self.analogs = Analogs(world)
        self.events = EventLedger()  # catalysts known to the world (T1)
        self.scorecard = Scorecard()  # one thesis per published report (T10)
        self._thesis: dict[str, int] = {}
        self._cal: dict = {}
        self.held: list[dict] = []
        self._s: dict = {}
        self.stats = {"published": 0, "degraded_narratives": 0, "held": 0, "noop": 0}

    # ---------- feature vector + flags ----------
    def _flags(self, horizon: str, d: dt.date, version: int, w: W.Window):
        evs = self.w.events_on(d)
        hi = [e for e in evs if e.importance == "high"]
        fomc = any(e.name == "FOMC" for e in hi)
        data0830 = any(e.name != "FOMC" for e in hi)
        if horizon == "overnight":
            return data0830, False, data0830
        if horizon == "rth":
            return fomc, fomc, False
        if horizon == "daily":
            return (fomc if version >= 2 else bool(hi)), fomc, False
        wk = sum(len([e for e in self.w.events_on(x) if e.importance == "high"]) for x in self.w.days
                 if w.start.date() <= x <= w.end.date())
        return wk >= 2, False, False

    def build_fv(self, inst: str, horizon: str, d: dt.date, w: W.Window, cutoff: dt.datetime, version: int):
        with_shocks = horizon == "rth" or (horizon == "daily" and version >= 2)
        ref = d if horizon != "weekly" else w.start.date() + dt.timedelta(days=1)
        ref = ref if ref in self.w.state else self.cal.next_open(ref)
        drivers, zmap = self.w.drivers_for(horizon, ref, cutoff, with_shocks=with_shocks, rng_key=version)
        dens, conflict, d0830 = self._flags(horizon, d, version, w)
        st = self.w.state[ref]
        fi = history.fragility_index(st.frag)["index"] if getattr(st, "frag", None) else 0.0
        fv = FeatureVector(inst, horizon, cutoff, drivers, st.regime, 0.5 if st.outage else 1.0, dens, conflict, d0830, fi)
        return fv, zmap, ref

    # ---------- T11 report fields ----------
    def _catalysts(self, cutoff: dt.datetime) -> list[dict]:
        """Next 1-3 known events strictly after the evidence cutoff (empty if the world knows none)."""
        imp = {"low": 1, "medium": 2, "high": 3}
        last = self.w.days[-1] if self.w.days else cutoff.date()
        d = cutoff.date()
        while d <= min(last, cutoff.date() + dt.timedelta(days=14)):
            for e in self.w.events_on(d):
                try:
                    self.events.add_event(e.id, e.name, "fed" if e.name == "FOMC" else "data", e.release_ts,
                                          imp.get(e.importance, 1), e.consensus, e.prior)
                except Exception:  # already registered
                    pass
            d += dt.timedelta(days=1)
        return [{"name": c["name"], "ts": c["ts"], "importance": c["importance"]}
                for c in self.events.next_catalysts(cutoff, 3)]

    def _secondary_views(self, inst: str, horizon: str, cutoff: dt.datetime) -> list[dict]:
        out = []
        for h in ("overnight", "rth", "daily", "weekly"):
            if h == horizon:
                continue
            r = self.led.latest_other(inst, h, cutoff.timestamp(), self.model_id)
            if r:
                out.append({"horizon": h, "bias": r["direction"], "conviction": r["label"], "trade_date": r["trade_date"],
                            "label": f"latest {h} call (separate window)"})
        return out

    # ---------- calibration ----------
    def _calibrator(self, horizon: str, cutoff: dt.datetime):
        key = (horizon, cutoff.year, cutoff.month)
        if key not in self._cal:
            first = dt.datetime(cutoff.year, cutoff.month, 1, tzinfo=NY).timestamp()
            rows = [r for r in self.led.graded(first, horizon, self.model_id, self.shadow)
                    if r["grade"] in ("hit", "miss") and r["direction"] != "neutral"]
            self._cal[key] = (Isotonic().fit([r["score"] for r in rows], [int(r["grade"] == "hit") for r in rows]), len(rows)) if len(rows) >= 100 else (None, len(rows))
        return self._cal[key]

    # ---------- packet / report ----------
    def _packet(self, inst, w, version, cutoff, res, fv, zmap, ref, prev):
        items, nums = [], []
        for dr in fv.drivers:
            nm, base, scale, unit = LEVELS[dr.name]
            num = round(abs(dr.z), 1) if unit == "sigma" else round(base + scale * dr.z, 2)
            c = res.contributions.get(dr.name, 0.0)
            items.append({"id": f"ev_{dr.name}", "evidence_id": f"ev_{dr.name}", "driver": dr.name, "pillar": self.cfg["drivers"][dr.name],
                          "z": dr.z, "contribution": c, "polarity": "support" if c * res.composite > 0 else "counter" if c else "neutral",
                          "weight": abs(c), "source": "synthetic", "source_ts": dr.observed_at.isoformat(), "numbers": [num],
                          "level_name": nm, "unit": unit, "text_claim": f"{nm} {num} {unit}"})
            nums.append(num)
        an = self.analogs.forward_stats(inst, ref)
        st = self.w.state[ref]
        disc = [h for h in st.headlines if h[1] == "false_alarm"]
        hist_ctx = None
        if getattr(st, "frag", None):
            fi = history.fragility_index(st.frag)
            stage = history.classify_stage(fi["index"], st.frag.get("speculative_finance", 0.0), 0.0, "stress" if st.outage else "normal")
            hist_ctx = history.history_context(st.frag, stage)
        doctrine = []
        if self.kb is not None:
            from . import kb as KB
            top = [LEVELS[i["driver"]][0] for i in sorted(items, key=lambda x: -abs(x["contribution"]))[:2]]
            q = " ".join(top) + " " + fv.regime.quadrant.replace("_", " ")
            rows = KB.retrieve(self.kb, q, 5) or KB.retrieve(self.kb, "monetary policy financial conditions credit liquidity", 5)
            doctrine = [{"ref": c["ref"], "text": c["text"]} for c in rows]
        return {"history": hist_ctx, "doctrine": doctrine, "instrument": inst, "horizon": w.horizon, "bias": res.direction, "conviction_label": res.conviction_label,
                "composite": res.composite, "caps": res.caps_applied, "regime": fv.regime.quadrant,
                "event_density_high": fv.event_density_high, "driver_items": items, "evidence_items": items, "numbers": nums,
                "discounted": bool(disc), "analogs": an, "prior": prev, "data_health": "degraded" if fv.data_quality <= 0.6 else "ok"}

    def _report(self, inst, w, version, cutoff, prepared, res, fv, packet, narr, p_correct, bucket_n, degraded, fails, ref):
        key = ReportStore.key(inst, w.horizon, w.start.isoformat(), version)
        evs = [e for dd in self.w.days if w.start.date() <= dd <= w.end.date() for e in self.w.events_on(dd)
               if w.start <= e.release_ts <= w.end]
        prev = packet["prior"]
        change = []
        if prev:
            import json
            old = json.loads(prev["pillars_json"])
            for p, v in sorted(res.pillar_contributions.items()):
                dlt = v - old.get(p, 0.0)
                if abs(dlt) >= 0.02:
                    change.append(f"{PILLAR_TAG[p]} pillar {'firmer' if dlt > 0 else 'weaker'} for {inst} since the prior report")
        return {
            "schema": "report.v1", "report_id": str(uuid.uuid5(uuid.NAMESPACE_URL, key)), "version": version, "status": "published",
            "instrument": inst, "contract": contracts.symbol(inst, w.trade_date), "horizon": w.horizon, "subwindow": None,
            "trade_date": w.trade_date.isoformat(),
            "window": {"start": w.start.isoformat(), "end": w.end.isoformat(), "tz": "America/New_York"},
            "prepared_at": prepared.isoformat(), "evidence_cutoff": cutoff.isoformat(), "bias": res.direction,
            "conviction": {"label": res.conviction_label, "score": round(res.conviction_score, 1), "p_correct": p_correct,
                           "bucket_n": bucket_n, "calibration_status": "calibrated" if p_correct is not None else "calibrating"},
            "main_idea": narr["main_idea"], "key_reasons": narr["key_reasons"], "support": narr["support"], "counter": narr["counter"],
            "counter_text": [_cap(_clause(i)) for i in packet["driver_items"] if i["evidence_id"] in narr["counter"]],
            "invalidation": [f"{i['driver'].replace('_', ' ')} moves {i['delta_z_to_neutral']:+.1f} sigma" for i in res.invalidations],
            "events": [{"ts": e.release_ts.isoformat(), "name": e.name, "importance": e.importance, "consensus": e.consensus,
                        "prior": round(e.prior, 3)} for e in evs],
            "why_this_window": narr["why_this_window"], "change_since_prior": change,
            "considered_and_discounted": ["geopolitical headline classed as false alarm"] if packet["discounted"] else [],
            "model": {"engine": res.engine_version, "narrative": getattr(self.narr, "version", "n/a"), "data_health": packet["data_health"]},
            "history_context": packet.get("history"), "doctrine_refs": [d["ref"] for d in packet.get("doctrine", [])],
            "caps_applied": res.caps_applied, "inputs_hash": res.inputs_hash, "narrative_degraded": degraded,
            "primary_horizon": w.horizon, "secondary_views": self._secondary_views(inst, w.horizon, cutoff),
            "catalysts": self._catalysts(cutoff), "what_would_change_my_mind": [f"{i['driver'].replace('_', ' ')} moves {i['delta_z_to_neutral']:+.1f} sigma" for i in res.invalidations],
            "already_priced": already_priced(True, bool(evs)), "driver_breakdown": driver_breakdown(res.contributions),
            "validators": [f.rule for f in fails], "operator_adjusted": False, "synthetic": True, "disclaimer": DISCLAIMER,
        }

    def publish_one(self, inst: str, horizon: str, d: dt.date, version: int, cutoff: dt.datetime, prepared: dt.datetime,
                    w: W.Window, prior_version: dict | None = None):
        fv, zmap, ref = self.build_fv(inst, horizon, d, w, cutoff, version)
        nrep = self.led.count_published(self.model_id, cutoff.timestamp())
        nhigh = sum(1 for r in self.led.graded(cutoff.timestamp(), horizon, self.model_id, self.shadow)
                    if r["raw_label"] == "high" and r["direction"] != "neutral" and r["grade"] in ("hit", "miss"))
        res = run_engine(fv, self.cfg, n_reports_for_model=nrep, calibrated_bucket_n=nhigh)
        if self.led.flag("kill_switch") == "1" and res.conviction_label == "high":
            res.conviction_label = "medium"
            res.caps_applied.append("kill_switch")
        cal, ncal = self._calibrator(horizon, cutoff)
        packet0 = None
        if self.analyst is not None and res.direction != "neutral" and res.conviction_label != "low":
            packet0 = self._packet(inst, w, version, cutoff, res, fv, zmap, ref, None)
            cc = self.analyst.counter_case(packet0)
            if cc and cc["counter_outweighs"]:  # deterministic consequence: one bucket down; the LLM never touches direction
                res.conviction_label = "low" if res.conviction_label == "medium" else "medium"
                res.caps_applied.append("adversarial_counter")
        p_correct = round(cal.predict(res.conviction_score), 3) if cal and res.direction != "neutral" else None
        prev = self.led.last_run(inst, horizon, w.end.timestamp(), self.model_id)
        packet = self._packet(inst, w, version, cutoff, res, fv, zmap, ref, dict(prev) if prev else None)
        degraded, fails, narr = False, [], None
        report = None
        for attempt, writer in enumerate((self.narr, self.narr, self.fallback)):
            try:
                narr = writer.generate(packet)
            except Exception as ex:  # provider failure: fall through to deterministic text
                fails = [validators.Failure("narrator_error", str(ex)[:80])]
                continue
            degraded = attempt == 2
            report = self._report(inst, w, version, cutoff, prepared, res, fv, packet, narr, p_correct, ncal, degraded, [], ref)
            fails = validators.validate_report(report, packet)
            if not fails:
                break
            report = None
        if report is None:
            self.stats["held"] += 1
            self.held.append({"inst": inst, "horizon": horizon, "date": d.isoformat(), "fails": [f.rule for f in fails]})
            return None
        if degraded:
            self.stats["degraded_narratives"] += 1
        key = ReportStore.key(inst, horizon, w.start.isoformat(), version)
        if not self.shadow:
            _, new = self.store.publish(report, prepared.isoformat())
            if not new:
                self.stats["noop"] += 1
                return report
        self.stats["published"] += 1
        self._s[(inst, horizon, d, version)] = res.composite
        evs = self.w.events_on(d)
        self.led.add_run(report_key=f"{self.model_id}|{key}" if self.shadow else key, instrument=inst, horizon=horizon,
                         trade_date=d.isoformat(), window_start=w.start.isoformat(), window_end=w.end.isoformat(),
                         window_end_ts=w.end.timestamp(), cutoff_ts=cutoff.timestamp(), version=version, model_id=self.model_id,
                         composite=res.composite, direction=res.direction, score=res.conviction_score, raw_label=res.raw_label,
                         label=res.conviction_label, p_correct=p_correct, regime=fv.regime.quadrant,
                         event_day=int(bool(evs)), shadow=self.shadow, contributions=res.contributions,
                         pillars=res.pillar_contributions, week=f"{w.end.isocalendar().year}-{w.end.isocalendar().week:02d}")
        if not self.shadow:
            self._record_thesis(report, key, inst, horizon, d, w, prepared, res, p_correct)
        return report

    def _record_thesis(self, report, key, inst, horizon, d, w, prepared, res, p_correct) -> None:
        po = self.w.window_prices(inst, w)[0]  # window-open price only; no forward prices are read here
        implied = grading.implied_move(self.w.vol_level(inst, d), self.w.variance_share(w))
        band = self.cfg["neutral_band_fraction"] * implied
        prob = p_correct if p_correct is not None else min(0.95, 0.5 + 0.2 * res.conviction_score / 100.0)
        top = sorted(report["driver_breakdown"], key=lambda b: -b["share"])[:2]  # credit modules that actually drove the call
        mods = [b["bucket"] for b in top if b["share"] > 0] or ["other"]
        inv = "; ".join(report["invalidation"]) or "no directional call to invalidate (neutral)"
        self._thesis[key] = self.scorecard.record(
            inst, horizon, res.direction, prob, inv, band, [c["name"] for c in report["catalysts"]],
            {"inputs_hash": res.inputs_hash, "probability_source": "calibrated" if p_correct is not None else "prior_v0"},
            mods, prepared, w.end, po)

    # ---------- grading ----------
    def grade_due(self, now: dt.datetime) -> int:
        n = 0
        paths: dict[int, list[float]] = {}
        for r in self.led.ungraded(now, self.shadow):
            inst, d = r["instrument"], dt.date.fromisoformat(r["trade_date"])
            ws, we = dt.datetime.fromisoformat(r["window_start"]), dt.datetime.fromisoformat(r["window_end"])
            w = W.Window(r["horizon"], d, ws, we)
            po, pc, path = self.w.window_prices(inst, w)
            ret = grading.window_return(po, pc)
            implied = grading.implied_move(self.w.vol_level(inst, d), self.w.variance_share(w))
            g = grading.grade(r["direction"], ret, implied, self.cfg["neutral_band_fraction"])
            exc = grading.excursions(r["direction"], po, path)
            tid = self._thesis.get(r["report_key"])
            if tid is not None:
                paths[tid] = [po, *path, pc]
            self.led.add_outcome(r["report_key"], ret, implied, g, grading.signed_standardized(r["direction"], ret, implied),
                                 exc[0] if exc else None, exc[1] if exc else None, (we + dt.timedelta(minutes=15)).timestamp())
            n += 1
        if paths:
            self.scorecard.grade_due(now, paths)
        return n

    # ---------- orchestration ----------
    def run_day(self, d: dt.date) -> None:
        monday = d - dt.timedelta(days=d.weekday())
        wk_first = next(x for x in (monday + dt.timedelta(days=k) for k in range(5)) if self.cal.is_open(x))
        if d == wk_first:
            sunday = d - dt.timedelta(days=(d.weekday() + 1) % 7)
            wcut = _at(sunday, 15)
            self.grade_due(wcut)
            ww = W.weekly(self.cal, d)
            for inst in INSTR if ww.trade_date <= self.w.days[-1] else ():
                self.publish_one(inst, "weekly", ww.trade_date, 1, wcut, _at(sunday, 17, 30), ww)
        prev = d - dt.timedelta(days=1)
        cut_on, prep_on = _at(prev, 17, 30), _at(prev, 17, 45)
        self.grade_due(cut_on)
        won, wday = W.overnight(self.cal, d), W.daily(self.cal, d)
        first = {}
        for inst in INSTR:
            self.publish_one(inst, "overnight", d, 1, cut_on, prep_on, won)
            first[inst] = self.publish_one(inst, "daily", d, 1, cut_on, prep_on, wday)
        cut_rth, prep_rth = _at(d, 8, 45), _at(d, 9, 10)
        wr = W.rth(self.cal, d)
        for inst in INSTR:
            self.publish_one(inst, "rth", d, 1, cut_rth, prep_rth, wr)
            v1 = first.get(inst)
            if v1 is not None and self._daily_changed(inst, d, wday, cut_rth, v1):
                self.publish_one(inst, "daily", d, 2, cut_rth, prep_rth, wday)

    def _daily_changed(self, inst, d, wday, cutoff, v1) -> bool:
        fv, _, _ = self.build_fv(inst, "daily", d, wday, cutoff, 2)
        res = run_engine(fv, self.cfg, n_reports_for_model=999, calibrated_bucket_n=999)
        s1 = self._s.get((inst, "daily", d, 1), res.composite)
        return res.direction != v1["bias"] or abs(res.composite - s1) > 0.02

    def run_period(self, start: dt.date, end: dt.date) -> None:
        for d in self.w.days:
            if start <= d <= end:
                self.run_day(d)
        self.grade_due(_at(end + dt.timedelta(days=7), 12))
