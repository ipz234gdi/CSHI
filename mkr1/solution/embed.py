"""Семантичні ембединги для пошуку: intfloat/multilingual-e5-small (118 млн параметрів, знає українську).

Рахую на CPU, бо GPU зайнята Gemma. Ембединги фрагментів кешую за хешем тексту,
тож повторна перевірка тієї самої лаби майже не витрачає часу.
Якщо модель не встановлена, пошук працює лише на BM25 (див. content.Index).
"""

import hashlib
import pathlib

import numpy as np

MODEL = "intfloat/multilingual-e5-small"
CACHE = pathlib.Path(__file__).parent / "cache" / "emb"
_model = None


def _load():
    global _model
    if _model is None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        torch.set_num_threads(max(1, (torch.get_num_threads() or 4)))
        tok = AutoTokenizer.from_pretrained(MODEL)
        net = AutoModel.from_pretrained(MODEL).eval()
        _model = (tok, net, torch)
    return _model


def _encode(texts, prefix):
    tok, net, torch = _load()
    out = []
    for i in range(0, len(texts), 16):
        batch = tok([prefix + t for t in texts[i:i + 16]], padding=True, truncation=True, max_length=512, return_tensors="pt")
        with torch.no_grad():
            h = net(**batch).last_hidden_state
        mask = batch["attention_mask"].unsqueeze(-1).float()
        v = (h * mask).sum(1) / mask.sum(1)              # середнє по токенах, як рекомендує картка e5
        out.append(torch.nn.functional.normalize(v, dim=-1).numpy())
    return np.vstack(out)


def passages(texts):
    """Ембединги фрагментів з кешем на диску."""
    CACHE.mkdir(parents=True, exist_ok=True)
    keys = [hashlib.sha1(t.encode("utf-8")).hexdigest() for t in texts]
    result, missing = {}, []
    for k, t in zip(keys, texts):
        f = CACHE / f"{k}.npy"
        if f.exists():
            result[k] = np.load(f)
        else:
            missing.append((k, t))
    if missing:
        vecs = _encode([t for _, t in missing], "passage: ")
        for (k, _), v in zip(missing, vecs):
            np.save(CACHE / f"{k}.npy", v)
            result[k] = v
    return np.vstack([result[k] for k in keys])


def query(text):
    return _encode([text], "query: ")[0]


def available():
    try:
        _load()
        return True
    except Exception:  # noqa: BLE001 — немає моделі чи бібліотеки: працюю без ембедингів
        return False
