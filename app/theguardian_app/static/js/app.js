// The dashboard: picks a view from the address, and handles sign-in state.

import { api, ApiError, h } from "./dom.js";
import { activityView } from "./views/activity.js";
import { alertsView } from "./views/alerts.js";
import { benchmarkView } from "./views/benchmark.js";
import { overviewView } from "./views/overview.js";
import { policyView } from "./views/policy.js";
import { scannerView } from "./views/scanner.js";

const VIEWS = {
  "/overview": overviewView,
  "/activity": activityView,
  "/alerts": alertsView,
  "/policies": policyView,
  "/scan-test": scannerView,
  "/benchmark": benchmarkView,
};

const root = document.getElementById("view");
let leave = null;

function showAccount(session) {
  const account = document.getElementById("account");
  if (session.mode === "demo") {
    account.append(h("span", { class: "tag" }, "Public demo"));
  } else if (session.mode === "password") {
    const signOut = async () => {
      await api("/logout", { method: "POST" });
      location.href = "/login";
    };
    account.append(h("button", { class: "button small", type: "button", onclick: signOut }, "Sign out"));
  } else {
    account.append(h("span", { class: "tag" }, "This computer only"));
  }
}

async function show(session) {
  leave?.();
  leave = null;
  const path = location.pathname;
  for (const link of document.querySelectorAll("#nav a")) {
    if (link.getAttribute("href") === path) {
      link.setAttribute("aria-current", "page");
      document.title = `${link.textContent.trim()} | The Guardian`;
      link.parentElement.scrollLeft = link.offsetLeft - 60; // on a phone the menu scrolls sideways
    } else link.removeAttribute("aria-current");
  }
  // each view draws into its own element, so a slow one can't write over the next
  const page = h("div", { class: "page" });
  root.replaceChildren(page);
  try {
    const cleanup = await VIEWS[path](page, session);
    if (page.isConnected) leave = cleanup;
    else cleanup?.();
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      location.href = "/login";
      return;
    }
    page.replaceChildren(h("p", { class: "error-text" }, error.message));
  }
}

const session = await api("/session");
if (!session.signed_in) location.href = "/login";
else {
  showAccount(session);
  document.addEventListener("click", (event) => {
    const link = event.target.closest("a");
    const plain = !event.ctrlKey && !event.metaKey && !event.shiftKey && event.button === 0;
    if (!link || !plain || link.origin !== location.origin || !(link.pathname in VIEWS)) return;
    event.preventDefault();
    history.pushState(null, "", link.href);
    show(session).then(() => root.focus({ preventScroll: true }));
    scrollTo(0, 0);
  });
  addEventListener("popstate", () => show(session));
  show(session);
}
