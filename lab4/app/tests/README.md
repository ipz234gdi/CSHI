# Тести й заміри

Усі результати зведені в [RESULTS.md](RESULTS.md). Команди запускаються з папки `app`. Для вимірювань потрібен Python 3.10+ і `pip install openai`, а сервер моделі вимикай, якщо в таблиці не сказано інше, бо скрипти запускають його самі.

| Тест | Що перевіряє | Команда | Результат |
|---|---|---|---|
| `bench.py` | TTFT і швидкість на 1, 2 і 4 клієнтах, скрипт із демо-матеріалів лекції 5, сервер запускаю сам | `python tests/bench.py --base-url http://127.0.0.1:8081/v1 --model gemma-4-e4b --concurrency 1 2 4 --requests 8 --max-tokens 100 --timeout 600 --reasoning-effort none --label after --output ../bench_results.csv` | `../bench_results.csv` |
| `sweep.py` | Який варіант налаштувань сервера найшвидший | `python tests/sweep.py` | `sweep_results.csv` |
| `warmup_test.py` | Чим холодна модель відрізняється від прогрітої | `python tests/warmup_test.py --rounds 5` | `warmup_results.csv` |
| `quality_check.py` | Якість відповідей на 10 текстах, сервер запускаю сам | `python tests/quality_check.py --model gemma-4-e4b --label after` | `quality/*.md` |
| `scenarios.py` | Шість сценаріїв у браузері, записує відео | `python tests/scenarios.py` | `scenarios_results.csv`, `../demo/` |
| `gguf_meta.py` | Дані моделі для розрахунку | `python tests/gguf_meta.py шлях/до/моделі.gguf` | вивід у термінал |
| `answer_outputs.py` | Таблиці для відповідей на питання 0.1, числа беруться з виводів ноутбука, потрібен `sacrebleu` | `python tests/answer_outputs.py 2` | знімки термінала в `../../demo/answers/` |
| `summarize.py` | Збирає все в одне зведення | `python tests/summarize.py` | `RESULTS.md`, `quality/summary.csv` |

## Звідки взялись дані

- Тексти для перевірки якості записані в `quality_check.py`, а `warmup_test.py` бере перші 5 із них.
- Промпти для `bench.py` вбудовані в сам скрипт.
- `table.py` друкує однакові таблиці для всіх тестів.
- `sweep_results.csv` я збирав двома запусками, потім обʼєднав їх у `sweep.py`, тому варіанти тут ті самі, а новий запуск перезапише файл.
- Тести квантизації запускались у Colab, вони є в `local_models_demo.ipynb`, а їхні таблиці лежать у `demo/colab`.
