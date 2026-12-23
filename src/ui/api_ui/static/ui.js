// Point d’entrée et coordination des interactions de l’interface.
import { showFile, loadFile, showColumns, clearStoredFile, sampleFile } from "./file-preview.js";
import { showRunFile, refreshRunFiles, clearRunFile, dropRunFile } from "./run-files.js";
import { tabSelection, positionTabMoves, selectTab } from "./tabs.js";
import { updateTransformationSummary } from "./editor.js";

const refreshAI = () => {
  document.querySelectorAll("[data-ai-creation]").forEach((panel) => {
    panel.hidden = !["left", "right"].every(
      (side) => panel.closest("form").querySelector(`[data-file-side="${side}"]`)?.files.length,
    );
  });
};

const refresh = (root) => {
  refreshAI();
  root.querySelectorAll("[data-file-status]").forEach((item) => showFile(item.dataset.fileStatus));
  refreshRunFiles(root);
  root.querySelectorAll("[data-column-rows]").forEach((item) => showColumns(item.dataset.columnRows));
  root.querySelectorAll("[data-transformation-summary]").forEach(updateTransformationSummary);
  root.querySelectorAll("[data-tabs]").forEach((group) => {
    group.querySelector(":scope > [data-tab-list], :scope > [data-tab-controls]").hidden = false;
    const fallback = group.querySelector(":scope > [data-tab-fallback-add]");
    if (fallback) fallback.hidden = true;
    group.querySelectorAll(":scope > [data-tab-panels] > [data-tab-panel] > .item-bar [data-tab-fallback-move]")
      .forEach((button) => { button.hidden = true; });
    selectTab(group, tabSelection.get(group.dataset.tabGroup) ?? 0);
  });
};

document.addEventListener("change", (event) => {
  const field = event.target;
  if (field.matches("[data-run-model]")) document.querySelector("[data-run-files]")?.remove();
  if (field.matches("[data-run-file]")) showRunFile(field);
  const summary = field.closest("[data-transformation-panel]")?.querySelector("[data-transformation-summary]");
  if (summary) updateTransformationSummary(summary);
  if (field.matches('select[name$="/stop"]')) {
    const panel = field.closest("[data-tab-panel]");
    const group = panel?.closest("[data-tabs]");
    if (group && ["/decision_policy/rules", "/grouping/decision_policy/rules"].includes(group.dataset.tabGroup)) {
      const tab = [...group.querySelectorAll("[data-tab-select]")].find(
        (item) => item.getAttribute("aria-controls") === panel.id,
      );
      tab?.querySelector("[data-tab-stop]")?.toggleAttribute("hidden", field.value !== "true");
      positionTabMoves(group);
    }
  }
  if (field.matches("[data-file-side]")) {
    refreshAI();
    void loadFile(field.dataset.fileSide, field.files[0]);
  } else if (window.htmx && field.matches("[data-refresh]")) {
    field.form.requestSubmit(field.form.querySelector("[data-refresh-button]"));
  }
});

document.addEventListener("input", (event) => {
  const summary = event.target.closest("[data-transformation-panel]")?.querySelector("[data-transformation-summary]");
  if (summary) updateTransformationSummary(summary);
});

window.addEventListener("resize", () => {
  document.querySelectorAll("[data-tabs]").forEach(positionTabMoves);
});

document.addEventListener("click", (event) => {
  const ai = event.target.closest("[data-ai-create]");
  if (ai) {
    event.preventDefault();
    void prepareAI(ai);
  }
  const tab = event.target.closest("[data-tab-select]");
  if (tab) selectTab(tab.closest("[data-tabs]"), Number(tab.dataset.tabSelect));
  const clear = event.target.closest("[data-file-clear]");
  if (clear) {
    const input = document.querySelector(`[data-file-side="${clear.dataset.fileClear}"]`);
    if (input) input.value = "";
    clearStoredFile(clear.dataset.fileClear);
    refreshAI();
  }
  const clearRun = event.target.closest("[data-run-file-clear]");
  if (clearRun) clearRunFile(clearRun);
  const check = event.target.closest("[data-check]");
  if (check) {
    document.querySelectorAll(`[name="use:${check.dataset.check}"]`).forEach((box) => {
      box.checked = check.value === "all";
    });
  }
});

const prepareAI = async (button) => {
  const form = button.form;
  const output = form.querySelector("[data-ai-status]");
  button.disabled = true;
  output.textContent = "Préparation des échantillons…";
  try {
    const left = form.querySelector('[data-file-side="left"]').files[0];
    const right = form.querySelector('[data-file-side="right"]').files[0];
    if (!left || !right) throw new Error("Sélectionnez les deux fichiers avant de continuer.");
    const samples = { left: await sampleFile(left), right: await sampleFile(right) };
    const data = new FormData(form);
    data.set("editor_action", "ai_create");
    data.set("ai_samples", JSON.stringify(samples));
    output.textContent = "Demande de proposition IA…";
    const response = await fetch(form.action, {
      method: "POST", body: data, credentials: "same-origin", headers: { "HX-Request": "true" },
    });
    if (response.status === 413) {
      throw new Error("Les échantillons dépassent la limite de l'atelier ; aucune proposition n'a été créée.");
    }
    const html = await response.text();
    if (!form.isConnected) return;
    const parsed = new DOMParser().parseFromString(html, "text/html");
    const main = parsed.querySelector("#main");
    if (!main) throw new Error("La réponse du service est illisible.");
    document.querySelector("#main").replaceWith(main);
    window.htmx?.process(main);
    refresh(main);
  } catch (error) {
    output.textContent = error instanceof Error ? error.message : "Analyse des fichiers impossible.";
    button.disabled = false;
  }
};

document.addEventListener("keydown", (event) => {
  const tab = event.target.closest("[data-tab-select]");
  if (!tab || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  const group = tab.closest("[data-tabs]");
  const tabs = [...group.querySelectorAll("[data-tab-list] > [data-tab-select]")].filter(
    (item) => item.closest("[data-tabs]") === group,
  );
  const index = tabs.indexOf(tab);
  let target;
  if (event.key === "Home") target = 0;
  else if (event.key === "End") target = tabs.length - 1;
  else {
    const direction = event.key === "ArrowRight" ? 1 : -1;
    target = (index + direction + tabs.length) % tabs.length;
  }
  event.preventDefault();
  selectTab(group, target);
  tabs[target].focus();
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
  if (dropRunFile(zone, event.dataTransfer.files)) return;
  if (!event.dataTransfer.files.length) return;
  const input = document.querySelector(`[data-file-side="${zone.dataset.dropzone}"]`);
  if (input) input.files = event.dataTransfer.files;
  refreshAI();
  void loadFile(zone.dataset.dropzone, event.dataTransfer.files[0]);
});

if (window.htmx) {
  window.htmx.onLoad(refresh);
} else {
  document.addEventListener("DOMContentLoaded", () => refresh(document));
}
