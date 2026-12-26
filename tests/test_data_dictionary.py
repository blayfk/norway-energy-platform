"""The data dictionary must list exactly the columns the setup SQL creates."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DICTIONARY = ROOT / "docs" / "data_dictionary.md"
SETUP = ROOT / "sql" / "setup"

CREATE = re.compile(
    r"CREATE\s+(?:OR\s+REPLACE\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([\w.`]+)\s*\(",
    re.IGNORECASE,
)
SKIP_FIRST_WORDS = {"constraint", "primary", "foreign", "unique", "check"}


def _split_top_level(body: str) -> list[str]:
    parts, depth, current, quote = [], 0, [], None
    for ch in body:
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0 and not quote:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    parts.append("".join(current))
    return parts


def _strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def ddl_columns() -> dict[str, list[str]]:
    tables: dict[str, list[str]] = {}
    for path in sorted(SETUP.glob("*.sql")):
        sql = _strip_comments(path.read_text(encoding="utf-8"))
        for match in CREATE.finditer(sql):
            name = match.group(1).replace("`", "").split(".")[-2:]
            key = ".".join(name)
            depth, i, quote = 1, match.end(), None
            while i < len(sql) and depth:
                ch = sql[i]
                if quote:
                    quote = None if ch == quote else quote
                elif ch in "'\"":
                    quote = ch
                else:
                    depth += {"(": 1, ")": -1}.get(ch, 0)
                i += 1
            columns = []
            for part in _split_top_level(sql[match.end() : i - 1]):
                words = part.split()
                if words and words[0].lower() not in SKIP_FIRST_WORDS:
                    columns.append(words[0].strip("`").lower())
            tables[key] = columns
    return tables


def dictionary_columns() -> dict[str, list[str]]:
    tables: dict[str, list[str]] = {}
    current = None
    for line in DICTIONARY.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            tables[current] = []
        elif current and line.startswith("| `"):
            tables[current].append(line.split("`")[1].lower())
    return {name: cols for name, cols in tables.items() if cols}


def test_dictionary_matches_setup_sql():
    ddl, doc = ddl_columns(), dictionary_columns()
    problems = []
    for table, columns in doc.items():
        if table not in ddl:
            continue  # views and tables created outside sql/setup are not compared
        if columns != ddl[table]:
            missing = [c for c in ddl[table] if c not in columns]
            extra = [c for c in columns if c not in ddl[table]]
            problems.append(f"{table}: not in dictionary {missing}, not in SQL {extra}")
    assert not problems, "\n".join(problems)


def test_every_created_table_is_documented():
    undocumented = sorted(set(ddl_columns()) - set(dictionary_columns()))
    assert not undocumented, f"add to docs/data_dictionary.md: {undocumented}"
