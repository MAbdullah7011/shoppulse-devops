import os
import time
from datetime import datetime
from pathlib import Path

import pytest
import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

APP_URL = os.getenv("APP_URL", "http://localhost:8000")
SELENIUM_REMOTE_URL = os.getenv("SELENIUM_REMOTE_URL", "")
REPORT_DIR = Path(os.getenv("REPORT_DIR", "reports/functional"))
SCREENSHOT_DIR = REPORT_DIR / "screenshots"
CAPTURE_PASS_SCREENSHOTS = os.getenv("CAPTURE_PASS_SCREENSHOTS", "false").lower() == "true"


def _wait_for_service(url: str, timeout: int = 60) -> None:
    deadline = time.time() + timeout
    last_err = None
    while time.time() < deadline:
        try:
            resp = requests.get(url, timeout=3)
            if resp.status_code == 200:
                return
        except Exception as exc:
            last_err = exc
        time.sleep(2)
    raise RuntimeError(f"Service at {url} did not become healthy within {timeout}s: {last_err}")


@pytest.fixture(scope="session", autouse=True)
def wait_for_stack():
    _wait_for_service(f"{APP_URL}/health", timeout=60)
    if SELENIUM_REMOTE_URL:
        status_url = SELENIUM_REMOTE_URL.rstrip("/") + "/status"
        _wait_for_service(status_url, timeout=60)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)


@pytest.fixture()
def driver(request):
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--window-size=1440,1080")

    if SELENIUM_REMOTE_URL:
        web_driver = webdriver.Remote(
            command_executor=SELENIUM_REMOTE_URL,
            options=chrome_options,
        )
    else:
        web_driver = webdriver.Chrome(options=chrome_options)

    web_driver.implicitly_wait(5)
    yield web_driver

    rep_call = getattr(request.node, "rep_call", None)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if rep_call and rep_call.failed:
        screenshot_path = SCREENSHOT_DIR / f"FAILED_{request.node.name}_{timestamp}.png"
        web_driver.save_screenshot(str(screenshot_path))
        print(f"\n[Selenium] Failure screenshot saved to: {screenshot_path}")
    elif CAPTURE_PASS_SCREENSHOTS and rep_call and rep_call.passed:
        screenshot_path = SCREENSHOT_DIR / f"PASSED_{request.node.name}_{timestamp}.png"
        web_driver.save_screenshot(str(screenshot_path))

    web_driver.quit()


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
