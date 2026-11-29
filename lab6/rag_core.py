"""Ядро RAG над моїми звітами МАПЗ: корпус, розбиття, індекс, пошук, генерація з цитуванням.
Цей файл записує клітинка %%writefile у rag_project.ipynb; його ж імпортує rag_app.py (інтерфейс Gradio)."""

import hashlib
import json
import pathlib
import re

import numpy as np

HERE = pathlib.Path(__file__).parent
CORPUS = HERE / "corpus"
CACHE = HERE / "cache"

TITLES = {
    "lab01_report": "Лаб. 1. Вимоги й діаграма варіантів використання",
    "lab02_report": "Лаб. 2. Діаграма класів",
    "lab03_report": "Лаб. 3. Діаграми об'єктів, компонентів і розгортання",
    "lab04_report": "Лаб. 4. Діаграма діяльності",
    "lab05_report": "Лаб. 5. Діаграма станів",
    "lab06_report": "Лаб. 6. Діаграми послідовності",
    "lab07_report": "Лаб. 7. Формальна специфікація Z і VDM-SL",
    "lab08_report": "Лаб. 8. Верифікація моделі в Alloy",
    "lab09_report": "Лаб. 9. Архітектура C4 і метрики якості моделей",
    "lab10_report": "Лаб. 10. BPMN-модель і тест-кейси",
    "project_glossary": "Словник моделі OnniMart",
    "project_readme": "Огляд проєкту OnniMart",
}


# ---------- корпус і розбиття ----------

def load_corpus():
    return [{"doc_id": p.stem, "title": TITLES.get(p.stem, p.stem), "text": p.read_text(encoding="utf-8")}
            for p in sorted(CORPUS.glob("*.md"))]


def sections(text):
    """Ділить Markdown на розділи за заголовками й пам'ятає шлях заголовків («3. Виконання › 3.4. ADR»).
    Заголовки всередині блоків коду (# у PlantUML) не рахую."""
    path, buf, out, in_code = [], [], [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        m = None if in_code else re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            if "".join(buf).strip():
                out.append((" › ".join(t for _, t in path), "\n".join(buf).strip()))
            level = len(m.group(1))
            path = [(l, t) for l, t in path if l < level] + [(level, m.group(2).strip())]
            buf = []
        else:
            buf.append(line)
    if "".join(buf).strip():
        out.append((" › ".join(t for _, t in path), "\n".join(buf).strip()))
    return out


def pack(text, size, overlap):
    """Ріже текст розділу на шматки до size символів по межах абзаців, рядків таблиць і речень,
    перекриття overlap символів беру з кінця попереднього шматка по межі речення."""
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap,
                                              separators=["\n\n", "\n", ". ", "; ", " ", ""], keep_separator="end")
    return splitter.split_text(text)


def split_corpus(docs, size=1000, overlap=150, context="short"):
    """context: "full" — назва документа й увесь шлях заголовків, "short" — назва документа й останній заголовок,
    "none" — лише текст фрагмента."""
    chunks = []
    for doc in docs:
        for section, body in sections(doc["text"]):
            last = section.split(" › ")[-1] if section else ""
            header = {"full": f"{doc['title']} › {section}" if section else doc["title"],
                      "short": f"{doc['title']} › {last}" if last else doc["title"],
                      "none": ""}[context]
            for piece in pack(body, size, overlap):
                chunks.append({"doc_id": doc["doc_id"], "title": doc["title"], "section": section,
                               "text": piece, "embed_text": f"{header}\n{piece}" if header else piece})
    return chunks


# ---------- ембединги ----------

