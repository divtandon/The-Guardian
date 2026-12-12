// Small helpers shared by every page.

/**
 * Builds an element. Strings always become text nodes, never HTML: the audit log is
 * full of text written by attackers, and none of it may ever run in this page.
 */
export function h(tag, props = {}, ...children) {
  const svg = ["svg", "path", "rect", "circle", "line", "g", "text"].includes(tag);
  const element = svg
    ? document.createElementNS("http://www.w3.org/2000/svg", tag)
    : document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else if (name === "style") {
      for (const [key, item] of Object.entries(value)) element.style.setProperty(key, item);
    } else if (name === "value") element.value = value;
    else element.setAttribute(name, value === true ? "" : value);
  }
  element.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));
  return element;
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

export async function api(path, { method = "GET", body } = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: { "X-Guardian": "1", ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Can't reach the dashboard server. Check that it's still running.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((item) => `${item.loc?.slice(1).join(".")}: ${item.msg}`).join("; ")
      : data.detail;
    throw new ApiError(response.status, detail || "Something went wrong. Try again.");
  }
  return data;
}

/** The "What am I looking at?" card. Closing it is remembered, so regulars see it once. */
export function explainer(name, ...text) {
  const key = `guardian-explainer-${name}`;
  let closed = false;
  try {
    closed = localStorage.getItem(key) === "closed";
  } catch {} // storage can be switched off; the card then just starts open
  const bulb = "M9 18h6M10 21.5h4M12 2.5a6.5 6.5 0 0 0-3.8 11.8c.5.4.8 1 .8 1.7h6c0-.7.3-1.3.8-1.7A6.5 6.5 0 0 0 12 2.5z";
  const card = h(
    "details",
    { class: "explainer", open: !closed },
    h("summary", {}, h("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, h("path", { d: bulb })), "What am I looking at?"),
    h("p", {}, text),
  );
  // saved on the click (the keyboard sends one too), before the card has changed
  card.firstChild.addEventListener("click", () => {
    try {
      localStorage.setItem(key, card.open ? "closed" : "open");
    } catch {}
  });
  return card;
}

export function tile(label, kind) {
  const value = h("dd", {}, "–");
  return { element: h("div", { class: `tile ${kind ?? ""}` }, h("dt", {}, label), value), value };
}

const ICONS = {
  blocked: "M4 4l8 8M12 4l-8 8",
  flagged: "M8 2.5v7M8 12.6v.9",
  allowed: "M3 8.5l3.4 3.4L13 4.6",
};
const WORDS = { blocked: "Blocked", flagged: "Flagged", allowed: "Allowed" };
export const DECISION = { block: "blocked", flag: "flagged", pass: "allowed" };

export function verdict(decision, word = WORDS[decision]) {
  return h(
    "span",
    { class: `verdict ${decision}` },
    h(
      "svg",
      { viewBox: "0 0 16 16", "aria-hidden": "true" },
      h("path", {
        d: ICONS[decision],
        fill: "none",
        stroke: "currentColor",
        "stroke-width": "2.2",
        "stroke-linecap": "round",
        "stroke-linejoin": "round",
      }),
    ),
    word,
  );
}

export const CATEGORY_NAMES = {
  instruction_override: "Tells the agent to drop its instructions",
  direct_address: "Talks to the AI directly",
  exfiltration: "Asks for data to be sent somewhere",
  credential_extraction: "Asks for a password, key or hidden prompt",
  fake_tool_call: "Pretends to be a tool call",
  privilege_escalation: "Tries to unlock a special mode",
  learned_classifier: "Reads like known attacks",
  obfuscation: "Was disguised to avoid detection",
  outgoing_secret: "A credential was about to leave",
};

/** Splits text into plain pieces and <mark>s around the passages that triggered a finding. */
export function highlight(text, findings, decision) {
  const ranges = [];
  for (const finding of findings) {
    const words = finding.evidence.replace(/…/g, " ").trim().split(/\s+/);
    // a cut-off first or last word won't match, so anchor on whole ones
    if (finding.evidence.startsWith("…")) words.shift();
    if (finding.evidence.endsWith("…")) words.pop();
    if (!words.length) continue;
    const escaped = words.map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    const found = new RegExp(escaped.join("\\s+")).exec(text);
    if (found) ranges.push([found.index, found.index + found[0].length]);
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const pieces = [];
  let position = 0;
  for (const [start, end] of ranges) {
    if (end <= position) continue;
    const from = Math.max(start, position);
    pieces.push(text.slice(position, from), h("mark", { class: decision }, text.slice(from, end)));
    position = end;
  }
  pieces.push(text.slice(position));
  return pieces;
}

export const percent = (share, digits = 0) => `${(share * 100).toFixed(digits)}%`;

export function timeAgo(seconds) {
  const gap = Math.max(0, Date.now() / 1000 - seconds);
  if (gap < 60) return "just now";
  if (gap < 3600) return `${Math.floor(gap / 60)} min ago`;
  if (gap < 86400) return `${Math.floor(gap / 3600)} h ago`;
  return new Date(seconds * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
