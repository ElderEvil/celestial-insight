document.addEventListener("htmx:beforeSwap", (event) => {
  if ([422, 429].includes(event.detail.xhr.status)) {
    event.detail.shouldSwap = true;
    event.detail.isError = false;
  }
});

function enableSamples() {
  const button = document.querySelector("#sample");
  if (!button) return;
  const spread = document.querySelector("#id_reading_type");
  const theme = document.querySelector("#id_theme");
  const intent = document.querySelector("#id_intent");
  const suggestions = JSON.parse(document.querySelector("#spread-suggestions").textContent);
  const update = () => {
    const recommended = suggestions[intent.value + ":" + theme.value];
    const label = spread.querySelector('option[value="' + recommended[0] + '"]').textContent;
    document.querySelector("#suggestion").textContent = spread.value === "suggest" ? "✦ " + label : "";
  };
  for (const field of [spread, theme, intent]) field.onchange = update;
  update();
  button.hidden = false;
  button.onclick = () => {
    const questions = document.querySelector("#questions").content.children;
    const field = document.querySelector("#id_question");
    const choices = [...questions].map((q) => q.textContent).filter((q) => q !== field.value);
    field.value = choices[Math.floor(Math.random() * choices.length)];
    field.focus();
  };
}
enableSamples();
document.addEventListener("htmx:afterSwap", enableSamples);
