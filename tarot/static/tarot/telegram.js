async function openReading() {
  const app = window.Telegram?.WebApp;
  app?.ready();
  if (!app?.initData) throw new Error();
  app.expand();
  const data = new FormData(document.querySelector("form"));
  data.set("init_data", app.initData);
  const response = await fetch(location.pathname + location.search, {
    method: "POST",
    body: data,
    signal: AbortSignal.timeout(12000),
  });
  if (!response.ok) throw new Error();
  location.replace((await response.json()).url);
}
openReading().catch(() => {
  document.querySelector("[role=status]").hidden = true;
  document.getElementById("retry").hidden = false;
});
