/* Séance Web — client-side play loop. All game state lives in this page. */
(function () {
  "use strict";

  const info = window.SEANCE_STORY || {};
  const isCustom = info.name === "custom";
  const source = isCustom
    ? (sessionStorage.getItem("seance:source") || "")
    : (info.source || "");

  const els = {
    title: document.getElementById("story-title"),
    text: document.getElementById("story-text"),
    choices: document.getElementById("choices"),
    ending: document.getElementById("ending"),
    error: document.getElementById("error"),
    inventory: document.getElementById("inventory"),
    variables: document.getElementById("variables"),
    saveBtn: document.getElementById("save-btn"),
    loadBtn: document.getElementById("load-btn"),
    restartBtn: document.getElementById("restart-btn"),
    saveNote: document.getElementById("save-note"),
  };

  let view = null;
  let busy = false;

  function saveKey() {
    return "seance:save:" + (info.name || "story");
  }

  function showError(message) {
    els.error.hidden = false;
    els.error.textContent = message;
  }

  function clearError() {
    els.error.hidden = true;
    els.error.textContent = "";
  }

  function note(message) {
    els.saveNote.hidden = false;
    els.saveNote.textContent = message;
  }

  function setBusy(value) {
    busy = value;
    document.body.classList.toggle("busy", value);
    for (const button of document.querySelectorAll(".choice")) {
      button.disabled = value;
    }
  }

  async function postJson(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    let data = {};
    try {
      data = await response.json();
    } catch (error) {
      data = {};
    }
    if (!response.ok) {
      const detail = data.detail;
      const issue = detail && detail.issues && detail.issues[0];
      if (issue) {
        const prefix = issue.line ? "Строка " + issue.line + ": " : "";
        throw new Error(prefix + issue.message);
      }
      if (detail && detail.error) throw new Error(detail.error);
      if (typeof detail === "string") throw new Error(detail);
      throw new Error("Ошибка запроса к серверу");
    }
    return data;
  }

  function formatValue(value) {
    if (typeof value === "string") return JSON.stringify(value);
    if (value === true) return "true";
    if (value === false) return "false";
    return String(value);
  }

  function render() {
    if (!view) return;
    const title = view.title || info.title || "История";
    document.title = "Séance — " + title;
    els.title.textContent = title;

    els.text.innerHTML = "";
    const paragraphs = (view.text || "").split(/\n{2,}/);
    for (const paragraph of paragraphs) {
      if (!paragraph.trim()) continue;
      const p = document.createElement("p");
      p.textContent = paragraph;
      els.text.appendChild(p);
    }

    if (view.ending) {
      els.ending.hidden = false;
      els.ending.textContent = "КОНЕЦ: " + view.ending;
    } else {
      els.ending.hidden = true;
      els.ending.textContent = "";
    }

    els.choices.innerHTML = "";
    if (view.ending) {
      const again = document.createElement("button");
      again.type = "button";
      again.className = "btn accent";
      again.textContent = "Пройти заново";
      again.addEventListener("click", start);
      els.choices.appendChild(again);
    } else {
      for (const choice of view.choices || []) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "choice";
        button.textContent = choice.text;
        button.addEventListener("click", () => choose(choice.index));
        els.choices.appendChild(button);
      }
    }

    renderSidebar();
    els.loadBtn.disabled = !localStorage.getItem(saveKey());
  }

  function renderSidebar() {
    const inventory = (view.state && view.state.inventory) || [];
    els.inventory.innerHTML = "";
    if (!inventory.length) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "пусто";
      els.inventory.appendChild(empty);
    } else {
      for (const item of inventory) {
        const li = document.createElement("li");
        li.textContent = item;
        els.inventory.appendChild(li);
      }
    }

    const variables = (view.state && view.state.variables) || {};
    els.variables.innerHTML = "";
    const keys = Object.keys(variables).sort();
    if (!keys.length) {
      const empty = document.createElement("dt");
      empty.className = "empty";
      empty.textContent = "нет значений";
      els.variables.appendChild(empty);
    } else {
      for (const key of keys) {
        const dt = document.createElement("dt");
        dt.textContent = key;
        const dd = document.createElement("dd");
        dd.textContent = formatValue(variables[key]);
        els.variables.appendChild(dt);
        els.variables.appendChild(dd);
      }
    }
  }

  async function start() {
    if (!source.trim()) {
      showError("История не найдена. Вернитесь на главную и начните заново.");
      return;
    }
    setBusy(true);
    clearError();
    try {
      view = await postJson("/api/play/start", { source });
      els.loadBtn.disabled = !localStorage.getItem(saveKey());
      render();
    } catch (error) {
      showError(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function choose(index) {
    if (!view || view.ending || busy) return;
    setBusy(true);
    clearError();
    try {
      view = await postJson("/api/play/step", {
        source,
        state: view.state,
        choice_index: index,
      });
      render();
    } catch (error) {
      showError(error.message);
    } finally {
      setBusy(false);
    }
  }

  function save() {
    if (!view) return;
    try {
      localStorage.setItem(
        saveKey(),
        JSON.stringify({ source, view, savedAt: Date.now() })
      );
      note("💾 Сохранено в браузере.");
      els.loadBtn.disabled = false;
    } catch (error) {
      showError("Не удалось сохранить: " + error.message);
    }
  }

  function load() {
    const raw = localStorage.getItem(saveKey());
    if (!raw) {
      note("Сохранений пока нет.");
      return;
    }
    try {
      const data = JSON.parse(raw);
      if (!data || !data.view) throw new Error("пустое сохранение");
      if (data.source && data.source !== source) {
        note("Сохранение относится к другой версии истории — начните заново.");
        return;
      }
      view = data.view;
      clearError();
      render();
      note("📂 Загружено из браузера.");
    } catch (error) {
      showError("Не удалось загрузить сохранение: " + error.message);
    }
  }

  els.saveBtn.addEventListener("click", save);
  els.loadBtn.addEventListener("click", load);
  els.restartBtn.addEventListener("click", start);

  start();
})();
