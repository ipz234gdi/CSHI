"""Збирає результати всіх тестів в одне зведення tests/RESULTS.md, модель для цього не потрібна.

    python tests/summarize.py
"""

import csv
import json
import pathlib
import re
import statistics

from table import md_table, print_table

TESTS = pathlib.Path(__file__).resolve().parent
LAB_DIR = TESTS.parent.parent
OUTPUT = TESTS / "RESULTS.md"

SWEEP_NAMES = {
    "default": "Без змін", "np1_c4096": "1 слот, контекст 4096", "np1_t6": "1 слот, 6 потоків",
    "np1_t16": "1 слот, 16 потоків", "np1_ngl18": "1 слот, 18 шарів на GPU", "np1_ngl26": "1 слот, 26 шарів на GPU",
    "mtp1": "draft-mtp, 1 токен", "np1_mtp2": "draft-mtp, 2 токени", "np1_mtp3": "draft-mtp, 3 токени",
    "np1_mtp5": "draft-mtp, 5 токенів", "mtp2_ngl21": "draft-mtp 2, 21 шар", "mtp2_ngl22": "draft-mtp 2, 22 шари",
    "mtp2_ngl24": "draft-mtp 2, 24 шари", "mtp2_t6": "draft-mtp 2, 6 потоків", "mtp2_again": "draft-mtp 2, повторний замір",
}


def read_csv(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def median(rows, key):
    return round(statistics.median(float(r[key]) for r in rows), 2)


def bench_table():
    return [{"Мітка": r["label"], "Модель": r["model"], "Клієнтів": r["concurrency"], "Помилок": r["errors"],
             "TTFT p50, с": r["ttft_p50_s"], "TTFT p95, с": r["ttft_p95_s"],
             "Токенів/с на користувача": r["tokens_per_s_per_user_p50"], "Throughput": r["throughput_tokens_per_s"]}
            for r in read_csv(LAB_DIR / "bench_results.csv")]


def sweep_table():
    rows = sorted(read_csv(TESTS / "sweep_results.csv"), key=lambda r: -float(r["tokens_per_s_per_user_p50"]))
    return [{"Місце": place, "Налаштування": SWEEP_NAMES.get(r["label"], r["label"]), "TTFT p50, с": r["ttft_p50_s"],
             "Токенів/с": r["tokens_per_s_per_user_p50"], "Throughput": r["throughput_tokens_per_s"]}
            for place, r in enumerate(rows, 1)]


def warmup_tables():
    rows = read_csv(TESTS / "warmup_results.csv")
    states = [{"Стан": state, "Запитів": len(part), "TTFT, с": median(part, "ttft_с"),
               "Токенів/с": median(part, "токенів_за_с"), "Повний час, с": median(part, "повний_час_с")}
              for state in ("холодна", "прогріта") if (part := [r for r in rows if r["стан"] == state])]
    positions = [{"Запит після запуску": n, "TTFT, с": median(part, "ttft_с"), "Токенів/с": median(part, "токенів_за_с")}
                 for n in sorted({r["запит"] for r in rows}) if (part := [r for r in rows if r["запит"] == n])]
    loads = [{"Запуск": r["запуск"], "Завантаження моделі, с": r["завантаження_с"]} for r in rows if r["запит"] == "1"]
    return states, positions, loads


def quality_rows():
    """Дістає показники кожної відповіді зі збережених файлів tests/quality."""
    rows = []
    for path in sorted((TESTS / "quality").glob("*.md")):
        label, model = path.stem.split("_", 1)
        for section in path.read_text(encoding="utf-8").split("\n## ")[1:]:
            name = section.split("\n", 1)[0]
            seconds, tokens, reason, valid = re.search(
                r"Час ([\d.]+) с, токенів (\d+), finish_reason (\w+), валідний JSON: (\w+)", section).groups()
            answer = re.search(r"```json\n(.*?)\n```", section, re.S).group(1)
            data = json.loads(answer) if valid == "так" else {}
            rows.append({"мітка": label, "модель": model, "текст": name, "час_с": float(seconds), "токенів": int(tokens),
                         "кінець": reason, "валідний_json": valid, "карток": len(data.get("cards", [])),
                         "правил": len(data.get("rules", []))})
    return rows


def quality_table(rows):
    groups = sorted({(r["мітка"], r["модель"]) for r in rows})
    table = []
    for label, model in groups:
        part = [r for r in rows if r["мітка"] == label and r["модель"] == model]
        table.append({"Мітка": label, "Модель": model, "Текстів": len(part),
                      "Валідний JSON": sum(r["валідний_json"] == "так" for r in part),
                      "Усього часу, с": round(sum(r["час_с"] for r in part), 1),
                      "Токенів": sum(r["токенів"] for r in part), "Карток": sum(r["карток"] for r in part),
                      "Правил": sum(r["правил"] for r in part)})
    return table


def main():
    bench, sweep = bench_table(), sweep_table()
    states, positions, loads = warmup_tables()
    answers = quality_rows()
    quality = quality_table(answers)
    scenarios = read_csv(TESTS / "scenarios_results.csv")

    with (TESTS / "quality" / "summary.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=answers[0].keys())
        writer.writeheader()
        writer.writerows(answers)

    sections = [
        ("1. Швидкість до й після оптимізації", "Дані з `bench_results.csv`.", [bench]),
        ("2. Перебір налаштувань", "Дані з `tests/sweep_results.csv`, один клієнт, 8 запитів, найшвидші вгорі.", [sweep]),
        ("3. Холодна модель проти прогрітої",
         "Дані з `tests/warmup_results.csv`. Холодним вважається перший запит після запуску сервера, значення це медіани.",
         [states, positions, loads]),
        ("4. Якість відповідей", "Дані з `tests/quality`, показники кожної відповіді є в `tests/quality/summary.csv`.", [quality]),
        ("5. Сценарії застосунку", "Дані з `tests/scenarios_results.csv`, сценарії проходять у браузері.", [scenarios]),
    ]
    text = ["# Результати тестів\n\nФайл створює `tests/summarize.py`, вручну його не редагую.\n"]
    for title, note, tables in sections:
        text.append(f"## {title}\n\n{note}\n")
        for table in tables:
            text.append(md_table(table))
            print_table(title, table)
    OUTPUT.write_text("\n".join(text), encoding="utf-8")
    print(f"\nЗведення збережено: {OUTPUT}")


if __name__ == "__main__":
    main()
