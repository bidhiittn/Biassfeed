from __future__ import annotations

import datetime as dt
import hashlib
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol


class Http(Protocol):
    def get(self, url: str, headers: dict | None = None) -> bytes: ...
    def post(self, url: str, body: bytes, headers: dict | None = None) -> bytes: ...


class UrllibHttp:
    def __init__(self, user_agent: str = "biasfeed/0.1 (contact: owner)", timeout: float = 20.0):
        self.ua, self.timeout = user_agent, timeout

    def get(self, url: str, headers: dict | None = None) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": self.ua, **(headers or {})})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return r.read()


    def post(self, url: str, body: bytes, headers: dict | None = None) -> bytes:
        req = urllib.request.Request(url, data=body, headers={"User-Agent": self.ua, **(headers or {})}, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return r.read()


@dataclass
class RawBatch:
    source: str
    url: str
    fetched_at: dt.datetime
    payload: bytes
    rows: list[dict] = field(default_factory=list)

    @property
    def raw_hash(self) -> str:
        return hashlib.sha256(self.payload).hexdigest()
