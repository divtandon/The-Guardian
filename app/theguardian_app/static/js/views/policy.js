import { api, explainer, h, verdict } from "../dom.js";

const toast = document.getElementById("toast");
const dialog = document.getElementById("receipt");
let toastTimer;

function notify(message) {
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (toast.hidden = true), 4000);
}

const button = (label, onclick, kind = "") => h("button", { class: `button ${kind}`, type: "button", onclick }, label);

function field(label, input, hint) {
  return h("label", { class: "field" }, label, input, hint && h("small", {}, hint));
}

function wide(element) {
  element.classList.add("wide");
  return element;
}

/** "a, b" to ["a", "b"] */
const items = (text) =>
  text
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);

// --- showing the policy ---

function grantRow(server) {
  const tools = server.allowed_tools.length
    ? server.allowed_tools.map((tool) => h("span", { class: "mono" }, tool))
    : [h("span", {}, "Every tool")];
  const denied = server.deny_tools.map((tool) => h("span", { class: "denied-tool" }, "except ", h("span", { class: "mono" }, tool)));
  return h(
    "tr",
    {},
    h("td", {}, server.name),
    h("td", {}, h("div", { class: "chips" }, tools, denied)),
    h("td", {}, server.allowed_paths ? h("span", { class: "mono" }, server.allowed_paths.join(", ")) : "Any"),
    h("td", {}, server.max_calls_per_minute != null ? `${server.max_calls_per_minute} a minute` : "None"),
  );
}

function agentPanel(id, policy, actions) {
  const headings = ["Server", "Tools", "Folders", "Limit"].map((name) => h("th", { scope: "col" }, name));
  return h(
    "section",
    { class: "panel agent" },
    h("div", { class: "agent-head" }, h("h2", {}, id), actions && h("div", {}, actions)),
    policy.allowed_servers.length
      ? h(
          "div",
          { class: "scroll" },
          h(
            "table",
            { class: "grants" },
            h("thead", {}, h("tr", {}, headings)),
            h("tbody", {}, policy.allowed_servers.map(grantRow)),
          ),
        )
      : h("p", { class: "empty" }, "This agent isn't allowed to use anything."),
  );
}

// --- changing it ---

function serverForm(server = {}) {
  const name = h("input", { required: true, value: server.name ?? "" });
  const tools = h("input", { value: (server.allowed_tools ?? []).join(", ") });
  const denied = h("input", { value: (server.deny_tools ?? []).join(", ") });
  const paths = h("input", { value: (server.allowed_paths ?? []).join(", ") });
  const limit = h("input", { type: "number", min: "0", value: server.max_calls_per_minute ?? "" });
  const element = h(
    "div",
    { class: "server-form" },
    h(
      "div",
      { class: "form-grid" },
      field("Server", name, "Its name in guardian.yaml"),
      field("Calls per minute", limit, "Leave empty for no limit"),
      wide(field("Allowed tools", tools, "Separate with commas. Empty means every tool.")),
      field("Denied tools", denied, "Refused even if allowed above"),
      field("Allowed folders", paths, "For example /shared/**"),
    ),
  );
  const read = () => ({
    name: name.value.trim(),
    allowed_tools: items(tools.value),
    deny_tools: items(denied.value),
    allowed_paths: items(paths.value).length ? items(paths.value) : null,
    max_calls_per_minute: limit.value === "" ? null : Number(limit.value),
  });
  return { element, read };
}

function openEditor(id, policy, done) {
  const forms = [];
  const holder = h("div");
  const add = (server) => {
    const form = serverForm(server);
    forms.push(form);
    const remove = () => {
      forms.splice(forms.indexOf(form), 1);
      form.element.remove();
    };
    form.element.append(button("Remove this server", remove, "small"));
    holder.append(form.element);
  };
  for (const server of policy?.allowed_servers.length ? policy.allowed_servers : [undefined]) add(server);

  const name = h("input", { required: true, value: id ?? "", readonly: Boolean(id) });
  const error = h("p", { class: "error-text", role: "alert" });
  const save = async (event) => {
    event.preventDefault();
    error.textContent = "";
    const agent = name.value.trim();
    try {
      const body = { allowed_servers: forms.map((form) => form.read()) };
      await api(`/policies/${encodeURIComponent(agent)}`, { method: "PUT", body });
      dialog.close();
      notify(`Saved. It applies from ${agent}'s next call.`);
      done();
    } catch (problem) {
      error.textContent = problem.message;
    }
  };
  dialog.replaceChildren(
    h(
      "form",
      { onsubmit: save },
      h("h2", { id: "receipt-title" }, id ? `Access for ${id}` : "Add an agent"),
      !id && h("div", { class: "form-grid" }, wide(field("Agent name", name, "Letters, digits, dots, dashes and underscores"))),
      holder,
      h("p", {}, button("Add another server", () => add(), "small")),
      error,
      h(
        "div",
        { class: "form-actions" },
        button("Cancel", () => dialog.close()),
        h("button", { class: "button primary", type: "submit" }, "Save access"),
      ),
    ),
  );
  dialog.showModal();
}

