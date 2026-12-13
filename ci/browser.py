"""Run only against the disposable container started by ci/smoke.sh."""

from playwright.sync_api import sync_playwright

EXPECTED_CARDS = 3


def exercise_reading(page, locale: str, *, reduced: bool):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(8000)
    page.goto(f"http://127.0.0.1:18931/?locale={locale}")
    page.evaluate("document.fonts.ready")
    page.locator("#toggle-guides").click()
    page.locator(".mentor-card").last.click()
    art = page.locator(".oracle")
    top = art.evaluate("el => el.getBoundingClientRect().top + scrollY")
    page.locator(".guide-note:visible summary").click()
    assert art.evaluate("el => el.getBoundingClientRect().top + scrollY") == top
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    guide = page.locator("[name=mentor]:checked").input_value()
    page.select_option("[name=reading_type]", "suggest")
    consent = page.locator("[name=use_jev_guidance]")
    assert not consent.is_checked()
    consent.check()
    page.locator(".mode input").check()
    assert not consent.is_checked()
    page.select_option("[name=reading_type]", "three_card_spread")
    page.locator("#sample").click()
    page.evaluate("""() => {
        window.sequence = [];
        document.addEventListener('animationend', e => {
            if (e.animationName === 'turn-card') sequence.push('turn');
        });
        document.addEventListener('animationstart', e => {
            if (e.animationName === 'reveal-ink') sequence.push('ink');
        });
    }""")
    page.locator(".draw").click()
    page.locator(".reading").wait_for()
    assert page.locator(".card-tile").count() == EXPECTED_CARDS
    if reduced:
        assert page.locator("[data-reveal]").count() == 0
    else:
        page.wait_for_function("sequence.includes('ink')")
        assert page.evaluate("sequence[0]") == "turn"
    page.go_back()
    page.locator("#toggle-guides").wait_for()
    assert page.locator(".guide-note:visible").count() == 1
    assert page.locator("[name=mentor]:checked").input_value() == guide
    assert page.locator(".sound-toggle").is_visible()
    page.go_forward()
    page.locator(".reading").wait_for()
    assert not page.locator("[data-reveal]").count()
    assert not errors, errors


with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    for width, lang, reduced_motion in [(1440, "en", False), (390, "uk", False), (320, "en", True)]:
        tab = browser.new_page(
            viewport={"width": width, "height": 900}, reduced_motion="reduce" if reduced_motion else "no-preference"
        )
        exercise_reading(tab, lang, reduced=reduced_motion)
        tab.close()
    browser.close()
