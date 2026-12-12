// OpsPilot website behaviour.
// - The playground: pick a real back-office problem, watch the email arrive, the router pick a team,
//   the agent work step by step and the policy gate decide, then make the call yourself.
// - The limit slider: move a refund limit and see which refunds would run and which would wait.
// - Use-case pages: a case plays when it scrolls into view, and its decision works in place.
// Without JavaScript the pages show a finished example instead.
(() => {
  const root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const ICON = {
    check: "M5 12.5l4.5 4.5L19 7.5",
    pause: "M9 5v14M15 5v14",
    thought: "M4 6h16M4 12h10M4 18h7",
    closed: "M6 6l12 12M18 6L6 18",
    log: "M4 6h16M4 12h16M4 18h10",
    support: "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12zM8.5 12h.01M12 12h.01M15.5 12h.01",
    invoices: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6M9 16h3",
    leads: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 12h.01",
    router: "M12 3v18M12 7h6l2.5 2.5L18 12h-6M12 13H6l-2.5 2.5L6 18h6",
  };
  const svg = (name) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ICON[name]}"/></svg>`;

  // a tiny DOM helper: text always goes in as text, never as HTML
  function el(tag, attrs = {}, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "html") node.innerHTML = v;         // only ever our own icon markup
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    }
    kids.flat().forEach((kid) => kid != null && node.append(kid.nodeType ? kid : document.createTextNode(String(kid))));
    return node;
  }

  // ---- header -------------------------------------------------------------------------------
  const head = document.querySelector(".site-head");
  const onScroll = () => head?.classList.toggle("is-scrolled", scrollY > 8);
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // ---- copy buttons ---------------------------------------------------------------------------
  document.querySelectorAll(".copy").forEach((button) => button.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(button.dataset.copy); button.textContent = "Copied"; }
    catch { button.textContent = "Select it"; }
    setTimeout(() => { button.textContent = "Copy"; }, 1800);
  }));

  // ---- the playground ---------------------------------------------------------------------------
  const pg = document.querySelector("[data-playground]");
  if (pg) {
    const scenarios = JSON.parse(document.getElementById("scenarios").textContent);
    const tabs = [...pg.querySelectorAll(".scn")];
    const stages = [...pg.querySelectorAll(".stage")];
    const main = pg.querySelector(".pg__main");
    const rail = pg.querySelector(".pg__rail");
    const status = pg.querySelector("[data-status]");
    let run = 0;

    const setStage = (i) => stages.forEach((s, k) => { s.dataset.state = k < i ? "done" : k === i ? "now" : "todo"; });

    async function play(id) {
      const mine = ++run;
      const s = scenarios.find((x) => x.id === id);
      const alive = () => mine === run;
      const pause = async (ms) => { if (!calm) await wait(ms); if (!alive()) throw new Error("stale"); };
      tabs.forEach((t) => t.setAttribute("aria-pressed", String(t.dataset.id === id)));
      status.textContent = `Playing: ${s.tab}`;
      try {
        // 1. the message arrives
        setStage(0);
        const body = el("p", { class: "mail__body is-typing" });
        const mail = el("article", { class: "mail", "aria-label": "Incoming message" },
          el("div", { class: "mail__head" }, el("span", {}, "From ", el("b", {}, s.from)), el("span", {}, s.when)),
          el("p", { class: "mail__subject" }, s.subject), body,
          s.flag ? el("span", { class: "mail__tag" }, s.flag) : null);
        const steps = el("ol", { class: "steps" });
        const pill = el("span", { class: "pill", "data-state": "working" }, "Working");
        const card = el("article", { class: "case" },
          el("header", { class: "case__head" },
            el("span", { class: "avatar", "data-agent": s.agent, "aria-hidden": "true", html: svg(s.agent) }),
            el("div", { class: "case__title" }, el("h3", {}, s.subject),
              el("p", { class: "case__meta" }, el("span", {}, `${s.agentName} agent`), el("span", {}, s.when))),
            pill),
          steps);
        main.replaceChildren(mail);
        rail.replaceChildren(el("h3", {}, "Needs you", el("span", { class: "count", "data-zero": true }, "0")),
          el("p", { class: "rail-empty" }, "Nothing yet. The agent stops here when a decision is yours."));
        if (calm) body.textContent = s.body;
        else for (let i = 0; i <= s.body.length; i += 3) { body.textContent = s.body.slice(0, i); await pause(12); }
        body.textContent = s.body;
        body.classList.remove("is-typing");
        await pause(500);

        // 2. the router, 3. the agent
        main.append(card);
        const items = s.steps.map(([state, text]) => {
          const li = el("li", { class: `step step--${state} is-pending` },
            el("span", { class: "step__icon", html: svg(state === "held" ? "pause" : state === "thought" ? "thought" : "check") }),
            el("span", { class: "step__text" }, text));
          steps.append(li);
          return li;
        });
        for (const [i, li] of items.entries()) {
          setStage(i === 0 ? 1 : 2);
          await pause(i === 0 ? 450 : 700);
          li.classList.remove("is-pending");
          li.classList.add("is-now");
        }

        // 4. the policy gate
        setStage(3);
        await pause(500);
        const g = s.gate;
        const log = el("ul", { class: "log", "aria-label": "What was recorded" });
        const finish = async (entries, pillText = "Done", pillState = "done") => {
          setStage(5);
          pill.dataset.state = pillState; pill.textContent = pillText;
          for (const entry of entries) { log.append(el("li", { html: svg("log") }, entry)); await pause(250); }
          stages[5].dataset.state = "done";
          status.textContent = `Finished: ${s.tab}. Pick another problem, or replay.`;
        };
        if (g.kind === "runs" || g.kind === "blocked") {
          rail.replaceChildren(el("h3", {}, "Needs you", el("span", { class: "count", "data-zero": true }, "0")),
            el("div", { class: `verdict verdict--${g.kind}` }, el("strong", {}, g.title), el("span", {}, g.why)), log);
          stages[4].dataset.state = "done";
          await finish(g.log, g.kind === "blocked" ? "Stopped" : "Done", g.kind === "blocked" ? "" : "done");
          return;
        }

        // 5. a person decides
        setStage(4);
        pill.dataset.state = "waiting"; pill.textContent = "Needs you";
        const done = el("p", { class: "ask__done", role: "status" });
        const ask = el("div", { class: "ask" },
          el("p", { class: "hint" }, "Your call"),
          el("p", { class: "ask__title" }, g.title),
          el("p", { class: "ask__why" }, g.why),
          g.draft ? el("p", { class: "ask__draft" }, g.draft) : null);
        const resolve = (choice, extra = {}) => {
          const outcome = g.choices[choice];
          ask.classList.add("is-resolved");
          ask.querySelector(".hint")?.remove();
          done.textContent = extra.message || outcome.message;
          rail.querySelector(".count").textContent = "0";
          rail.querySelector(".count").setAttribute("data-zero", "");
          const held = items.find((li) => li.classList.contains("step--held"));
          if (held) { held.classList.replace("step--held", "step--done"); held.querySelector(".step__icon").innerHTML = svg("check"); held.querySelector(".step__text").textContent = extra.step || outcome.step; }
          finish(extra.log || outcome.log).catch(() => {});
        };
        const buttons = el("div", { class: "ask__buttons" });
        Object.entries(g.choices).forEach(([key, choice], i) => {
          buttons.append(el("button", { class: `btn btn--sm ${i === 0 ? "btn--accent pulse" : "btn--line"}`, type: "button",
            onclick: () => (key === "edit" ? openEdit() : resolve(key)) }, choice.label));
        });
        const edit = el("div", { class: "ask__edit" });
        function openEdit() {
          const input = el("input", { type: "number", min: "1", step: "0.01", value: g.amount.toFixed(2), "aria-label": "Refund amount", inputmode: "decimal" });
          const confirm = () => {
            const value = Number(input.value);
            if (!value || value <= 0) return input.focus();
            const money = `$${value.toFixed(2)}`;
            if (value === g.amount) return resolve("approve");
            resolve("edit", {
              message: `Approved ${money} instead of $${g.amount.toFixed(2)}. Lesson saved: ${g.lesson}`,
              step: `Refund of ${money} on ${g.order}: edited and approved by you`,
              log: [`${money} refunded to the customer`, `Lesson saved: ${g.lesson}`, "Your edit counts toward the agent's trust score"],
            });
          };
          input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); confirm(); } });
          edit.replaceChildren(el("span", { class: "money" }, el("span", {}, "$"), input),
            el("button", { class: "btn btn--accent btn--sm", type: "button", onclick: confirm }, "Approve this amount"));
          edit.classList.add("is-open");
          input.focus(); input.select();
        }
        ask.append(buttons, edit, done);
        rail.replaceChildren(el("h3", {}, "Needs you", el("span", { class: "count" }, "1")), ask, log);
        status.textContent = "Your turn: make the call in Needs you.";
      } catch (err) {
        if (err.message !== "stale") throw err;
      }
    }

    tabs.forEach((t) => t.addEventListener("click", () => play(t.dataset.id)));
    pg.querySelector("[data-replay]")?.addEventListener("click", () => {
      const current = tabs.find((t) => t.getAttribute("aria-pressed") === "true") || tabs[0];
      play(current.dataset.id);
    });
    if ("IntersectionObserver" in window && !calm) {
      const seen = new IntersectionObserver((entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        seen.disconnect();
        play(tabs[0].dataset.id);
      }, { threshold: 0.35 });
      seen.observe(pg);
    } else {
      play(tabs[0].dataset.id);
    }
  }

  // ---- the limit slider ---------------------------------------------------------------------------
  const slider = document.querySelector("[data-limit]");
  if (slider) {
    const out = document.querySelector("[data-limit-value]");
    const sum = document.querySelector("[data-limit-sum]");
    const rows = [...document.querySelectorAll(".refunds li")];
    const update = () => {
      const limit = Number(slider.value);
      out.textContent = `$${limit}`;
      let held = 0, heldMoney = 0;
      rows.forEach((row) => {
        const amount = Number(row.dataset.amount);
        const runs = amount <= limit;
        const badge = row.querySelector("em");
        badge.dataset.state = runs ? "runs" : "waits";
        badge.textContent = runs ? "Runs on its own" : "Waits for you";
        if (!runs) { held += 1; heldMoney += amount; }
      });
      sum.innerHTML = "";
      sum.append(`With a $${limit} limit, `, el("b", {}, `${rows.length - held} of ${rows.length}`), " refunds go through on their own and ",
        el("b", {}, `${held}`), held === 1 ? " waits" : " wait", " for you, holding ", el("b", {}, `$${heldMoney.toFixed(0)}`), " until a person agrees.");
    };
    slider.addEventListener("input", update);
    update();
  }

  // ---- use-case pages: a case plays in view, and its decision works in place ------------------------------
  const CHECK = svg("check");
  document.querySelectorAll(".case[data-play]").forEach((card) => {
    const ask = card.querySelector(".ask");
    const steps = [...card.querySelectorAll(".step")];
    const summary = card.querySelector(".case__summary");
    const pill = card.querySelector(".pill");
    const resolve = (message) => {
      ask.classList.add("is-resolved");
      ask.querySelector(".ask__done").textContent = message;
      const held = card.querySelector(".step--held");
      if (held) {
        if (ask.dataset.after) held.querySelector(".step__text").textContent = ask.dataset.after;
        held.classList.replace("step--held", "step--done");
        held.querySelector(".step__icon").innerHTML = CHECK;
      }
      if (pill) { pill.dataset.state = "done"; pill.textContent = "Done"; }
    };
    ask?.addEventListener("click", (event) => {
      const action = event.target.closest("[data-action]")?.dataset.action;
      const edit = ask.querySelector(".ask__edit");
      const input = edit?.querySelector("input");
      if (action === "approve") resolve(ask.dataset.approved);
      if (action === "reject") resolve(ask.dataset.rejected);
      if (action === "edit") { edit.classList.add("is-open"); input.focus(); input.select(); }
      if (action === "confirm") {
        const value = Number(input.value), original = Number(ask.dataset.amount);
        if (!value || value <= 0) return input.focus();
        resolve(value === original ? ask.dataset.approved
          : `Approved $${value.toFixed(2)} instead of $${original.toFixed(2)}. Lesson saved: ${ask.dataset.lesson}`);
      }
    });
    if (calm || !("IntersectionObserver" in window)) return;
    steps.forEach((s) => s.classList.add("is-pending"));
    if (ask) ask.classList.add("is-queued");
    if (summary) summary.hidden = true;
    if (pill) { pill.dataset.state = "working"; pill.textContent = "Working"; }
    const seen = new IntersectionObserver(async (entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      seen.disconnect();
      for (const step of steps) {
        await wait(650);
        step.classList.remove("is-pending");
        step.classList.add("is-now");
        if (step.classList.contains("step--held") && ask) ask.classList.remove("is-queued");
      }
      if (summary) summary.hidden = false;
      if (pill && pill.dataset.state === "working") { pill.dataset.state = pill.dataset.final; pill.textContent = pill.dataset.finalText; }
    }, { threshold: 0.3 });
    seen.observe(card);
  });
})();
