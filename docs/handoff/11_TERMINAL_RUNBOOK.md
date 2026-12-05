# 11 Terminal Runbook

```
# setup
git clone https://github.com/nq-lang/BiasFeed.git && cd BiasFeed
pip install -e ".[dev]"            # pyyaml; dev: pytest, hypothesis, ruff
pytest -q                          # 147 passed
ruff check .                       # clean

# run the app (synthetic data, anchored to today)
python -m biasfeed.serve 8000      # binds immediately; warming page ~10 s; then full app
bash scripts/dev_start.sh          # supervised background start (what Codespaces runs)
curl localhost:8000/v1/health

# codespaces: .devcontainer runs scripts/dev_start.sh on create/start/attach; port 8000 -> preview

# static demo page (self-contained) and data
python scripts/build_demo.py       # writes web/demo.html + web/demo_data.json (gitignored)

# research / KB (local only, copyrighted text never committed)
python scripts/ingest_books.py KIN=/path/kindleberger.pdf SOR=/path/sorkin.pdf CHA=/path/chancellor.pdf LOW=/path/lowenstein.pdf
# needs poppler (pdftotext)

# LLM (optional)
export ANTHROPIC_API_KEY=...       # then wire AnthropicClient into Pipeline(narrator=LLMNarrative(narrative_complete(client)))
```
Push with a token via header (never stored): `git -c http.extraheader="Authorization: Basic $(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)" push origin HEAD:main`

Headless screenshots (what produced `screenshots/`): `npm i puppeteer-core @sparticuz/chromium`; launch with `chromium.args`, `--no-sandbox`, `headless:'shell'`, viewport 390x844 at deviceScaleFactor 2.

Gotchas: do not `pkill -f` a pattern that appears in your own shell command; background servers need `setsid nohup ... &`; SQLite objects shared across server threads need `check_same_thread=False` plus a lock.
