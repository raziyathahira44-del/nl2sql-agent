"""Parsing the model's JSON reply, including replies cut off at the token limit."""
import json
from types import SimpleNamespace

import pytest

import nl2sql


FIRST_QUERY = ("SELECT p.name AS product, SUM(oi.quantity * oi.unit_price) AS revenue FROM products p "
               "JOIN order_items oi ON p.product_id = oi.product_id JOIN orders o ON oi.order_id = o.order_id "
               "WHERE o.status != 'cancelled' GROUP BY p.name ORDER BY revenue DESC LIMIT 5")

# Real failure seen with qwen2.5:7b: the model repeats variants of the query and the
# JSON is cut off at num_predict, so it never closes.
LOOPING_REPLY = (
    '{\n  "can_answer": true,\n  "sql": "' + FIRST_QUERY + '; SELECT product, FORMAT(revenue, 2) AS revenue '
    'FROM (SELECT p.name AS product, SUM(oi.quantity * oi.unit_price) AS revenue FROM products p JOIN order_ite'
)


@pytest.fixture
def model_reply(monkeypatch):
    """Make the Ollama client return a fixed reply."""
    reply = {}

    class FakeClient:
        def chat(self, **kwargs):
            reply["options"] = kwargs["options"]
            return SimpleNamespace(message=SimpleNamespace(content=reply["content"]))

    monkeypatch.setattr(nl2sql, "_client", lambda: FakeClient())
    return reply


def test_valid_json_reply(model_reply):
    model_reply["content"] = json.dumps({"can_answer": True, "sql": "SELECT 1", "explanation": "test"})
    draft = nl2sql._ask_llm([])
    assert draft.sql == "SELECT 1"
    assert draft.explanation == "test"


def test_token_limit_is_sent_to_the_model(model_reply):
    model_reply["content"] = json.dumps({"can_answer": True, "sql": "SELECT 1", "explanation": "x"})
    nl2sql._ask_llm([])
    assert model_reply["options"]["num_predict"] == nl2sql.config.LLM_MAX_TOKENS


def test_looping_reply_recovers_first_statement(model_reply):
    model_reply["content"] = LOOPING_REPLY
    draft = nl2sql._ask_llm([])
    assert draft.can_answer is True
    assert draft.sql == FIRST_QUERY
    assert nl2sql.validate(draft.sql) == FIRST_QUERY   # passes the safety checks unchanged


def test_recovery_undoes_json_escapes(model_reply):
    model_reply["content"] = r'{"can_answer": true, "sql": "SELECT name\nFROM products WHERE name = \"Pen\"; SELECT'
    assert nl2sql._ask_llm([]).sql == 'SELECT name\nFROM products WHERE name = "Pen"'


@pytest.mark.parametrize("content", [
    '{"can_answer": false, "sql": "SELECT 1; SELECT 2',      # refusal is never turned into a query
    '{"can_answer": true, "sql": "SELECT name FROM products',  # no complete statement yet
    'not json at all',
])
def test_unrecoverable_replies_still_raise(model_reply, content):
    model_reply["content"] = content
    with pytest.raises(ValueError):
        nl2sql._ask_llm([])


def test_recovered_query_runs_through_ask(monkeypatch, model_reply):
    executed = []
    monkeypatch.setattr(nl2sql, "_context", lambda: ("products(...)", "2026-11-30"))
    monkeypatch.setattr(nl2sql.db, "run_query",
                        lambda sql: executed.append(sql) or (["product", "revenue"], [("Phone", 999.0)]))
    model_reply["content"] = LOOPING_REPLY

    result = nl2sql.ask("Top 5 products by revenue")

    assert result["error"] is None
    assert result["rows"] == [("Phone", 999.0)]
    assert executed == [FIRST_QUERY]
