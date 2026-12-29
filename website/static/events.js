(() => {
  const root = document.querySelector(".ev");
  if (!root) return;
  const url = new URL(location.href);
  root.querySelectorAll("[data-switch]").forEach((group) => {
    const key = group.dataset.switch;
    const buttons = Array.from(group.querySelectorAll("button"));
    const panels = root.querySelectorAll("[data-" + key + "]");
    function show(button) {
      for (const b of buttons)
        b.setAttribute("aria-pressed", String(b === button));
      for (const p of panels)
        p.classList.toggle("ev-off", p.dataset[key] !== button.value);
    }
    show(
      buttons.find((b) => b.value === url.searchParams.get(key)) || buttons[0],
    );
    for (const button of buttons)
      button.addEventListener("click", () => {
        show(button);
        const current = new URL(location.href);
        if (button === buttons[0]) current.searchParams.delete(key);
        else current.searchParams.set(key, button.value);
        history.replaceState(null, "", current);
      });
  });
  const field = root.querySelector("#ev-filter");
  const terms = root.querySelectorAll("[data-term]");
  function filter() {
    const match = field.value.trim().toLowerCase();
    let count = 0,
      n = 0;
    for (const item of terms) {
      const on = item.dataset.term.toLowerCase().includes(match);
      item.classList.toggle("ev-off", !on);
      if (on) {
        count++;
        n += Number(item.querySelector("b").textContent);
      }
    }
    root.querySelector("#ev-found").textContent =
      count +
      " of " +
      terms.length +
      " terms · " +
      n +
      (n === 1 ? " event" : " events");
  }
  if (field) {
    field.addEventListener("input", filter);
    filter();
  }
  root
    .querySelector("#ev-print")
    .addEventListener("click", () => window.print());
  root.classList.add("ev-live");
})();