class Embedder:
    """Обгортка над sentence-transformers: Qwen3-Embedding кодує запит з інструкцією (prompt_name="query"),
    e5 вимагає префіксів «query: » і «passage: »."""

    def __init__(self, name, device="cuda", dtype=None):
        import torch
        from sentence_transformers import SentenceTransformer
        kwargs = {"model_kwargs": {"dtype": dtype or (torch.float16 if device == "cuda" else torch.float32)}}
        self.name = name
        self.model = SentenceTransformer(name, device=device, **kwargs)
        self.e5 = "e5" in name

    def to_cpu(self):
        self.model = self.model.to("cpu").float()

    def passages(self, texts, batch_size=16):
        CACHE.mkdir(exist_ok=True)
        key = hashlib.sha1(json.dumps([self.name, texts], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
        path = CACHE / f"emb_{key}.npy"
        if path.exists():
            return np.load(path)
        prefixed = [("passage: " + t) if self.e5 else t for t in texts]
        vectors = self.model.encode(prefixed, normalize_embeddings=True, batch_size=batch_size,
                                    show_progress_bar=False).astype(np.float32)
        np.save(path, vectors)
        return vectors

    def query(self, text):
        if self.e5:
            v = self.model.encode("query: " + text, normalize_embeddings=True)
        else:
            v = self.model.encode(text, normalize_embeddings=True, prompt_name="query")
        return np.asarray(v, dtype=np.float32)


# ---------- індекс і пошук ----------

def tokenize(text):
    """Для BM25: слова в нижньому регістрі, українські слова обрізаю до 6 літер, щоб «гуртожитку» і
    «гуртожиток» збігалися (грубий стемінг)."""
    words = re.findall(r"\w+", text.lower())
    return [w[:6] if re.match(r"[а-яіїєґʼ']", w) and len(w) > 6 else w for w in words]


class Index:
    def __init__(self, chunks, embedder):
        import faiss
        from rank_bm25 import BM25Okapi
        self.chunks = chunks
        self.embedder = embedder
        vectors = embedder.passages([c["embed_text"] for c in chunks])
        self.faiss = faiss.IndexFlatIP(vectors.shape[1])   # ембединги нормалізовані: скалярний добуток = косинус
        self.faiss.add(vectors)
        self.bm25 = BM25Okapi([tokenize(c["embed_text"]) for c in chunks])
        self.reranker = None

    def semantic(self, query, k=20):
        scores, ids = self.faiss.search(self.embedder.query(query)[None, :], k)
        return [int(i) for i in ids[0] if i >= 0]

    def lexical(self, query, k=20):
        scores = self.bm25.get_scores(tokenize(query))
        return [int(i) for i in np.argsort(-scores)[:k]]

    def hybrid(self, query, k=20, c=60):
        fused = {}
        for ranking in (self.semantic(query, k), self.lexical(query, k)):
            for rank, i in enumerate(ranking, start=1):
                fused[i] = fused.get(i, 0.0) + 1 / (c + rank)
        return sorted(fused, key=fused.get, reverse=True)[:k]

    def reranked(self, query, k=20, candidates=20):
        ids = self.hybrid(query, candidates)
        scores = self.reranker.predict([(query, self.chunks[i]["embed_text"]) for i in ids], show_progress_bar=False)
        return [ids[j] for j in np.argsort(-scores)][:k]


# ---------- метрики ретриву ----------

def first_hit_rank(index, ids, gold, evidence):
    for rank, i in enumerate(ids, start=1):
        c = index.chunks[i]
        if c["doc_id"] in gold and re.search(evidence, c["text"], re.I):
            return rank
    return None


def retrieval_metrics(index, method, benchmark, depth=10):
    ranks = [first_hit_rank(index, method(q["question"], depth), q["gold"], q["evidence"])
             for q in benchmark if q["gold"]]
    hit = lambda k: float(np.mean([r is not None and r <= k for r in ranks]))
    return {"hit@1": hit(1), "hit@3": hit(3), "hit@5": hit(5),
            "MRR": float(np.mean([1 / r if r else 0 for r in ranks]))}, ranks


# ---------- генерація ----------

REFUSAL = "У звітах немає відповіді."
SYSTEM_PROMPT = (
    "Ти асистент, що відповідає на питання про звіти студента з лабораторних робіт МАПЗ "
    "(проєкт OnniMart, вебсистема моніторингу цін). "
    "Відповідай лише на основі наданих фрагментів звітів, нічого не додавай від себе. "
    "Після кожного твердження вказуй у квадратних дужках номер фрагмента, на якому воно ґрунтується, наприклад [2]. "
    f"Якщо у фрагментах немає відповіді на питання, відповідай лише: «{REFUSAL}» "
    "Відповідай українською мовою, коротко, одним-трьома реченнями."
)


def format_context(index, ids):
    return "\n\n".join(f"[{n}] {index.chunks[i]['title']} › {index.chunks[i]['section']}\n{index.chunks[i]['text']}"
                       for n, i in enumerate(ids, start=1))


def build_messages(question, context, system=SYSTEM_PROMPT):
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"Фрагменти звітів:\n\n{context}\n\nПитання: {question}"}]


class Generator:
    """Gemma 4 E4B через llama-server з лаби 4 (OpenAI-сумісний API)."""

    def __init__(self, base_url="http://127.0.0.1:8081/v1", model="gemma-4-e4b"):
        from openai import OpenAI
        self.client = OpenAI(base_url=base_url, api_key="local")
        self.model = model
        self.tokens = {"prompt": 0, "completion": 0}

    def chat(self, messages, max_tokens=300):
        r = self.client.chat.completions.create(
            model=self.model, messages=messages, temperature=0, max_tokens=max_tokens,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}})
        if r.usage:
            self.tokens["prompt"] += r.usage.prompt_tokens
            self.tokens["completion"] += r.usage.completion_tokens
        return r.choices[0].message.content.strip()


def answer(index, generator, question, k=5, search="reranked", system=SYSTEM_PROMPT):
    ids = getattr(index, search)(question, k)
    text = generator.chat(build_messages(question, format_context(index, ids), system))
    cited = [int(n) for n in re.findall(r"\[(\d+)\]", text)]
    sources = [index.chunks[ids[n - 1]] for n in dict.fromkeys(cited) if 0 < n <= len(ids)]
    return {"question": question, "answer": text, "ids": ids, "cited": cited, "sources": sources}
