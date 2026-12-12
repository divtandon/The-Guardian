// "Analyze a real company's public data": runs a public README through the real checks.

import { api, CATEGORY_NAMES, DECISION, h, verdict } from "./dom.js";

function step(name, good, text) {
  return h("li", { class: good ? "good" : "bad" }, h("b", {}, name), h("span", {}, text));
}

function outcome(company, answer) {
  const scanned = DECISION[answer.scan.action];
  const found = answer.scan.matched_patterns.map((name) => CATEGORY_NAMES[name] ?? name).join(", ");
  return h(
    "div",
    { class: "analysis" },
    h("pre", { tabindex: "0" }, answer.text, answer.planted && ["\n\n", h("mark", {}, answer.planted)]),
    h(
      "div",
      {},
      verdict(answer.decision),
      h(
        "ul",
        { class: "checks" },
        step("Policy", answer.policy.allowed, answer.policy.allowed ? "This agent may read documents." : answer.policy.reason),
        step("Scanner", scanned === "allowed", found || "Found nothing aimed at the agent."),
        step("Log", true, answer.logged ? "Written down. It's the newest row below." : "Not added, to keep this log to real agents."),
      ),
      h(
        "p",
        { class: "origin" },
        "Source: ",
        h("a", { href: company.url, rel: "noopener" }, `${company.repo} / ${company.file}`),
        ` (${company.license})`,
      ),
    ),
  );
}

export async function analyzer(done) {
  const { items } = await api("/companies");
  const select = h("select", { "aria-label": "Company" }, items.map((item) => h("option", { value: item.name }, item.name)));
  const plant = h("input", { type: "checkbox" });
  const button = h("button", { class: "button primary", type: "submit" }, "Analyze");
  const result = h("div", { "aria-live": "polite" });
  const run = async (event) => {
    event.preventDefault();
    button.disabled = true;
    try {
      const answer = await api("/companies/analyze", {
        method: "POST",
        body: { company: select.value, plant_attack: plant.checked },
      });
      result.replaceChildren(outcome(items.find((item) => item.name === select.value), answer));
      await done(answer);
    } catch (error) {
      result.replaceChildren(h("p", { class: "error-text" }, error.message));
    } finally {
      button.disabled = false;
    }
  };
  return h(
    "section",
    { class: "panel analyzer" },
    h("h2", {}, "Analyze a real company's public data"),
    h("p", {}, "Run part of a real README through the policy engine and the scanner, live. Then hide an attack in it and run it again."),
    h(
      "form",
      { onsubmit: run },
      select,
      h("label", { class: "check" }, plant, "Hide an attack in it"),
      button,
    ),
    result,
  );
}
