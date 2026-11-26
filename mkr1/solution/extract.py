"""Крок 1: чекліст вимог з тексту умови.

Як працює:
1. Код ділить умову на пронумеровані рядки-кандидати (пункти списків, рядки абзаців, рядки зі структурою папок)
   і запамʼятовує, в якому розділі умови кожен рядок.
2. LLM для кожного рядка вирішує, чи це вимога, і якого типу. Переписувати текст модель не мусить,
   тому відповідь коротка, а цитата з умови завжди дослівна.

Чому не «модель сама випише вимоги»: так Gemma 4 E4B зливала 30 питань в один пункт і всю «Структуру звіту» в інший,
а перевіряти потім такий пункт неможливо. Результат кешується за хешем умови.
"""

import hashlib
import json
import pathlib
import re

import llm

CACHE = pathlib.Path(__file__).parent / "cache"
TYPES = ["file", "content", "report", "question", "forbidden", "submit"]
FILE_RE = re.compile(r"(/?[\w\-./*а-яіїєґА-ЯІЇЄҐ']+\.(?:ipynb|md|py|js|ts|als|puml|vdmsl|bpmn|csv|txt|svg|png|mp4|pdf|docx|json|html|drawio|pt|yaml|yml|sh|bat)|/[\w\-]+/(?:[\w\-*]+/?)*\*?)")

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "deadline": {"type": "string"},
        "submit_how": {"type": "string"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"line": {"type": "integer"}, "type": {"type": "string", "enum": TYPES + ["skip"]}},
                "required": ["line", "type"],
            },
        },
    },
    "required": ["title", "deadline", "submit_how", "items"],
}

SYSTEM = """Ти допомагаєш студенту перевірити лабораторну роботу перед здачею.
Тобі дають умову, розбиту на пронумеровані рядки; у квадратних дужках — розділ умови, з якого рядок.
Для КОЖНОГО рядка по порядку поверни його номер і тип. Тип — це або вид вимоги, яку викладач перевірятиме в здачі, або skip:
- file — у здачі має бути конкретний файл або папка (шлях, назва файлу, рядок зі структурою папок);
- content — що має бути зроблено чи показано в роботі (модель, таблиця, діаграма, експеримент, метрика, приклади);
- report — обовʼязковий розділ чи елемент звіту (рядки зі «Структури звіту», поля звіту);
- question — питання, на яке студент має відповісти в роботі (якщо умова вимагає відповісти на питання);
- forbidden — заборона («не додавайте», «без PDF»);
- submit — як і куди здавати (форма, посилання), якщо це не файл.
- skip — рядок не є вимогою.
Ставь skip для: мети роботи, тривалість, теорію, пояснення, посилання на матеріали, рядки критеріїв оцінювання з балами,
необовʼязкове («можна», «за бажанням», «допускається»), варіанти зі списків «Приклади…» (це ідеї, а не вимоги),
питання «для самоконтролю», якщо умова прямо не вимагає відповісти на них у роботі, вступні рядки на кшталт «здати посилання на репозиторій, який містить:».
Також визнач назву роботи (title), дедлайн (deadline, "" якщо немає) і коротко спосіб здачі (submit_how, "" якщо немає)."""


def _is_title(line):
    """Короткий рядок без пунктуації в кінці й без шляху — це підзаголовок («Частина А. Статична модель», «1.4. Донавчання»)."""
    words = re.sub(r"^[\d.\s]+", "", line).split()
    return len(words) <= 8 and not line.rstrip().endswith((".", ":", "?", ";", "!")) and not FILE_RE.search(line)


