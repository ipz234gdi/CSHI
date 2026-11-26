"""Перекладає частину англійського MASSIVE українською, зберігаючи розмітку параметрів.

Джерело: Amazon MASSIVE 1.1, en-US, ліцензія CC BY 4.0 (https://github.com/alexa/massive).
Переклад робить локальна Gemma 4 E4B через llama-server (lab4/app/start_server.bat, порт 8081).

    python translate_massive.py шлях/до/en-US.jsonl

Розмітка `[time : five am]` має лишитись у перекладі з тією самою назвою параметра: `[time : пʼятій ранку]`.
Переклади, де розмітка зламалась, відкидаються. Скрипт можна перезапускати: готові id пропускаються.
"""

import json
import pathlib
import random
import re
import sys
import time
import urllib.request
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")

HERE = pathlib.Path(__file__).resolve().parent
URL = "http://127.0.0.1:8081/v1/chat/completions"
SIZES = {"train": 3300, "dev": 330, "test": 770}  # трохи більше, ніж треба: частина перекладів відпаде
OUT_NAME = {"train": "train", "dev": "validation", "test": "test"}
BATCH = 8
SLOT = re.compile(r"\[(\w+) : ([^\[\]]+?)\]")

SYSTEM = """You translate voice assistant commands from English into natural spoken Ukrainian.
Rules:
- Keep every annotation in the form [slot_name : value]. Never translate or change slot_name, translate only the value.
- Keep the same number of annotations with the same slot names. Do not add new brackets.
- Inflect the value so the sentence is grammatical Ukrainian, for example "о [time : сьомій ранку]".
- Names of people, songs, apps and brands stay as they are. The wake word "olly" stays "оллі".
- Use informal "ти". Write lowercase without a final period, like a spoken command.
- Answer with the numbered list only, one line per input, the same numbers."""

EXAMPLE_IN = """1. wake me up at [time : five am] [date : this week]
2. olly quiet
3. what's the weather like in [place_name : london] [date : tomorrow]"""
EXAMPLE_OUT = """1. розбуди мене о [time : пʼятій ранку] [date : цього тижня]
2. оллі тихо
3. яка погода в [place_name : лондоні] [date : завтра]"""


def ask(lines, temperature):
    numbered = "\n".join(f"{i}. {line}" for i, line in enumerate(lines, 1))
    body = {
        "model": "gemma-4-e4b",
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": EXAMPLE_IN},
            {"role": "assistant", "content": EXAMPLE_OUT},
            {"role": "user", "content": numbered},
        ],
        "temperature": temperature,
        "max_tokens": 60 * len(lines),
        "reasoning_effort": "none",
        "chat_template_kwargs": {"enable_thinking": False},
    }
    request = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        text = json.load(response)["choices"][0]["message"]["content"]
    answers = {}
    for line in text.splitlines():
        match = re.match(r"\s*(\d+)[.)]\s*(.+)", line)
        if match:
            answers[int(match.group(1))] = match.group(2).strip()
    return [answers.get(i) for i in range(1, len(lines) + 1)]


def check(source, translated):
    """Повертає причину відмови або None, якщо переклад придатний."""
    if not translated:
        return "немає відповіді"
    if translated.count("[") != translated.count("]"):
        return "зламані дужки"
    if Counter(s for s, _ in SLOT.findall(source)) != Counter(s for s, _ in SLOT.findall(translated)):
        return "інші параметри"
    plain = SLOT.sub(r"\2", translated)
    if "[" in plain or not re.search("[а-яіїєґ]", plain.lower()):
        return "не українською"
    return None


def to_example(row, translated):
    slots = {}
    for name, value in SLOT.findall(translated):
        value = value.strip()
        slots[name] = value if name not in slots else f"{slots[name]}; {value}"
    return {"id": row["id"], "utt": SLOT.sub(lambda m: m.group(2).strip(), translated),
            "annot_utt": translated, "scenario": row["scenario"], "intent": row["intent"],
            "slots": slots, "en_annot_utt": row["annot_utt"]}


def main():
    rows = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8")]
    random.seed(42)
    rejected = Counter()
    for partition, size in SIZES.items():
        pool = [r for r in rows if r["partition"] == partition]
        random.shuffle(pool)
        if partition == "train":  # щоб кожен намір точно потрапив у тренування
            first = {}
            for r in pool:
                first.setdefault(r["intent"], r)
            pool = list(first.values()) + [r for r in pool if r is not first[r["intent"]]]
        chosen = pool[:size]
        out = HERE / f"massive_uk_{OUT_NAME[partition]}.jsonl"
        done = {json.loads(l)["id"] for l in out.open(encoding="utf-8")} if out.exists() else set()
        todo = [r for r in chosen if r["id"] not in done]
        print(f"{partition}: усього {len(chosen)}, уже є {len(done)}, перекладаю {len(todo)}")
        start = time.time()
        with out.open("a", encoding="utf-8") as file:
            for i in range(0, len(todo), BATCH):
                batch = todo[i:i + BATCH]
                answers = ask([r["annot_utt"] for r in batch], 0.2)
                for row, answer in zip(batch, answers):
                    reason = check(row["annot_utt"], answer)
                    if reason:
                        answer = ask([row["annot_utt"]], 0.6)[0]
                        reason = check(row["annot_utt"], answer)
                    if reason:
                        rejected[reason] += 1
                        continue
                    file.write(json.dumps(to_example(row, answer), ensure_ascii=False) + "\n")
                file.flush()
                left = (time.time() - start) / (i + len(batch)) * (len(todo) - i - len(batch))
                print(f"  {i + len(batch)}/{len(todo)}, відкинуто {sum(rejected.values())}, лишилось ~{left / 60:.0f} хв", flush=True)
    print("Відкинуто:", dict(rejected))


if __name__ == "__main__":
    main()
