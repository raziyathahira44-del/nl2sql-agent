"""FastAPI service.  Run:  uvicorn app:app --reload"""
import json

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

import config
from charts import pick_chart, to_frame
from nl2sql import ask

app = FastAPI(title="Natural Language to SQL Agent")


class Question(BaseModel):
    question: str


@app.get("/health")
def health():
    return {"status": "ok", "llm": config.LLM_MODEL, "db_user": config.DB_USER}


@app.post("/ask")
def ask_endpoint(q: Question):
    if not q.question.strip():
        raise HTTPException(400, "Question is empty")
    result = ask(q.question)
    df = to_frame(result["columns"], result["rows"])
    chart = pick_chart(df)
    return {
        **{k: v for k, v in result.items() if k not in ("rows", "columns")},
        "columns": list(df.columns),
        "rows": json.loads(df.to_json(orient="values")),   # JSON-safe (NaN -> null)
        "chart": json.loads(chart.to_json()) if chart is not None else None,
    }
