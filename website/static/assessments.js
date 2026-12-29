(() => {
  const page = document.querySelector(".ma");
  const controls = [...page.querySelectorAll("[data-picker]")];
  function render() {
    const params = new URLSearchParams(location.search);
    for (const root of controls) {
      const field = root.querySelector("select");
      field.value = params.get(field.name) || field.options[0].value;
      if (field.selectedIndex < 0) field.selectedIndex = 0;
      root.querySelectorAll("[data-choice]").forEach((item) => {
        item.hidden = item.dataset.choice !== field.value;
      });
    }
  }
  page.classList.add("ma-js");
  controls.forEach((root) =>
    root.addEventListener("change", (event) => {
      const { name, value } = event.target;
      const url = new URL(location.href);
      url.searchParams.set(name, value);
      history.pushState(null, "", url);
      render();
    }),
  );
  document
    .getElementById("ma-print")
    .addEventListener("click", () => window.print());
  window.addEventListener("popstate", render);
  render();
})();
