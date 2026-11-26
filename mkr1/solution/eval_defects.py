"""Оцінка на внесених дефектах: беру справжню здану лабу, ламаю її відомим способом і дивлюсь, чи скрипт це помітить.

    python eval_defects.py                  # усі дефекти з eval/defects.json
    python eval_defects.py --only lab09     # лише одна лаба

Для кожної лаби:
  1. копіюю у тимчасову папку лише файли, які бачить git (без ігнорованих ваг), роблю git init і коміт;
  2. проганяю check_lab.py на чистій копії, це базовий рівень (там можуть бути справжні недоліки);
  3. для кожного дефекту роблю свіжу копію, ламаю, комічу (крім дефекту «незакомічено») і проганяю ще раз;
  4. дефект «спійманий», якщо зʼявився новий ❌/⚠️, який стосується саме його (регулярний вираз expect);
     інші нові ❌/⚠️ рахую як шум.
Результат: eval/defects_result.md і eval/defects_result.json.
"""

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).parent
EVAL = HERE / "eval"
FAKE_TOKEN = "hf" + "_" + "Xq7" * 12      # вигаданий, лише формат; у репозиторії зібраний рядок не лежить


def git(args, cwd):
    return subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")


def copy_tracked(src, dst):
    """Копіює лише те, що потрапило б у репозиторій: відстежувані файли й нові неігноровані."""
    src = pathlib.Path(src).resolve()
    top = git(["rev-parse", "--show-toplevel"], src).stdout.strip()
    if top:
        names = git(["ls-files", "-co", "--exclude-standard", "-z", "--", "."], src).stdout.split("\0")
    else:
        names = [p.relative_to(src).as_posix() for p in src.rglob("*") if p.is_file()]
    for n in filter(None, names):
        if (src / n).is_file():
            (dst / n).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / n, dst / n)


def commit_all(d):
    git(["init", "-q"], d)
    git(["add", "-A"], d)
    git(["-c", "user.name=eval", "-c", "user.email=eval@local", "commit", "-qm", "snapshot"], d)


def drop_md_section(text, heading):
    """Вирізає розділ markdown від заголовка, що збігається з heading, до наступного заголовка того ж чи вищого рівня."""
    lines, out, skip_level = text.splitlines(keepends=True), [], None
    for line in lines:
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m and skip_level is not None and len(m.group(1)) <= skip_level:
            skip_level = None
        if m and skip_level is None and re.search(heading, m.group(2)):
            skip_level = len(m.group(1))
            continue
        if skip_level is None:
            out.append(line)
    if len(out) == len(lines):
        raise ValueError(f"розділ «{heading}» не знайдено")
    return "".join(out)


def apply(d, op):
    kind, *a = op
    p = d / a[0]
    if kind == "delete":
        p.unlink()
    elif kind == "rename":
        p.rename(d / a[1])
    elif kind == "drop_section":
        p.write_text(drop_md_section(p.read_text(encoding="utf-8"), a[1]), encoding="utf-8")
    elif kind == "add_file":
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as f:
            f.truncate(int(float(a[1]) * 2**20))
    elif kind == "append":
        with open(p, "a", encoding="utf-8") as f:
            f.write(a[1].replace("{FAKE_TOKEN}", FAKE_TOKEN))
    elif kind == "replace":
        t = p.read_text(encoding="utf-8")
        if a[1] not in t:
            raise ValueError(f"у {a[0]} немає «{a[1][:40]}»")
        p.write_text(t.replace(a[1], a[2]), encoding="utf-8")
    elif kind == "csv_head":
        rows = p.read_text(encoding="utf-8").splitlines(keepends=True)
        p.write_text("".join(rows[: int(a[1]) + 1]), encoding="utf-8")
    elif kind == "nb_clear_outputs":
        nb = json.loads(p.read_text(encoding="utf-8"))
        for c in nb["cells"]:
            if c.get("cell_type") == "code":
                c["outputs"], c["execution_count"] = [], None
        p.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    elif kind == "nb_drop_cells":
        nb = json.loads(p.read_text(encoding="utf-8"))
        before = len(nb["cells"])
        nb["cells"] = [c for c in nb["cells"] if not re.search(a[1], "".join(c.get("source", [])))]
        if len(nb["cells"]) == before:
            raise ValueError(f"у {a[0]} немає клітинок за «{a[1]}»")
        p.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        raise ValueError(f"невідома операція {kind}")


