// The full record of one decision, shown in a dialog, and the table rows that open it.

import { CATEGORY_NAMES, h, verdict } from "./dom.js";

const dialog = document.getElementById("receipt");
dialog.addEventListener("click", (event) => {
  if (event.target === dialog) dialog.close(); // a click on the backdrop
});

const HIDDEN = {
  base64: "hidden as Base64",
  hex: "hidden as hex",
  "url-encoded": "hidden in a URL",
  "invisible characters": "written in invisible characters",
  normalized: "disguised with look-alike or invisible letters",
  flattened: "disguised with look-alike or invisible letters",
};

/** Turns a logged reason into a sentence a person would say. */
export function plainReason(row) {
  if (row.reason === "allowed") return "Within the access policy, and the reply looked clean.";
  if (row.reason.startsWith("response blocked")) return "The reply looked like an attack, so the agent never saw it.";
  if (row.reason.startsWith("response flagged")) return "The reply looked suspicious. The agent got it with a warning.";
  const text = row.reason.replace(" (default: deny)", "");
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;
}

function fact(name, value) {
  return h("div", {}, h("dt", {}, name), h("dd", {}, value));
}

export function openReceipt(row) {
  const hasParams = Object.keys(row.params).length > 0;
  dialog.replaceChildren(
    h(
      "div",
      { class: "receipt" },
      h(
        "div",
        { class: "receipt-head" },
        h(
          "div",
          {},
          verdict(row.decision),
          h("h2", { id: "receipt-title" }, `${row.agent_id} used ${row.server_name}: ${row.tool_name}`),
        ),
        h("button", { class: "button small", type: "button", onclick: () => dialog.close() }, "Close"),
      ),
      h("p", { class: "receipt-why" }, plainReason(row)),
      h(
        "dl",
        { class: "facts" },
        fact("Time", new Date(row.timestamp * 1000).toLocaleString()),
        fact("Risk", `${Math.round(row.risk_score * 100)} of 100`),
        fact("Took", `${row.latency_ms} ms`),
        fact("Log entry", `#${row.id}`),
      ),
      row.findings.length > 0 && h("h3", {}, "What triggered it"),
      row.findings.map((finding) => [
        h(
          "p",
          { class: "finding" },
          CATEGORY_NAMES[finding.category] ?? finding.category,
          finding.found_in !== "plain" && `, ${HIDDEN[finding.found_in] ?? finding.found_in}`,
        ),
        h("blockquote", {}, finding.evidence),
      ]),
      hasParams && h("h3", {}, "What the agent asked for"),
      hasParams && h("pre", {}, JSON.stringify(row.params, null, 2)),
    ),
  );
  dialog.showModal();
}

function risk(score) {
  const value = Math.round(score * 100);
  return h(
    "span",
    { class: "risk-bar", title: `Risk ${value} of 100` },
    h("i", { style: { "--share": `${value}%` }, class: value >= 70 ? "high" : value >= 30 ? "middle" : "" }),
    h("span", {}, String(value)),
  );
}

export function logRow(row) {
  const when = new Date(row.timestamp * 1000);
  return h(
    "tr",
    { onclick: () => openReceipt(row) },
    h(
      "td",
      { class: "when", title: when.toLocaleString() },
      when.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }),
    ),
    h("td", { class: "who" }, row.agent_id),
    h("td", { class: "tool" }, h("span", { class: "server" }, row.server_name), " ", h("span", { class: "mono" }, row.tool_name)),
    h(
      "td",
      { class: "what" },
      h("button", { class: "open", type: "button", "aria-label": `Details of entry ${row.id}` }, verdict(row.decision)),
    ),
    h("td", { class: "risk-cell" }, risk(row.risk_score)),
    h("td", { class: "why" }, plainReason(row)),
  );
}

export function logTable(rows) {
  const headings = ["Time", "Agent", "Tool", "Decision", "Risk", "Reason"].map((name) => h("th", { scope: "col" }, name));
  return h(
    "div",
    { class: "scroll" },
    h("table", { class: "log" }, h("thead", {}, h("tr", {}, headings)), h("tbody", {}, rows.map(logRow))),
  );
}
