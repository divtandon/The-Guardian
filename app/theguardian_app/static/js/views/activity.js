import { api, h } from "../dom.js";
import { logRow, logTable } from "../receipt.js";

const PAGE = 50;
const DECISIONS = [
  ["", "All decisions"],
  ["stopped", "Blocked or flagged"],
  ["blocked", "Blocked"],
  ["flagged", "Flagged"],
  ["allowed", "Allowed"],
];

async function showSeal(element) {
  const check = await api("/activity/verify");
  element.textContent = check.ok
    ? `Log verified: all ${check.entries.toLocaleString()} entries are intact.`
    : `This log was altered at or just before entry #${check.broken_at}.`;
  element.classList.toggle("broken", !check.ok);
}

export async function activityView(root) {
  const address = new URLSearchParams(location.search);
  const agents = (await api("/activity/agents")).items;

  const option = (value, label, chosen) => h("option", { value, selected: value === chosen }, label);
  const search = h("input", {
    type: "search",
    placeholder: "Search tools, reasons and requests",
    "aria-label": "Search",
    value: address.get("search") ?? "",
  });
  const decision = h(
    "select",
    { "aria-label": "Decision" },
    DECISIONS.map(([value, label]) => option(value, label, address.get("decision") ?? "")),
  );
  const agent = h(
    "select",
    { "aria-label": "Agent" },
    option("", "All agents", ""),
    agents.map((name) => option(name, name, address.get("agent"))),
  );
  const list = h("section", { class: "panel" });
  const seal = h("p", { class: "seal" }, "Checking the log…");
  root.append(
    h(
      "div",
      { class: "page-head" },
      h(
        "div",
        {},
        h("h1", {}, "Activity"),
        h("p", {}, "Every tool call, newest first. Select one for the full record."),
      ),
      seal,
    ),
    h("div", { class: "filters" }, search, decision, agent),
    list,
  );

  function fetchPage(offset) {
    const query = new URLSearchParams({ limit: PAGE, offset });
    if (search.value.trim()) query.set("search", search.value.trim());
    if (decision.value) query.set("decision", decision.value);
    if (agent.value) query.set("agent_id", agent.value);
    return api(`/activity?${query}`);
  }

  function pager(table, start) {
    let count = start;
    const button = h("button", { class: "button small", type: "button" }, "Show older calls");
    const row = h("div", { class: "more" }, button);
    button.addEventListener("click", async () => {
      button.disabled = true;
      const { items } = await fetchPage(count);
      count += items.length;
      table.querySelector("tbody").append(...items.map(logRow));
      button.disabled = false;
      if (items.length < PAGE) row.remove();
    });
    return row;
  }

  let latest = 0;
  async function load() {
    const mine = ++latest;
    const shown = new URLSearchParams();
    if (search.value.trim()) shown.set("search", search.value.trim());
    if (decision.value) shown.set("decision", decision.value);
    if (agent.value) shown.set("agent", agent.value);
    history.replaceState(null, "", shown.size ? `?${shown}` : location.pathname);

    const { items } = await fetchPage(0);
    if (mine !== latest) return; // a newer search has already started
    if (!items.length) {
      const message = shown.size
        ? "Nothing matches these filters."
        : "No calls yet. They'll appear here once an agent connects through the gateway.";
      list.replaceChildren(h("p", { class: "empty" }, message));
      return;
    }
    const table = logTable(items);
    list.replaceChildren(table);
    if (items.length === PAGE) list.append(pager(table, items.length));
  }

  let typing;
  search.addEventListener("input", () => {
    clearTimeout(typing);
    typing = setTimeout(load, 250);
  });
  decision.addEventListener("change", load);
  agent.addEventListener("change", load);
  await load();
  showSeal(seal).catch(() => (seal.textContent = "The log couldn't be checked."));
  return () => clearTimeout(typing);
}
