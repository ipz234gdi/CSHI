"""Крок 2: механічні перевірки без LLM — файли, ноутбуки, ваги й токени, git і GitHub.

Кожна перевірка повертає словник {"id", "status", "text", "detail"}, де status:
  ok — виконано, fail — не виконано, warn — перевір сам, info — просто інформація.
"""

import json
import pathlib
import re
import subprocess
import urllib.error
import urllib.request

SKIP_DIRS = {".git", ".ipynb_checkpoints", "__pycache__", "node_modules", ".venv", "venv", "cache", "runs"}
WEIGHT_EXT = {".safetensors", ".bin", ".pt", ".pth", ".ckpt", ".gguf", ".onnx", ".h5", ".keras"}
TEXT_EXT = {".md", ".txt", ".py", ".ipynb", ".json", ".yaml", ".yml", ".env", ".ini", ".cfg", ".js", ".ts", ".sh", ".bat", ".ps1", ".toml"}
SECRET_RE = re.compile(r"hf_[A-Za-z0-9]{30,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9_\-]{32,}|AIza[0-9A-Za-z_\-]{35}")
BIG = 50 * 1024 * 1024


def git(args, cwd):
    """Запускає git і повертає (код, вивід); якщо git немає — (1, '')."""
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=30)
        if "dubious ownership" in (r.stderr or ""):
            return 2, "dubious"
        return r.returncode, r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def walk(root):
    for p in sorted(root.rglob("*")):
        if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            yield p


class Work:
    """Папка зі здачею і, якщо є, git-репозиторій навколо неї."""

    def __init__(self, path):
        self.dir = pathlib.Path(path).resolve()
        code, top = git(["rev-parse", "--show-toplevel"], self.dir)
        self.dubious = top == "dubious"
        self.repo = pathlib.Path(top).resolve() if code == 0 and top else None
        self.root = self.repo or self.dir.parent
        self._ignored = None

    def rel(self, p):
        return p.relative_to(self.root).as_posix()

    def ignored(self, paths):
        """Які з файлів git проігнорує (тобто вони не потраплять у репозиторій)."""
        if not self.repo or not paths:
            return set()
        # байти й -z: у текстовому режимі Windows дописує \r до кожного рядка, і git бачить «інші» шляхи
        r = subprocess.run(["git", "check-ignore", "-z", "--stdin"], cwd=self.repo,
                           input="\0".join(self.rel(p) for p in paths).encode("utf-8"), capture_output=True)
        return {x for x in r.stdout.decode("utf-8").split("\0") if x}


def resolve(work, path):
    """Повертає (status, detail) для вимоги «має бути файл path»."""
    raw = path.strip().strip("`")
    if raw.startswith("/"):
        base, rel = work.root, raw.lstrip("/")
        first = rel.split("/", 1)[0]
        if not work.repo and first == work.dir.name:
            base = work.dir.parent
    else:
        base, rel = work.dir, raw
    if "*" in rel:
        found = [p for p in base.glob(rel) if not p.name.startswith(".")]
        if found:
            return "ok", f"знайдено {len(found)}: " + ", ".join(work.rel(p) if work.root in p.parents else p.name for p in found[:4])
        folder = base / rel.split("*")[0]
        return "fail", f"папки {raw} немає або вона порожня" if not folder.exists() else f"у {raw} немає файлів"
    target = base / rel
    if target.exists():
        return "ok", work.rel(target) if work.root in target.parents else str(target)
    same = [p for p in walk(work.root if work.repo else work.dir) if p.name.lower() == target.name.lower()]
    if same:
        return "fail", f"файл є, але не там: {work.rel(same[0])}, а треба {raw}"
    return "fail", f"немає {raw}"


SAVE_RE = re.compile(r"збереж|файл|створ|додай|експорт|покладіть", re.I)
COUNT_RE = re.compile(r"(?:щонайменше|не менше|мінімум)\W{0,3}(\d+)", re.I)


def check_files(work, items):
    """Файли з умови. Беру шляхи не лише з пунктів типу file, а й з будь-якого пункту, де файл треба зберегти
    («…збережіть усі тест-кейси у файлі Лаб10_тест_кейси.csv»): модель відносить такий рядок до змісту."""
    from extract import FILE_RE
    results, seen = [], set()
    for item in items:
        if not item["paths"]:              # чекліст із кешу старої версії: шляхи були лише в пунктах file
            item["paths"] = [x.rstrip(".,;)") for x in FILE_RE.findall(item["quote"])]
        if not item["paths"] or item["type"] in ("question", "forbidden", "submit"):
            continue
        if item["type"] != "file" and not SAVE_RE.search(item["quote"]):
            continue
        for path in item["paths"]:
            if path in seen:
                continue
            seen.add(path)
            status, detail = resolve(work, path)
            results.append({"id": item["id"], "status": status, "text": f"файл {path}", "detail": detail})
            if status == "ok" and path.lower().endswith(".csv"):
                results += _csv_count(work, item, path)
    return results


def _csv_count(work, item, path):
    """«щонайменше 12 тест-кейсів у CSV» рахує код, а не модель: модель бачить лише частину файлу."""
    m = COUNT_RE.search(item["quote"].replace("*", ""))
    if not m:
        return []
    need = int(m.group(1))
    raw = path.strip("`").lstrip("/")
    target = work.dir / raw if (work.dir / raw).exists() else work.root / raw
    rows = [r for r in target.read_text(encoding="utf-8", errors="replace").splitlines()[1:] if r.strip()]
    return [{"id": item["id"], "status": "ok" if len(rows) >= need else "fail", "text": f"рядків у {pathlib.PurePath(raw).name} (треба ≥ {need})",
             "detail": f"рядків даних: {len(rows)}"}]


