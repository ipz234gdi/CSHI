"""Друкує в термінал таблиці для відповідей на питання 0.1, числа беруться з виводів ноутбука.

    pip install sacrebleu
    python tests/answer_outputs.py 2

Номер це питання: 2, 5, 7, 13 або 17. Для питання 5 метрики рахуються тут же через sacrebleu.
"""

import json
import pathlib
import re
import sys

from table import print_table

NOTEBOOK = pathlib.Path(__file__).resolve().parents[2] / "local_models_demo.ipynb"
NUMBER = r"-?\d+(?:\.\d+)?"


def cell_output(start, kind):
    """Повертає вивід клітинки, код якої починається зі start, і перший блок із потрібним словом."""
    cells = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    cell = next(c for c in cells if "".join(c["source"]).startswith(start))
    for output in cell["outputs"]:
        text = "".join(output.get("text", output.get("data", {}).get("text/plain", [])))
        if kind in text:
            return text
    raise LookupError(start)


def rows_by_name(text, names):
    """Збирає числа рядка з усіх блоків таблиці pandas, бо широка таблиця друкується частинами."""
    values = {name: [] for name in names}
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0] in values:
            values[parts[0]] += [float(p) for p in parts[1:] if re.fullmatch(NUMBER, p)]
    return values


def question_2():
    values = rows_by_name(cell_output("chrf = evaluate.load", "перплексія"), ["fp16", "int8", "int4", "int2"])
    print_table("Питання 2: метрики від fp16 до int2", [
        {"варіант": name, "перплексія En": v[3], "перплексія Укр": v[4], "chrF": v[5], "BLEU": v[6]}
        for name, v in values.items()])


def question_5():
    import sacrebleu
    from sacrebleu.metrics import CHRF

    meeting = "Зустріч перенесли на четвер на третю годину."
    rain = "Завтра буде дощ, тож візьміть парасольку."
    pairs = [("копія еталона", "правильний", meeting, meeting),
             ("int8", "правильний", "Зустріч перенесли на четвер, о 15 годин.", meeting),
             ("int4", "неправильний", "Завтра буде дощ, тому взміть засіб.", rain)]
    chrf = CHRF()
    print_table("Питання 5: BLEU і chrF для окремих речень", [
        {"джерело": source, "зміст": meaning, "переклад": text,
         "BLEU": round(sacrebleu.corpus_bleu([text], [[reference]]).score, 1),
         "chrF": round(chrf.corpus_score([text], [[reference]]).score, 1)}
        for source, meaning, text, reference in pairs])


def question_7():
    text = cell_output("BASE_PROMPTS", "промпт")
    rows = [{"промпт": prompt.replace("\\n", " "), "відповідь Base-моделі": answer.strip()}
            for prompt, answer in re.findall(r"=== промпт: '(.*?)'\n(.*?)(?=\n\n|\Z)", text, re.S)]
    print_table("Питання 7: промпти для Base-моделі", rows)


def question_13():
    text = cell_output("import random", "осмислений")
    rows = []
    for name in ("осмислений текст", "ті самі слова, перемішані", "випадкові слова"):
        english, ukrainian = re.search(rf"{name}\s+({NUMBER})\s+({NUMBER})", text).groups()
        rows.append({"текст": name, "English": float(english), "Українська": float(ukrainian)})
    print_table("Питання 13: перплексія fp16 на різних текстах", rows)


def question_17():
    values = rows_by_name(cell_output("SMALL_MODEL_ID", "памʼять моделі"), ["fp16", "int8", "int4", "int2"])
    print_table("Питання 17: квантизація на 1.7B і 4B", [
        {"варіант": name, "1.7B En": v[1], "1.7B Укр": v[2], "1.7B chrF": v[3],
         "4B En": v[5], "4B Укр": v[6], "4B chrF": v[7]}
        for name, v in values.items()])


QUESTIONS = {"2": question_2, "5": question_5, "7": question_7, "13": question_13, "17": question_17}

if __name__ == "__main__":
    QUESTIONS[sys.argv[1]]()
