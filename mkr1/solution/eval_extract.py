"""Оцінка чеклісту: чи не загубила модель вимоги з умови.

    python eval_extract.py

Еталон будую механічно, без моделі й без мого суб'єктивного вибору: кожен пункт нумерованого чи маркованого
списку з розділів «Завдання», «Структура звіту», «Файли» (для умов СШІ — з усіх розділів, крім теорії).
Пункт еталону покритий, якщо хоча б один пункт чеклісту містить щонайменше 60% його значущих слів.

Повнота = покриті / усі пункти еталону. Точність так не порахуєш (чекліст навмисно дрібніший за еталон),
тому окремо рахую частку пунктів чеклісту, що не відповідають жодному пункту еталону: це кандидати в шум.
Результат: eval/extract_result.md і .json.
"""

import json
import pathlib
import re
import sys

import extract
from content import _tokens
from task_text import load_task

HERE = pathlib.Path(__file__).parent
ROOT = (HERE / "../../../..").resolve()
TASKS = [
    *(f"МАПЗ/Tasks/lab{n}/Лабораторна_робота_{n:02d}.md" for n in range(3, 11)),
    "МАПЗ/Tasks/lab2/Лабораторна_робота_02.html",
    "СШІ/CSHI/mkr1/solution/examples/tasks/sshi_lab5.md",
    "СШІ/CSHI/mkr1/solution/examples/tasks/sshi_mkr1.md",
]
KEEP = re.compile(r"завдан|структур\w* звіт|файл|звіт|здач|вимог|результат|питанн|оформлен", re.I)
DROP = re.compile(r"самоконтрол|критері|оцінюв|теорі|приклад|літератур|контрольн\w* питан", re.I)
ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(.*\S)")


def gold_items(req, plain=False):
    """plain=True для умов з HTML, де пункти списку втратили маркери: тоді пунктом є кожен абзац розділу.
    Якщо в умові немає заголовків (умови СШІ, скопійовані з сайту), беру всі пункти списків, крім посилань."""
    items, keep = [], not re.search(r"(?m)^#{1,6}\s", req)
    for line in req.splitlines():
        h = re.match(r"^#{1,6}\s+(.*)", line)
        if h:
            keep = bool(KEEP.search(h.group(1))) and not DROP.search(h.group(1))
            continue
        b = re.match(r"^\*\*(.+?)\*\*\s*$", line)          # «**Частина А**» лише уточнює розділ
        if b:
            keep = keep and not DROP.search(b.group(1))
            continue
        m = ITEM.match(line)
        text = m.group(1) if m else (line.strip() if plain else "")
        if keep and text and len(_tokens(text)) >= 2 and "](http" not in text:
            items.append(text)
    return items


def covered(gold, item_texts):
    g = set(_tokens(gold))
    best = max((len(g & set(_tokens(t))) / len(g) for t in item_texts), default=0)
    return best >= 0.6


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = []
    for rel in TASKS:
        _, req = load_task(ROOT / rel)
        gold = gold_items(req, plain=rel.endswith(".html"))
        checklist, cached = extract.extract_checklist(req)
        texts = [it["quote"] + " " + it.get("section", "") for it in checklist["items"]]
        missed = [g for g in gold if not covered(g, texts)]
        unmatched = [it["quote"] for it in checklist["items"]
                     if not any(len(set(_tokens(it["quote"])) & set(_tokens(g))) / max(len(set(_tokens(it["quote"]))), 1) >= 0.6 for g in gold)]
        rows.append({"task": rel.split("/")[-1], "gold": len(gold), "items": len(checklist["items"]), "covered": len(gold) - len(missed),
                     "missed": missed, "unmatched": len(unmatched), "unmatched_examples": unmatched[:5]})
        print(f"{rel.split('/')[-1]:<32} еталон {len(gold):>3}, покрито {len(gold) - len(missed):>3}, "
              f"чекліст {len(checklist['items']):>3}, без пари {len(unmatched):>3}{' (кеш)' if cached else ''}")

    g = sum(r["gold"] for r in rows)
    c = sum(r["covered"] for r in rows)
    n = sum(r["items"] for r in rows)
    u = sum(r["unmatched"] for r in rows)
    out = HERE / "eval"
    out.mkdir(exist_ok=True)
    (out / "extract_result.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# Повнота чеклісту", "",
          f"Умов: {len(rows)}. Повнота: **{c}/{g} = {100 * c / g:.0f}%** пунктів еталону покрито. "
          f"Пунктів чеклісту без пари в еталоні: {u}/{n} = {100 * u / n:.0f}% (частина з них справжні вимоги поза списками, частина шум).", "",
          "| Умова | Еталон | Покрито | Повнота | Пунктів чеклісту | Без пари |", "|---|---|---|---|---|---|"]
    md += [f"| {r['task']} | {r['gold']} | {r['covered']} | {100 * r['covered'] / max(r['gold'], 1):.0f}% | {r['items']} | {r['unmatched']} |" for r in rows]
    md += ["", "## Пропущені пункти", ""]
    for r in rows:
        md += [f"- **{r['task']}**: {m}" for m in r["missed"]]
    (out / "extract_result.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\nПовнота {c}/{g} = {100 * c / g:.0f}%, без пари {u}/{n}")


if __name__ == "__main__":
    main()
