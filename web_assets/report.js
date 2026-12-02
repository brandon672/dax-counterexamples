(() => {
  "use strict";
  const list = document.getElementById("list");
  const items = Array.from(list.querySelectorAll(".formula"));
  const choices = Array.from(document.querySelectorAll("[data-filter]"));
  const failure = (state) => state === "error" || state === "mismatch";
  function refresh() {
    let shown = 0;
    for (const item of items) {
      item.hidden = choices.some((select) => {
        const key = select.dataset.filter;
        const value = select.value;
        if (!value) return false;
        return key === "state" && value === "failed" ? !failure(item.dataset.state) : item.dataset[key] !== value;
      });
      if (!item.hidden) shown++;
    }
    document.getElementById("shown").textContent = "Showing " + shown + " of " + items.length + " measures";
    document.getElementById("empty").hidden = shown !== 0;
  }
  choices.forEach((select) => select.addEventListener("change", refresh));
  const reset = document.getElementById("reset");
  if (reset) reset.addEventListener("click", () => {
    choices.forEach((select) => { select.value = ""; });
    refresh();
  });
  list.addEventListener("change", (event) => {
    const select = event.target.closest(".check-filter");
    if (!select) return;
    const block = select.closest(".checks");
    let visible = 0;
    block.querySelectorAll("[data-cell-state]").forEach((row) => {
      row.hidden = select.value === "failed" && !failure(row.dataset.cellState);
      if (!row.hidden) visible++;
    });
    block.querySelector(".check-empty").hidden = visible !== 0;
  });
})();
