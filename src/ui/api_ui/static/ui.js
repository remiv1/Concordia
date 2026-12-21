"use strict";

// Les fichiers sont analysés ici et ne quittent jamais le navigateur : seule une
// description (colonnes, exemples, type deviné) est gardée le temps de la session.
const FILE_KEY = "concordia:file:";
const CSV_PREVIEW_BYTES = 5 * 1024 * 1024;
const JSON_MAX_BYTES = 20 * 1024 * 1024;
const MAX_ROWS = 2000;
const DEFAULT_NAMES = { left: "Source gauche", right: "Source droite" };

const storedFile = (side) => {
  try {
    return JSON.parse(sessionStorage.getItem(FILE_KEY + side));
  } catch {
    return null;
  }
};

const decode = (buffer) => {
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(buffer);
  } catch {
    return new TextDecoder("windows-1252").decode(buffer);
  }
};

const occurrences = (text, character) => text.split(character).length - 1;

const detectDelimiter = (text) => {
  const firstLine = text.split(/\r?\n/, 1)[0];
  return [";", "\t", "|"].reduce(
    (best, item) => (occurrences(firstLine, item) > occurrences(firstLine, best) ? item : best), ",",
  );
};

// Lecteur CSV à états : gère les guillemets doublés et les retours à la ligne cités.
class CsvReader {
  constructor(delimiter) {
    this.delimiter = delimiter;
    this.rows = [];
    this.row = [];
    this.cell = "";
    this.quoted = false;
  }

  endRow() {
    this.row.push(this.cell);
    if (this.row.some((value) => value.trim() !== "")) this.rows.push(this.row);
    this.row = [];
    this.cell = "";
  }

  // Retourne le nombre de caractères supplémentaires consommés.
  readQuoted(character, next) {
    if (character !== '"') {
      this.cell += character;
      return 0;
    }
    if (next === '"') {
      this.cell += '"';
      return 1;
    }
    this.quoted = false;
    return 0;
  }

  readPlain(character, next) {
    if (character === '"' && this.cell === "") {
      this.quoted = true;
    } else if (character === this.delimiter) {
      this.row.push(this.cell);
      this.cell = "";
    } else if (character === "\n" || character === "\r") {
      this.endRow();
      return character === "\r" && next === "\n" ? 1 : 0;
    } else {
      this.cell += character;
    }
    return 0;
  }

  read(text) {
    for (let index = 0; index < text.length && this.rows.length <= MAX_ROWS; index += 1) {
      const read = this.quoted ? this.readQuoted : this.readPlain;
      index += read.call(this, text[index], text[index + 1]);
    }
    if (this.cell !== "" || this.row.length) this.endRow();
    return this.rows;
  }
}

const parseCsv = (source, truncated) => {
  const text = source.replace(/^\uFEFF/, "");
  const rows = new CsvReader(detectDelimiter(text)).read(text);
  if (truncated && rows.length > 1) rows.pop();
  const [header = [], ...body] = rows;
  return { columns: header.map((name) => name.trim()), rows: body.slice(0, MAX_ROWS) };
};

const parseJson = (text) => {
  let data = JSON.parse(text.replace(/^\uFEFF/, ""));
  if (!Array.isArray(data) && data && typeof data === "object") {
    data = Object.values(data).find(Array.isArray) || [data];
  }
  const records = (Array.isArray(data) ? data : []).filter(
    (item) => item && typeof item === "object" && !Array.isArray(item),
  ).slice(0, MAX_ROWS);
  const columns = [...new Set(records.flatMap(Object.keys))];
  const rows = records.map((record) => columns.map((name) => {
    const value = record[name];
    if (value === null || value === undefined) return "";
    return typeof value === "object" ? JSON.stringify(value) : String(value);
  }));
  return { columns, rows };
};

const inferType = (values) => {
  const filled = values.map((value) => String(value ?? "").trim()).filter(Boolean).slice(0, 200);
  const every = (pattern) => filled.length > 0 && filled.every((value) => pattern.test(value));
  if (every(/^(true|false|vrai|faux|oui|non|yes|no)$/i)) return "boolean";
  if (every(/^[+-]?(0|[1-9]\d*)$/)) return "integer";
  const plain = /^[+-]?(0|[1-9]\d*)([.,]\d+)?$/;
  const grouped = /^[+-]?\d{1,3}([ \u00a0\u202f.,]\d{3})+([.,]\d+)?$/;
  if (filled.length && filled.every((value) => plain.test(value) || grouped.test(value))) return "float";
  if (every(/^(\d{4}-\d{2}-\d{2}|\d{2}[/.-]\d{2}[/.-]\d{4})([ T][\d:.]+)?$/)) return "date";
  return "string";
};

