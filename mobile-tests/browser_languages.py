"""Run with python mobile-tests/browser_languages.py and optional CHROME=/path/to/chromium."""
from contextlib import closing, contextmanager
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from latency import VIEW, state

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'mobile-app'), str(ROOT)]
from skymobile.host import make_server
from skymobile.session import Session


@contextmanager
def editor(browser, root):
    """Use a fresh server, session and browser context with the same archive."""
    with closing(Session(root)) as app, make_server(app) as server:
        listener = Thread(target=server.serve_forever, args=(.05,), daemon=True)
        listener.start()
        errors = []
        try:
            with browser.new_page(viewport=VIEW, is_mobile=True, has_touch=True, locale='en-GB') as page:
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(server.url)
                page.wait_for_selector('body[data-ready=true] #exact:visible', timeout=60000)
                yield page
            assert not errors, errors
        finally:
            server.shutdown()
            listener.join(5)


def map_pixels(page):
    # Compare the decoded image actually shown by the browser, independent of CSS and PNG metadata.
    return page.locator('#exact').evaluate("""async image => {
        await image.decode();
        const canvas = document.createElement('canvas');
        canvas.width = image.naturalWidth; canvas.height = image.naturalHeight;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(image, 0, 0);
        const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
        return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', pixels)));
    }""")


def switch(page, code, label):
    page.click('#more')
    page.select_option('#language', code)
    expect(page.locator('html')).to_have_attribute('lang', code)
    expect(page.locator('#open')).to_have_text(label)
    page.click('#close')
    expect(page.locator('#map')).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('[data-tab=color]')).to_have_attribute('aria-pressed', 'true')
    return map_pixels(page)


def run(browser, root):
    with editor(browser, root) as page:
        expect(page.locator('#open')).to_have_text('Open')
        page.click('#presets')
        page.get_by_text('Save current adjustments', exact=True).click()
        # A preset name identical to an Italian translation key must remain user data.
        page.get_by_label('Name', exact=True).fill('Stelle')
        page.click('#content .primary')
        expect(page.locator('#sheet')).to_be_hidden()
        page.click('[data-tab=color]')
        page.click('#map')
        original = state(page)['result']
        english = map_pixels(page)
        italian = switch(page, 'it', 'Apri')
        assert italian != english
        assert switch(page, 'en', 'Open') == english
        page.click('#presets')
        expect(page.locator('#content').get_by_text('Stelle', exact=True)).to_be_visible()
        page.click('#close')
        assert switch(page, 'it', 'Apri') == italian
        assert state(page)['result'] == original
    with editor(browser, root) as page:
        expect(page.locator('html')).to_have_attribute('lang', 'it')
        expect(page.locator('#open')).to_have_text('Apri')
        expect(page.locator('[data-tab=color]')).to_have_text('Colore')


if __name__ == '__main__':
    with TemporaryDirectory() as root, patch.dict(os.environ, SKYCROME_LANG=''), sync_playwright() as pw:
        with pw.chromium.launch(executable_path=os.environ.get('CHROME'), args=['--disable-webgl']) as browser:
            run(browser, root)
    print('OK · Live EN/IT switching, editor state, preset name, map pixels and restart')
