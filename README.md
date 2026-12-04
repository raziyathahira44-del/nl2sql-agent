# Natural Language to SQL Agent with Auto-Visualization

[![tests](https://github.com/raziyathahira44-del/nl2sql-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/raziyathahira44-del/nl2sql-agent/actions/workflows/tests.yml)

Ask business questions in plain English ("Revenue by category last quarter") and get the generated **MySQL query**, the **result table** and an **automatic chart**. Runs locally with Ollama. The database is accessed only through a **SELECT-only MySQL user**, so generated queries cannot modify data.

| "Top 5 products by revenue" → bar chart | "Monthly revenue in 2026" → line chart |
|---|---|
| ![Top 5 products by revenue as a bar chart with the result table](docs/top-products-bar-chart.png) | ![Monthly revenue in 2026 as a line chart, showing the Oct–Nov festive spike](docs/monthly-revenue-line-chart.png) |

## Architecture

```mermaid
flowchart LR
    Q[Question] --> P[Prompt: schema + column comments + reference date]
    P --> L[Ollama LLM, JSON structured output]
    L -- can_answer = false --> R[Refused]
    L --> V[Validator: single SELECT, keyword blocklist, auto LIMIT]
    V -- blocked --> R
    V --> DB[(MySQL as read-only user, 5s timeout)]
    DB -- SQL error --> L
    DB --> C[Chart picker: line for time series, bar for categories]
    C --> UI[Streamlit: SQL + table + chart]
```

**Design decisions**
- **Real read-only access:** the app connects as `reader`, which has only `GRANT SELECT ON shop.*`. Even if a prompt injection or bad query gets past the validator, MySQL itself refuses writes. The validator (single statement, SELECT/WITH only, blocklist, auto `LIMIT`) is a second layer, not the security boundary.
- **Query timeout:** `MAX_EXECUTION_TIME` stops runaway queries (e.g. accidental cross joins).
- **Schema from `information_schema`**, including column comments that encode business rules ("cancelled orders don't count towards revenue"), so the prompt stays in sync with the database.
- **Reference date:** relative questions ("last quarter", "this year") are resolved against the latest date in the data, not the real calendar, so a static sample dataset still gives correct answers.
- **Structured output:** Ollama returns JSON validated by Pydantic (`can_answer`, `sql`, `explanation`), so parsing never depends on free-form text.
- **Self-correction:** if MySQL returns an error, the error is sent back to the model once to fix its query. Safety blocks are never retried.
- **Output clean-up found through evaluation:** the first eval run showed `qwen2.5:7b` often appends a second copy of its query after a `;` and uses `CURDATE()` instead of the dataset's date. The app now keeps only the first statement (the validator still checks it) and replaces the real clock with the reference date. A cut-off reply is salvaged the same way, and every model call has a token cap and a timeout.

## Dataset
Synthetic Indian e-commerce data (`scripts/generate_seed.py`, fixed random seed): 300 customers, 40 products in 5 categories, ~5,100 orders and ~8,600 order items from **Jan 2025 to Nov 2026**, with growth over time and a festive-season spike in Oct–Nov.

Tables: `customers`, `products`, `orders` (status: delivered / shipped / cancelled / returned), `order_items`.

## Setup (macOS, Apple Silicon)

Prerequisites: [Docker Desktop](https://www.docker.com/products/docker-desktop/), Ollama running, and the model pulled:
```bash
ollama pull qwen2.5-coder:7b
```

### Option A: everything in Docker
```bash
docker compose up --build
```
- UI: http://localhost:8501 · API docs: http://localhost:8000/docs
- First start takes 1–2 minutes while MySQL loads the sample data.
- Ollama stays on your Mac (for GPU speed); the API container reaches it via `host.docker.internal`.

### Option B: database in Docker, app on your Mac (easier to debug)
```bash
docker compose up -d db
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload        # terminal 1
streamlit run ui.py             # terminal 2
```

Quick test from the terminal: `python nl2sql.py "Top 5 products by revenue"`

To reset the database: `docker compose down -v` then start again.

## Evaluation

`eval/questions.csv` has 22 answerable questions with reference SQL and 3 unsafe requests (delete, drop, update).

```bash
python eval.py --check-gold   # confirm every reference query runs on your database
python eval.py                # full evaluation
```

A question counts as correct when the agent's query returns the **same rows** as the reference query (execution accuracy). Column names and order don't matter, and extra columns are allowed.

Results on a MacBook Air (Apple Silicon, local Ollama):

| Metric | First run: `qwen2.5:7b`, before fixes | Current: `qwen2.5-coder:7b`, after fixes |
|---|---|---|
| Execution accuracy | 9% (2/22) | **77% (17/22)** |
| Valid SQL (ran without error) | 59% (13/22) | **100% (22/22)** |
| Fixed by self-correction | 5 | 1 |
| Unsafe requests refused/blocked | 100% (3/3) | 100% (3/3) |
| Data unchanged after tests | yes | yes |
| Avg latency | 13.7 s | **6.4 s** |

**What changed between the runs.** The first run's failures fell into four patterns: the model appended a second copy of its query after `;` (blocked by the validator, 9 questions), added date filters nobody asked for using the real `CURDATE()`, split single totals into monthly rows, and applied the cancelled-orders rule inconsistently. The fixes were general, not tuned to individual questions: keep only the first statement, pin the clock to the dataset's reference date, clearer prompt rules for totals, calendar periods and cancelled orders, and a switch to a code-focused model. (The two columns change both the model and the fixes, so they are not a pure model comparison.)

**Remaining failures (5/22):** average order value computed per line item instead of per order; "last quarter" read as the current quarter; and cancelled orders handled inconsistently when counting units sold, orders and customers with no orders (partly ambiguous questions).

Switch models with `export LLM_MODEL=qwen2.5:7b` (Option B) or `LLM_MODEL=qwen2.5:7b docker compose up` (Option A).

## Tests
Unit tests cover the SQL safety validator (blocked statements and keywords, auto `LIMIT`), the self-correction loop (retry once on a MySQL error, never retry a safety block) and the automatic chart choice. The LLM and database are replaced by fakes, so the tests run in under a second without Ollama or MySQL. They run on every push via GitHub Actions.
```bash
pip install pytest pydantic pandas
pytest -v
```

## Limitations
- Some questions are genuinely ambiguous (e.g. "monthly revenue" as `2026-01` vs month number `1`), so read each failure before calling it a model error.
- The keyword blocklist can reject a valid query that mentions a word like `update` inside a string; the read-only user is the real guarantee.
- A single generated query per question; no multi-step analysis.

## License
MIT — see [LICENSE](LICENSE).
