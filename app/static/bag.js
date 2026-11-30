// Check tokens off without reloading. Without this script the forms still work with a reload.
(() => {
  const count = document.getElementById("packed-count");
  document.querySelectorAll("form.toggle").forEach((form) => {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = form.querySelector("button");
      const field = form.querySelector("input[name=packed]");
      button.disabled = true;
      try {
        const r = await fetch(form.action, {
          method: "POST",
          headers: { Accept: "application/json" },
          body: new FormData(form),
        });
        if (!r.ok) throw new Error(r.status);
        const data = await r.json();
        button.classList.toggle("done", data.packed);
        button.setAttribute("aria-pressed", data.packed ? "true" : "false");
        field.value = data.packed ? "0" : "1";
        const done = document.querySelectorAll("form.toggle .check.done").length;
        count.textContent = done + " of " + count.dataset.total + " packed";
      } catch (e) {
        form.submit();  // fall back to a normal post and reload
      } finally {
        button.disabled = false;
      }
    });
  });
})();
