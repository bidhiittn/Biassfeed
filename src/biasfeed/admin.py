"""Operator controls (file 06 s6, file 02 s2.9): override with mandatory reason, hold, kill switch. All logged."""
from __future__ import annotations

import datetime as dt
import json

from .ledger import Ledger
from .store import ReportStore

REASON_CODES = {"data_error", "event_risk", "model_failure", "compliance", "manual_review"}


class Admin:
    def __init__(self, store: ReportStore, ledger: Ledger):
        self.store, self.led = store, ledger

    def override(self, instrument: str, horizon: str, window_start: str, version: int, *, user: str, reason_code: str,
                 note: str, new_bias: str | None = None, new_label: str | None = None, now: dt.datetime | None = None) -> dict:
        if reason_code not in REASON_CODES or not note.strip():
            raise ValueError("override requires a valid reason code and a note")
        old = self.store.get(instrument, horizon, window_start, version)
        if old is None:
            raise KeyError("report not found")
        new = {k: v for k, v in old.items() if k not in ("hash", "prev_hash")}
        before = {"bias": old["bias"], "label": old["conviction"]["label"]}
        new["version"] = version + 1
        new["operator_adjusted"] = True
        if new_bias:
            new["bias"] = new_bias
        if new_label:
            new["conviction"] = dict(new["conviction"], label=new_label)
        new["operator_note"] = f"Operator adjusted ({reason_code})"
        ts = (now or dt.datetime.now(dt.UTC)).isoformat()
        self.store.publish(new, ts)
        old_key = ReportStore.key(instrument, horizon, window_start, version)
        row = self.led.db.execute("SELECT * FROM bias_run WHERE report_key=?", (old_key,)).fetchone()
        if row:  # graded as published: the adjusted call is what gets graded
            r = dict(row)
            r.pop("contributions_json"), r.pop("pillars_json")
            r.update(report_key=ReportStore.key(instrument, horizon, window_start, version + 1), version=version + 1,
                     direction=new["bias"], label=new["conviction"]["label"],
                     contributions=json.loads(row["contributions_json"]), pillars=json.loads(row["pillars_json"]))
            self.led.add_run(**r)
        with self.led.db:
            self.led.db.execute("INSERT INTO override_log(report_key,user,ts,reason,before_json,after_json) VALUES(?,?,?,?,?,?)",
                                (old_key, user, ts, f"{reason_code}: {note}", json.dumps(before),
                                 json.dumps({"bias": new["bias"], "label": new["conviction"]["label"]})))
        return new

    def kill_switch(self, on: bool) -> None:
        self.led.set_flag("kill_switch", "1" if on else "0")

    def overrides(self) -> list[dict]:
        return [dict(r) for r in self.led.db.execute("SELECT * FROM override_log ORDER BY id")]
