function prepareForm() {
  const form = document.querySelector(".journey-form");
  if (!form) return;
  const { question, reading_type: spread, theme, intent } = form.elements;
  const suggestions = JSON.parse(form.querySelector("#spread-suggestions").textContent);
  const hints = JSON.parse(form.querySelector("#spread-hints").textContent);
  const toggle = form.querySelector("#toggle-guides");
  if (toggle) {
    const cards = [...form.querySelectorAll(".mentor-card")];
    const showGuides = (expanded) => {
      toggle.setAttribute("aria-expanded", String(expanded));
      // Keep the chosen reader in the compact row, including after form validation.
      const selected = cards.findIndex((card) => card.querySelector("input").checked);
      cards.forEach((card, index) => {
        card.hidden = !expanded && index > 1 && index !== Math.max(2, selected);
      });
    };
    toggle.hidden = false;
    toggle.onclick = () => showGuides(toggle.getAttribute("aria-expanded") !== "true");
    showGuides(false);
  }
  const update = () => {
    const auto = spread.value === "suggest";
    const match = form.elements.use_jev;
    if (match && (!auto || form.elements.cards_only.checked)) match.checked = false;
    const key = auto ? suggestions[intent.value + ":" + theme.value]?.[0] : spread.value;
    const label = Array.from(spread.options).find((option) => option.value === key)?.text;
    form.querySelector("#suggestion").textContent = (auto && label ? label + " · " : "") + (hints[key] || "");
    if (match?.checked) form.querySelector("#suggestion").textContent = hints.jev;
    form.querySelectorAll("[data-guide]").forEach((bio) => {
      bio.hidden = form.elements.mentor.value !== bio.dataset.guide;
    });
  };
  form.onchange = update;
  update();

  const sample = form.querySelector("#sample");
  const choices = [...form.querySelector("#questions").content.children].map((item) => item.textContent);
  const allowSample = () => {
    sample.hidden = question.value.trim() !== "" && !choices.includes(question.value);
  };
  question.oninput = allowSample;
  allowSample();
  sample.onclick = () => {
    question.value = choices[(choices.indexOf(question.value) + 1) % choices.length];
    question.focus();
    question.select();
  };
}

function showNetworkError() {
  const warning = document.querySelector("#network-error");
  warning.hidden = false;
  warning.scrollIntoView({ block: "nearest" });
}

document.addEventListener("htmx:beforeRequest", () => {
  document.querySelector("#network-error").hidden = true;
});
document.addEventListener("htmx:beforeSwap", (event) => {
  if ([422, 429].includes(event.detail.xhr.status)) {
    event.detail.shouldSwap = true;
    event.detail.isError = false;
  }
});
for (const name of ["responseError", "sendError", "timeout"]) {
  document.addEventListener("htmx:" + name, showNetworkError);
}
document.addEventListener("htmx:afterSwap", (event) => {
  prepareForm();
  const reading = document.querySelector("article.reading");
  if (reading) {
    document.title = reading.dataset.title;
    document.querySelector(".language")?.remove();
    if (event.detail.xhr.status === 201) {
      reading.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  }
  const error = document.querySelector(".journey-form .errorlist");
  if (error) {
    error.setAttribute("role", "alert");
    error.scrollIntoView({ block: "center" });
    error.parentElement.querySelector("input,textarea,select")?.focus({ preventScroll: true });
  }
});
prepareForm();
