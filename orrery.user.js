// ==UserScript==
// @name         Orrery · claude.ai
// @namespace    https://github.com/lazypanic999/orrery
// @version      1.0
// @description  Tells your local Orrery map when Claude is writing in a claude.ai chat. Sends only the chat title, its address and whether Claude is busy, and only to your own computer.
// @match        https://claude.ai/*
// @grant        GM_xmlhttpRequest
// @connect      127.0.0.1
// @connect      localhost
// @run-at       document-idle
// @noframes
// ==/UserScript==
(function () {
  'use strict';
  const PORT = '__PORT__';
  const ENDPOINT = 'http://127.0.0.1:' + (/^\d+$/.test(PORT) ? PORT : '4747') + '/api/web';
  // chat, project task or Claude Code session id from the address bar
  const conv = () => {
    const m = location.pathname.match(/\/(?:chat|task|tasks|session|code)\/([\w-]{8,})/);
    return m ? m[1] : null;
  };
  const title = () => document.title.replace(/\s*[-–|·]\s*Claude\s*$/i, '').trim() || 'claude.ai';
  // Claude is writing when a message is streaming or the stop button is on screen
  const busy = () => !!document.querySelector(
    '[data-is-streaming="true"], button[aria-label*="Stop" i], button[aria-label*="Durdur" i], button[aria-label*="Arrêter" i], button[aria-label*="Detener" i], button[aria-label*="Stopp" i]');
  let lastBusy = false, lastSent = 0;
  function send(force) {
    const id = conv();
    if (!id) return;
    const b = busy();
    const now = Date.now();
    // every 5 s while open; at once when Claude starts or stops writing
    if (!force && b === lastBusy && now - lastSent < 5000) return;
    lastBusy = b; lastSent = now;
    GM_xmlhttpRequest({
      method: 'POST', url: ENDPOINT, timeout: 3000,
      headers: { 'Content-Type': 'application/json', 'X-Orrery': '1' },
      data: JSON.stringify({ conv: id, title: title(), url: location.origin + location.pathname, busy: b }),
      onerror() {}, ontimeout() {}
    });
  }
  setInterval(() => send(false), 1000);
  send(true);
})();
