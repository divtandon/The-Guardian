import { explainer, h } from "../dom.js";
import { startInspector } from "../inspector.js";

export async function scannerView(root) {
  const parts = {
    list: h("ul", { class: "examples", "aria-label": "Examples" }),
    source: h("pre", { class: "source", tabindex: "0" }),
    editor: h("textarea", { maxlength: "20000", "aria-label": "Text to check", hidden: true }),
    result: h("div", { "aria-live": "polite" }),
    origin: h("p", { class: "origin" }),
    editButton: h("button", { class: "button small", type: "button" }, "Edit the text"),
  };
  root.append(
    h(
      "div",
      { class: "page-head" },
      h(
        "div",
        {},
        h("h1", {}, "Scan test"),
        h("p", {}, "Check any text exactly as the gateway checks a tool's reply. Pick a real example, or paste your own."),
      ),
    ),
    explainer(
      "scanner",
      "Attackers hide orders inside ordinary-looking text, hoping an AI will follow them. On the left is what a tool sent back. On the right is what your agent would get after The Guardian has read it first. ",
      "The scanner isn't perfect, and the list includes one attack it misses and one harmless sentence it gets wrong.",
    ),
    h(
      "div",
      { class: "inspector" },
      parts.list,
      h(
        "div",
        { class: "pane" },
        h("div", { class: "pane-head" }, h("h3", {}, "What the tool returned"), parts.editButton),
        parts.source,
        parts.editor,
        parts.origin,
      ),
      h("div", { class: "pane" }, h("div", { class: "pane-head" }, h("h3", {}, "What your agent receives")), parts.result),
    ),
  );
  await startInspector(parts);
}
