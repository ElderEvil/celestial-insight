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
    const match = form.elements.use_jev_guidance;
    if (match && (!auto || form.elements.cards_only.checked)) match.checked = false;
    const key = auto ? suggestions[intent.value + ":" + theme.value]?.[0] : spread.value;
    const label = Array.from(spread.options).find((option) => option.value === key)?.text;
    form.querySelector("#suggestion").textContent = (auto && label ? label + " · " : "") + (hints[key] || "");
    if (match?.checked) form.querySelector("#suggestion").textContent = hints.jev;
    const selected = form.querySelector(".mentor-card input:checked");
    if (selected) {
      form.closest(".workspace").dataset.reader = selected.dataset.reader;
      question.placeholder = selected.dataset.prompt;
    }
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

// The interpretation replaces the article. Keep only unseen positions across that swap.
const unseenCards = new Set();
let revealObserver;

function revealCards(reading, freshDraw) {
  revealObserver?.disconnect();
  if (!window.IntersectionObserver || !matchMedia("(prefers-reduced-motion: no-preference)").matches) {
    unseenCards.clear();
    return;
  }

  const tiles = reading.querySelectorAll(".card-tile");
  if (freshDraw) {
    unseenCards.clear();
    tiles.forEach((tile) => unseenCards.add(tile.id));
  }
  const interpreted = reading.querySelector(".insight");
  if (interpreted) reading.dataset.interpreted = unseenCards.size ? "pending" : "ready";
  if (!unseenCards.size) return;

  revealObserver = new IntersectionObserver(
    (entries, observer) => {
      const visible = entries.filter((entry) => entry.isIntersecting && entry.target.isConnected);
      const stagger = 145;
      const lastTurn = (visible.length - 1) * stagger;
      for (const [index, entry] of visible.entries()) {
        const tile = entry.target.closest(".card-tile");
        observer.unobserve(entry.target);
        unseenCards.delete(tile.id);
        // HTMX restores the inline style of the matched tile ID while settling.
        entry.target.style.setProperty("--delay", index * stagger + "ms");
        for (const copy of tile.querySelectorAll(":scope > div:not(.card-art)")) {
          copy.style.setProperty("--copy-delay", lastTurn + index * 65 + "ms");
        }
        tile.dataset.reveal = "turn";
      }
      // Shorter interpretations can bring another row into view on mobile.
      if (reading.dataset.interpreted === "pending") {
        const turns = visible.flatMap(({ target }) => target.getAnimations?.() ?? []);
        reading.dataset.interpreted = "waiting";
        Promise.allSettled(turns.map((turn) => turn.finished)).then(() => {
          reading.dataset.interpreted = "ready";
        });
      }
    },
    { rootMargin: "0px 0px -44px" },
  );
  for (const tile of tiles) {
    if (!unseenCards.has(tile.id)) continue;
    tile.dataset.reveal = "waiting";
    revealObserver.observe(tile.querySelector(".card-art"));
  }
}

function showNetworkError() {
  const warning = document.querySelector("#network-error");
  warning.hidden = false;
  warning.scrollIntoView({ block: "nearest" });
}

// Back/Forward replaces the whole body without an afterSwap event.
document.addEventListener("htmx:historyRestore", () => {
  revealObserver?.disconnect();
  unseenCards.clear();
  prepareForm();
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted) prepareForm();
});

document.addEventListener("htmx:beforeRequest", () => {
  document.querySelector("#network-error").hidden = true;
});
document.addEventListener("htmx:beforeSwap", (event) => {
  // A fast guide response replaces the whole spread. Let visible cards finish turning first.
  const reading = event.detail.target;
  if (reading.matches("article.reading") && reading.getAnimations) {
    let remaining = 0;
    for (const animation of reading.getAnimations({ subtree: true })) {
      if (animation.animationName === "turn-card") {
        remaining = Math.max(remaining, animation.effect.getComputedTiming().endTime - animation.currentTime);
      }
    }
    if (remaining > 0) event.detail.swapOverride = "outerHTML swap:" + Math.ceil(remaining + 32) + "ms";
  }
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
    revealCards(reading, event.detail.xhr.status === 201);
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
