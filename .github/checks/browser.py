"""Smoke-test the dashboard and offline guide using the hosted Ubuntu runner's ChromeDriver."""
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


GUIDE_CHECK = """
    const click = i => {
        document.querySelector('[data-answer="' + i + '"]').click();
        return document.getElementById('feedback').textContent;
    };
    const answers = click(0).startsWith('This control') && click(3).startsWith('Correct.');
    const links = Array.from(document.querySelectorAll('nav a'));
    const views = links.every(link => {
        link.click();
        window.dispatchEvent(new Event('hashchange'));
        return document.querySelector('section:not([hidden])').id === link.hash.slice(1)
            && document.documentElement.scrollWidth <= innerWidth;
    });
    const terms = {recipes: 'boundary', symptoms: 'WSL', keywords: 'ghost', areas: 'arrays'};
    const filters = Object.entries(terms).every(([id, term]) => {
        const box = document.getElementById(id);
        const rows = document.querySelectorAll('[data-search="' + id + '"] tbody tr');
        const search = text => {
            box.value = text;
            box.dispatchEvent(new Event('input'));
            return Array.from(rows).filter(row => !row.hidden).length;
        };
        const count = search(term);
        return count > 0 && count < rows.length && search('no_such_row_987') === 0
            && !document.getElementById(id + '-empty').hidden && search('') === rows.length;
    });
    document.querySelector('nav a[href="#TECHNIQUES"]').click();
    window.dispatchEvent(new Event('hashchange'));
    const score = () => document.getElementById('score').textContent;
    const choose = value => document.querySelector('#mutants input[value="' + value + '"]').click();
    const initial = score();
    choose('10');
    const partial = score();
    choose('00');
    const complete = score();
    choose('10');
    const mutants = initial.startsWith('0/2') && partial.includes('Equality survived')
        && complete.startsWith('2/2') && score().includes('OR survived');
    choose('00');
    const recipes = document.querySelectorAll('#TECHNIQUES details');
    const reveals = recipes.length === 6 && Array.from(recipes).every(recipe => {
        const toggle = recipe.querySelector('summary');
        toggle.click();
        const revealed = recipe.open && recipe.querySelector('p').getClientRects().length
            && document.documentElement.scrollWidth <= innerWidth;
        toggle.click();
        return revealed && !recipe.open;
    });
    return [answers, links.length, views, filters, reveals && mutants];
"""


def check_reliability(base):
    for width in (1024, 375):
        webdriver(base + "/window/rect", {"width": width, "height": 800})
        values = webdriver(base + "/execute/sync", {"args": [], "script": """
            const links = Array.from(document.querySelectorAll('nav a'));
            const targets = links.every(a => document.querySelector(a.hash));
            const detail = document.querySelector('details');
            if (!detail.open) detail.querySelector('summary').click();
            return [document.querySelector('.brand').textContent.includes('Simulation'),
                    links.length, targets, detail.open,
                    document.querySelectorAll('figure').length,
                    document.documentElement.scrollWidth <= innerWidth];
        """})
        if values != [True, 5, True, True, 3, True]:
            raise RuntimeError(f"Unexpected reliability report at {width}px: {values}")
        print(f"Reliability report passed at {width}px")


def check_compiler(base):
    for width in (1024, 375):
        webdriver(base + "/window/rect", {"width": width, "height": 800})
        values = webdriver(base + "/execute/sync", {"args": [], "script": """
            const links = Array.from(document.querySelectorAll('nav a'));
            const targets = links.every(link => document.querySelector(link.hash));
            const info = document.querySelector('details');
            if (info.open) info.querySelector('summary').click();
            info.querySelector('summary').click();
            return [document.querySelector('.brand').textContent.includes('Synthetic exercise'),
                    links.length, targets, info.open, document.querySelectorAll('tbody tr').length,
                    document.querySelectorAll('tr.review').length,
                    document.querySelector('aside').textContent.includes('--replay 0 0'),
                    document.documentElement.scrollWidth <= innerWidth];
        """})
        if values != [True, 4, True, True, 63, 6, True, True]:
            raise RuntimeError(f"Unexpected compiler report at {width}px: {values}")
        print(f"Compiler report passed at {width}px")


def check(page, reliability=False, compiler=False):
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
        if compiler:
            return check_compiler(base)
        if reliability:
            return check_reliability(base)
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
        guide = Path(__file__).resolve().parents[2] / "docs/community/index.html"
        for width in (1024, 375):
            webdriver(base + "/window/rect", {"width": width, "height": 800})
            webdriver(base + "/url", {"url": guide.as_uri()})
            values = webdriver(base + "/execute/sync", {"args": [], "script": GUIDE_CHECK})
            if values != [True, 11, True, True, True]:
                raise RuntimeError(f"Unexpected guide at {width}px: {values}")
            print(f"Guide exercise, navigation, filters and layout passed at {width}px")
    finally:
        webdriver(base, method="DELETE")


if __name__ == "__main__":
    driver = subprocess.Popen(["chromedriver", "--port=9515"])
    try:
        check(Path(sys.argv[1]), "--reliability" in sys.argv[2:], "--compiler" in sys.argv[2:])
    finally:
        driver.terminate()
        driver.wait(timeout=10)