def run_check(task, d, out_json, note):
    cmd = [sys.executable, str(HERE / "check_lab.py"), "--task", str(task), "--dir", str(d), "--offline", "--json", str(out_json), "--note", note]
    subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    return json.loads(pathlib.Path(out_json).read_text(encoding="utf-8"))


def bad(results):
    return {(r["id"], r["text"]): r for r in results if r["status"] in ("fail", "warn")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=str(EVAL / "defects.json"))
    ap.add_argument("--only", help="лише лаба з цим ключем")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    spec = json.loads(pathlib.Path(args.spec).read_text(encoding="utf-8"))
    base = (HERE / spec.get("root", ".")).resolve()
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="labdefects_"))
    rows = []
    for lab in spec["labs"]:
        if args.only and lab["key"] != args.only:
            continue
        task, src = base / lab["task"], base / lab["dir"]
        clean_dir = tmp / lab["key"] / "clean" / src.name
        clean_dir.mkdir(parents=True)
        copy_tracked(src, clean_dir)
        for op in lab.get("prep", []):     # напр. перейменувати файли за умовою, щоб старе відхилення не ховало нові
            apply(clean_dir, op)
        commit_all(clean_dir)
        t = time.time()
        clean = run_check(task, clean_dir, tmp / f"{lab['key']}_clean.json", f"eval: {lab['key']} чиста копія")
        print(f"{lab['key']}: чиста копія, {len(bad(clean['results']))} ❌/⚠️, {time.time() - t:.0f} с")
        clean_bad = bad(clean["results"])
        for df in lab["defects"]:
            d = tmp / lab["key"] / df["id"] / src.name
            d.mkdir(parents=True)
            copy_tracked(src, d)
            for op in lab.get("prep", []):
                apply(d, op)
            commit_all(d)
            for op in df["ops"]:
                apply(d, op)
            if not df.get("uncommitted"):
                git(["add", "-A"], d)
                git(["-c", "user.name=eval", "-c", "user.email=eval@local", "commit", "-qm", "defect"], d)
            res = run_check(task, d, tmp / f"{lab['key']}_{df['id']}.json", f"eval: {lab['key']} {df['id']}")
            new = [r for k, r in bad(res["results"]).items()
                   if k not in clean_bad or (clean_bad[k]["status"] == "warn" and r["status"] == "fail")]
            hit = [r for r in new if re.search(df["expect"], f"{r['text']} {r['detail']} {r.get('source', '')}", re.I)]
            noise = [r for r in new if r not in hit]
            row = {"lab": lab["key"], "id": df["id"], "kind": df["kind"], "desc": df["desc"], "caught": bool(hit),
                   "by": [f"{r['id']} {r['status']}: {r['text'][:70]} — {r['detail'][:90]}" for r in hit],
                   "noise": [f"{r['id']} {r['status']}: {r['text'][:70]}" for r in noise], "seconds": res["seconds"]}
            rows.append(row)
            print(f"  {'✅' if hit else '❌'} {df['id']:<14} {df['desc'][:60]}  ({res['seconds']:.0f} с, шум {len(noise)})")

    EVAL.mkdir(exist_ok=True)
    old = EVAL / "defects_result.json"
    if args.only and old.exists():         # прогін однієї лаби: решту рядків беру з попереднього результату
        keep = [r for r in json.loads(old.read_text(encoding="utf-8")) if r["lab"] != args.only]
        rows = [r for r in keep if r["lab"] < args.only] + rows + [r for r in keep if r["lab"] > args.only]
    (EVAL / "defects_result.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    write_md(rows)
    shutil.rmtree(tmp, ignore_errors=True)


def write_md(rows):
    caught = sum(r["caught"] for r in rows)
    md = ["# Внесені дефекти: що скрипт помітив", "",
          f"Спіймано **{caught} з {len(rows)}** ({100 * caught / max(len(rows), 1):.0f}%), "
          f"нових хибних тривог разом {sum(len(r['noise']) for r in rows)}, середній час прогону {sum(r['seconds'] for r in rows) / max(len(rows), 1):.0f} с.", ""]
    kinds = {}
    for r in rows:
        kinds.setdefault(r["kind"], []).append(r["caught"])
    md += ["| Тип дефекту | Спіймано |", "|---|---|"] + [f"| {k} | {sum(v)}/{len(v)} |" for k, v in kinds.items()] + [""]
    md += ["| Лаба | Дефект | Спіймано | Чим | Шум |", "|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['lab']} | {r['desc']} | {'✅' if r['caught'] else '❌'} | {'<br>'.join(r['by']).replace('|', '/') or '-'} | {len(r['noise'])} |")
    (EVAL / "defects_result.md").write_text("\n".join(md) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
