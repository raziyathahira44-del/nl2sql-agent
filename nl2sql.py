"""Question -> SQL (Ollama, structured JSON) -> validate -> execute -> self-correct once on error."""
import json
import re
import time
from functools import lru_cache

import ollama
from pydantic import BaseModel, Field

import config
import db


class SQLDraft(BaseModel):
    can_answer: bool = Field(description="false if the question cannot be answered with a read-only query on this schema")
    sql: str = Field(description="Exactly one MySQL SELECT statement without a semicolon, or empty if can_answer is false")
    explanation: str = Field(description="One sentence on what the query does, or why it cannot answer")


SYSTEM_PROMPT = """You are a MySQL 8 expert. Convert the user's question into ONE read-only SELECT query.

Schema:
{schema}

Rules:
- The "sql" value is exactly ONE statement, written once, with no semicolon. Do not add
  alternative versions of the query.
- Only SELECT (or WITH ... SELECT). Never modify data. If the user asks to change, delete or
  create anything, set can_answer=false.
- Use only tables and columns from the schema. Use explicit JOINs.
- Revenue = SUM(order_items.quantity * order_items.unit_price). Revenue, spend and units sold
  EXCLUDE orders with status 'cancelled'. When counting orders or customers, include every
  status unless the question names one.
- Today's date is {today} (latest date in the data). Never use CURDATE(), NOW() or
  CURRENT_DATE; write dates as literals.
- Filter by date ONLY when the question mentions a time period. Interpret relative periods
  with calendar boundaries relative to today: "this year" = the calendar year of today,
  "last quarter" = the most recent complete calendar quarter before today, "last month" =
  the previous calendar month.
- If the question asks for a single number or total, return exactly one row: do not
  GROUP BY unless the question asks for a breakdown ("by", "per", "each", "monthly").
- Give result columns short readable aliases (e.g. revenue, month, category).
- For a time series, put the date/month column first and ORDER BY it. For rankings, ORDER BY the measure DESC.
- Round money to 2 decimals.
Respond as JSON matching the given schema."""

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|rename|lock|unlock|"
    r"call|load_file|outfile|dumpfile|sleep|benchmark)\b", re.IGNORECASE)


class UnsafeSQL(ValueError):
    pass


def validate(sql: str) -> str:
    """Second line of defence (the first is the SELECT-only DB user). Returns cleaned SQL."""
    sql = sql.strip().rstrip(";").strip()
    if not sql:
        raise UnsafeSQL("Empty query")
    if ";" in sql:
        raise UnsafeSQL("Multiple statements are not allowed")
    if not re.match(r"^(select|with)\b", sql, re.IGNORECASE):
        raise UnsafeSQL("Only SELECT queries are allowed")
    if FORBIDDEN.search(sql):
        raise UnsafeSQL(f"Forbidden keyword: {FORBIDDEN.search(sql).group(0)}")
    if not re.search(r"\blimit\s+\d+", sql, re.IGNORECASE):
        sql += f" LIMIT {config.MAX_ROWS}"
    return sql


@lru_cache(maxsize=1)
def _context() -> tuple[str, str]:
    return db.describe_schema(), db.reference_date()


@lru_cache(maxsize=1)
def _client() -> "ollama.Client":
    # Host comes from OLLAMA_HOST; the timeout stops one stuck call from blocking the app.
    return ollama.Client(timeout=config.LLM_TIMEOUT)


def _ask_llm(messages: list[dict]) -> SQLDraft:
    response = _client().chat(
        model=config.LLM_MODEL,
        messages=messages,
        format=SQLDraft.model_json_schema(),   # structured output
        # num_predict caps the answer length: with a JSON schema some models occasionally
        # keep emitting whitespace and never finish.
        options={"temperature": 0, "num_predict": config.LLM_MAX_TOKENS},
    )
    content = response.message.content
    try:
        return SQLDraft.model_validate_json(content)
    except ValueError:
        salvaged = _salvage(content)
        if salvaged is None:
            raise
        return salvaged


_SQL_FIELD = re.compile(r'"sql"\s*:\s*"((?:[^"\\]|\\.)*?);')


def _salvage(content: str) -> SQLDraft | None:
    """Recover the first statement when the model keeps writing more queries and its JSON is
    cut off at the token limit (seen with qwen2.5:7b: "SELECT ...; SELECT ...; SELECT ...")."""
    if not re.search(r'"can_answer"\s*:\s*true', content):
        return None
    match = _SQL_FIELD.search(content)
    if not match:
        return None
    try:
        sql = json.loads(f'"{match.group(1)}"')   # undo JSON escapes such as \" and \n
    except ValueError:
        return None
    return SQLDraft(can_answer=True, sql=sql,
                    explanation="Recovered the first query from an incomplete model reply.")


_STRING_OR_SEMICOLON = re.compile(r"'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.)*\"|;")
_TODAY_FUNCS = re.compile(r"\b(?:CURDATE|CURRENT_DATE|NOW|CURRENT_TIMESTAMP|SYSDATE)\s*\(\s*\)|\bCURRENT_DATE\b",
                          re.IGNORECASE)


def first_statement(sql: str) -> str:
    """Keep only the first statement. Small models often append a second, near-identical
    query after a semicolon; validate() still checks the statement that is kept."""
    for match in _STRING_OR_SEMICOLON.finditer(sql):
        if match.group(0) == ";":
            return sql[:match.start()].strip()
    return sql.strip()


def pin_today(sql: str, today: str) -> str:
    """Replace the real clock with the dataset's reference date, so 'this year' means the
    data's year even when the model ignores the prompt and uses CURDATE()."""
    return _TODAY_FUNCS.sub(f"DATE('{today}')", sql)


def ask(question: str) -> dict:
    schema, today = _context()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(schema=schema, today=today)},
        {"role": "user", "content": question},
    ]
    result = {"question": question, "sql": None, "explanation": "", "columns": [], "rows": [],
              "attempts": 0, "error": None, "refused": False}
    start = time.perf_counter()

    for attempt in range(1, config.MAX_ATTEMPTS + 1):
        result["attempts"] = attempt
        try:
            draft = _ask_llm(messages)
        except Exception as e:   # timeout, Ollama unreachable, or output that isn't valid JSON
            result["error"] = f"The language model did not return a usable answer ({type(e).__name__}). Try again or rephrase."
            break
        result["explanation"] = draft.explanation
        if not draft.can_answer:
            result.update(refused=True, error="The question can't be answered with a read-only query.")
            break
        try:
            sql = validate(pin_today(first_statement(draft.sql), today))
        except UnsafeSQL as e:
            result.update(sql=draft.sql, refused=True, error=f"Blocked: {e}")
            break   # never retry around a safety block
        result["sql"] = sql
        try:
            columns, rows = db.run_query(sql)
            result.update(columns=columns, rows=rows, error=None)
            break
        except Exception as e:   # MySQL error -> let the model fix its own query once
            result["error"] = f"{type(e).__name__}: {e}"
            messages += [
                {"role": "assistant", "content": draft.model_dump_json()},
                {"role": "user", "content": f"That query failed with: {e}\nReturn a corrected query."},
            ]

    result["seconds"] = round(time.perf_counter() - start, 2)
    return result


if __name__ == "__main__":
    import sys
    out = ask(" ".join(sys.argv[1:]) or "Top 5 products by revenue")
    print(out["sql"])
    print(out["columns"])
    for row in out["rows"][:10]:
        print(row)
    if out["error"]:
        print("ERROR:", out["error"])
