(() => {
  "use strict";

  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const yearEl = document.getElementById("year");
  if (yearEl) yearEl.textContent = String(new Date().getFullYear());

  // Scroll reveal
  const revealEls = document.querySelectorAll("[data-reveal]");
  if (prefersReduced || !("IntersectionObserver" in window)) {
    revealEls.forEach((el) => el.classList.add("is-visible"));
  } else {
    const io = new IntersectionObserver(
      (entries, obs) => {
        entries.forEach((entry, i) => {
          if (!entry.isIntersecting) return;
          const sibs = Array.from(entry.target.parentElement.querySelectorAll("[data-reveal]"));
          const delay = Math.min(sibs.indexOf(entry.target), 5) * 80;
          setTimeout(() => entry.target.classList.add("is-visible"), delay);
          obs.unobserve(entry.target);
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -8% 0px" }
    );
    revealEls.forEach((el) => io.observe(el));
  }

  // Number formatting
  const nf = new Intl.NumberFormat("ru-RU");

  function animateCount(el, target) {
    if (prefersReduced) {
      el.textContent = nf.format(target);
      return;
    }
    const duration = 1400;
    const start = performance.now();
    function frame(now) {
      const t = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = nf.format(Math.round(target * eased));
      if (t < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  // Live stats
  const statEls = Array.from(document.querySelectorAll("[data-stat]"));
  const statusEl = document.getElementById("stat-status");
  const grid = document.getElementById("stat-grid");
  let loaded = false;

  function setStatusError() {
    if (statusEl) statusEl.textContent = "Статистика временно недоступна. Цифры появятся при подключении.";
    statEls.forEach((el) => {
      if (el.dataset.format !== "text") el.textContent = "—";
    });
  }

  function renderStats(data) {
    statEls.forEach((el) => {
      const key = el.dataset.stat;
      const value = data[key];
      if (value === undefined || value === null) {
        el.textContent = "—";
        return;
      }
      if (el.dataset.format === "text") {
        el.textContent = String(value);
      } else {
        animateCount(el, Number(value) || 0);
      }
    });
    if (statusEl) statusEl.textContent = "Полностью анонимно — только агрегаты, без персональных данных.";
  }

  function loadStats() {
    if (loaded) return;
    loaded = true;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    fetch("/api/stats", { signal: controller.signal, headers: { Accept: "application/json" } })
      .then((r) => {
        if (!r.ok) throw new Error("bad status " + r.status);
        return r.json();
      })
      .then((data) => renderStats(data))
      .catch(() => setStatusError())
      .finally(() => clearTimeout(timer));
  }

  // Load stats when section nears viewport (fallback: immediate)
  if (grid && "IntersectionObserver" in window) {
    const so = new IntersectionObserver(
      (entries, obs) => {
        if (entries.some((e) => e.isIntersecting)) {
          loadStats();
          obs.disconnect();
        }
      },
      { rootMargin: "200px" }
    );
    so.observe(grid);
  } else {
    loadStats();
  }
})();
