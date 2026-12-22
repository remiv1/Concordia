// Applique le thème avant le premier affichage et conserve le choix local.
(() => {
  const key = "concordia-theme";
  let choice = "system";
  let storageError = false;

  const apply = (value) => {
    choice = value === "dark" || value === "light" ? value : "system";
    if (choice === "system") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = choice;
  };
  const warn = (error) => {
    storageError = true;
    console.warn("Impossible de mémoriser le thème :", error);
    const warning = document.getElementById("theme-warning");
    if (warning) warning.textContent = "Le choix du thème ne peut pas être mémorisé.";
  };

  try {
    apply(localStorage.getItem(key));
  } catch (error) {
    warn(error);
    apply("system");
  }

  document.addEventListener("DOMContentLoaded", () => {
    const control = document.getElementById("theme-control");
    const select = document.getElementById("theme");
    const warning = document.getElementById("theme-warning");
    control.hidden = false;
    select.value = choice;
    if (storageError) warning.textContent = "Le choix du thème ne peut pas être mémorisé.";
    select.addEventListener("change", () => {
      apply(select.value);
      try {
        if (choice === "system") localStorage.removeItem(key);
        else localStorage.setItem(key, choice);
        storageError = false;
        warning.textContent = "";
      } catch (error) {
        warn(error);
      }
    });
    window.addEventListener("storage", (event) => {
      if (event.key === key || event.key === null) {
        apply(event.key === null ? null : event.newValue);
        select.value = choice;
      }
    });
  });
})();