const describe = (file, parsed, truncated) => ({
  name: file.name,
  rows: parsed.rows.length,
  truncated: truncated || parsed.rows.length >= MAX_ROWS,
  columns: parsed.columns.filter(Boolean).map((name) => {
    const index = parsed.columns.indexOf(name);
    const values = parsed.rows.map((row) => row[index] ?? "");
    return {
      name,
      type: inferType(values),
      samples: [...new Set(values.map((value) => value.trim()).filter(Boolean))].slice(0, 3),
    };
  }),
});

const analyse = async (file) => {
  const json = /\.json$/i.test(file.name) || file.type === "application/json";
  if (json && file.size > JSON_MAX_BYTES) {
    throw new Error("Fichier JSON trop volumineux pour l’aperçu : utilisez un extrait de moins de 20 Mo.");
  }
  const truncated = !json && file.size > CSV_PREVIEW_BYTES;
  const text = decode(await file.slice(0, json ? file.size : CSV_PREVIEW_BYTES).arrayBuffer());
  const parsed = json ? parseJson(text) : parseCsv(text, truncated);
  if (!parsed.columns.filter(Boolean).length) throw new Error("Aucune colonne n’a été trouvée dans ce fichier.");
  return describe(file, parsed, truncated);
};

const showFile = (side) => {
  const status = document.querySelector(`[data-file-status="${side}"]`);
  if (!status) return;
  const info = storedFile(side);
  const clear = document.querySelector(`[data-file-clear="${side}"]`);
  if (clear) clear.hidden = !info;
  status.classList.toggle("loaded", Boolean(info));
  if (!info) {
    status.textContent = "Aucun fichier chargé.";
    return;
  }
  const rows = `${info.rows.toLocaleString("fr-FR")} ligne${info.rows > 1 ? "s" : ""} analysée${info.rows > 1 ? "s" : ""}`;
  const title = document.createElement("strong");
  title.textContent = info.name;
  const detail = document.createElement("span");
  detail.textContent = `${info.columns.length} colonnes · ${rows}${info.truncated ? " (début du fichier)" : ""}`;
  const chips = document.createElement("ul");
  chips.className = "chips";
  info.columns.forEach((column) => {
    const chip = document.createElement("li");
    chip.textContent = column.name;
    chips.append(chip);
  });
  status.replaceChildren(title, detail, chips);
};

const loadFile = async (side, file) => {
  const status = document.querySelector(`[data-file-status="${side}"]`);
  if (!file || !status) return;
  status.classList.remove("error");
  status.textContent = `Analyse de ${file.name}…`;
  try {
    sessionStorage.setItem(FILE_KEY + side, JSON.stringify(await analyse(file)));
    const name = document.getElementById(`field/sources/${side}/name`);
    if (name && (!name.value.trim() || name.value === DEFAULT_NAMES[side])) {
      name.value = file.name.replace(/\.[^.]+$/, "");
    }
    showFile(side);
  } catch (error) {
    status.classList.add("error");
    status.textContent = error instanceof SyntaxError
      ? "Le fichier JSON est illisible."
      : error.message || "Le fichier n’a pas pu être analysé.";
  }
};

const typeSelect = (side, column, labelId) => {
  const model = document.querySelector(`[name="newtype:${side}"]`);
  const select = model.cloneNode(true);
  select.removeAttribute("id");
  select.name = `type:${side}:${column.name}`;
  select.value = column.type;
  delete select.dataset.typeOptions;
  select.setAttribute("aria-labelledby", `type-${side} ${labelId}`);
  return select;
};

