"""Веб-інтерфейс до RAG над моїми звітами МАПЗ.

    python rag_app.py            # відкриває http://127.0.0.1:7860

Потрібен llama-server з Gemma 4 E4B на порту 8081 (як у лабі 4). Ембедер і reranker працюють на CPU,
ембединги фрагментів беруться з кешу cache/, який створює rag_project.ipynb (або рахуються при першому запуску).
"""

import gradio as gr
from sentence_transformers import CrossEncoder

import rag_core as R

embedder = R.Embedder("Qwen/Qwen3-Embedding-0.6B", device="cpu")
index = R.Index(R.split_corpus(R.load_corpus(), 500, 80, context="short"), embedder)
index.reranker = CrossEncoder("BAAI/bge-reranker-v2-m3", device="cpu")
generator = R.Generator()

EXAMPLES = [
    "Який стиль архітектури обрано в ADR-001?",
    "Чому тест TC-16 впаде на поточному коді?",
    "Скільки станів на діаграмі станів картки мережі?",
    "Скільки коштує оренда VPS для OnniMart на місяць?",
]


def ask(question, k):
    if not question.strip():
        return "", ""
    result = R.answer(index, generator, question, k=int(k))
    blocks = []
    for n, i in enumerate(result["ids"], start=1):
        c = index.chunks[i]
        mark = "✅ цитується" if n in result["cited"] else ""
        quote = " ".join(c["text"].split())[:350]
        blocks.append(f"**[{n}] {c['title']} › {c['section'].split(' › ')[-1]}** {mark}\n\n> {quote}…")
    return f"### Відповідь\n\n{result['answer']}", "### Знайдені фрагменти\n\n" + "\n\n".join(blocks)


with gr.Blocks(title="RAG: мої звіти МАПЗ") as demo:
    gr.Markdown("## Питання до моїх звітів з МАПЗ (OnniMart)\nВідповідь будується лише з фрагментів звітів, "
                "номер у квадратних дужках — фрагмент-джерело зі списку нижче.")
    with gr.Row():
        question = gr.Textbox(label="Питання", scale=4, placeholder="Наприклад: чому обрано модульний моноліт?")
        k = gr.Slider(1, 15, value=8, step=1, label="Фрагментів у контексті", scale=1)
    button = gr.Button("Запитати", variant="primary")
    answer = gr.Markdown()
    sources = gr.Markdown()
    gr.Examples(EXAMPLES, inputs=question)
    button.click(ask, [question, k], [answer, sources])
    question.submit(ask, [question, k], [answer, sources])

if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", server_port=7860)