def check_notebooks(work):
    results = []
    for nb_path in walk(work.dir):
        if nb_path.suffix != ".ipynb":
            continue
        try:
            nb = json.loads(nb_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            results.append({"id": "NB", "status": "fail", "text": f"ноутбук {nb_path.name}", "detail": "файл пошкоджений, не JSON"})
            continue
        code = [c for c in nb.get("cells", []) if c.get("cell_type") == "code" and "".join(c.get("source", [])).strip()]
        ran = sum(1 for c in code if c.get("execution_count"))
        errors = [o.get("ename", "") for c in code for o in c.get("outputs", []) if o.get("output_type") == "error"]
        if errors:
            status, detail = "fail", f"помилки у виводах: {', '.join(sorted(set(errors)))}"
        elif code and ran < len(code):
            status, detail = "warn", f"виконано {ran} з {len(code)} клітинок коду"
        else:
            status, detail = "ok", f"виконано {ran}/{len(code)}, без помилок"
        results.append({"id": "NB", "status": status, "text": f"ноутбук {nb_path.name}", "detail": detail})
    return results


def check_hygiene(work, items):
    """Великі файли, ваги (якщо умова їх забороняє), ключі й токени — лише серед файлів, які потраплять у репозиторій."""
    files = list(walk(work.dir))
    ignored = work.ignored(files)
    tracked = [p for p in files if not work.repo or work.rel(p) not in ignored]
    results = []
    big = [p for p in tracked if p.stat().st_size > BIG]
    results.append({"id": "SIZE", "status": "fail" if big else "ok", "text": "файли понад 50 MB",
                    "detail": ", ".join(f"{work.rel(p) if work.repo else p.name} ({p.stat().st_size // 2**20} MB)" for p in big) or "немає"})
    forbids_weights = any(item["type"] == "forbidden" and re.search(r"ваг|weights|адаптер|чекпоінт|модел", item["quote"], re.I) for item in items)
    if forbids_weights:
        weights = [p for p in tracked if p.suffix.lower() in WEIGHT_EXT]
        hidden = sum(1 for p in files if p.suffix.lower() in WEIGHT_EXT) - len(weights)
        results.append({"id": "WEIGHTS", "status": "fail" if weights else "ok", "text": "ваги моделі не потрапляють у репозиторій",
                        "detail": (", ".join(p.name for p in weights[:5]) if weights else "у репозиторій не йдуть")
                        + (f"; ще {hidden} файл(ів) ваг відсікає .gitignore" if hidden else "")})
    leaks = []
    for p in tracked:
        if p.suffix.lower() in TEXT_EXT and p.stat().st_size < 5 * 2**20:
            if SECRET_RE.search(p.read_text(encoding="utf-8", errors="ignore")):
                leaks.append(p.name)
    results.append({"id": "SECRETS", "status": "fail" if leaks else "ok", "text": "токени й ключі API у файлах",
                    "detail": ", ".join(leaks) if leaks else "не знайдено"})
    return results


def github_url(work):
    code, url = git(["remote", "get-url", "origin"], work.repo)
    m = re.search(r"github\.com[:/]([^/]+)/(.+?)(?:\.git)?$", url or "")
    if not m:
        return None
    owner = m.group(1).split("@")[-1]
    return f"https://github.com/{owner}/{m.group(2)}"


def check_git(work, online=True):
    if work.dubious:
        return [{"id": "GIT", "status": "warn", "text": "git-репозиторій",
                 "detail": "git відмовляється працювати (dubious ownership: папку створив інший обліковий запис Windows). "
                           "Виправлення: git config --global --add safe.directory <шлях до репозиторію>"}]
    if not work.repo:
        return [{"id": "GIT", "status": "warn", "text": "git-репозиторій", "detail": "папка не в git-репозиторії, здати посиланням не вийде"}]
    rel = work.rel(work.dir)
    results = []
    _, dirty = git(["status", "--porcelain", "--", rel], work.repo)
    results.append({"id": "GIT", "status": "fail" if dirty else "ok", "text": "усі зміни закомічені",
                    "detail": f"незакомічено файлів: {len(dirty.splitlines())}" if dirty else "так"})
    code, ahead = git(["rev-list", "--count", "@{u}..HEAD"], work.repo)
    if code != 0:
        results.append({"id": "PUSH", "status": "warn", "text": "коміти запушені", "detail": "гілка без upstream, push не налаштований"})
    else:
        results.append({"id": "PUSH", "status": "fail" if ahead != "0" else "ok", "text": "коміти запушені",
                        "detail": f"незапушених комітів: {ahead}" if ahead != "0" else "так"})
    base = github_url(work)
    if online and base:
        _, branch = git(["rev-parse", "--abbrev-ref", "HEAD"], work.repo)
        url = f"{base}/tree/{branch}/{rel}"
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "lab-checker"})
            status = urllib.request.urlopen(req, timeout=15).status
        except urllib.error.HTTPError as e:
            status = e.code
        except (urllib.error.URLError, TimeoutError):
            status = None
        ok = status == 200
        results.append({"id": "PUBLIC", "status": "ok" if ok else ("warn" if status is None else "fail"),
                        "text": "папку видно в публічному репозиторії", "detail": f"{url} → {status or 'немає мережі'}"})
    return results
