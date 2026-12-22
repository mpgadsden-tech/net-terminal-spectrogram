// Net Terminal Spectrogram — Sine JavaScript mod for Zen Browser.
// Receives FFT bands from the local PipeWire helper over loopback WebSocket.
(() => {
  if (window.__netTerminalSpectrogramLoaded) return;
  window.__netTerminalSpectrogramLoaded = true;

  const TOOLBAR_ID = "zen-media-controls-toolbar";
  const WS_URL = "ws://127.0.0.1:18765/ntscope-v1-7c1a9d3e5b2f4a8c9d0e1f6a3b5c7d9e";
  const BANDS = 64;
  const HISTORY = 180;
  const history = [];
  let latest = new Array(BANDS).fill(0);
  let socket = null;
  let reconnectTimer = null;
  let raf = 0;
  let lastFrame = 0;

  const log = (...args) => console.info("[Net Terminal Spectrogram]", ...args);

  function connect() {
    if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) return;
    try {
      socket = new WebSocket(WS_URL);
      socket.onopen = () => log("PipeWire link online");
      socket.onmessage = event => {
        try {
          const packet = JSON.parse(event.data);
          if (Array.isArray(packet.bands)) {
            latest = packet.bands.slice(0, BANDS).map(v => Math.max(0, Math.min(255, Number(v) || 0)));
            while (latest.length < BANDS) latest.push(0);
            history.push(latest.slice());
            if (history.length > HISTORY) history.shift();
          }
        } catch (_) {}
      };
      socket.onclose = () => {
        socket = null;
        if (!reconnectTimer) reconnectTimer = setTimeout(() => { reconnectTimer = null; connect(); }, 2500);
      };
      socket.onerror = () => { try { socket.close(); } catch (_) {} };
    } catch (error) {
      log("WebSocket unavailable", error);
    }
  }

  function draw(canvas) {
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.round(rect.width * dpr));
    const height = Math.max(1, Math.round(rect.height * dpr));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const ctx = canvas.getContext("2d", { alpha: false });
    ctx.fillStyle = "#070609";
    ctx.fillRect(0, 0, width, height);

    // Right-to-left spectrogram: low frequencies at bottom, treble at top.
    const cols = Math.min(HISTORY, Math.max(1, history.length));
    const cellW = width / HISTORY;
    const cellH = height / BANDS;
    for (let x = 0; x < cols; x++) {
      const frame = history[history.length - cols + x];
      for (let band = 0; band < BANDS; band++) {
        const value = frame[band] / 255;
        if (value < .035) continue;
        const y = height - (band + 1) * cellH;
        // bass = red, mids = orange, highs = amber; restrained CRT bloom.
        const r = Math.round(90 + 165 * Math.min(1, value * 1.5));
        const g = Math.round(20 + 181 * Math.pow(value, 1.25) * (band / BANDS));
        const b = Math.round(12 + 28 * value);
        ctx.fillStyle = \`rgba(\${r},\${g},\${b},\${.18 + value * .82})\`;
        ctx.fillRect(x * cellW, y, Math.max(1, cellW + .4), Math.max(1, cellH + .3));
      }
    }
    // Fine scanlines and gold baseline.
    ctx.fillStyle = "rgba(255,220,220,.055)";
    for (let y = 0; y < height; y += Math.max(3, Math.round(3 * dpr))) ctx.fillRect(0, y, width, 1);
    ctx.fillStyle = "rgba(255,201,60,.62)";
    ctx.fillRect(0, height - 1, width, 1);
  }

  function ensureCard(card) {
    if (card.querySelector(":scope > .nt-spectrogram-wrap")) return;
    const wrap = document.createElement("div");
    wrap.className = "nt-spectrogram-wrap";
    wrap.setAttribute("aria-hidden", "true");
    const canvas = document.createElement("canvas");
    canvas.className = "nt-spectrogram-canvas";
    const status = document.createElement("span");
    status.className = "nt-spectrogram-status";
    status.textContent = "WAITING";
    wrap.append(canvas, status);
    card.appendChild(wrap);
    card.__ntSpectrogram = { canvas, status };
  }

  function refresh() {
    const toolbar = document.getElementById(TOOLBAR_ID);
    if (!toolbar) return;
    const cards = toolbar.querySelectorAll(".zen-media-card");
    cards.forEach(card => ensureCard(card));
    const hasCards = cards.length > 0;
    if (hasCards) connect();
    else if (socket && socket.readyState < WebSocket.CLOSING) {
      try { socket.close(); } catch (_) {}
      socket = null;
    }
  }

  function render(now) {
    raf = 0;
    if (now - lastFrame < 45) { raf = requestAnimationFrame(render); return; }
    lastFrame = now;
    const toolbar = document.getElementById(TOOLBAR_ID);
    if (toolbar) {
      toolbar.querySelectorAll(".zen-media-card").forEach(card => {
        ensureCard(card);
        const ui = card.__ntSpectrogram;
        if (!ui) return;
        draw(ui.canvas);
        ui.status.textContent = socket && socket.readyState === WebSocket.OPEN ? "LIVE" : "LINK OFFLINE";
        ui.status.style.color = socket && socket.readyState === WebSocket.OPEN ? "#e53935" : "#8b5656";
      });
    }
    raf = requestAnimationFrame(render);
  }

  function start() {
    const toolbar = document.getElementById(TOOLBAR_ID);
    if (toolbar) {
      new MutationObserver(refresh).observe(toolbar, { childList: true, subtree: true });
      refresh();
    } else {
      const observer = new MutationObserver(() => {
        const found = document.getElementById(TOOLBAR_ID);
        if (found) { observer.disconnect(); new MutationObserver(refresh).observe(found, { childList: true, subtree: true }); refresh(); }
      });
      observer.observe(document.documentElement, { childList: true, subtree: true });
    }
    refresh();
    if (!raf) raf = requestAnimationFrame(render);
    window.addEventListener("unload", () => {
      if (raf) cancelAnimationFrame(raf);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      try { socket?.close(); } catch (_) {}
    }, { once: true });
  }

  if (window.gBrowserInit?.delayedStartupFinished) start();
  else {
    const observer = subject => {
      if (subject === window) {
        Services.obs.removeObserver(observer, "browser-delayed-startup-finished");
        start();
      }
    };
    Services.obs.addObserver(observer, "browser-delayed-startup-finished");
  }
})();