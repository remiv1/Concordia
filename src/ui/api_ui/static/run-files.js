// Sélection et dépôt des fichiers destinés à une exécution.
const showRunFile = (field) => {
  const card = field.closest("[data-run-file-card]");
  const status = card.querySelector("[data-run-file-status]");
  const file = field.files[0];
  status.classList.remove("error");
  status.classList.toggle("loaded", Boolean(file));
  status.textContent = file ? file.name : "Aucun fichier chargé.";
  card.querySelector("[data-run-file-clear]").hidden = !file;
};

const refreshRunFiles = (root) => {
  if (window.htmx) root.querySelectorAll("[data-run-model-confirm]").forEach((button) => { button.hidden = true; });
  root.querySelectorAll("[data-run-file]").forEach((field) => {
    field.classList.add("visually-hidden");
    showRunFile(field);
  });
};

const clearRunFile = (button) => {
  const field = button.closest("[data-run-file-card]").querySelector("[data-run-file]");
  field.value = "";
  showRunFile(field);
};

const dropRunFile = (zone, files) => {
  const field = zone.querySelector("[data-run-file]");
  if (!field) return false;
  if (files.length !== 1) {
    field.value = "";
    showRunFile(field);
    const status = field.closest("[data-run-file-card]").querySelector("[data-run-file-status]");
    status.classList.add("error");
    status.textContent = "Déposez un seul fichier pour cette source.";
    return true;
  }
  field.files = files;
  showRunFile(field);
  return true;
};

export { showRunFile, refreshRunFiles, clearRunFile, dropRunFile };
