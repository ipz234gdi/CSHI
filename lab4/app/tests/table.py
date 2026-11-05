"""Спільний вивід результатів: таблиці в термінал і в Markdown."""

import sys

sys.stdout.reconfigure(encoding="utf-8")


def _text(value):
    return f"{value:,.2f}" if isinstance(value, float) else str(value)


def print_table(title, rows):
    """Друкує список словників рівними колонками."""
    print(f"\n{title}")
    if not rows:
        print("  немає даних")
        return
    columns = list(rows[0])
    widths = [max(len(c), *(len(_text(r[c])) for r in rows)) for c in columns]
    line = "  ".join("-" * w for w in widths)
    print(line)
    print("  ".join(c.ljust(w) for c, w in zip(columns, widths)))
    print(line)
    for row in rows:
        print("  ".join(_text(row[c]).ljust(w) for c, w in zip(columns, widths)))
    print(line)


def md_table(rows):
    """Повертає той самий список словників як таблицю Markdown."""
    if not rows:
        return "немає даних\n"
    columns = list(rows[0])
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(_text(r[c]) for c in columns) + " |" for r in rows]
    return "\n".join(lines) + "\n"
