"""Research-source parsers (RSS/Atom, Crossref JSON, HTML listing) -> research.Document. Parsers are pure and fixture-tested;
endpoints are unverified against live servers. HTML listings are heuristic and must be replaced by per-site adapters once verified."""
from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

from ..research import Document
from ..sources import Source


def _date(s: str | None) -> str | None:
    if not s:
        return None
    s = s.strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    try:
        return parsedate_to_datetime(s).date().isoformat()
    except (TypeError, ValueError):
        return None


def _clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse_feed(xml_bytes: bytes, src: Source) -> list[Document]:
    root = ET.fromstring(xml_bytes)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    items = root.findall(".//item") or root.findall(".//a:entry", ns)
    for it in items:
        title = _clean((it.findtext("title") or it.findtext("a:title", namespaces=ns)))
        link = it.findtext("link") or (it.find("a:link", ns).get("href") if it.find("a:link", ns) is not None else "")
        date = _date(it.findtext("pubDate") or it.findtext("a:updated", namespaces=ns) or it.findtext("a:published", namespaces=ns))
        body = _clean(it.findtext("description") or it.findtext("a:summary", namespaces=ns) or it.findtext("a:content", namespaces=ns))
        if title and link and date:
            out.append(Document(src.id, title, link.strip(), date, body))
    return out


def parse_crossref(payload: bytes, src: Source) -> list[Document]:
    out = []
    for it in json.loads(payload).get("message", {}).get("items", []):
        title = _clean((it.get("title") or [""])[0])
        parts = (it.get("issued") or it.get("published") or {}).get("date-parts", [[None]])[0]
        if not title or not parts or parts[0] is None or not it.get("URL"):
            continue
        y, m, d = (parts + [1, 1])[:3]
        out.append(Document(src.id, title, it["URL"], dt.date(y, m or 1, d or 1).isoformat(), _clean(it.get("abstract")),
                            tuple(f"{a.get('given', '')} {a.get('family', '')}".strip() for a in it.get("author", []))))
    return out


def parse_html_listing(page: str, src: Source, today: dt.date | None = None) -> list[Document]:
    """Heuristic: anchors with long link text. Publication date is taken from a date near the link, else `today` (flagged by caller)."""
    out = []
    for m in re.finditer(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', page, flags=re.S | re.I):
        title = _clean(m.group(2))
        if len(title) < 25:
            continue
        near = page[max(0, m.start() - 160): m.end() + 160]
        dm = re.search(r"(\d{4}-\d{2}-\d{2})|((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2}, \d{4})", near)
        date = _date(dm.group(1)) if dm and dm.group(1) else None
        if dm and dm.group(2):
            try:
                date = dt.datetime.strptime(dm.group(2)[:3] + dm.group(2)[dm.group(2).index(" "):], "%b %d, %Y").date().isoformat()
            except ValueError:
                date = None
        out.append(Document(src.id, title, urljoin(src.url, m.group(1)), date or (today or dt.date.today()).isoformat(), ""))
    return out


def parse_source(src: Source, payload: bytes) -> list[Document]:
    if src.kind == "rss":
        return parse_feed(payload, src)
    if src.kind == "crossref":
        return parse_crossref(payload, src)
    return parse_html_listing(payload.decode("utf-8", "replace"), src)
