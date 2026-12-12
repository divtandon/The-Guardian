import { api, explainer, h, timeAgo } from "../dom.js";
import { logTable } from "../receipt.js";

const KINDS = ["allowed", "flagged", "blocked"]; // stacked from the bottom up
const NAMES = { allowed: "Allowed", flagged: "Flagged", blocked: "Blocked" };
const HEIGHT = 218;
const LEFT = 30;
const BOTTOM = 24;

/** One bar segment. Only the top of a stack gets round corners. */
function segment(x, y, width, height, round) {
  const r = round ? Math.min(4, height, width / 2) : 0;
  const right = x + width;
  return `M${x} ${y + height}V${y + r}Q${x} ${y} ${x + r} ${y}H${right - r}Q${right} ${y} ${right} ${y + r}V${y + height}Z`;
}

const hour = (seconds) => new Date(seconds * 1000).toLocaleTimeString([], { hour: "numeric" });

/** Keeps the chart drawn at its real size, so text stays readable on a phone. */
function timelineChart(timeline) {
  const plot = h("div", { class: "plot" });
  let drawn = 0;
  new ResizeObserver(([entry]) => {
    const width = Math.round(entry.contentRect.width);
    if (!width || width === drawn) return;
    drawn = width;
    plot.replaceChildren(...drawTimeline(timeline, width));
  }).observe(plot);
  return plot;
}

function drawTimeline(timeline, width) {
  const most = Math.max(4, ...timeline.map((slot) => slot.allowed + slot.flagged + slot.blocked));
  const steps = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000];
  const step = steps.find((size) => most / size <= 4) ?? Math.ceil(most / 4);
  const top = Math.ceil(most / step) * step;
  const plotHeight = HEIGHT - BOTTOM - 8;
  const y = (value) => 8 + plotHeight * (1 - value / top);
  const band = (width - LEFT) / timeline.length;
  const barWidth = Math.min(24, band * 0.62);

  const svg = h("svg", {
    viewBox: `0 0 ${width} ${HEIGHT}`,
    role: "group",
    "aria-label": "Calls per hour by decision",
  });
  for (let value = 0; value <= top; value += step) {
    svg.append(
      h("line", { class: value ? "grid" : "axis", x1: LEFT, x2: width, y1: y(value), y2: y(value) }),
      h("text", { x: LEFT - 8, y: y(value) + 4, "text-anchor": "end" }, String(value)),
    );
  }
  const tip = h("div", { class: "tip", hidden: true });
  const hide = () => (tip.hidden = true);

  timeline.forEach((slot, index) => {
    const x = LEFT + band * index + (band - barWidth) / 2;
    const present = KINDS.filter((kind) => slot[kind] > 0);
    let base = y(0);
    present.forEach((kind, position) => {
      const size = y(0) - y(slot[kind]);
      const last = position === present.length - 1;
      const drawn = Math.max(1, last ? size : size - 2); // a sliver of background separates the colors
      svg.append(h("path", { class: kind, d: segment(x, base - drawn, barWidth, drawn, last) }));
      base -= size;
    });
    if (index % (width < 420 ? 6 : 4) === 0) {
      svg.append(h("text", { x: x + barWidth / 2, y: HEIGHT - 4, "text-anchor": "middle" }, hour(slot.start)));
    }
    const show = () => {
      tip.replaceChildren(
        h("strong", {}, `From ${hour(slot.start)}`),
        ...[...KINDS].reverse().map((kind) => h("div", {}, `${slot[kind]} ${kind}`)),
      );
      tip.hidden = false;
      const center = LEFT + band * (index + 0.5);
      const offset = band / 2 + 6;
      tip.style.left = `${20 + center}px`;
      tip.style.transform = `translateX(${center > width * 0.6 ? `calc(-100% - ${offset}px)` : `${offset}px`})`;
    };
    svg.append(
      h("rect", {
        class: "hit",
        x: LEFT + band * index,
        y: 8,
        width: band,
        height: plotHeight,
        tabindex: "0",
        role: "img",
        "aria-label": `From ${hour(slot.start)}: ${KINDS.map((kind) => `${slot[kind]} ${kind}`).join(", ")}`,
        onmouseenter: show,
        onfocus: show,
        onmouseleave: hide,
        onblur: hide,
      }),
    );
  });
  return [svg, tip];
}

