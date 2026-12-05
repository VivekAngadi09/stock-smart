import os
import re
import sqlite3
from pathlib import Path

from flask import current_app
from google import genai

SCHEMA = """
product(id, name, category, price, stock)
sale(id, date, total)
sale_item(id, sale_id, product_id, quantity, unit_price)
purchase(id, date, supplier, product_id, quantity, unit_cost)

Relationships:
sale_item.sale_id = sale.id
sale_item.product_id = product.id
purchase.product_id = product.id

Dates are stored as text like '2026-12-03 14:30:00.123456'.
Use date(sale.date) and date('now', 'localtime') for day comparisons.
Money is in rupees.
"""

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|"
    r"detach|pragma|vacuum|user)\b",
    re.IGNORECASE,
)


def ask_model(prompt):
    model = os.environ.get("GEMINI_MODEL")
    if not model:
        raise RuntimeError("GEMINI_MODEL is not set in .env")
    client = genai.Client()
    response = client.models.generate_content(model=model, contents=prompt)
    return response.text


def clean_sql(text):
    text = text.strip()
    text = re.sub(r"^```(?:sql)?", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"```$", "", text).strip()
    return text.rstrip(";").strip()


def is_safe(sql):
    if not sql.lower().startswith("select"):
        return False
    if ";" in sql:
        return False
    if FORBIDDEN.search(sql):
        return False
    return True


def run_readonly(sql):
    db_path = Path(current_app.instance_path) / "stocksmart.db"
    conn = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA query_only = ON")
        cursor = conn.execute(sql)
        columns = [c[0] for c in cursor.description]
        rows = cursor.fetchmany(50)
        return columns, rows
    finally:
        conn.close()


def answer_question(question):
    sql_prompt = f"""You are an expert in SQLite.
Write ONE SQLite SELECT query that answers the shop owner's question.

Tables:
{SCHEMA}

Rules:
- Reply with ONLY the SQL, no explanation and no markdown.
- Only use the tables above. Never modify data.
- Use LIMIT 20 unless the question asks for more.
- If the question cannot be answered with these tables, reply with:
  SELECT 'I cannot answer that from the shop data' AS message

Question: {question}"""

    sql = clean_sql(ask_model(sql_prompt))

    if not is_safe(sql):
        return {"sql": sql,
                "error": "I can only run safe, read-only questions about "
                         "products, sales and purchases."}
    try:
        columns, rows = run_readonly(sql)
    except sqlite3.Error as e:
        return {"sql": sql, "error": f"The query didn't run: {e}"}

    summary_prompt = f"""A shop owner asked: {question}
The database returned columns {columns} and rows {rows}.
Answer in 1-3 short, friendly sentences in plain English.
Use rupees (₹) for money. Don't mention SQL or the database."""

    answer = ask_model(summary_prompt)
    return {"sql": sql, "columns": columns, "rows": rows, "answer": answer}