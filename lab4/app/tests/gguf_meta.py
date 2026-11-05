"""Читає з GGUF-файлу дані для розрахунку: кількість параметрів, шарів і розмір ключа.

    python tests/gguf_meta.py шлях/до/моделі.gguf
"""

import struct
import sys

from table import print_table

FORMATS = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
WANTED = ("general.size", "general.name", "general.file", "block_count", "context_length", "embedding_length",
          "head_count", "key_length", "value_length", "expert", "quantiz")


def read_text(file):
    length = struct.unpack("<Q", file.read(8))[0]
    return file.read(length).decode("utf-8", "replace")


def read_value(file, kind):
    if kind == 8:
        return read_text(file)
    if kind == 9:
        item_kind, count = struct.unpack("<IQ", file.read(12))
        items = [read_value(file, item_kind) for _ in range(count)]
        return items if count < 8 else f"<масив {count}>"
    layout = "<" + FORMATS[kind]
    return struct.unpack(layout, file.read(struct.calcsize(layout)))[0]


def main():
    with open(sys.argv[1], "rb") as file:
        assert file.read(4) == b"GGUF", "Це не GGUF-файл"
        _, tensor_count, key_count = struct.unpack("<IQQ", file.read(20))
        rows = []
        for _ in range(key_count):
            key = read_text(file)
            value = read_value(file, struct.unpack("<I", file.read(4))[0])
            if any(word in key for word in WANTED):
                rows.append({"ключ": key, "значення": value})

        parameters = 0
        for _ in range(tensor_count):
            read_text(file)
            dimensions = struct.unpack("<I", file.read(4))[0]
            sizes = struct.unpack("<" + "Q" * dimensions, file.read(8 * dimensions))
            file.read(12)
            product = 1
            for size in sizes:
                product *= size
            parameters += product

    rows.append({"ключ": "тензорів", "значення": tensor_count})
    rows.append({"ключ": "параметрів, млрд", "значення": round(parameters / 1e9, 2)})
    print_table("Параметри моделі", rows)


if __name__ == "__main__":
    main()
