"""Збирає корпус для rag_project.ipynb із моїх звітів МАПЗ (проєкт OnniMart).

Лаби 1–5 здавались у .docx: беру з них текст і таблиці в Markdown (зображення діаграм відкидаю).
Лаби 6–10, словник моделі й README вже в Markdown, копіюю як є.

    python build_corpus.py "C:\\IPZ\\IPZ-23-4-(4.1)\\МАПЗ"
"""

import pathlib
import re
import shutil
import sys

import docx

HERE = pathlib.Path(__file__).parent


def docx_to_markdown(path):
    doc = docx.Document(str(path))
    body = doc.element.body
    lines = []
    tables = iter(doc.tables)
    paragraphs = iter(doc.paragraphs)
    # обходжу тіло документа по порядку, щоб таблиці стояли на своїх місцях
    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            p = next(paragraphs)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name or "").lower()
            level = re.search(r"(?:heading|заголовок)\s*(\d)", style)
            runs = [r for r in p.runs if r.text.strip()]
            bold = runs and all(r.bold for r in runs) and len(text) < 120
            if not lines:
                prefix = "# "                    # перший рядок: «Лабораторна робота № N»
            elif level:
                prefix = "#" * int(level.group(1)) + " "
            elif bold:
                # у моїх docx заголовки — це жирні абзаци стилю Normal: «Завдання 2. …», «2.3. …»
                prefix = "### " if re.match(r"\d+\.\d+\.", text) else "## "
            else:
                prefix = ""
            lines.append(prefix + text)
        elif tag == "tbl":
            t = next(tables)
            rows = [[c.text.strip().replace("\n", " ").replace("|", "/") for c in r.cells] for r in t.rows]
            if not rows:
                continue
            table = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
            table += ["| " + " | ".join(r) + " |" for r in rows[1:]]
            lines.append("\n".join(table))             # таблиця — один блок, рядки без порожніх рядків між ними
    return "\n\n".join(l for l in lines if l is not None)


def main(src):
    src = pathlib.Path(src)
    for n in range(1, 6):
        text = docx_to_markdown(src / f"lab_{n}" / f"Lab_{n} МАПЗ.docx")
        (HERE / f"lab0{n}_report.md").write_text(text, encoding="utf-8")
    for n in range(6, 11):
        shutil.copy(src / f"lab{n:02d}" / f"lab{n:02d}_report.md", HERE / f"lab{n:02d}_report.md")
    for name in ("glossary.md", "README.md"):
        shutil.copy(src / name, HERE / ("project_" + name.lower()))
    for p in sorted(HERE.glob("*.md")):
        print(f"{p.name:<24} {len(p.read_text(encoding='utf-8')):>7} символів")


if __name__ == "__main__":
    main(sys.argv[1])
