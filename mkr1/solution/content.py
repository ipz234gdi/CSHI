"""Крок 3: змістовні перевірки. Для кожної вимоги шукаю у файлах здачі найближчі фрагменти (BM25),
а LLM вирішує: виконано, частково чи немає, і на який фрагмент спирається.

Модель не бачить усієї роботи (вона більша за контекст), лише 4 найближчі фрагменти. Тому вердикт
«немає» може бути хибним, якщо пошук не знайшов потрібне місце, і у звіті кожен вердикт іде з джерелом.
"""

import hashlib
import json
import math
import pathlib
import re
from collections import Counter

import llm
from checks import SKIP_DIRS, WEIGHT_EXT

CACHE = pathlib.Path(__file__).parent / "cache"
CHUNK = 1400
DOC_EXT = {".md", ".txt", ".ipynb", ".docx", ".py", ".js", ".ts", ".als", ".puml", ".vdmsl", ".csv", ".sql", ".java", ".cs", ".html"}

SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["done", "partial", "missing"]},
        "evidence": {"type": "array", "items": {"type": "integer"}},
        "count": {"type": "integer"},
        "comment": {"type": "string"},
    },
    "required": ["status", "evidence", "count", "comment"],
}

SYSTEM = """Ти перевіряєш лабораторну роботу студента перед здачею. Тобі дають одну вимогу з умови
і кілька фрагментів із файлів роботи (знайдених пошуком, тож потрібного може й не бути).
Визнач статус:
- done — фрагменти показують, що вимогу виконано повністю (для питання — є змістовна відповідь саме на нього);
- partial — виконано частково (не вистачає кількості, частини пункту, пояснення);
- missing — у фрагментах цього немає.
Якщо у вимозі є кількість («щонайменше 5», «не менше восьми рядків»), порахуй, скільки є у фрагментах, і запиши в count; інакше count = -1.
evidence — номери фрагментів, на які спираєшся. comment — до 25 слів українською: що є і чого бракує.
Будь суворим, але не вигадуй: оцінюй лише те, що бачиш у фрагментах."""


def _text_of_notebook(path):
    nb = json.loads(path.read_text(encoding="utf-8"))
    parts = []
    for i, c in enumerate(nb.get("cells", []), 1):
        src = "".join(c.get("source", []))
        out = ""
        for o in c.get("outputs", []):
            t = o.get("text") or o.get("data", {}).get("text/plain") or ""
            out += "".join(t) if isinstance(t, list) else t
        if c.get("cell_type") == "code" and out.strip():
            src += "\n[вивід]\n" + out.strip()[:700]
        if src.strip():
            parts.append((f"клітинка {i}", src))
    return parts


def _text_of_docx(path):
    import docx

    doc = docx.Document(str(path))
    parts, title, buf = [], "початок", []
    for p in doc.paragraphs:
        if (p.style.name or "").lower().startswith(("heading", "заголовок")) and p.text.strip():
            if buf:
                parts.append((title, "\n".join(buf)))
            title, buf = p.text.strip()[:60], [p.text]
        elif p.text.strip():
            buf.append(p.text)
    if buf:
        parts.append((title, "\n".join(buf)))
    for ti, t in enumerate(doc.tables, 1):
        rows = [" | ".join(c.text.strip() for c in r.cells) for r in t.rows]
        parts.append((f"таблиця {ti}", "\n".join(rows)))
    return parts


def _text_of_markdown(text):
    parts, title, buf = [], "початок", []
    for line in text.splitlines():
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m:
            if "".join(buf).strip():
                parts.append((title, "\n".join(buf)))
            title, buf = m.group(1).strip()[:60], [line]
        else:
            buf.append(line)
    if "".join(buf).strip():
        parts.append((title, "\n".join(buf)))
    return parts


