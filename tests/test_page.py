"""The phone page in a real browser. Skipped when Playwright and its Chromium are not installed."""

import threading
import time

import pytest

from echodive.links.phone import Phone
from echodive.sim import PretendMac

sync = pytest.importorskip("playwright.sync_api")


class PatientMac(PretendMac):
    def ask(self, question, stopping):
        while not question.done and not stopping.is_set():
            time.sleep(0.01)

    def settle(self):
        time.sleep(0.8)  # long enough to let go while the dive goes on


@pytest.fixture
def page(diver):
    d = diver([['done "It is sent" seen "Message sent"']], PatientMac())
    d.log.teach(
        "write that {body}",
        ["open Mail", 'click "New Message"', 'type "Body" = "{body}"', 'click "Send"'],
        "write that I am late",
    )
    phone = Phone(d, lambda goal: threading.Thread(target=d.tell, args=(goal,)).start(), host="127.0.0.1")
    with sync.sync_playwright() as p:
        try:
            browser = p.chromium.launch(args=["--no-proxy-server"])
        except sync.Error:
            pytest.skip("Chromium is not installed")
        page = browser.new_page(viewport={"width": 375, "height": 667})
        page.mac = d.hands
        page.problems = []
        page.on("pageerror", lambda e: page.problems.append(str(e)))
        page.goto(phone.start())
        page.wait_for_selector("#main:visible")
        yield page
        d.stop()
        phone.stop()
        browser.close()
        assert page.problems == []


def hold(page, seconds):
    box = page.locator("#main").bounding_box()
    page.mouse.move(box["x"] + 50, box["y"] + 50)
    page.mouse.down()
    time.sleep(seconds)
    page.mouse.up()


def test_change_a_word_then_hold_to_allow(page):
    page.click("#title button")
    page.fill("#words", "the train is stuck")
    page.press("#words", "Enter")
    page.click("#main")
    page.wait_for_selector("#screen.alert")
    assert "the train is stuck" in page.inner_text("#body")
    page.click("#main")  # a tap is not a yes
    hold(page, 0.4)
    time.sleep(0.2)
    assert not page.mac.sent
    hold(page, 1.3)  # letting go must not press the Stop button that appears
    page.wait_for_selector("#tile:visible")
    assert page.mac.sent and page.inner_text("#title") == "It is sent" and page.inner_text("#tile") == "Message sent"


def test_no(page):
    page.click("#main")
    page.wait_for_selector("#screen.alert")
    page.click("#left")
    page.get_by_text("Back at the surface").wait_for()
    assert not page.mac.sent and "you said no" in page.inner_text("#title")
