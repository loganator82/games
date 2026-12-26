// Start screen, back button and fullscreen for a game page. Loaded by tools/decorate_pygbag.py.
(() => {
  const script = document.currentScript;
  const slug = script && script.dataset.game;
  const g = (typeof GAMES !== "undefined" ? GAMES : []).find((x) => x.slug === slug) || { title: document.title, controls: [], tags: [] };
  const root = "../";
  const $ = (tag, cls, text, parent) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  };
  const touch = matchMedia("(pointer: coarse)").matches;

  // font for the title (optional; falls back to a heavy system font)
  const f = document.createElement("link");
  f.rel = "stylesheet"; f.href = "https://fonts.googleapis.com/css2?family=Bungee&display=swap";
  document.head.appendChild(f);

  const cover = $("div", touch && g.needsKeyboard ? "touch" : "", "", document.body);
  cover.id = "cover";
  if (g.accent) cover.style.setProperty("--accent", g.accent);
  if (g.poster) { const bg = $("img", "bg", "", cover); bg.src = root + g.poster; bg.alt = ""; }
  const back = $("a", "back", "← Pixel Pit Games", cover);
  back.href = root;
  const panel = $("div", "panel", "", cover);
  $("h1", "", g.title, panel);
  if (g.tagline) $("p", "tag", g.tagline, panel);
  const btn = $("button", "", touch && g.needsKeyboard ? "Try anyway" : "Play", panel);
  btn.id = "playBtn";
  const status = $("div", "status", "Loading game…", panel);
  const bar = $("div", "bar", "", panel); $("i", "", "", bar);
  $("div", "warn", "This game needs a keyboard, so it won't work well on a phone. Open this page on a laptop to play.", panel);
  if (g.controls && g.controls.length) {
    const keys = $("div", "keys", "", panel);
    for (const c of g.controls) { const row = $("div", "", "", keys); $("b", "", c.who, row); $("span", "", c.keys, row); }
  }

  // top bar: appears when the mouse moves, hides again when it stops
  const top = $("div", "", "", document.body);
  top.id = "bar";
  const home = $("a", "", "← Pixel Pit Games", top); home.href = root;
  const fs = $("button", "", "Fullscreen", top);
  fs.onclick = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen().catch(() => {});
    focusGame();
  };
  if (touch) top.style.display = "none";     // its hidden home link would sit on the game's MENU button
  let hideTimer;
  addEventListener("mousemove", () => {
    if (!cover.classList.contains("gone")) return;
    top.classList.add("show"); clearTimeout(hideTimer);
    hideTimer = setTimeout(() => top.classList.remove("show"), 2200);
  });

  const focusGame = () => { const c = document.getElementById("canvas"); if (c) c.focus(); };
  // pygbag asks "leave site?" when you navigate away; for a back link that's just annoying
  const leave = () => { window.onbeforeunload = null; };
  back.addEventListener("click", leave); home.addEventListener("click", leave);

  btn.addEventListener("click", () => {          // this click is also what the browser needs to allow sound
    if (window.trackEvent) window.trackEvent("play/" + slug);          // counted once per click on Play
    btn.disabled = true; btn.textContent = "Starting…"; btn.style.opacity = ".7";
    focusGame();
  });

  // mirror pygbag's progress messages, and drop the cover once the game is running
  const box = document.getElementById("infobox");
  const sync = () => {
    if (!box) return;
    if (box.style.display === "none") {
      setTimeout(() => { cover.classList.add("gone"); focusGame(); }, 250);
      setTimeout(() => cover.remove(), 900);
      return;
    }
    const t = (box.textContent || "").trim();
    if (/ready to start/i.test(t)) { cover.classList.add("ready"); status.textContent = "Ready!"; }
    else if (t) status.textContent = t.replace(/\s*\.\.\.$/, "…");
  };
  if (box) new MutationObserver(sync).observe(box, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ["style"] });
  sync();
})();
