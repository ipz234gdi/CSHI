"""Перебирає налаштування llama-server і міряє кожне скриптом bench.py.

Для кожного варіанта скрипт запускає сервер, робить 8 запитів по 100 токенів від одного клієнта і вимикає сервер.
Результати зберігаються в tests/sweep_results.csv. Сервер перед запуском має бути вимкнений.

    pip install openai
    python tests/sweep.py
"""

import csv
import pathlib
import subprocess
import sys
import time

from table import print_table
from warmup_test import server_ready

TESTS = pathlib.Path(__file__).resolve().parent
OUTPUT = TESTS / "sweep_results.csv"
HOME = pathlib.Path.home()
LLAMA = HOME / "prism-llama" / "llama-server.exe"
MODELS = HOME / ".lmstudio" / "models"
MODEL = MODELS / "lmstudio-community/gemma-4-E4B-it-GGUF/gemma-4-E4B-it-Q4_K_M.gguf"
DRAFT = MODELS / "unsloth/gemma-4-E4B-it-GGUF/mtp-gemma-4-E4B-it-Q8_0.gguf"

ONE_SLOT = ["-np", "1", "-c", "4096"]


def mtp(tokens):
    return ONE_SLOT + ["--spec-type", "draft-mtp", "-md", str(DRAFT), "--spec-draft-n-max", str(tokens)]


CONFIGS = {
    "default": [],
    "np1_c4096": ONE_SLOT,
    "np1_t6": ONE_SLOT + ["-t", "6"],
    "np1_t16": ONE_SLOT + ["-t", "16"],
    "np1_ngl18": ONE_SLOT + ["-ngl", "18"],
    "np1_ngl26": ONE_SLOT + ["-ngl", "26"],
    "mtp1": mtp(1),
    "np1_mtp2": mtp(2),
    "np1_mtp3": mtp(3),
    "np1_mtp5": mtp(5),
    "mtp2_ngl21": mtp(2) + ["-ngl", "21"],
    "mtp2_ngl22": mtp(2) + ["-ngl", "22"],
    "mtp2_ngl24": mtp(2) + ["-ngl", "24"],
    "mtp2_t6": mtp(2) + ["-t", "6"],
    "mtp2_again": mtp(2),
}


def main():
    OUTPUT.unlink(missing_ok=True)
    for label, extra in CONFIGS.items():
        print(f"{label}: запускаю сервер", flush=True)
        server = subprocess.Popen([str(LLAMA), "-m", str(MODEL), "-a", "gemma-4-e4b", "--port", "8081", *extra],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(600):
                if server_ready() or server.poll() is not None:
                    break
                time.sleep(0.2)
            assert server_ready(), f"{label}: сервер не запустився"
            subprocess.run([sys.executable, str(TESTS / "bench.py"), "--base-url", "http://127.0.0.1:8081/v1",
                            "--model", "gemma-4-e4b", "--concurrency", "1", "--requests", "8", "--max-tokens", "100",
                            "--timeout", "120", "--reasoning-effort", "none", "--label", label,
                            "--output", str(OUTPUT)], check=True, capture_output=True)
        finally:
            server.kill()
            server.wait()
            time.sleep(3)

    with OUTPUT.open(encoding="utf-8") as file:
        rows = [{"варіант": r["label"], "TTFT p50, с": r["ttft_p50_s"], "токенів/с": r["tokens_per_s_per_user_p50"],
                 "throughput": r["throughput_tokens_per_s"]} for r in csv.DictReader(file)]
    print_table("Перебір налаштувань", rows)


if __name__ == "__main__":
    main()
