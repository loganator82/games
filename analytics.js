// Visitor counting for Pixel Pit Games, using GoatCounter (no cookies, no personal data).
// To turn it on: make a free account at goatcounter.com and put your site name in CODE below.
// If you choose "pixelpit", your stats live at https://pixelpit.goatcounter.com. Leave CODE empty and nothing is sent.
(() => {
  const CODE = "loganator82";

  window.trackEvent = () => {};                       // safe to call from anywhere; does nothing until CODE is set
  if (!CODE) return;

  // Skip counting my own visits: run  localStorage.skipgc = "t"  once in the browser console on this site.
  const s = document.createElement("script");
  s.async = true;
  s.src = "https://gc.zgo.at/count.js";
  s.dataset.goatcounter = `https://${CODE}.goatcounter.com/count`;
  document.head.appendChild(s);

  window.trackEvent = (name) => {
    try { window.goatcounter.count({ path: name, title: name, event: true }); } catch (e) { /* not loaded yet or blocked */ }
  };
})();
