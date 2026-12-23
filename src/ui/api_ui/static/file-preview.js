// Analyse locale des fichiers de référence et affichage des colonnes.
// Les fichiers restent dans le navigateur ; seule leur description est conservée en session.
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

const detectDelimiter = (text) => {
  const counts = { ",": 0, ";": 0, "\t": 0, "|": 0 };
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (character === '"') {
      if (quoted && text[index + 1] === '"') index += 1;
      else quoted = !quoted;
    } else if (!quoted && (character === "\n" || character === "\r")) {
      break;
    } else if (!quoted && Object.hasOwn(counts, character)) {
      counts[character] += 1;
    }
  }
  return [";", "\t", "|"].reduce((best, item) => (
    counts[item] > counts[best] ? item : best
  ), ",");
};

// Lecteur CSV à états : gère les guillemets doublés et les retours à la ligne cités.
class CsvReader {
  constructor(delimiter, limit = MAX_ROWS) {
    this.delimiter = delimiter;
    this.limit = limit;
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
    for (let index = 0; index < text.length && this.rows.length <= this.limit; index += 1) {
      const read = this.quoted ? this.readQuoted : this.readPlain;
      index += read.call(this, text[index], text[index + 1]);
    }
    if (this.cell !== "" || this.row.length) this.endRow();
    return this.rows;
  }
}

const parseCsv = (source, truncated, limit = MAX_ROWS) => {
  const text = source.replace(/^\uFEFF/, "");
  const reader = new CsvReader(detectDelimiter(text), limit);
  const rows = reader.read(text);
  if (limit === Infinity && reader.quoted) throw new Error("Le fichier CSV est incomplet.");
  if (truncated && rows.length > 1) rows.pop();
  const [header = [], ...body] = rows;
  return { columns: header.map((name) => name.trim()), rows: body.slice(0, limit) };
};

const parseJson = (text, limit = MAX_ROWS) => {
  let data = JSON.parse(text.replace(/^\uFEFF/, ""));
  if (!Array.isArray(data) && data && typeof data === "object") {
    data = Object.values(data).find(Array.isArray) || [data];
  }
  if (!Array.isArray(data)) throw new Error("Le fichier JSON doit contenir des objets.");
  const records = data.filter(
    (item) => item && typeof item === "object" && !Array.isArray(item),
  ).slice(0, limit);
  if (limit === Infinity && records.length !== data.length) {
    throw new Error("Le fichier JSON doit contenir uniquement des objets.");
  }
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

const sampleFile = async (file) => {
  const json = /\.json$/i.test(file.name) || file.type === "application/json";
  if (json && file.size > JSON_MAX_BYTES) {
    throw new Error("Fichier JSON trop volumineux : utilisez un fichier de moins de 20 Mo.");
  }
  const text = decode(await file.arrayBuffer());
  const parsed = json ? parseJson(text, Infinity) : parseCsv(text, false, Infinity);
  const { columns, rows } = parsed;
  if (!columns.length || columns.some((name) => !name) || new Set(columns).size !== columns.length) {
    throw new Error("Les noms de colonnes doivent être non vides et uniques.");
  }
  if (!rows.length || rows.some((row) => row.length !== columns.length)) {
    throw new Error("Le fichier doit contenir des lignes de même largeur que son en-tête.");
  }
  const count = Math.min(rows.length, Math.max(15, Math.ceil(rows.length / 10)));
  const selected = Array.from({ length: count }, (_, index) => {
    const position = count === 1 ? 0 : Math.floor(index * (rows.length - 1) / (count - 1));
    return Object.fromEntries(columns.map((name, column) => [name, rows[position][column]]));
  });
  return { total: rows.length, rows: selected };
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

const clearStoredFile = (side) => {
  sessionStorage.removeItem(FILE_KEY + side);
  showFile(side);
};

export { showFile, loadFile, showColumns, clearStoredFile, sampleFile };
