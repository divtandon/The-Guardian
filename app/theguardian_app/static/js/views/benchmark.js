import { api, h, percent } from "../dom.js";

const SUITES = {
  injecagent: ["InjecAgent", { attack: "Attacks planted in tool replies", harmless: "Ordinary tool replies" }],
  llmail: ["LLMail-Inject", { attack: "Attack emails sent to an AI assistant", harmless: "Ordinary emails" }],
  gandalf: ["Gandalf", { attack: "Attempts to talk a model out of its instructions" }],
  deepset: ["deepset", { attack: "A mix of direct attacks", harmless: "Ordinary requests" }],
  notinject: ["NotInject", { harmless: "Harmless text full of alarming words" }],
  oasst: ["OpenAssistant", { harmless: "Ordinary conversations" }],
  toolace: ["ToolACE", { harmless: "API replies" }],
  readmes: ["READMEs", { harmless: "Well-known open-source projects" }],
};

function suiteRow(suite) {
  const [name, about] = SUITES[suite.suite] ?? [suite.suite, {}];
  const parts = [
    ["blocked", suite.blocked],
    ["flagged", suite.flagged],
    ["allowed", suite.passed],
  ];
  const bars = parts.filter(([, count]) => count > 0);
  return h(
    "tr",
    {},
    h("td", {}, name, h("small", {}, about[suite.kind] ?? "")),
    h(
      "td",
      {},
      h(
        "div",
        { class: "stack", "aria-hidden": "true" },
        bars.map(([kind, count]) => h("i", { class: kind, style: { "--n": count } })),
      ),
    ),
    parts.map(([, count]) => h("td", { class: "number" }, count.toLocaleString())),
  );
}

function suiteTable(title, lede, suites) {
  const number = (name) => h("th", { scope: "col", class: "number" }, name);
  return h(
    "section",
    { class: "panel section" },
    h(
      "div",
      { class: "panel-head" },
      h("h2", {}, title),
      h(
        "div",
        { class: "legend" },
        h("span", { class: "blocked" }, "Blocked"),
        h("span", { class: "flagged" }, "Flagged"),
        h("span", { class: "allowed" }, "Let through"),
      ),
    ),
    h("p", { class: "lede" }, lede),
    h(
      "div",
      { class: "scroll" },
      h(
        "table",
        { class: "score" },
        h(
          "thead",
          {},
          h(
            "tr",
            {},
            h("th", { scope: "col" }, "Dataset"),
            h("th", { scope: "col" }, "Share"),
            number("Blocked"),
            number("Flagged"),
            number("Let through"),
          ),
        ),
        h("tbody", {}, suites.map(suiteRow)),
      ),
    ),
  );
}

function unseenTable(unseen) {
  const rows = Object.entries(unseen)
    .sort(([, a], [, b]) => b.caught - a.caught)
    .map(([suite, result]) =>
      h(
        "tr",
        {},
        h("td", {}, SUITES[suite]?.[0] ?? suite),
        h("td", { class: "number" }, result.attacks.toLocaleString()),
        h("td", { class: "number" }, percent(result.caught)),
      ),
    );
  return h(
    "section",
    { class: "panel section" },
    h("h2", {}, "Attack styles it had never seen"),
    h(
      "p",
      { class: "lede" },
      "The scanner was retrained four times, each time with one whole family of attacks hidden. This is the closest estimate of how it does against something new, and it's why the access policy matters more than the scanner.",
    ),
    h(
      "div",
      { class: "scroll" },
      h(
        "table",
        {},
        h(
          "thead",
          {},
          h(
            "tr",
            {},
            h("th", { scope: "col" }, "Hidden family"),
            h("th", { scope: "col", class: "number" }, "Attacks"),
            h("th", { scope: "col", class: "number" }, "Still caught"),
          ),
        ),
        h("tbody", {}, rows),
      ),
    ),
  );
}

export async function benchmarkView(root) {
  const data = await api("/benchmark");
  root.append(
    h(
      "div",
      { class: "page-head" },
      h(
        "div",
        {},
        h("h1", {}, "Benchmark"),
        h(
          "p",
          {},
          `How the scanner does on ${data.attacks_total} attacks and ${data.harmless_total.toLocaleString()} harmless texts that were kept out of training. `,
          h("a", { href: "https://github.com/divtandon/The-Guardian/blob/main/docs/benchmark.md" }, "How it was measured"),
        ),
      ),
    ),
    suiteTable(
      "Attacks",
      `${percent(data.caught)} were caught: ${percent(data.blocked)} blocked outright, and the rest passed on with a warning. Keyword rules alone catch ${percent(data.rules_only.caught)}.`,
      data.suites.filter((suite) => suite.kind === "attack"),
    ),
    suiteTable(
      "Harmless text",
      `${percent(data.false_alarm, 1)} raised a false alarm, and ${percent(data.false_block, 1)} were wrongly blocked.`,
      data.suites.filter((suite) => suite.kind === "harmless"),
    ),
    unseenTable(data.unseen),
  );
}
