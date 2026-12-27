"""Smoke-test a generated page using the hosted Ubuntu runner's ChromeDriver."""
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


def webdriver(path, data=None, method=None):
    body = None if data is None else json.dumps(data).encode()
    request = Request("http://127.0.0.1:9515" + path, data=body, method=method,
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)["value"]


def check(page):
    for _ in range(50):
        try:
            webdriver("/status")
            break
        except URLError:
            time.sleep(0.1)
    options = {"browserName": "chrome", "goog:chromeOptions": {"args": ["--headless"]}}
    session = webdriver("/session", {"capabilities": {"alwaysMatch": options}})
    base = "/session/" + session["sessionId"]
    try:
        webdriver(base + "/url", {"url": page.resolve().as_uri()})
        for width in (1024, 375):
            webdriver(base + "/window/rect", {"width": width, "height": 800})
            values = webdriver(base + "/execute/sync", {"args": [], "script": """
                const toggle = document.querySelector('label');
                const count = () => Array.from(document.querySelectorAll('tbody tr'))
                    .filter(row => row.getClientRects().length).length;
                const all = count();
                toggle.click();
                const filtered = count();
                toggle.click();
                return [all, filtered, count(), document.documentElement.scrollWidth <= innerWidth,
                        document.querySelector('header span').textContent];
            """})
            if values != [3, 1, 3, True, "Simulated demo"]:
                raise RuntimeError(f"Unexpected dashboard at {width}px: {values}")
            print(f"Dashboard filter and layout passed at {width}px")
    finally:
        webdriver(base, method="DELETE")


if __name__ == "__main__":
    driver = subprocess.Popen(["chromedriver", "--port=9515"])
    try:
        check(Path(sys.argv[1]))
    finally:
        driver.terminate()
        driver.wait(timeout=10)
