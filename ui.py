"""Streamlit front end.  Run (API must be running):  streamlit run ui.py"""
import json
import os

import pandas as pd
import plotly.io as pio
import requests
import streamlit as st

API = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="Ask your data", page_icon="📊", layout="wide")
st.title("📊 Ask your sales data in plain English")
st.caption("Sample e-commerce database · Jan 2025 – Nov 2026 · read-only access")

examples = ["Top 5 products by revenue", "Monthly revenue in 2026",
            "Revenue by category last quarter", "Which state has the most customers?"]
cols = st.columns(len(examples))
for col, ex in zip(cols, examples):
    if col.button(ex):
        st.session_state["q"] = ex

question = st.text_input("Your question", key="q")
if st.button("Ask", type="primary", disabled=not question):
    with st.spinner("Writing and running SQL..."):
        r = requests.post(f"{API}/ask", json={"question": question}, timeout=300)
    if not r.ok:
        st.error(r.text)
    else:
        data = r.json()
        if data["error"]:
            st.warning(data["error"])
        if data["sql"]:
            st.code(data["sql"], language="sql")
        st.caption(f"{data['explanation']}  ·  {data['seconds']}s  ·  attempts: {data['attempts']}")
        if data["chart"]:
            st.plotly_chart(pio.from_json(json.dumps(data["chart"])), use_container_width=True)
        if data["rows"]:
            st.dataframe(pd.DataFrame(data["rows"], columns=data["columns"]), use_container_width=True)
