"""Проходить шість сценаріїв у справжньому браузері й записує відео роботи застосунку.

Скрипт сам запускає сервер моделі й сторінку, перевіряє результат кожного сценарію і зберігає таблицю
в tests/scenarios_results.csv, а відео й скриншоти в demo/. Сервер перед запуском має бути вимкнений.

    pip install openai playwright imageio-ffmpeg
    python -m playwright install ffmpeg
    python tests/scenarios.py
"""

import csv
import functools
import http.server
import pathlib
import subprocess
import threading

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

from table import print_table
from warmup_test import start_server, stop_server

APP_DIR = pathlib.Path(__file__).resolve().parent.parent
DEMO = APP_DIR / "demo"
OUTPUT = APP_DIR / "tests" / "scenarios_results.csv"
PAGE_PORT = 5500
GERMAN = ("Letzte Woche bin ich mit dem Zug nach Berlin gefahren. Ich habe meine alte Freundin besucht, und wir sind "
          "zusammen ins Museum gegangen. Obwohl es stark geregnet hat, hatten wir viel Spaß.")
UKRAINIAN = "Вчора ми ходили на лекцію про штучний інтелект, і вона була дуже цікавою."


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass  # щоб журнал сторінки не змішувався з результатами тесту


class Scenarios:
    def __init__(self, page):
        self.page = page
        self.rows = []

    def caption(self, text):
        self.page.evaluate("""t => {
          let c = document.getElementById('rec-caption');
          if (!c) {
            c = document.createElement('div');
            c.id = 'rec-caption';
            c.style.cssText = 'position:fixed;left:50%;bottom:18px;transform:translateX(-50%);background:#111c;'
              + 'color:#fff;padding:9px 18px;border-radius:9px;font:600 17px system-ui;z-index:9999;'
              + 'pointer-events:none;max-width:90%;text-align:center';
            document.body.append(c);
          }
          c.textContent = t;
        }""", text)

    def record(self, name, expected, actual, passed):
        self.rows.append({"сценарій": name, "очікування": expected, "результат": actual,
                          "статус": "пройдено" if passed else "ПОМИЛКА"})

    def wait_done(self):
        self.page.wait_for_selector("#stop", state="visible", timeout=10000)
        self.page.wait_for_selector("#stop", state="hidden", timeout=180000)

    def scroll_to(self, selector):
        self.page.evaluate("s => document.querySelector(s).scrollIntoView({behavior: 'smooth', block: 'center'})", selector)
        self.page.wait_for_timeout(1200)

    def top(self):
        self.page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
        self.page.wait_for_timeout(900)

    def english(self):
        page = self.page
        self.caption("Сценарій 1: англійський текст, картки зʼявляються під час генерації")
        page.click("#sample")
        page.wait_for_timeout(1500)
        page.click("#run")
        self.wait_done()
        title, cards, rules = page.inner_text("#title"), page.locator(".card").count(), page.locator(".rule").count()
        page.wait_for_timeout(800)
        self.caption("Натискаю на картку: переклад і приклад із тексту")
        self.scroll_to("#cards")
        for index in range(min(3, cards)):
            page.locator(".card").nth(index).click()
            page.wait_for_timeout(1300)
        page.screenshot(path=DEMO / "screenshot-cards.png")
        self.caption("Граматичні правила з прикладами з тексту")
        self.scroll_to("#rules")
        page.wait_for_timeout(2800)
        page.screenshot(path=DEMO / "screenshot-rules.png")
        self.top()
        self.caption("Експорт карток для Anki")
        with page.expect_download() as download:
            page.click("#export")
        name = download.value.suggested_filename
        page.wait_for_timeout(1800)
        self.record("Англійський текст", "картки, правила, файл для Anki",
                    f"{title}, карток {cards}, правил {rules}, {name}",
                    "англійська" in title and cards > 0 and rules > 0 and name == "cards.tsv")

    def german(self):
        page = self.page
        self.caption("Сценарій 2: німецький текст")
        page.fill("#text", "")
        page.type("#text", GERMAN, delay=12)
        page.click("#run")
        self.wait_done()
        title, cards = page.inner_text("#title"), page.locator(".card").count()
        self.scroll_to("#cards")
        page.locator(".card").nth(0).click()
        page.wait_for_timeout(2200)
        self.top()
        self.record("Німецький текст", "мова визначена, є картки", f"{title}, карток {cards}",
                    "німецька" in title and cards > 0)

    def ukrainian(self):
        page = self.page
        self.caption("Сценарій 3: український текст, картки робити не треба")
        page.fill("#text", "")
        page.type("#text", UKRAINIAN, delay=14)
        page.click("#run")
        self.wait_done()
        title, note = page.inner_text("#title"), page.inner_text("#note")
        self.scroll_to("#result")
        page.wait_for_timeout(3000)
        self.top()
        self.record("Український текст", "карток немає, є пояснення", f"{title}: {note}", title == "Карток немає" and bool(note))

    def too_long(self):
        page = self.page
        self.caption("Сценарій 4: текст понад 2500 символів не надсилається моделі")
        page.fill("#text", "The quick brown fox jumps over the lazy dog. " * 60)
        page.wait_for_timeout(1200)
        page.click("#run")
        page.wait_for_timeout(3000)
        error = page.inner_text("#error")
        self.record("Задовгий текст", "повідомлення про ліміт", error, "задовгий" in error)

    def stop(self):
        page = self.page
        self.caption("Сценарій 5: зупинка генерації")
        page.fill("#text", GERMAN)
        page.wait_for_timeout(500)
        page.click("#run")
        page.wait_for_timeout(5000)
        page.click("#stop")
        page.wait_for_selector("#stop", state="hidden")
        page.wait_for_timeout(2500)
        error = page.inner_text("#error")
        self.record("Зупинка генерації", "генерація спиняється", error, "зупинено" in error)

    def no_server(self, server):
        page = self.page
        self.caption("Сценарій 6: сервер вимкнено, застосунок підказує, що робити")
        stop_server(server)
        page.click("#run")
        page.wait_for_selector("#error:not([hidden])", timeout=15000)
        page.wait_for_timeout(4000)
        error = page.inner_text("#error")
        page.screenshot(path=DEMO / "screenshot-no-server.png")
        self.record("Сервер вимкнено", "підказка запустити сервер", error, "start_server.bat" in error)