def collect_chunks(work):
    """Ріже текстові файли роботи на фрагменти до ~1400 символів із міткою «файл, місце».
    Файли, які відсікає .gitignore, пропускаю: викладач їх не побачить."""
    root = work.dir
    files = [p for p in sorted(root.rglob("*")) if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(root).parts)]
    ignored = work.ignored(files)
    chunks = []
    # опис папки: модель не читає .ipt, .mp4, .png, але з назв і розмірів видно, що збірка, анімація чи знімки є
    listing = [f"{p.relative_to(root).as_posix()} ({p.stat().st_size / 2**20:.1f} MB)" for p in files
               if not (work.repo and work.rel(p) in ignored)]
    if listing:
        for piece in _pack("Файли в папці роботи:\n" + "\n".join(listing)):
            chunks.append({"file": "(список файлів)", "where": "папка", "text": piece})
    for p in files:
        if work.repo and work.rel(p) in ignored:
            continue
        if p.suffix.lower() not in DOC_EXT or p.suffix.lower() in WEIGHT_EXT or p.stat().st_size > 3 * 2**20:
            continue
        try:
            if p.suffix == ".ipynb":
                parts = _text_of_notebook(p)
            elif p.suffix == ".docx":
                parts = _text_of_docx(p)
            elif p.suffix in (".md", ".txt"):
                parts = _text_of_markdown(p.read_text(encoding="utf-8", errors="replace"))
            else:
                text = p.read_text(encoding="utf-8", errors="replace")
                if p.suffix == ".csv":
                    text = "\n".join(text.splitlines()[:40])
                parts = [("код", text)]
        except Exception as e:  # noqa: BLE001 — один зламаний файл не має зупиняти перевірку
            parts = [("помилка читання", f"{type(e).__name__}: {e}")]
        name = p.relative_to(root).as_posix()
        for where, text in parts:
            for piece in _pack(text):
                chunks.append({"file": name, "where": where, "text": piece})
    return chunks


def _pack(text):
    """Ділить текст на шматки до CHUNK символів по межах рядків, щоб пункт списку чи абзац не розрізався навпіл."""
    pieces, buf = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > CHUNK:                    # дуже довгий рядок (вивід, мінімізований код) ріжу як є
            if buf.strip():
                pieces.append(buf)
            pieces.append(line[:CHUNK])
            buf, line = "", line[CHUNK:]
        if len(buf) + len(line) > CHUNK and buf.strip():
            pieces.append(buf)
            buf = ""
        buf += line
    if buf.strip():
        pieces.append(buf)
    return pieces


def _tokens(text):
    words = re.findall(r"[a-zA-Zа-яА-ЯіїєґІЇЄҐ0-9_]+", text.lower())
    return [w[:6] if re.match(r"[а-яіїєґ]", w) and len(w) > 6 else w for w in words if len(w) > 2]


class Index:
    """Гібридний пошук: BM25 (точні терміни, назви файлів, номери) + ембединги e5 (той самий зміст іншими словами).
    Два рейтинги обʼєдную через Reciprocal Rank Fusion. Без моделі ембедингів працює лише BM25."""

    def __init__(self, chunks, use_embeddings=True):
        self.chunks = chunks
        self.vectors = None
        if use_embeddings and chunks:
            import embed
            if embed.available():
                self.vectors = embed.passages([c["file"] + " " + c["where"] + "\n" + c["text"] for c in chunks])
        self.docs = [Counter(_tokens(c["file"] + " " + c["where"] + " " + c["text"])) for c in chunks]
        self.avg = sum(sum(d.values()) for d in self.docs) / max(len(self.docs), 1)
        df = Counter(t for d in self.docs for t in d)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query, k=5, number=None):
        q = set(_tokens(query))
        bm25 = []
        for i, d in enumerate(self.docs):
            length = sum(d.values())
            bm25.append(sum(self.idf.get(t, 0) * d[t] * 2.2 / (d[t] + 1.2 * (0.25 + 0.75 * length / self.avg)) for t in q if t in d))
        rank_bm = {i: r for r, i in enumerate(sorted(range(len(bm25)), key=lambda i: -bm25[i]))}
        if self.vectors is not None:
            import embed
            sim = self.vectors @ embed.query(query)
            rank_emb = {i: r for r, i in enumerate(sorted(range(len(sim)), key=lambda i: -sim[i]))}
        else:
            rank_emb = {}
        scores = []
        for i in range(len(self.chunks)):
            s = 1 / (60 + rank_bm[i]) if bm25[i] > 0 else 0.0
            if rank_emb:
                s += 1 / (60 + rank_emb[i])
            if number is not None and re.search(rf"(?m)^#+\s*(питання\s*)?{number}[.)]\s", self.chunks[i]["text"]):
                s += 1.0                   # для «питання 17» спершу беру секцію з заголовком «17.»
            scores.append((s, i))
        # не більше 4 з 5 фрагментів з одного файлу: інакше довгий звіт витісняє код (.als, .py), де й лежить відповідь
        picked, per_file = [], Counter()
        for s, i in sorted(scores, reverse=True):
            if s <= 0 or len(picked) == k:
                break
            f = self.chunks[i]["file"]
            if per_file[f] < 4:
                picked.append(self.chunks[i])
                per_file[f] += 1
        return picked


