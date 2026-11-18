"""Index the owner's book PDFs into the LOCAL knowledge base (knowledge/kb.sqlite, gitignored).
usage: python scripts/ingest_books.py KIN=path/to/kindleberger.pdf LOW=path/to/lowenstein.pdf ..."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from biasfeed import kb  # noqa: E402
from biasfeed.research import pdf_text  # noqa: E402


def main(args: list[str]) -> None:
    db = kb.connect()
    for a in args:
        code, _, path = a.partition("=")
        text = pdf_text(path)
        if not text:
            print(f"{code}: could not extract text from {path}")
            continue
        print(f"{code}: {kb.ingest_text(db, code, text)} chunks")


if __name__ == "__main__":
    main(sys.argv[1:])