function totals(data) {
  const { allowed, flagged, blocked } = data.totals;
  const row = (name, value) => h("div", {}, h("dt", {}, name), h("dd", {}, value.toLocaleString()));
  return h(
    "dl",
    { class: "totals" },
    h("div", {}, h("dt", {}, "Calls blocked"), h("dd", { class: "lead" }, blocked.toLocaleString())),
    row("Flagged", flagged),
    row("Allowed", allowed),
    row("All calls", allowed + flagged + blocked),
  );
}

function agentsTable(agents) {
  if (!agents.length) return h("p", { class: "empty" }, "No agent has made a call yet.");
  const rows = agents.map((agent) =>
    h(
      "tr",
      {},
      h("td", {}, h("a", { href: `/activity?agent=${encodeURIComponent(agent.agent_id)}` }, agent.agent_id)),
      h("td", { class: "number" }, agent.calls.toLocaleString()),
      h("td", { class: "number" }, agent.blocked.toLocaleString()),
      h("td", { class: "when" }, timeAgo(agent.last_seen)),
    ),
  );
  return h(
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
          h("th", { scope: "col" }, "Agent"),
          h("th", { scope: "col", class: "number" }, "Calls"),
          h("th", { scope: "col", class: "number" }, "Blocked"),
          h("th", { scope: "col" }, "Last seen"),
        ),
      ),
      h("tbody", {}, rows),
    ),
  );
}

function legend() {
  return h("div", { class: "legend" }, [...KINDS].reverse().map((kind) => h("span", { class: kind }, NAMES[kind])));
}

export async function overviewView(root, session) {
  const body = h("div");
  root.append(
    h(
      "div",
      { class: "page-head" },
      h(
        "div",
        {},
        h("h1", {}, "Overview"),
        h("p", {}, "What your agents did in the last 24 hours, and what The Guardian stopped."),
      ),
    ),
    explainer(
      "overview",
      "Each bar is an hour of your agents using tools. Red is what The Guardian refused, yellow is what it let through with a warning, and green went through untouched. ",
      session.mode === "demo" &&
        "In this demo the agents are invented, but the text they read comes from public datasets and the verdicts come from the real scanner.",
    ),
    body,
  );

  async function refresh() {
    const [data, recent] = await Promise.all([api("/activity/overview"), api("/activity?decision=stopped&limit=6")]);
    body.replaceChildren(
      h(
        "section",
        { class: "panel summary" },
        totals(data),
        h("div", {}, h("div", { class: "panel-head" }, h("h2", {}, "Calls per hour"), legend()), timelineChart(data.timeline)),
      ),
      h(
        "div",
        { class: "split" },
        h(
          "section",
          { class: "panel" },
          h(
            "div",
            { class: "panel-head" },
            h("h2", {}, "Recently stopped"),
            h("a", { href: "/alerts" }, "See all alerts"),
          ),
          recent.items.length
            ? logTable(recent.items)
            : h("p", { class: "empty" }, "Nothing has been blocked or flagged yet."),
        ),
        h("section", { class: "panel" }, h("h2", {}, "Agents"), agentsTable(data.agents)),
      ),
    );
  }

  await refresh();
  // pause while someone is reading, so nothing moves under their cursor
  const timer = setInterval(() => {
    const busy = document.hidden || body.matches(":hover, :focus-within") || document.querySelector("dialog[open]");
    if (!busy) refresh().catch(() => {});
  }, 10000);
  return () => clearInterval(timer);
}
