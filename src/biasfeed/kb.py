"""Local knowledge base of the owner's books: chunked, FTS5-indexed, retrieval with chapter/page citations. The index stays LOCAL
(gitignored; copyrighted text is never committed or shown). Reports may only paraphrase: `verbatim_overlap` guards against copying."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

CODES = {"MIS": "Mishkin", "BER": "Bernanke", "GLI": "Gliner", "CSS": "Carlsson-Szlezak & Swartz", "BKM": "Bodie-Kane-Marcus",
         "DAM": "Damodaran", "KOL": "Koller", "ROS": "Ross", "HAL": "Halmos", "KIN": "Kindleberger", "SOR": "Sorkin",
         "CHA": "Chancellor", "LOW": "Lowenstein"}
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "knowledge" / "kb.sqlite"
SCHEMA = "CREATE VIRTUAL TABLE IF NOT EXISTS kb USING fts5(text, book UNINDEXED, chapter UNINDEXED, page UNINDEXED, tokenize='porter unicode61');"
CH_RE = re.compile(r"^\s*chapter\s+(\d+|[ivxlc]+)\b", re.I)  # explicit headings only; otherwise cite the page


def connect(path: str | Path = DEFAULT_PATH) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path))
    db.execute(SCHEMA)
    return db


def chunk_pages(pages: list[str], size: int = 600, overlap: int = 80) -> list[tuple[str, str, int]]:
    """(text, chapter, page_index) chunks of ~size words with overlap; chapter tracked heuristically from headings."""
    out, chapter, buf, buf_page, step = [], "?", [], 1, max(1, size - overlap)
    for pno, page in enumerate(pages, 1):
        for line in page.splitlines():
            m = CH_RE.match(line)
            if m and len(line.split()) <= 10:
                chapter = m.group(1).upper()
            words = line.split()
            if words and not buf:
                buf_page = pno
            buf.extend(words)
            while len(buf) >= size:
                out.append((" ".join(buf[:size]), chapter, buf_page))
                buf = buf[step:]
                buf_page = pno
    if len(buf) > overlap:
        out.append((" ".join(buf), chapter, buf_page))
    return out


def ingest_text(db: sqlite3.Connection, code: str, text: str, size: int = 600, overlap: int = 80) -> int:
    if code not in CODES:
        raise ValueError(f"unknown book code {code}")
    db.execute("DELETE FROM kb WHERE book=?", (code,))
    rows = chunk_pages(text.split("\f"), size, overlap)
    db.executemany("INSERT INTO kb(text, book, chapter, page) VALUES(?,?,?,?)", [(t, code, c, p) for t, c, p in rows])
    db.commit()
    return len(rows)


def _q(query: str) -> str:
    toks = [t for t in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", query.lower()) if t not in {"the", "and", "for", "with", "that", "this", "from"}]
    return " OR ".join(f'"{t}"' for t in toks[:12])


def retrieve(db: sqlite3.Connection, query: str, k: int = 5, book: str | None = None) -> list[dict]:
    q = _q(query)
    if not q:
        return []
    sql = "SELECT text, book, chapter, page, bm25(kb) AS s FROM kb WHERE kb MATCH ?" + (" AND book=?" if book else "") + " ORDER BY s LIMIT ?"
    rows = db.execute(sql, (q, *((book,) if book else ()), k)).fetchall()
    return [{"text": r[0], "book": r[1], "chapter": r[2], "page": r[3], "score": r[4], "ref": f"[{r[1]} ch.{r[2]} pdf p.{r[3]}]"} for r in rows]


def verbatim_overlap(text: str, chunks: list[str], n: int = 8) -> list[str]:
    """n-word sequences of `text` that also appear verbatim in any chunk (case/punctuation-insensitive). Empty list = clean."""
    norm = lambda s: re.findall(r"[a-z0-9']+", s.lower())  # noqa: E731
    t = norm(text)
    grams = {" ".join(t[i:i + n]) for i in range(len(t) - n + 1)}
    hits = set()
    for c in chunks:
        w = norm(c)
        hits |= grams & {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}
    return sorted(hits)
