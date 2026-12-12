import { api, h, percent } from "./dom.js";
import { startHero } from "./hero.js";
import { startInspector } from "./inspector.js";

const byId = (id) => document.getElementById(id);

// without WebGL the page keeps its still picture, set in landing.css
try {
  if (!startHero(byId("scene"))) byId("scene").classList.add("still");
} catch {
  byId("scene").classList.add("still");
}

function bar(label, share, muted) {
  return h(
    "div",
    { class: muted ? "bar-row muted" : "bar-row" },
    h("div", { class: "bar-label" }, h("span", {}, label), h("b", {}, percent(share))),
    h("div", { class: "bar-track" }, h("div", { class: "bar-fill", style: { "--share": percent(share, 1) } })),
  );
}

startInspector({
  list: byId("examples"),
  source: byId("source"),
  editor: byId("editor"),
  result: byId("result"),
  origin: byId("origin"),
  editButton: byId("edit"),
}).catch((error) => {
  byId("result").replaceChildren(h("p", { class: "error-text" }, error.message));
});

api("/benchmark").then((data) => {
  byId("attack-count").textContent = data.attacks_total.toLocaleString("en-US");
  byId("harmless-count").textContent = data.harmless_total.toLocaleString("en-US");
  byId("catch-chart").append(
    bar("Attacks caught, The Guardian", data.caught),
    bar("Attacks caught, keyword rules alone", data.rules_only.caught, true),
    bar("Harmless texts wrongly flagged or blocked", data.false_alarm, true),
  );
  const unseen = Object.values(data.unseen).map((item) => item.caught);
  byId("unseen-low").textContent = percent(Math.min(...unseen));
  byId("unseen-high").textContent = percent(Math.max(...unseen));
});
