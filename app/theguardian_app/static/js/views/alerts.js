import { api, explainer, h } from "../dom.js";
import { logRow, logTable } from "../receipt.js";

const PAGE = 50;
const TABS = [
  ["stopped", "All alerts"],
  ["blocked", "Blocked"],
  ["flagged", "Flagged for review"],
];

/** The tools that get refused most, which usually means a policy or an agent needs a look. */
function refusedPanel(tools) {
  const most = Math.max(...tools.map((tool) => tool.blocked));
  return h(
    "section",
    { class: "panel refused" },
    h("h2", {}, "Refused most in 24 hours"),
    tools.length
      ? h(
          "ul",
          {},
          tools.map((tool) =>
            h(
              "li",
              {},
              h("span", {}, h("span", { class: "server" }, tool.server_name), " ", h("span", { class: "mono" }, tool.tool_name)),
              h("b", {}, tool.blocked.toLocaleString()),
              h("i", { style: { "--share": `${(tool.blocked / most) * 100}%` } }),
            ),
          ),
        )
      : h("p", { class: "empty" }, "Nothing was refused."),
  );
}

export async function alertsView(root) {
  let chosen = "stopped";
  let latest = 0;
  const list = h("section", { class: "panel" });
  const side = h("div");

  async function load() {
    const mine = ++latest;
    const { items } = await api(`/activity?decision=${chosen}&limit=${PAGE}`);
    if (mine !== latest) return;
    if (!items.length) {
      list.replaceChildren(h("p", { class: "empty" }, "Nothing here, which is good news: The Guardian hasn't had to step in."));
      return;
    }
    list.replaceChildren(logTable(items));
    if (items.length < PAGE) return;
    let count = items.length;
    const more = h("button", { class: "button small", type: "button" }, "Show older alerts");
    const row = h("div", { class: "more" }, more);
    more.addEventListener("click", async () => {
      more.disabled = true;
      const next = await api(`/activity?decision=${chosen}&limit=${PAGE}&offset=${count}`);
      if (mine !== latest) return;
      count += next.items.length;
      list.querySelector("tbody").append(...next.items.map(logRow));
      more.disabled = false;
      if (next.items.length < PAGE) row.remove();
    });
    list.append(row);
  }

  const tabs = TABS.map(([value, label]) => {
    const button = h("button", { type: "button", "aria-pressed": String(value === chosen) }, label);
    button.addEventListener("click", () => {
      chosen = value;
      for (const tab of tabs) tab.setAttribute("aria-pressed", String(tab === button));
      load();
    });
    return button;
  });

  root.append(
    h(
      "div",
      { class: "page-head" },
      h("div", {}, h("h1", {}, "Alerts"), h("p", {}, "Everything The Guardian blocked or flagged, most recent first.")),
      h("div", { class: "tabs", role: "group", "aria-label": "Show" }, tabs),
    ),
    explainer(
      "alerts",
      "This is the short list: only the moments The Guardian stepped in, either refusing a request outright or flagging a reply for a person to review. ",
      "An empty page is good news. Each row says why in plain English, and selecting it shows the exact text that set it off.",
    ),
    h("div", { class: "split" }, list, side),
  );
  const [data] = await Promise.all([api("/activity/overview"), load()]);
  side.append(refusedPanel(data.refused_tools));
}