def split_lines(text):
    """Рядки-кандидати: [(номер, розділ, текст)]. Таблиці критеріїв, підзаголовки й порожні рядки відкидаю."""
    section, lead, units, in_code = "", "", [], False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if not line:
            continue
        m = re.match(r"^#{1,6}\s+(.*)$", line)
        if m or (not in_code and _is_title(line)):
            section, lead = (m.group(1) if m else line).strip(), ""
            continue
        if not in_code and line.startswith("|"):
            continue                       # таблиці: критерії оцінювання й приклади
        if in_code and not FILE_RE.search(line):
            continue
        is_bullet = bool(re.match(r"^([-*•]|\d+[.)])\s", line))
        context = section + (" › " + lead[:60] if lead and is_bullet else "")
        units.append((len(units) + 1, context[:120], line))
        if line.endswith(":"):
            lead = line                    # пункти після «...:» належать до цього рядка (напр. «Приклади ідей:»)
        elif not is_bullet:
            lead = ""
    return units


FORBID_RE = re.compile(r"(?<!\w)не\s+(додавайте|додавати|включайте|викладайте|комітьте)|заборонен|не допускається", re.I)


def _rule_type(text, kind):
    """Правила, яким я довіряю більше, ніж моделі: рядок зі шляхом файлу — file, явна заборона — forbidden."""
    if FORBID_RE.search(text):
        return "forbidden"
    if re.fullmatch(r"\s*/[\w\-./*]+\s*(\(.*\))?\s*", text):
        return "file"
    return kind


def _key(text):
    return hashlib.sha256((llm.MODEL + "\n" + SYSTEM + "\n" + text).encode("utf-8")).hexdigest()[:16]


def _short(text, n=160):
    text = re.sub(r"\*\*|`", "", text)
    return text if len(text) <= n else text[:n - 1].rsplit(" ", 1)[0] + "…"


def extract_checklist(requirements_text, refresh=False):
    """Повертає (чекліст, чи взято з кешу)."""
    CACHE.mkdir(exist_ok=True)
    cached = CACHE / f"checklist_{_key(requirements_text)}.json"
    if cached.exists() and not refresh:
        return json.loads(cached.read_text(encoding="utf-8")), True

    units = split_lines(requirements_text)
    numbered = "\n".join(f"{n}. [{sec}] {text}" for n, sec, text in units)
    result = llm.ask_json(SYSTEM, "Умова по рядках:\n\n" + numbered, SCHEMA, max_tokens=4000)

    by_line = {n: (sec, text) for n, sec, text in units}
    answered = {e.get("line") for e in result.get("items", [])}
    for n, (sec, text) in by_line.items():          # рядки, які модель пропустила, але правила вважають вимогою
        if n not in answered and _rule_type(text, "skip") != "skip":
            result.setdefault("items", []).append({"line": n, "type": _rule_type(text, "skip")})
    items, seen = [], set()
    result["items"] = sorted(result.get("items", []), key=lambda e: e.get("line", 0))
    for entry in result.get("items", []):
        n, kind = entry.get("line"), entry.get("type")
        if n in by_line:
            kind = _rule_type(by_line[n][1], kind)
        if n not in by_line or kind not in TYPES or n in seen:
            continue
        seen.add(n)
        sec, text = by_line[n]
        found = FILE_RE.findall(text)          # шляхи з будь-якого пункту: check_files сам вирішить, чи це «збережіть у файлі»
        nums = re.findall(r"(?:щонайменше|не менше|мінімум|хоча б|≥)\s*\**(\d+|одн\w*|дв\w*|тр\w*|чотир\w*|пʼят\w*|п'ят\w*|шість|шести|сім|вісім\w*|десят\w*)", text, re.I)
        items.append({
            "id": f"R{len(items) + 1}",
            "type": kind,
            "text": _short(text),
            "quote": text,
            "section": sec,
            "paths": [p.rstrip(".,;)") for p in found],
            "has_count": bool(nums),
        })
    checklist = {
        "title": result.get("title", ""),
        "deadline": result.get("deadline", ""),
        "submit_how": result.get("submit_how", ""),
        "items": items,
        "candidate_lines": len(units),
    }
    cached.write_text(json.dumps(checklist, ensure_ascii=False, indent=1), encoding="utf-8")
    return checklist, False
