// Résumé des transformations, transitions de l’éditeur et erreurs HTMX.
import { rememberTabAction } from "./tabs.js";

let editorScroll = null;

const updateTransformationSummary = (summary) => {
  const form = summary.closest("form");
  const path = summary.dataset.transformationSummary;
  const fieldValue = (name) => {
    const field = form.elements.namedItem(name);
    if (!field?.value) return "";
    return field instanceof HTMLSelectElement ? field.selectedOptions[0].textContent.trim() : field.value;
  };
  const listFields = (name) => [...form.elements]
    .filter((field) => field.name?.startsWith(`${name}/`) && /^\d+$/.test(field.name.slice(name.length + 1)));
  const listValues = (name) => listFields(name).map((field) => field.value).filter(Boolean);
  const input = fieldValue(`${path}/input`);
  const inputs = [input, ...listValues(`${path}/inputs`)].filter(Boolean);
  summary.querySelector("[data-summary-source]").textContent = fieldValue(`${path}/source`) || "À choisir";
  summary.querySelector("[data-summary-inputs]").textContent = inputs.join(", ") || "À choisir";
  summary.querySelector("[data-summary-output]").textContent = fieldValue(`${path}/output`)
    || (input ? `${input} (modifiée)` : "À définir");
  summary.querySelectorAll("[data-summary-field]").forEach((item) => {
    const name = item.dataset.summaryField;
    const value = fieldValue(`${name}/~value`) || fieldValue(name);
    const list = listValues(name);
    if (value || list.length) item.textContent = value || list.join(", ");
    else if (listFields(name).length || form.elements.namedItem(name) || form.elements.namedItem(`${name}/~value`)) {
      item.textContent = "À choisir";
    }
  });
};

// Prépare l'animation de sortie avant que HTMX ne remplace l'étape.
document.addEventListener("submit", (event) => {
  const action = event.submitter?.value || "";
  const panel = event.target.querySelector(".wizard-step");
  if (!panel) return;
  if (!action.startsWith("step:")) {
    editorScroll = window.scrollY;
    rememberTabAction(panel, action);
    return;
  }
  editorScroll = null;
  const target = Number(action.slice(5));
  const current = Number(panel.dataset.step);
  if (target !== current) panel.dataset.leaving = target > current ? "forward" : "back";
}, true);

document.addEventListener("htmx:responseError", (event) => {
  if (event.detail.elt?.matches("[data-run-model]")) {
    event.detail.elt.form.querySelector("[data-run-model-confirm]").hidden = false;
  }
  const feedback = document.querySelector("#feedback");
  const message = new DOMParser().parseFromString(event.detail.xhr.responseText, "text/html")
    .querySelector("[role=alert]");
  feedback.className = "alert container";
  feedback.setAttribute("role", "alert");
  feedback.textContent = message ? message.textContent.trim() : "La requête a échoué. Réessayez.";
  document.querySelector(".wizard-step")?.removeAttribute("data-leaving");
  editorScroll = null;
});

document.addEventListener("htmx:sendError", (event) => {
  const field = event.detail.elt;
  if (!field?.matches("[data-run-model]")) return;
  field.form.querySelector("[data-run-model-confirm]").hidden = false;
  const feedback = document.querySelector("#feedback");
  feedback.className = "alert container";
  feedback.setAttribute("role", "alert");
  feedback.textContent = "Impossible de charger les sources. Réessayez.";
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
  } else if (editorScroll !== null) {
    window.scrollTo({ top: editorScroll, behavior: "instant" });
  }
  editorScroll = null;
});

export { updateTransformationSummary };