def main():
    DEMO.mkdir(exist_ok=True)
    handler = functools.partial(QuietHandler, directory=str(APP_DIR))
    pages = http.server.ThreadingHTTPServer(("127.0.0.1", PAGE_PORT), handler)
    threading.Thread(target=pages.serve_forever, daemon=True).start()
    server, _ = start_server()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome", headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 800}, record_video_dir=str(DEMO),
                                          record_video_size={"width": 1280, "height": 800}, accept_downloads=True)
            page = context.new_page()
            page.goto(f"http://127.0.0.1:{PAGE_PORT}/index.html")
            page.wait_for_selector("#server.ok", timeout=10000)
            run = Scenarios(page)
            run.caption("Застосунок «Картки з тексту»: сервер із локальною Gemma 4 E4B запущено")
            page.wait_for_timeout(3000)
            for scenario in (run.english, run.german, run.ukrainian, run.too_long, run.stop):
                scenario()
            run.no_server(server)
            raw_video = pathlib.Path(page.video.path())
            context.close()
            browser.close()
    finally:
        stop_server(server)
        pages.shutdown()

    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(raw_video), "-c:v", "libx264",
                    "-preset", "slow", "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
                    str(DEMO / "app-demo.mp4")], check=True)
    raw_video.unlink()

    with OUTPUT.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=run.rows[0].keys())
        writer.writeheader()
        writer.writerows(run.rows)
    print_table("Сценарії застосунку", run.rows)


if __name__ == "__main__":
    main()
