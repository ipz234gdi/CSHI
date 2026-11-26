"""Перевірка лабораторної роботи перед здачею.

    python check_lab.py --task умова.md --dir шлях/до/лаби

Що робить:
  1. читає умову й будує чекліст вимог (LLM, результат кешується);
  2. механічно перевіряє файли за точною структурою, ноутбуки, ваги, токени, git і GitHub;
  3. для вимог до змісту шукає потрібні місця у файлах і просить LLM оцінити, чи виконано;
  4. друкує звіт ✅ / ⚠️ / ❌ і зберігає його в runs/, а запуск — у runs/runs.jsonl.
"""

import argparse
import datetime as dt
import json
import pathlib
import sys
import time

import checks
import content
import extract
import llm
from task_text import load_task

HERE = pathlib.Path(__file__).parent
RUNS = HERE / "runs"
ICON = {"ok": "✅", "warn": "⚠️", "fail": "❌", "info": "ℹ️"}
SEMANTIC = {"content", "report", "question", "forbidden"}


def main():
    ap = argparse.ArgumentParser(description="Перевірка лаби перед здачею")
    ap.add_argument("--task", required=True, help="файл з умовою: .md, .txt, .html, .ipynb, .docx")
    ap.add_argument("--dir", required=True, help="папка з роботою")
    ap.add_argument("--no-llm", action="store_true", help="лише механічні перевірки (без моделі)")
    ap.add_argument("--offline", action="store_true", help="не перевіряти GitHub")
    ap.add_argument("--refresh", action="store_true", help="перебудувати чекліст, ігноруючи кеш")
    ap.add_argument("--checklist-only", action="store_true", help="лише показати чекліст вимог")
    ap.add_argument("--note", default="", help="примітка до запуску в лозі (напр. 'перед здачею')")
    ap.add_argument("--json", help="зберегти всі результати ще й у JSON (для eval_defects.py)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    started = time.time()
    _, req_text = load_task(args.task)
    work = checks.Work(args.dir)
    print(f"Умова: {args.task}\nРобота: {work.dir}\n")

    checklist, from_cache = {"title": "", "deadline": "", "submit_how": "", "items": []}, False
    use_llm = not args.no_llm
    if use_llm:
        problem = llm.check_server()
        if problem:
            print(f"⚠️  Модель недоступна ({llm.BASE_URL}): {problem}\n   Роблю лише механічні перевірки. Запусти llama-server або задай LLM_BASE_URL.\n")
            use_llm = False
    if use_llm:
        t = time.time()
        checklist, from_cache = extract.extract_checklist(req_text, refresh=args.refresh)
        print(f"Чекліст: {len(checklist['items'])} вимог ({'з кешу' if from_cache else f'{time.time() - t:.0f} с'})"
              f"{'; дедлайн ' + checklist['deadline'] if checklist['deadline'] else ''}")
        if args.checklist_only:
            for it in checklist["items"]:
                print(f"  {it['id']:>4} {it['type']:<9} {it['text']}")
            return

    if not use_llm:
        cached = extract.CACHE / f"checklist_{extract._key(req_text)}.json"
        if cached.exists():                # без моделі все одно беру чекліст з минулого запуску: файли й CSV перевіряє код
            checklist = json.loads(cached.read_text(encoding="utf-8"))
            print(f"Чекліст: {len(checklist['items'])} вимог (з кешу, без моделі)")

    results = []
    results += checks.check_files(work, checklist["items"])
    results += checks.check_notebooks(work)
    results += checks.check_hygiene(work, checklist["items"])
    results += checks.check_git(work, online=not args.offline)

    if use_llm:
        index = content.Index(content.collect_chunks(work))
        todo = [it for it in checklist["items"] if it["type"] in SEMANTIC]
        weights_done = any(r["id"] == "WEIGHTS" for r in results)
        for n, item in enumerate(todo, 1):
            if item["type"] == "forbidden" and weights_done:
                continue                   # заборону на ваги вже перевірено кодом, точніше за модель
            if item["quote"].rstrip().endswith(":"):
                continue                   # вступ до списку («Мій звіт:», «Структура файлів:»): його покривають пункти списку
            print(f"\r  змістовні перевірки: {n}/{len(todo)}", end="", flush=True)
            try:
                results.append(content.check_item(index, item))
            except llm.LLMError as e:
                results.append({"id": item["id"], "status": "warn", "text": item["text"], "detail": f"не вдалося перевірити: {e}"})
        print("\r" + " " * 40 + "\r", end="")
        for it in checklist["items"]:
            if it["type"] == "submit":
                results.append({"id": it["id"], "status": "info", "text": it["text"], "detail": "зробити вручну при здачі"})

    elapsed = time.time() - started
    report = render(args, work, checklist, results, elapsed)
    print(report["console"])
    save(args, work, checklist, results, elapsed, report["markdown"])
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps({"seconds": round(elapsed, 1), "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")


def render(args, work, checklist, results, elapsed):
    counts = {s: sum(1 for r in results if r["status"] == s) for s in ICON}
    lines, md = [], []
    head = f"{checklist.get('title') or pathlib.Path(args.task).stem} — {work.dir.name}"
    md += [f"# Перевірка: {head}", "", f"Дата: {dt.datetime.now():%d.%m.%Y %H:%M}, тривалість {elapsed:.0f} с, модель `{llm.MODEL}`", "",
           f"✅ {counts['ok']} · ⚠️ {counts['warn']} · ❌ {counts['fail']} · ℹ️ {counts['info']}", "",
           "| | ID | Вимога | Результат | Де |", "|---|---|---|---|---|"]
    order = {"fail": 0, "warn": 1, "ok": 2, "info": 3}
    for r in sorted(results, key=lambda r: order[r["status"]]):
        lines.append(f"{ICON[r['status']]} {r['id']:>7}  {r['text'][:90]}\n            {r['detail']}" + (f"\n            ↳ {r['source']}" if r.get("source") else ""))
        md.append(f"| {ICON[r['status']]} | {r['id']} | {r['text'].replace('|', '/')} | {r['detail'].replace('|', '/')} | {r.get('source', '').replace('|', '/')} |")
    summary = f"\n✅ {counts['ok']}  ⚠️ {counts['warn']}  ❌ {counts['fail']}   за {elapsed:.0f} с"
    if llm.stats["calls"]:
        summary += f", викликів моделі {llm.stats['calls']}, токенів {llm.stats['prompt_tokens'] + llm.stats['completion_tokens']}"
    return {"console": "\n".join(lines) + "\n" + summary, "markdown": "\n".join(md) + "\n"}


def save(args, work, checklist, results, elapsed, markdown):
    RUNS.mkdir(exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"{stamp}_{work.dir.name}"
    (RUNS / f"{name}.md").write_text(markdown, encoding="utf-8")
    record = {
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "task": str(pathlib.Path(args.task).name),
        "dir": str(work.dir),
        "note": args.note,
        "seconds": round(elapsed, 1),
        "items": len(checklist["items"]),
        "ok": sum(r["status"] == "ok" for r in results),
        "warn": sum(r["status"] == "warn" for r in results),
        "fail": sum(r["status"] == "fail" for r in results),
        "fails": [f"{r['id']}: {r['text'][:80]} — {r['detail'][:120]}" for r in results if r["status"] == "fail"],
        "llm": dict(llm.stats),
        "model": llm.MODEL,
        "report": f"runs/{name}.md",
    }
    with open(RUNS / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"Звіт: {RUNS / (name + '.md')}")


if __name__ == "__main__":
    main()
