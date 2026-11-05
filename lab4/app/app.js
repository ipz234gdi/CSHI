// Застосунок спілкується прямо з llama-server через OpenAI-сумісний API, окремий бекенд не потрібен.
const SERVER = "http://127.0.0.1:8081";
const FIRST_TOKEN_TIMEOUT_MS = 180000; // довгий текст модель може читати довго
const NEXT_TOKEN_TIMEOUT_MS = 60000;
const CONFIG = window.CARD_CONFIG;

const $ = (id) => document.getElementById(id);
const SAMPLE = "Last weekend I went to the seaside with my family. We stayed in a small hotel near the beach. "
  + "If the weather had been better, we would have stayed longer. My brother caught a fish, but he let it go.";

let modelName = "";
let controller = null;
let stopReason = "";
let lastResult = null;

function show(id, visible) { $(id).hidden = !visible; }

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text; // лише textContent, бо текст моделі не можна вставляти як HTML
  return node;
}

function showError(message) {
  $("error").textContent = message;
  show("error", true);
}

async function checkServer() {
  const pill = $("server");
  try {
    const response = await fetch(`${SERVER}/v1/models`, { signal: AbortSignal.timeout(4000) });
    if (!response.ok) throw new Error(String(response.status));
    const data = await response.json();
    modelName = data.data?.[0]?.id ?? "";
    pill.textContent = `Модель: ${modelName || "готова"}`;
    pill.className = "pill ok";
    return true;
  } catch {
    pill.textContent = "Сервер не запущено";
    pill.className = "pill bad";
    return false;
  }
}

function updateCount() {
  const length = $("text").value.length;
  $("count").textContent = `${length} / ${CONFIG.max_text_chars} символів`;
  $("count").classList.toggle("over", length > CONFIG.max_text_chars);
}

// Дістає з ще не дописаного JSON ті об'єкти масиву, що вже закриті, щоб картки зʼявлялися під час генерації.
function completeObjects(raw, key) {
  const start = raw.indexOf(`"${key}"`);
  if (start < 0) return [];
  const found = [];
  let depth = 0;
  let inString = false;
  let objectStart = -1;
  for (let i = raw.indexOf("[", start); i >= 0 && i < raw.length; i += 1) {
    const char = raw[i];
    if (inString) {
      if (char === "\\") i += 1;
      else if (char === '"') inString = false;
    } else if (char === '"') {
      inString = true;
    } else if (char === "{") {
      if (depth === 0) objectStart = i;
      depth += 1;
    } else if (char === "}") {
      depth -= 1;
      if (depth === 0) {
        try { found.push(JSON.parse(raw.slice(objectStart, i + 1))); } catch { /* ще неповний обʼєкт */ }
      }
    } else if (char === "]" && depth === 0) {
      break;
    }
  }
  return found;
}

const normalize = (value) => value.toLowerCase().replace(/[\s.,!?;:«»"“”„'’]+/g, " ").trim();
// Модель іноді скорочує приклад трьома крапками, тому кожну частину перевіряємо окремо.
const inSource = (value, source) => value.split(/\.\.\.|…/)
  .map(normalize).filter(Boolean)
  .every((part) => normalize(source).includes(part));

function renderCard(card, source) {
  const node = element("button", "card");
  node.setAttribute("aria-pressed", "false");
  const paint = () => {
    const flipped = node.getAttribute("aria-pressed") === "true";
    node.replaceChildren();
    if (!flipped) {
      node.append(element("div", "term", card.term), element("div", "hint", "натисни, щоб побачити переклад"));
      return;
    }
    node.append(element("div", "translation", card.translation), element("div", "example", card.example));
    if (!inSource(card.example, source)) {
      node.append(element("div", "warn", "Такого речення немає в тексті, перевір його"));
    }
  };
  node.addEventListener("click", () => {
    node.setAttribute("aria-pressed", String(node.getAttribute("aria-pressed") !== "true"));
    paint();
  });
  paint();
  return node;
}

function renderRule(rule, source) {
  const node = element("article", "rule");
  node.append(element("h3", "", rule.title), element("p", "", rule.explanation));
  const list = element("ul");
  for (const example of rule.examples ?? []) {
    const known = inSource(example, source);
    list.append(element("li", "", known ? example : `${example} (немає в тексті)`));
  }
  node.append(list);
  return node;
}

function renderPartial(cards, rules, source) {
  while ($("cards").children.length < cards.length) {
    $("cards").append(renderCard(cards[$("cards").children.length], source));
  }
  while ($("rules").children.length < rules.length) {
    $("rules").append(renderRule(rules[$("rules").children.length], source));
  }
  show("rulesTitle", rules.length > 0);
  show("result", cards.length + rules.length > 0);
}

// Читає потік Server-Sent Events і для кожного шматка відповіді викликає onDelta.
async function readStream(response, onDelta) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finishReason = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return finishReason;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) {
      if (!line.startsWith("data: ") || line.includes("[DONE]")) continue;
      const choice = JSON.parse(line.slice(6)).choices?.[0];
      if (choice?.finish_reason) finishReason = choice.finish_reason;
      if (choice?.delta?.content) onDelta(choice.delta.content);
    }
  }
}

