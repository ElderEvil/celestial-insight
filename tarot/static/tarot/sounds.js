// Synthesize short cues locally, only after the listener opts in.
(() => {
  if (!window.AudioContext) return;

  const key = "celestial.sound";
  let enabled = false;
  let audio;
  try {
    enabled = localStorage.getItem(key) === "on";
  } catch {
    // Storage can be unavailable in embedded browsers.
  }

  function showState() {
    const button = document.querySelector(".sound-toggle");
    if (!button) return;
    button.hidden = false;
    button.setAttribute("aria-pressed", String(enabled));
    button.title = enabled ? button.dataset.disable : button.dataset.enable;
  }

  function play(cue) {
    if (!enabled || document.hidden) return;
    try {
      audio ??= new AudioContext();
      if (audio.state !== "running") audio.resume().catch(() => {});
      cue(audio, audio.currentTime + 0.01);
    } catch {
      // A webview can expose Web Audio but block playback.
      enabled = false;
      showState();
    }
  }

  function envelope(ctx, start, attack, duration, volume) {
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0, start);
    gain.gain.linearRampToValueAtTime(volume, start + attack);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
    gain.connect(ctx.destination);
    return gain;
  }

  function note(ctx, start, frequency, duration, volume) {
    const tone = ctx.createOscillator();
    tone.frequency.value = frequency;
    tone.connect(envelope(ctx, start, 0.012, duration, volume));
    tone.start(start);
    tone.stop(start + duration);
  }

  function chime(ctx, start) {
    note(ctx, start, 523.25, 0.85, 0.085);
    note(ctx, start + 0.085, 659.25, 0.9, 0.06);
    note(ctx, start + 0.17, 784, 1.1, 0.045);
  }

  // Two short sweeps of filtered noise mimic cards sliding over paper.
  function draw(ctx, start) {
    const paper = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * 0.2), ctx.sampleRate);
    const samples = paper.getChannelData(0);
    for (let i = 0; i < samples.length; i++) samples[i] = Math.random() * 2 - 1;
    for (const offset of [0, 0.09]) {
      const at = start + offset;
      const slide = ctx.createBufferSource();
      slide.buffer = paper;
      const filter = ctx.createBiquadFilter();
      filter.type = "bandpass";
      filter.frequency.setValueAtTime(950, at);
      filter.frequency.exponentialRampToValueAtTime(3200, at + 0.16);
      slide.connect(filter).connect(envelope(ctx, at, 0.035, 0.2, 0.17));
      slide.start(at);
    }
  }

  showState();
  document.addEventListener("htmx:historyRestore", showState);
  document.addEventListener("click", (event) => {
    if (!event.target.closest(".sound-toggle")) return;
    enabled = !enabled;
    if (enabled) play(chime);
    else if (audio) {
      audio.close().catch(() => {});
      audio = undefined;
    }
    showState();
    try {
      localStorage.setItem(key, enabled ? "on" : "off");
    } catch {
      // The control still works for this page.
    }
  });

  document.addEventListener("change", (event) => {
    if (event.target.matches(".mentor-card input:checked")) {
      play((ctx, start) => note(ctx, start, 392, 0.32, 0.06));
    }
  });
  document.addEventListener("htmx:beforeRequest", (event) => {
    if (event.detail.elt.matches(".journey-form")) play(draw);
  });
  document.addEventListener("htmx:afterSwap", (event) => {
    // Only a newly persisted draw, never a validation error or interpretation refresh.
    if (event.detail.xhr.status === 201 && document.querySelector("article.reading")) play(chime);
  });
})();
