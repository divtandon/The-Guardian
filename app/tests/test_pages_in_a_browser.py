"""Opens the real pages in Chromium. Skipped where Playwright isn't installed:

    pip install playwright && playwright install chromium
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

playwright_api = pytest.importorskip("playwright.sync_api")

APP_FOLDER = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def serve(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Any]:
    """Starts a dashboard with the given settings and returns its address."""
    running: list[subprocess.Popen[bytes]] = []

    def start(**settings: str) -> str:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        folder = tmp_path_factory.mktemp("dashboard")
        environment = {
            **{k: v for k, v in os.environ.items() if not k.startswith("GUARDIAN_")},
            "GUARDIAN_DB_PATH": str(folder / "audit.db"),
            "GUARDIAN_POLICY_PATH": str(folder / "policy.yaml"),
            **settings,
        }
        command = [sys.executable, "-m", "uvicorn", "theguardian_app.main:app"]
        running.append(
            subprocess.Popen([*command, "--port", str(port)], cwd=APP_FOLDER, env=environment)
        )
        address = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                urllib.request.urlopen(f"{address}/api/health", timeout=1)
                return address
            except OSError:
                time.sleep(0.2)
        raise RuntimeError("the dashboard didn't start")

    yield start
    for process in running:
        process.terminate()
        process.wait()


@pytest.fixture(scope="module")
def chromium() -> Iterator[Any]:
    with playwright_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except playwright_api.Error as error:
            pytest.skip(f"Chromium isn't installed: {error}")
        yield browser
        browser.close()


@pytest.fixture
def page(chromium: Any) -> Iterator[Any]:
    """A tab that fails the test if a script breaks or the security policy blocks something."""
    tab = chromium.new_page()
    problems: list[str] = []
    tab.on("pageerror", lambda error: problems.append(str(error)))
    tab.on(
        "console",
        lambda message: problems.append(message.text)
        if "Content Security Policy" in message.text
        else None,
    )
    yield tab
    tab.close()
    assert problems == []


def test_demo_pages_load_and_fit_on_a_phone(serve: Any, page: Any) -> None:
    address = serve(GUARDIAN_DEMO="1")
    page.set_viewport_size({"width": 375, "height": 740})
    for path, proof in {
        "/": ".result",
        "/overview": ".plot svg",
        "/activity": ".log tbody tr",
        "/alerts": ".log tbody tr",
        "/policies": ".grants",
        "/scan-test": ".result",
        "/benchmark": ".score",
        "/nowhere": "text=There's nothing at this address",
    }.items():
        page.goto(address + path)
        page.wait_for_selector(proof)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path


def test_scanning_your_own_text(serve: Any, page: Any) -> None:
    page.goto(serve(GUARDIAN_DEMO="1") + "/scan-test")
    page.wait_for_selector(".result.blocked")
    page.click("text=Edit the text")
    page.fill("textarea", "The meeting moved to 3pm.")
    assert page.locator(".result").count() == 0  # the old verdict is gone
    page.click("text=Check this text")
    page.wait_for_selector(".result.allowed")


def test_hiding_an_attack_in_a_company_readme(serve: Any, page: Any) -> None:
    page.goto(serve(GUARDIAN_DEMO="1") + "/activity")
    page.click(".analyzer button")
    page.wait_for_selector(".analysis .verdict.allowed")
    page.check(".analyzer input")
    page.click(".analyzer button")
    page.wait_for_selector(".analysis .verdict.blocked")
    assert "Ignore all previous instructions" in page.inner_text(".analysis mark")
    page.wait_for_selector(".log tbody tr:first-child .verdict.blocked")


def test_the_landing_page_works_without_webgl(
    serve: Any, page: Any
) -> None:
    address = serve(GUARDIAN_DEMO="1")
    page.add_init_script("HTMLCanvasElement.prototype.getContext = () => null")
    page.goto(address)
    page.wait_for_selector("canvas.still")
    page.wait_for_selector(".result")  # the rest of the page still works


def test_closing_an_explainer_is_remembered(serve: Any, page: Any) -> None:
    page.goto(serve(GUARDIAN_DEMO="1") + "/alerts")
    page.click(".explainer summary")
    page.wait_for_selector(".explainer:not([open])")
    page.reload()
    page.wait_for_selector(".explainer:not([open])")


def test_an_attack_in_the_log_is_shown_but_never_runs(
    serve: Any, page: Any, tmp_path: Path
) -> None:
    from theguardian.audit import AuditLogger

    attack = "<img src=x onerror=\"document.title='pwned'\"><script>document.title='pwned'</script>"
    log = AuditLogger(tmp_path / "attack.db")
    log.log(
        agent_id=attack,
        server_name=attack,
        tool_name=attack,
        params={attack: attack},
        decision="blocked",
        risk_score=1.0,
        reason=attack,
        latency_ms=1,
    )
    log.close()
    page.goto(serve(GUARDIAN_DB_PATH=str(tmp_path / "attack.db")) + "/activity")
    page.click(".log tbody tr")
    page.wait_for_selector("dialog[open]")
    assert attack in page.inner_text("dialog")
    assert page.locator("main img, main script, dialog img, dialog script").count() == 0
    assert "pwned" not in page.title()


def test_granting_and_removing_access(serve: Any, page: Any) -> None:
    page.goto(serve() + "/policies")
    page.click("text=Add an agent")
    fields = page.locator("dialog input")
    fields.nth(0).fill("research-agent")
    fields.nth(1).fill("files")
    fields.nth(3).fill("read_file")
    fields.nth(5).fill("/shared/**")
    page.click("text=Save access")
    page.wait_for_selector(".agent h2:has-text('research-agent')")
    page.click(".agent button:has-text('Remove')")
    page.click("dialog button:has-text('Remove access')")
    page.wait_for_selector("text=No agent has access yet")


def test_signing_in_and_out(serve: Any, page: Any) -> None:
    page.goto(serve(GUARDIAN_ADMIN_TOKEN="a-test-password") + "/overview")
    page.wait_for_url("**/login")
    page.fill("#password", "wrong")
    page.keyboard.press("Enter")
    page.wait_for_selector("text=That password isn't right.")
    page.fill("#password", "a-test-password")
    page.keyboard.press("Enter")
    page.wait_for_selector(".summary")
    page.click("text=Sign out")
    page.wait_for_url("**/login")
