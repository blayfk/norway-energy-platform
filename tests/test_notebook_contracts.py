"""The notebooks write to tables defined in sql/setup. Keep the two in step.

A column list in a notebook that silently drifts from the DDL loads nulls into the new column
(this happened once with model_metric.scope), so compare them here.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def ddl_columns(sql_file: str, table: str) -> list[str]:
    text = (ROOT / "sql" / "setup" / sql_file).read_text()
    block = re.search(
        rf"CREATE TABLE IF NOT EXISTS {re.escape(table)} \((.*?)\n\)", text, re.DOTALL
    ).group(1)
    cols = []
    for line in block.splitlines():
        m = re.match(r"\s{2}(\w+)\s+[A-Z]", line)
        if m and m.group(1).upper() != "CONSTRAINT":
            cols.append(m.group(1))
    return cols


def select_lists(notebook: str) -> list[list[str]]:
    tree = ast.parse((ROOT / "notebooks" / notebook).read_text())
    found = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "select"
            and node.args
            and all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in node.args)
        ):
            found.append([a.value for a in node.args])
    return found


def test_model_notebook_writes_match_table_definitions():
    lists = select_lists("50_model_price_baseline.py")
    prediction = ddl_columns("32_gold_model_tables.sql", "energy.gold.model_prediction")
    metric = ddl_columns("32_gold_model_tables.sql", "energy.gold.model_metric")
    assert prediction in lists
    assert metric in lists