def _cache_key(item, found):
    raw = json.dumps([llm.MODEL, SYSTEM, item["quote"], [f["text"] for f in found]], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _query(item):
    """Запит для пошуку: сам рядок умови; для короткого пункту списку додаю рядок, що його вводить («1.6. Мій звіт:»).
    Повну назву розділу не додаю: у коротких пунктах вона переважує суть («Висновок» губився серед «Порівняння»)."""
    q = item["quote"]
    if len(q) < 60 and "›" in item.get("section", ""):
        q += " " + item["section"].split("›")[-1]
    return q


def _verdict(item, found):
    CACHE.mkdir(exist_ok=True)
    cached = CACHE / f"verdict_{_cache_key(item, found)}.json"
    if cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))
    fragments = "\n\n".join(f"[{i}] {f['file']}, {f['where']}:\n{f['text']}" for i, f in enumerate(found, 1))
    user = f"Вимога ({item['type']}, розділ «{item.get('section', '')}»):\n{item['quote']}\n\nФрагменти з роботи:\n\n{fragments}"
    verdict = llm.ask_json(SYSTEM, user, SCHEMA, max_tokens=600)
    cached.write_text(json.dumps(verdict, ensure_ascii=False), encoding="utf-8")
    return verdict


def check_item(index, item):
    """Перевіряє одну вимогу. Якщо модель не бачить виконання, друга спроба на наступних 5 фрагментах,
    яких вона ще не бачила: часто відповідь є, але пошук поставив її нижче (приклади у виводах коду, таблиці в .als)."""
    number = None
    if item["type"] == "question":
        m = re.match(r"^\s*(\d+)[.)]", item["quote"])
        number = int(m.group(1)) if m else None
    found = index.search(_query(item), number=number)
    if not found:
        return {"id": item["id"], "status": "fail", "text": item["text"], "detail": "у файлах роботи нічого схожого не знайдено", "source": ""}
    verdict = _verdict(item, found)
    attempts = 1
    if verdict.get("status") != "done":
        more = [c for c in index.search(_query(item), k=10, number=number) if c not in found][:5]
        if more:
            second = _verdict(item, more)
            attempts = 2
            if {"done": 2, "partial": 1}.get(second.get("status"), 0) > {"done": 2, "partial": 1}.get(verdict.get("status"), 0):
                verdict, found = second, more
    status = {"done": "ok", "partial": "warn", "missing": "fail"}.get(verdict.get("status"), "warn")
    refs = [found[i - 1] for i in verdict.get("evidence", []) if isinstance(i, int) and 1 <= i <= len(found)]
    source = "; ".join(f"{f['file']} ({f['where']})" for f in (refs or found[:1]))
    detail = verdict.get("comment", "")
    if verdict.get("count", -1) >= 0:
        detail += f" [нараховано: {verdict['count']}]"
    return {"id": item["id"], "status": status, "text": item["text"], "detail": detail, "source": source, "attempts": attempts}
