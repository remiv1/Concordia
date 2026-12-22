// Gestion des onglets et conservation de leur sélection après actualisation.
const tabSelection = new Map();

const positionTabMoves = (group) => {
  const controls = group.querySelector(":scope > [data-tab-controls]");
  if (!controls) return;
  const tab = controls.querySelector('[role="tab"][aria-selected="true"]');
  const tabs = controls.querySelectorAll('[role="tab"]');
  const moves = controls.querySelectorAll(":scope > [data-tab-move]");
  moves.forEach((move) => {
    move.hidden = !tab?.getClientRects().length;
    if (move.hidden) return;
    const tabRect = tab.getBoundingClientRect();
    const controlsRect = controls.getBoundingClientRect();
    const index = Number(tab.dataset.tabSelect);
    move.value = `${move.dataset.tabMove}:${group.dataset.tabGroup}/${index}`;
    move.disabled = move.dataset.tabMove === "up" ? index === 0 : index === tabs.length - 1;
    move.style.top = `${tabRect.top - controlsRect.top}px`;
    move.style.height = `${tabRect.height}px`;
    const left = tabRect.left - controlsRect.left;
    move.style.left = `${move.dataset.tabMove === "up" ? left : left + tabRect.width - move.offsetWidth}px`;
  });
};

const selectTab = (group, index) => {
  const tabs = [...group.querySelectorAll("[data-tab-list] > [data-tab-select]")].filter(
    (tab) => tab.closest("[data-tabs]") === group,
  );
  const panels = [...group.querySelectorAll(":scope > [data-tab-panels] > [data-tab-panel]")];
  const selected = Math.max(0, Math.min(index, tabs.length - 1));
  tabSelection.set(group.dataset.tabGroup, selected);
  tabs.forEach((tab, position) => {
    tab.setAttribute("aria-selected", String(position === selected));
    tab.tabIndex = position === selected ? 0 : -1;
  });
  panels.forEach((panel, position) => {
    panel.hidden = position !== selected;
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", tabs[position].id);
  });
  positionTabMoves(group);
  group.querySelectorAll("[data-tabs]").forEach(positionTabMoves);
};

const rememberTransformationTabs = (operation, index, count) => {
  const key = (item) => `/transformations/${item}/pipeline`;
  if (operation === "remove") {
    for (let item = index; item < count - 1; item += 1) {
      if (tabSelection.has(key(item + 1))) tabSelection.set(key(item), tabSelection.get(key(item + 1)));
      else tabSelection.delete(key(item));
    }
    tabSelection.delete(key(count - 1));
    return;
  }
  const other = index + (operation === "up" ? -1 : 1);
  const selected = tabSelection.get(key(index));
  const otherSelected = tabSelection.get(key(other));
  if (otherSelected === undefined) tabSelection.delete(key(index));
  else tabSelection.set(key(index), otherSelected);
  if (selected === undefined) tabSelection.delete(key(other));
  else tabSelection.set(key(other), selected);
};

const rememberTabAction = (panel, action) => {
  const [operation, path] = action.split(":");
  const match = path?.match(/^(.*)\/(\d+)$/);
  const groupPath = operation === "add" ? path : match?.[1];
  const group = [...panel.querySelectorAll("[data-tabs]")].find(
    (item) => item.dataset.tabGroup === groupPath,
  );
  if (!group) return;
  const count = group.querySelectorAll(":scope > [data-tab-panels] > [data-tab-panel]").length;
  const index = Number(match?.[2]);
  if (groupPath === "/transformations" && ["up", "down", "remove"].includes(operation)) {
    rememberTransformationTabs(operation, index, count);
  }
  if (operation === "add") tabSelection.set(groupPath, count);
  if (operation === "remove") tabSelection.set(groupPath, Math.min(index, count - 2));
  if (operation === "up") tabSelection.set(groupPath, index - 1);
  if (operation === "down") tabSelection.set(groupPath, index + 1);
};

export { tabSelection, positionTabMoves, selectTab, rememberTabAction };
