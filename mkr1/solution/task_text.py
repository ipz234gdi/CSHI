"""Читає текст умови лаби з різних форматів і залишає лише розділи з вимогами.

Умови МАПЗ займають 50–65 KB, з них 80% — теорія й приклад виконання. Вимоги там лише в розділах
«Завдання», «Структура звіту», «Критерії», «Питання». Відсікаю решту кодом ще до моделі:
це в рази зменшує промпт і модель не плутає вимоги з прикладом виконання.
"""

import html
import json
import pathlib
import re

KEEP = re.compile(r"завдан|порядок|вимог|структур|звіт|оформ|здава|здач|критері|оціню|питан|результат роботи|файл|мета", re.I)
DROP = re.compile(r"теорет|приклад|література|скорочен|довідник|розшифр|інструмент|складні місця|методика|роль ші", re.I)
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def _join_pdf_lines(text):
    """PDF переносить рядки посеред речення («...збірку з» / «прив'язками та зв'язками.»).
    Склеюю рядок з попереднім, якщо той не закінчився крапкою, двокрапкою тощо, а новий не починає пункт списку."""
    out = []
    for line in text.replace("\f", "\n").splitlines():
        cur = line.strip()
        starts_item = re.match(r"^(\d+[.)]|[-*•●])\s", cur)
        if out and cur and out[-1] and not starts_item and not re.search(r"[.:;!?]$", out[-1]):
            out[-1] += " " + cur
        else:
            out.append(cur)
    return "\n".join(out)


def read_any(path):
    """Повертає текст файлу умови: .md/.txt як є, .html без тегів, .ipynb — markdown-клітинки, .docx — абзаци й таблиці, .pdf — через pdftotext."""
    path = pathlib.Path(path)
    ext = path.suffix.lower()
    if ext in (".md", ".txt", ""):
        return path.read_text(encoding="utf-8", errors="replace")
    if ext in (".html", ".htm"):
        raw = path.read_text(encoding="utf-8", errors="replace")
        raw = re.sub(r"(?is)<(script|style).*?</\1>", "", raw)
        raw = re.sub(r"(?i)<h([1-6])[^>]*>", lambda m: "\n" + "#" * int(m.group(1)) + " ", raw)
        raw = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</tr>|</h[1-6]>", "\n", raw)
        return html.unescape(re.sub(r"<[^>]+>", "", raw))
    if ext == ".pdf":
        # pdftotext з poppler (є в Git for Windows / MSYS2); -layout тримає пункти списків на своїх рядках
        import subprocess
        r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"], capture_output=True)
        if r.returncode != 0:
            raise RuntimeError("не вдалося прочитати PDF: потрібен pdftotext (poppler)")
        return _join_pdf_lines(r.stdout.decode("utf-8", errors="replace"))
    if ext == ".ipynb":
        nb = json.loads(path.read_text(encoding="utf-8"))
        return "\n\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "markdown")
    if ext == ".docx":
        import docx  # python-docx

        doc = docx.Document(str(path))
        lines = []
        for p in doc.paragraphs:
            style = (p.style.name or "").lower()
            level = re.search(r"heading (\d)|заголовок (\d)", style)
            prefix = "#" * int(next(g for g in level.groups() if g)) + " " if level else ""
            lines.append(prefix + p.text)
        for t in doc.tables:
            for row in t.rows:
                lines.append(" | ".join(cell.text.strip() for cell in row.cells))
        return "\n".join(lines)
    raise ValueError(f"не знаю, як читати {ext}")


def requirement_sections(text):
    """Залишає вступ і розділи з вимогами; якщо заголовків markdown немає, повертає текст цілим."""
    lines = text.splitlines()
    if sum(bool(HEADING.match(l)) for l in lines) < 3:
        return text.strip()
    kept, keep_stack = [], []          # keep_stack: (рівень, чи залишати) для вкладених розділів
    keep_current = True                # вступ до першого розділу (назва, мета) залишаю
    for line in lines:
        m = HEADING.match(line)
        if m:
            level, title = len(m.group(1)), m.group(2)
            while keep_stack and keep_stack[-1][0] >= level:
                keep_stack.pop()
            parent = keep_stack[-1][1] if keep_stack else None
            if level <= 1:
                decision = True        # назва лаби
            elif parent is False or DROP.search(title):   # підрозділи теорії й прикладу відкидаю цілком
                decision = False
            elif KEEP.search(title):
                decision = True
            else:
                decision = parent if parent is not None else False
            keep_stack.append((level, decision))
            keep_current = decision
        if keep_current:
            kept.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def load_task(path):
    full = read_any(path)
    return full, requirement_sections(full)