function confirmRemoval(id, done) {
  const remove = async () => {
    try {
      await api(`/policies/${encodeURIComponent(id)}`, { method: "DELETE" });
      notify(`Removed all access for ${id}.`);
      done();
    } catch (problem) {
      notify(problem.message);
    }
    dialog.close();
  };
  dialog.replaceChildren(
    h("h2", { id: "receipt-title" }, `Remove all access for ${id}?`),
    h("p", { class: "receipt-why" }, "Every call it makes will be denied, starting with the next one."),
    h("div", { class: "form-actions" }, button("Keep access", () => dialog.close()), button("Remove access", remove, "danger")),
  );
  dialog.showModal();
}

// --- asking "what if" ---

/** Answered by the gateway's own policy engine, not a copy of its rules. */
function askPanel(agents, example) {
  const agent = h("input", { required: true, value: example.agent_id ?? agents[0] ?? "" });
  const server = h("input", { required: true, value: example.server ?? "" });
  const tool = h("input", { required: true, value: example.tool ?? "" });
  const path = h("input", { value: example.path ?? "" });
  const answer = h("div", { "aria-live": "polite" });
  const ask = async (event) => {
    event.preventDefault();
    try {
      const result = await api("/policies/test", {
        method: "POST",
        body: {
          agent_id: agent.value.trim(),
          server: server.value.trim(),
          tool: tool.value.trim(),
          params: path.value.trim() ? { path: path.value.trim() } : {},
        },
      });
      answer.replaceChildren(
        h(
          "div",
          { class: "answer" },
          verdict(result.allowed ? "allowed" : "blocked"),
          h("p", {}, result.allowed ? "The policy permits this call." : result.reason),
        ),
      );
    } catch (problem) {
      answer.replaceChildren(h("p", { class: "error-text" }, problem.message));
    }
  };
  return h(
    "section",
    { class: "panel" },
    h("h2", {}, "Would this call be allowed?"),
    h(
      "form",
      { class: "ask", onsubmit: ask },
      field("Agent", agent),
      field("Server", server),
      field("Tool", tool),
      field("Path, if the tool takes one", path),
      h("button", { class: "button", type: "submit" }, "Check"),
      answer,
    ),
  );
}

/** A question worth asking: a path that tries to climb out of the allowed folder. */
function escapeAttempt(entries) {
  for (const [agent_id, rules] of entries) {
    const server = rules.allowed_servers.find((item) => item.allowed_paths?.length && item.allowed_tools.length);
    if (!server) continue;
    const folder = server.allowed_paths[0].replace(/\/?\*+.*$/, "");
    return { agent_id, server: server.name, tool: server.allowed_tools[0], path: `${folder}/../private/salaries.csv` };
  }
  return {};
}

export async function policyView(root, session) {
  const editable = session.mode !== "demo";
  const agents = h("div");
  const refresh = async () => {
    const policy = await api("/policies");
    const entries = Object.entries(policy.agents);
    const actions = (id, rules) => [
      button("Edit", () => openEditor(id, rules, refresh), "small"),
      button("Remove", () => confirmRemoval(id, refresh), "small danger"),
    ];
    agents.replaceChildren(
      ...entries.map(([id, rules]) => agentPanel(id, rules, editable && actions(id, rules))),
      entries.length ? "" : h("p", { class: "panel empty" }, "No agent has access yet, so every call is denied."),
      h(
        "details",
        { class: "panel raw" },
        h("summary", {}, "View the whole policy as JSON"),
        h("pre", { tabindex: "0" }, JSON.stringify(policy, null, 2)),
      ),
    );
    return entries;
  };
  const entries = await refresh();
  root.append(
    h(
      "div",
      { class: "page-head" },
      h(
        "div",
        {},
        h("h1", {}, "Policy"),
        h("p", {}, "What each agent may use. Anything not listed here is denied.", !editable && " It's read-only in this demo."),
      ),
      editable && button("Add an agent", () => openEditor(null, null, refresh), "primary"),
    ),
    explainer(
      "policy",
      "This is the guest list. Each agent may use only the servers, tools and folders written next to its name, and everything else is refused. ",
      "Even an agent that has been tricked can't do what it was never allowed to do.",
    ),
    h(
      "div",
      { class: "split" },
      agents,
      askPanel(
        entries.map(([id]) => id),
        escapeAttempt(entries),
      ),
    ),
  );
}
