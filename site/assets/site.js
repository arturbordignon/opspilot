// OpsPilot website behaviour.
// The landing page's app window plays a morning of work: cases arrive one after another, tick
// through their steps, and the decisions they stop for land in "Needs you", where the visitor can
// approve, edit or reject them. Use-case pages play their case when it scrolls into view.
// Without JavaScript, or with reduced motion, everything is simply shown finished.
(() => {
  const root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const canPlay = !calm && "IntersectionObserver" in window;
  const STEP_MS = 650;
  const CHECK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));

  // ---- header -------------------------------------------------------------------------------
  const head = document.querySelector(".site-head");
  const onScroll = () => head?.classList.toggle("is-scrolled", scrollY > 8);
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // ---- decisions ------------------------------------------------------------------------------
  const counters = [...document.querySelectorAll("[data-count]")];
  const empties = [...document.querySelectorAll(".rail-empty")];
  const asks = [...document.querySelectorAll(".ask")];
  const shown = new Set();   // filled once cases are set up, from whatever is visible then
  const resolved = new Set();

  function refreshCount() {
    const waiting = [...shown].filter((id) => !resolved.has(id)).length;
    counters.forEach((el) => { el.textContent = waiting; el.toggleAttribute("data-zero", waiting === 0); });
    empties.forEach((el) => { el.hidden = shown.size > 0; });
  }

  function surface(ask) {
    if (!ask || shown.has(ask.dataset.ask)) return;
    shown.add(ask.dataset.ask);
    ask.classList.remove("is-queued");
    if (!calm) ask.classList.add("is-arriving");
    refreshCount();
  }

  function resolve(ask, message) {
    ask.classList.add("is-resolved");
    ask.querySelector(".ask__done").textContent = message;
    resolved.add(ask.dataset.ask);
    shown.add(ask.dataset.ask);
    const card = document.getElementById(`case-${ask.dataset.case}`);
    const held = card?.querySelector(".step--held");
    if (held) {
      if (ask.dataset.after) held.querySelector(".step__text").textContent = ask.dataset.after;
      held.classList.replace("step--held", "step--done");
      held.querySelector(".step__icon").innerHTML = CHECK;
    }
    const pill = card?.querySelector(".pill");
    if (pill) { pill.dataset.state = "done"; pill.textContent = "Done"; }
    refreshCount();
  }

  asks.forEach((ask) => {
    const edit = ask.querySelector(".ask__edit");
    const input = edit?.querySelector("input");
    ask.addEventListener("click", (event) => {
      const action = event.target.closest("[data-action]")?.dataset.action;
      if (action === "approve") resolve(ask, ask.dataset.approved);
      if (action === "reject") resolve(ask, ask.dataset.rejected);
      if (action === "edit") { edit.classList.add("is-open"); input.focus(); input.select(); }
      if (action === "confirm") {
        const value = Number(input.value);
        const original = Number(ask.dataset.amount);
        if (!value || value <= 0) return input.focus();
        resolve(ask, value === original ? ask.dataset.approved
          : `Approved $${value.toFixed(2)} instead of $${original.toFixed(2)}. Lesson saved: ${ask.dataset.lesson}`);
      }
    });
    input?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); ask.querySelector('[data-action="confirm"]').click(); }
    });
  });

  // ---- cases ----------------------------------------------------------------------------------
  const askFor = (card) => document.querySelector(`.ask[data-case="${card.id.replace("case-", "")}"]`);

  function setPill(card, working) {
    const pill = card.querySelector(".pill");
    if (!pill || pill.dataset.state === "done" && !working) return;
    if (working) { pill.dataset.state = "working"; pill.textContent = "Working"; }
    else { pill.dataset.state = pill.dataset.final; pill.textContent = pill.dataset.finalText; }
  }

  function finish(card) {
    card.querySelectorAll(".step").forEach((s) => s.classList.remove("is-pending"));
    card.querySelectorAll(".case__summary").forEach((el) => { el.hidden = false; });
    surface(askFor(card));
    setPill(card, false);
  }

  function prepare(card) {
    card.querySelectorAll(".step").forEach((s) => s.classList.add("is-pending"));
    card.querySelectorAll(".case__summary").forEach((el) => { el.hidden = true; });
    const ask = askFor(card);
    if (ask && card.contains(ask)) ask.classList.add("is-queued");
    setPill(card, true);
  }

  async function play(card) {
    const steps = [...card.querySelectorAll(".step")];
    for (const step of steps) {
      await wait(STEP_MS);
      step.classList.remove("is-pending");
      step.classList.add("is-now");
      if (step.classList.contains("step--held")) surface(askFor(card));
    }
    card.querySelectorAll(".case__summary").forEach((el) => { el.hidden = false; });
    setPill(card, false);
  }

  // the landing page's window: a feed that fills up, newest on top
  const feed = document.querySelector(".feed");
  const feedCases = feed ? [...feed.querySelectorAll(".case[data-order]")].sort((a, b) => a.dataset.order - b.dataset.order) : [];
  // cases elsewhere on a page play on their own when they come into view
  const loose = [...document.querySelectorAll(".case[data-play]")].filter((c) => !feed?.contains(c));

  if (!canPlay) {
    [...feedCases, ...loose].forEach(finish);
  } else {
    feedCases.forEach((card) => { card.classList.add("is-queued"); prepare(card); });
    document.querySelectorAll(".app-rail .ask").forEach((a) => a.classList.add("is-queued"));
    loose.forEach(prepare);
    const seen = new IntersectionObserver((entries) => entries.forEach(async (entry) => {
      if (!entry.isIntersecting) return;
      seen.unobserve(entry.target);
      if (entry.target === feed) {
        for (const card of feedCases) {
          card.classList.remove("is-queued");
          card.classList.add("is-arriving");
          feed.scrollTop = 0;
          await play(card);
          await wait(900);
        }
      } else {
        play(entry.target);
      }
    }), { threshold: 0.3 });
    if (feed) seen.observe(feed);
    loose.forEach((card) => seen.observe(card));
  }

  // ---- copy buttons -------------------------------------------------------------------------------
  document.querySelectorAll(".copy").forEach((button) => button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      button.textContent = "Copied";
    } catch {
      button.textContent = "Select it";
    }
    setTimeout(() => { button.textContent = "Copy"; }, 1800);
  }));

  asks.filter((a) => !a.classList.contains("is-queued")).forEach((a) => shown.add(a.dataset.ask));
  refreshCount();
})();
