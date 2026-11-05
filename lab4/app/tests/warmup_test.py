"""Порівнює холодну модель із прогрітою.

Скрипт кілька разів запускає start_server.bat і міряє час завантаження моделі. Після кожного запуску йде
5 запитів, як у застосунку: перший вважається холодним, решта прогрітими. Тексти щоразу зсуваються, тому кожен
із них побуває холодним, і різниця не залежить від довжини тексту. Сервер перед запуском має бути вимкнений.

    pip install openai
    python tests/warmup_test.py --rounds 5

Результати кожного запиту зберігаються в tests/warmup_results.csv.
"""

import argparse
import csv
import json
import pathlib
import statistics
import subprocess
import time
import urllib.request

from openai import OpenAI

from quality_check import CONFIG, TEXTS
from table import print_table

APP_DIR = pathlib.Path(__file__).resolve().parent.parent
OUTPUT = APP_DIR / "tests" / "warmup_results.csv"
SERVER = "http://127.0.0.1:8081"
MODEL = "gemma-4-e4b"
TEXTS_PER_ROUND = 5


def server_ready():
    try:
        with urllib.request.urlopen(f"{SERVER}/health", timeout=2) as response:
            return response.status == 200
    except OSError:
        return False


def start_server():
    """Запускає сервер і повертає процес та час до готовності."""
    assert not server_ready(), "Спочатку вимкни сервер, інакше модель уже прогріта"
    start = time.perf_counter()
    process = subprocess.Popen(["cmd", "/c", ".\\start_server.bat"], cwd=APP_DIR,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while not server_ready():
        assert process.poll() is None, "Сервер не запустився"
        assert time.perf_counter() - start < 300, "Сервер не запустився за 5 хвилин"
        time.sleep(0.1)
    return process, time.perf_counter() - start


def stop_server(process):
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    process.wait()
    time.sleep(3)  # щоб відеопамʼять встигла звільнитись


def ask(client, text):
    """Один запит зі стрімінгом; повертає час до першого токена, токени, швидкість і повний час."""
    start = time.perf_counter()
    first = None
    tokens = 0
    stream = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": CONFIG["system"]},
                  {"role": "user", "content": f"<text>\n{text}\n</text>"}],
        temperature=CONFIG["temperature"],
        max_tokens=CONFIG["max_tokens"],
        seed=1,
        stream=True,
        stream_options={"include_usage": True},
        response_format={"type": "json_schema", "json_schema": {"name": "cards", "schema": CONFIG["schema"]}},
        extra_body={"reasoning_effort": "none"},
    )
    for chunk in stream:
        if chunk.usage:
            tokens = chunk.usage.completion_tokens
        if chunk.choices and chunk.choices[0].delta.content and first is None:
            first = time.perf_counter()
    end = time.perf_counter()
    return first - start, tokens, (tokens - 1) / (end - first), end - start


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()

    client = OpenAI(base_url=f"{SERVER}/v1", api_key="local", timeout=600)
    texts = TEXTS[:TEXTS_PER_ROUND]
    rows = []
    for round_number in range(args.rounds):
        process, load_s = start_server()
        print(f"Запуск {round_number + 1}: модель завантажилась за {load_s:.1f} с", flush=True)
        try:
            for index in range(TEXTS_PER_ROUND):
                name, text = texts[(round_number + index) % TEXTS_PER_ROUND]
                ttft, tokens, speed, total = ask(client, text)
                state = "холодна" if index == 0 else "прогріта"
                rows.append({"запуск": round_number + 1, "запит": index + 1, "стан": state, "текст": name,
                             "завантаження_с": round(load_s, 2), "ttft_с": round(ttft, 3), "токенів": tokens,
                             "токенів_за_с": round(speed, 1), "повний_час_с": round(total, 2)})
                print(f"  {state}, {name}: TTFT {ttft:.2f} с, {speed:.1f} токенів/с, {total:.1f} с", flush=True)
        finally:
            stop_server(process)

    with OUTPUT.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    summary = []
    for state in ("холодна", "прогріта"):
        part = [r for r in rows if r["стан"] == state]
        summary.append({"стан": state, "запитів": len(part),
                        "TTFT, с": statistics.median(r["ttft_с"] for r in part),
                        "токенів/с": statistics.median(r["токенів_за_с"] for r in part),
                        "повний час, с": statistics.median(r["повний_час_с"] for r in part)})
    print_table("Холодна модель проти прогрітої, медіани", summary)


if __name__ == "__main__":
    main()
