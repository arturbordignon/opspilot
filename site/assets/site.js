// OpsPilot site: cases tick through their steps as they come into view, the decisions they stop
// for collect in the "Needs you" rail, and the visitor can approve, edit or reject them.
// Without JavaScript every step and decision is simply shown.
(() => {
  const root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const STEP_MS = 700;

  // ---- decisions ---------------------------------------------------------------------------
  const railItems = new Map([...document.querySelectorAll(".rail__item")].map((el) => [el.dataset.ask, el]));
  const counters = [...document.querySelectorAll("[data-count]")];
  const empty = document.querySelector(".rail__empty");
  const bar = document.querySelector(".mobile-bar");
  const shown = new Set();
  const resolved = new Set();

  function refreshCount() {
    const waiting = [...shown].filter((id) => !resolved.has(id)).length;
    counters.forEach((el) => {
      el.textContent = waiting;
      el.toggleAttribute("data-zero", waiting === 0);
    });
    if (empty) empty.hidden = shown.size > 0;
    if (bar) {
      bar.classList.toggle("is-on", waiting > 0);
      bar.querySelector("span").textContent = `${waiting} decision${waiting === 1 ? "" : "s"} need${waiting === 1 ? "s" : ""} you`;
    }
    const close = document.querySelector("[data-close-line]");
    if (close && shown.size && waiting === 0) close.textContent = close.dataset.done;
  }

  function surface(id) {
    if (!id || shown.has(id)) return;
    shown.add(id);
    const item = railItems.get(id);
    if (item) {
      item.classList.add("is-in");
      if (!calm) item.classList.add("is-new");
    }
    refreshCount();
  }

  const CHECK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';

  function resolve(ask, message, label) {
    const id = ask.dataset.ask;
    ask.classList.add("is-resolved");
    ask.querySelector(".ask__done").textContent = message;
    resolved.add(id);
    shown.add(id);
    const item = railItems.get(id);
    if (item) {
      item.classList.add("is-in", "is-resolved");
      item.querySelector("small").textContent = label;
    }
    const held = ask.closest(".case")?.querySelector(".step--held");
    if (held) {
      if (ask.dataset.after) held.querySelector(".step__text").textContent = ask.dataset.after;
      held.classList.replace("step--held", "step--done");
      held.querySelector(".step__icon").innerHTML = CHECK;
    }
    const pill = ask.closest(".case")?.querySelector(".pill");
    if (pill) { pill.dataset.state = "done"; pill.textContent = "Done"; }
    refreshCount();
  }

  document.querySelectorAll(".ask").forEach((ask) => {
    const edit = ask.querySelector(".ask__edit");
    ask.addEventListener("click", (event) => {
      const action = event.target.closest("[data-action]")?.dataset.action;
      if (!action) return;
      if (action === "approve") resolve(ask, ask.dataset.approved, "Approved by you");
      if (action === "reject") resolve(ask, ask.dataset.rejected, "Rejected by you");
      if (action === "edit") {
        edit.classList.add("is-open");
        edit.querySelector("input")?.focus();
      }
      if (action === "confirm") {
        const value = Number(edit.querySelector("input").value);
        const original = Number(ask.dataset.amount);
        if (!value || value <= 0) return edit.querySelector("input").focus();
        const money = `$${value.toFixed(2)}`;
        if (value === original) resolve(ask, ask.dataset.approved, "Approved by you");
        else resolve(ask, `Approved ${money} instead of $${original.toFixed(2)}. Lesson saved: ${ask.dataset.lesson}`,
          `Approved at ${money}`);
      }
    });
    edit?.querySelector("input")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); ask.querySelector('[data-action="confirm"]').click(); }
    });
  });

  bar?.querySelector("button").addEventListener("click", () => {
    const next = [...document.querySelectorAll(".ask")].find((a) => shown.has(a.dataset.ask) && !resolved.has(a.dataset.ask));
    next?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "center" });
  });

  // ---- cases play as they come into view ------------------------------------------------------
  const cases = [...document.querySelectorAll(".case[data-play]")];

  function finish(card) {
    card.querySelectorAll(".step").forEach((s) => s.classList.remove("is-pending"));
    card.querySelectorAll(".ask").forEach((a) => { a.hidden = false; surface(a.dataset.ask); });
    const pill = card.querySelector(".pill");
    if (pill && pill.dataset.final && pill.dataset.state !== "done") { pill.dataset.state = pill.dataset.final; pill.textContent = pill.dataset.finalText; }
  }

  if (calm || !("IntersectionObserver" in window)) {
    cases.forEach(finish);
  } else {
    cases.forEach((card) => {
      card.querySelectorAll(".step").forEach((s) => s.classList.add("is-pending"));
      card.querySelectorAll(".ask, .case__summary").forEach((el) => { el.hidden = true; });
      const pill = card.querySelector(".pill");
      if (pill) { pill.dataset.state = "working"; pill.textContent = "Working"; }
    });
    const play = (card) => {
      const steps = [...card.querySelectorAll(".step")];
      steps.forEach((step, i) => setTimeout(() => {
        step.classList.remove("is-pending");
        step.classList.add("is-now");
        if (step.classList.contains("step--held")) {
          card.querySelectorAll(".ask").forEach((a) => { a.hidden = false; surface(a.dataset.ask); });
        }
        if (i === steps.length - 1) {
          card.querySelectorAll(".case__summary").forEach((el) => { el.hidden = false; });
          const pill = card.querySelector(".pill");
          if (pill && pill.dataset.state === "working") { pill.dataset.state = pill.dataset.final; pill.textContent = pill.dataset.finalText; }
        }
      }, (i + 1) * STEP_MS));
    };
    const seen = new IntersectionObserver((entries) => entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      seen.unobserve(entry.target);
      play(entry.target);
    }), { threshold: 0.35 });
    cases.forEach((card) => seen.observe(card));
  }

  // ---- autonomy dial -----------------------------------------------------------------------
  document.querySelectorAll(".dial").forEach((dial) => {
    const buttons = [...dial.querySelectorAll("button")];
    const panels = [...document.querySelectorAll(`[data-dial="${dial.id}"]`)];
    buttons.forEach((button, i) => button.addEventListener("click", () => {
      buttons.forEach((b) => b.setAttribute("aria-checked", String(b === button)));
      dial.style.setProperty("--i", i);
      panels.forEach((p) => p.classList.toggle("is-on", p.dataset.level === button.dataset.level));
    }));
    dial.addEventListener("keydown", (e) => {
      const current = buttons.findIndex((b) => b.getAttribute("aria-checked") === "true");
      const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!step) return;
      e.preventDefault();
      const next = buttons[(current + step + buttons.length) % buttons.length];
      next.click();
      next.focus();
    });
  });

  // ---- copy buttons ---------------------------------------------------------------------------
  document.querySelectorAll(".copy").forEach((button) => button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      button.textContent = "Copied";
    } catch {
      button.textContent = "Select and copy";
    }
    setTimeout(() => { button.textContent = "Copy"; }, 1800);
  }));

  refreshCount();
})();