function startWatchdog() {
  let timer = null;
  const arm = (ms, reason) => {
    clearTimeout(timer);
    timer = setTimeout(() => { stopReason = reason; controller.abort(); }, ms);
  };
  arm(FIRST_TOKEN_TIMEOUT_MS, "first-token");
  return { tick: () => arm(NEXT_TOKEN_TIMEOUT_MS, "next-token"), clear: () => clearTimeout(timer) };
}

function setBusy(busy) {
  $("run").disabled = busy;
  $("sample").disabled = busy;
  $("text").disabled = busy;
  show("stop", busy);
  show("progress", busy);
}

function resetResult() {
  lastResult = null;
  $("cards").replaceChildren();
  $("rules").replaceChildren();
  ["result", "error", "note", "export", "rulesTitle"].forEach((id) => show(id, false));
  $("bar").style.width = "0";
  $("title").textContent = "Картки";
}

function finish(raw, source, finishReason) {
  let data;
  try {
    data = JSON.parse(raw);
  } catch {
    const cards = completeObjects(raw, "cards");
    if (finishReason === "length") {
      showError(`Модель не вклалась у ліміт ${CONFIG.max_tokens} токенів, тому результат неповний. `
        + "Встав коротший текст і спробуй ще раз.");
    } else {
      showError("Модель повернула некоректну відповідь, спробуй ще раз.");
    }
    lastResult = cards.length ? { cards, rules: completeObjects(raw, "rules") } : null;
    show("export", Boolean(lastResult));
    return;
  }
  const cards = data.cards ?? [];
  const rules = data.rules ?? [];
  renderPartial(cards, rules, source);
  lastResult = { cards, rules };
  $("title").textContent = cards.length
    ? `Картки: ${data.language || "мова невідома"}, рівень ${data.level || "невідомо"}`
    : "Карток немає";
  show("result", true);
  show("export", cards.length > 0);
  if (data.note) {
    $("note").textContent = data.note;
    show("note", true);
  } else if (!cards.length && !rules.length) {
    $("note").textContent = "Модель не знайшла в тексті, що вчити.";
    show("note", true);
  }
}

async function run() {
  const source = $("text").value.trim();
  resetResult();
  if (!source) return showError("Спочатку встав текст.");
  if (source.length > CONFIG.max_text_chars) {
    return showError(`Текст задовгий: ${source.length} символів, а можна ${CONFIG.max_text_chars}.`);
  }
  if (!await checkServer()) {
    return showError("Сервер не відповідає. Запусти start_server.bat, дочекайся завантаження моделі й спробуй ще раз.");
  }

  controller = new AbortController();
  stopReason = "";
  setBusy(true);
  $("status").textContent = "Модель читає текст…";
  const watchdog = startWatchdog();
  const started = performance.now();
  let firstAt = 0;
  let pieces = 0;
  let raw = "";

  try {
    const response = await fetch(`${SERVER}/v1/chat/completions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({
        model: modelName,
        stream: true,
        temperature: CONFIG.temperature,
        max_tokens: CONFIG.max_tokens,
        reasoning_effort: "none",
        response_format: { type: "json_schema", json_schema: { name: "cards", schema: CONFIG.schema } },
        messages: [
          { role: "system", content: CONFIG.system },
          { role: "user", content: `<text>\n${source}\n</text>` },
        ],
      }),
    });
    if (!response.ok) {
      const detail = await response.text();
      throw new Error(detail.includes("exceed") || detail.includes("context")
        ? "Текст не вміщається в контекст моделі, скороти його."
        : `Сервер відповів помилкою ${response.status}.`);
    }
    const finishReason = await readStream(response, (delta) => {
      watchdog.tick();
      if (!firstAt) firstAt = performance.now();
      pieces += 1;
      raw += delta;
      $("bar").style.width = `${Math.min(100, (pieces / CONFIG.max_tokens) * 100)}%`;
      const seconds = (performance.now() - firstAt) / 1000;
      const speed = seconds > 1 ? `, ${(pieces / seconds).toFixed(1)} ток/с` : "";
      $("status").textContent = `Модель пише: ${pieces} токенів${speed}`;
      renderPartial(completeObjects(raw, "cards"), completeObjects(raw, "rules"), source);
    });
    finish(raw, source, finishReason);
    console.info(`Готово за ${((performance.now() - started) / 1000).toFixed(1)} с`);
  } catch (error) {
    if (stopReason === "first-token") showError("Таймаут: модель надто довго не починала відповідь. Спробуй коротший текст.");
    else if (stopReason === "next-token") showError("Таймаут: модель перестала відповідати посеред генерації.");
    else if (error.name === "AbortError") showError("Генерацію зупинено.");
    else if (error instanceof TypeError) showError("Звʼязок із сервером обірвався. Перевір, чи він ще працює.");
    else showError(error.message);
  } finally {
    watchdog.clear();
    setBusy(false);
    checkServer();
  }
}

function exportAnki() {
  const clean = (value) => String(value).replace(/[\t\r\n]+/g, " ");
  const rows = lastResult.cards.map((card) => [card.term, card.translation, card.example].map(clean).join("\t"));
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([rows.join("\n")], { type: "text/tab-separated-values" }));
  link.download = "cards.tsv";
  link.click();
  URL.revokeObjectURL(link.href);
}

$("run").addEventListener("click", run);
$("stop").addEventListener("click", () => controller?.abort());
$("sample").addEventListener("click", () => { $("text").value = SAMPLE; updateCount(); });
$("text").addEventListener("input", updateCount);
$("export").addEventListener("click", exportAnki);
updateCount();
checkServer();
