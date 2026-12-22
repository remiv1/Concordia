"""Vérifie le choix du thème dans le navigateur."""
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js est requis pour tester le thème.")
def test_theme_suit_le_systeme_et_memorise_le_choix() -> None:
    """Le choix explicite survit au rechargement et Système l'efface."""
    script = r"""
const assert = require("node:assert/strict");
const path = process.argv[1];
const values = new Map();
global.localStorage = {
  getItem: (key) => values.get(key) ?? null,
  setItem: (key, value) => values.set(key, value),
  removeItem: (key) => values.delete(key),
};
function load() {
  const handlers = {};
  const control = {hidden: true};
  const select = {value: "", addEventListener: (name, handler) => { handlers[name] = handler; }};
  const warning = {textContent: ""};
  const root = {dataset: {}, removeAttribute: () => { delete root.dataset.theme; }};
  global.document = {
    documentElement: root,
    getElementById: (id) => ({"theme-control": control, theme: select, "theme-warning": warning})[id],
    addEventListener: (name, handler) => { handlers[name] = handler; },
  };
  global.window = {addEventListener: (name, handler) => { handlers[name] = handler; }};
  delete require.cache[require.resolve(path)];
  require(path);
  handlers.DOMContentLoaded();
  return {root, control, select, warning, handlers};
}
let page = load();
assert.equal(page.root.dataset.theme, undefined);
assert.equal(page.select.value, "system");
assert.equal(page.control.hidden, false);
page.select.value = "dark";
page.handlers.change();
assert.equal(page.root.dataset.theme, "dark");
page = load();
assert.equal(page.root.dataset.theme, "dark");
assert.equal(page.select.value, "dark");
page.select.value = "system";
page.handlers.change();
assert.equal(page.root.dataset.theme, undefined);
assert.equal(values.size, 0);
page.handlers.storage({key: "concordia-theme", newValue: "light"});
assert.equal(page.root.dataset.theme, "light");
assert.equal(page.select.value, "light");
page = load();
assert.equal(page.select.value, "system");
global.localStorage = {
  getItem: () => { throw new Error("Stockage désactivé"); },
  setItem: () => { throw new Error("Stockage désactivé"); },
};
console.warn = () => {};
page = load();
assert.match(page.warning.textContent, /ne peut pas être mémorisé/);
page.select.value = "dark";
page.handlers.change();
assert.equal(page.root.dataset.theme, "dark");
assert.match(page.warning.textContent, /ne peut pas être mémorisé/);
"""
    theme = Path(__file__).parents[2] / "src/ui/api_ui/static/theme.js"
    subprocess.run(["node", "-e", script, str(theme)], check=True, capture_output=True, text=True)
