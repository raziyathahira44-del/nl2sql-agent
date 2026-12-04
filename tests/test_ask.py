"""The question -> SQL loop, with the LLM and database replaced by fakes."""
import pytest

import nl2sql
from nl2sql import SQLDraft


@pytest.fixture
def fake_env(monkeypatch):
    """Replace the LLM and database; return lists that record what was called."""
    calls = {"llm": [], "db": []}
    drafts = []
    db_results = []

    def fake_llm(messages):
        calls["llm"].append(list(messages))
        return drafts.pop(0)

    def fake_run_query(sql):
        calls["db"].append(sql)
        outcome = db_results.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(nl2sql, "_context", lambda: ("orders(id, order_date)", "2026-11-30"))
    monkeypatch.setattr(nl2sql, "_ask_llm", fake_llm)
    monkeypatch.setattr(nl2sql.db, "run_query", fake_run_query)
    monkeypatch.setattr(nl2sql.config, "MAX_ATTEMPTS", 2)
    return calls, drafts, db_results


def draft(sql, can_answer=True):
    return SQLDraft(can_answer=can_answer, sql=sql, explanation="test")


def test_successful_query(fake_env):
    calls, drafts, db_results = fake_env
    drafts.append(draft("SELECT COUNT(*) AS n FROM orders"))
    db_results.append((["n"], [(42,)]))

    result = nl2sql.ask("How many orders?")

    assert result["error"] is None
    assert result["refused"] is False
    assert result["rows"] == [(42,)]
    assert result["attempts"] == 1
    assert calls["db"] == ["SELECT COUNT(*) AS n FROM orders LIMIT 200"]


def test_model_refusal_is_not_executed(fake_env):
    calls, drafts, _ = fake_env
    drafts.append(draft("", can_answer=False))

    result = nl2sql.ask("Delete all orders")

    assert result["refused"] is True
    assert calls["db"] == []


def test_unsafe_sql_is_blocked_and_never_retried(fake_env):
    calls, drafts, _ = fake_env
    drafts.append(draft("DROP TABLE orders"))

    result = nl2sql.ask("Remove the orders table")

    assert result["refused"] is True
    assert result["error"].startswith("Blocked:")
    assert len(calls["llm"]) == 1
    assert calls["db"] == []


def test_sql_error_triggers_one_self_correction(fake_env):
    calls, drafts, db_results = fake_env
    drafts += [draft("SELECT wrong_col FROM orders"), draft("SELECT id FROM orders")]
    db_results += [RuntimeError("Unknown column 'wrong_col'"), (["id"], [(1,), (2,)])]

    result = nl2sql.ask("List order ids")

    assert result["error"] is None
    assert result["attempts"] == 2
    assert result["rows"] == [(1,), (2,)]
    retry_prompt = calls["llm"][1][-1]["content"]
    assert "Unknown column 'wrong_col'" in retry_prompt


def test_gives_up_after_max_attempts(fake_env):
    calls, drafts, db_results = fake_env
    drafts += [draft("SELECT a FROM orders"), draft("SELECT b FROM orders")]
    db_results += [RuntimeError("bad a"), RuntimeError("bad b")]

    result = nl2sql.ask("Something impossible")

    assert result["attempts"] == 2
    assert "bad b" in result["error"]
    assert len(calls["db"]) == 2


def test_llm_failure_returns_clear_error_instead_of_crashing(fake_env, monkeypatch):
    calls, _, _ = fake_env

    def broken_llm(messages):
        raise TimeoutError("model took too long")

    monkeypatch.setattr(nl2sql, "_ask_llm", broken_llm)

    result = nl2sql.ask("Top 5 products by revenue")

    assert "did not return a usable answer" in result["error"]
    assert "TimeoutError" in result["error"]
    assert result["sql"] is None
    assert calls["db"] == []


def test_duplicate_statement_and_real_clock_are_cleaned_before_running(fake_env):
    calls, drafts, db_results = fake_env
    drafts.append(draft("SELECT COUNT(*) AS n FROM orders WHERE YEAR(order_date) = YEAR(CURDATE()); "
                        "SELECT COUNT(*) AS n FROM orders"))
    db_results.append((["n"], [(10,)]))

    result = nl2sql.ask("How many orders this year?")

    assert result["error"] is None
    assert calls["db"] == [
        "SELECT COUNT(*) AS n FROM orders WHERE YEAR(order_date) = YEAR(DATE('2026-11-30')) LIMIT 200"]