const showColumns = (side) => {
  const body = document.querySelector(`[data-column-rows="${side}"]`);
  const info = storedFile(side);
  if (!body || !info) return;
  const hint = document.querySelector(`[data-columns-hint="${side}"]`);
  hint.textContent = `Colonnes détectées dans ${info.name}. Cochez celles à utiliser.`;
  info.columns.forEach((column, index) => {
    let row = [...body.rows].find((item) => item.dataset.column === column.name);
    if (!row) {
      row = body.insertRow();
      row.dataset.column = column.name;
      const id = `file-${side}-${index}`;
      const checkbox = Object.assign(document.createElement("input"), {
        type: "checkbox", name: `use:${side}`, value: column.name, id,
      });
      const label = Object.assign(document.createElement("label"), {
        htmlFor: id, id: `${id}-label`, textContent: column.name,
      });
      row.insertCell().append(checkbox);
      row.insertCell().append(label);
      row.insertCell().append(typeSelect(side, column, label.id));
      row.insertCell().className = "samples";
    }
    row.cells[3].textContent = column.samples.join(" · ");
  });
};

const refresh = (root) => {
  root.querySelectorAll("[data-file-status]").forEach((item) => showFile(item.dataset.fileStatus));
  root.querySelectorAll("[data-column-rows]").forEach((item) => showColumns(item.dataset.columnRows));
};

document.addEventListener("change", (event) => {
  const field = event.target;
  if (field.matches("[data-file-side]")) {
    void loadFile(field.dataset.fileSide, field.files[0]);
  } else if (window.htmx && field.matches("[data-refresh]")) {
    field.form.requestSubmit(field.form.querySelector("[data-refresh-button]"));
  }
});

document.addEventListener("click", (event) => {
  const clear = event.target.closest("[data-file-clear]");
  if (clear) {
    sessionStorage.removeItem(FILE_KEY + clear.dataset.fileClear);
    showFile(clear.dataset.fileClear);
  }
  const check = event.target.closest("[data-check]");
  if (check) {
    document.querySelectorAll(`[name="use:${check.dataset.check}"]`).forEach((box) => {
      box.checked = check.value === "all";
    });
  }
});

["dragenter", "dragover"].forEach((type) => document.addEventListener(type, (event) => {
  const zone = event.target.closest?.("[data-dropzone]");
  if (!zone) return;
  event.preventDefault();
  zone.classList.add("dragging");
}));

document.addEventListener("dragleave", (event) => {
  event.target.closest?.("[data-dropzone]")?.classList.remove("dragging");
});

document.addEventListener("drop", (event) => {
  const zone = event.target.closest?.("[data-dropzone]");
  if (!zone) return;
  event.preventDefault();
  zone.classList.remove("dragging");
  void loadFile(zone.dataset.dropzone, event.dataTransfer.files[0]);
});

// Prépare l'animation de sortie avant que HTMX ne remplace l'étape.
document.addEventListener("submit", (event) => {
  const action = event.submitter?.value || "";
  const panel = event.target.querySelector(".wizard-step");
  if (!panel || !action.startsWith("step:")) return;
  const target = Number(action.slice(5));
  const current = Number(panel.dataset.step);
  if (target !== current) panel.dataset.leaving = target > current ? "forward" : "back";
}, true);

document.addEventListener("htmx:responseError", (event) => {
  const feedback = document.querySelector("#feedback");
  const message = new DOMParser().parseFromString(event.detail.xhr.responseText, "text/html")
    .querySelector("[role=alert]");
  feedback.className = "alert container";
  feedback.setAttribute("role", "alert");
  feedback.textContent = message ? message.textContent.trim() : "La requête a échoué. Réessayez.";
  document.querySelector(".wizard-step")?.removeAttribute("data-leaving");
});

document.addEventListener("htmx:beforeRequest", () => {
  const feedback = document.querySelector("#feedback");
  feedback.className = "";
  feedback.textContent = "";
});

document.addEventListener("htmx:afterSettle", () => {
  const alert = document.querySelector("#main [role=alert][tabindex]");
  const moved = document.querySelector(".wizard-step[data-direction='forward'], .wizard-step[data-direction='back']");
  if (alert) {
    alert.focus();
  } else if (moved) {
    document.querySelector("#main").scrollIntoView({ block: "start" });
    document.querySelector("#step-title")?.focus({ preventScroll: true });
  }
});

if (window.htmx) {
  window.htmx.onLoad(refresh);
} else {
  document.addEventListener("DOMContentLoaded", () => refresh(document));
}
