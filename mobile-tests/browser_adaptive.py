"""Opt-in Auto Adaptive. Run python mobile-tests/browser_adaptive.py with optional CHROME."""
import os
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from browser_languages import editor
from latency import GAMMA, VIEW, state


def ready(page, previous):
    page.wait_for_function("""n => Number(document.body.dataset.revision)>n &&
        document.querySelector('#status').dataset.stage==='ready'""", arg=previous, timeout=90000)
    return state(page)['result']


def check_layout(page):
    for width, height in [(320, 568), (375, 667), (844, 390), (768, 1024), (1440, 900)]:
        page.set_viewport_size(dict(width=width, height=height))
        for selector in ('#sheet', '#content', '#autoClassic', '#autoAdaptive'):
            item = page.locator(selector)
            assert item.evaluate('e => e.scrollWidth <= e.clientWidth+1'), (width, selector)
            if selector.startswith('#auto'):
                item.scroll_into_view_if_needed()
                box = item.bounding_box()
                assert box['height'] >= 44 and box['y'] + box['height'] <= height + 1, box
    page.set_viewport_size(VIEW)


def run(page):
    loc = page.locator
    initial = state(page)['result']
    response = page.request.post(page.url+'api/describe', data={'frame': initial['frame']})
    try:
        assert response.ok
        data = response.json()
    finally:
        response.dispose()
    classic = initial['recipe']
    assert classic['profile'] == data['suggested']
    assert classic['options'] == data['profiles'][data['suggested']]
    assert data['adaptive']['accepted']
    adaptive = dict(classic, options=data['adaptive']['options'])
    assert classic != adaptive

    page.click('#profile')
    expect(loc('#autoClassic')).to_have_attribute('aria-current', 'true')
    expect(loc('#autoAdaptive')).to_contain_text('Same target · Similarity 100%')
    check_layout(page)
    assert state(page)['result'] == initial
    page.click('#autoAdaptive')
    expect(loc('#toast')).to_have_text('Auto Adaptive selected')
    applied = ready(page, initial['seq'])
    assert applied['recipe'] == adaptive
    page.click('#undo')
    page.click('#profile')
    expect(loc('#autoClassic')).to_have_attribute('aria-current', 'true')
    page.click('#close')
    page.click('#redo')

    page.click('#more')
    page.select_option('#language', 'it')
    expect(loc('html')).to_have_attribute('lang', 'it')
    page.click('#close')
    page.click('#profile')
    expect(loc('#autoAdaptive')).to_have_attribute('aria-current', 'true')
    expect(loc('#autoAdaptive')).to_contain_text('Stesso soggetto · Somiglianza 100%')
    check_layout(page)
    page.click('#close')

    # Switching type has to replace the suggestion, even if the original frame is unchanged.
    page.click('#inspect')
    loc('#content select').last.select_option('yes')
    page.get_by_text('Ricalcola in automatico', exact=True).click()
    expect(loc('#mediaInfo')).to_contain_text('Mosaico')
    page.click('#profile')
    expect(loc('#autoAdaptive')).to_be_disabled()
    expect(loc('#autoAdaptive')).to_contain_text('Nessun esempio compatibile')
    expect(loc('#autoAdaptive')).to_contain_text('Usa Auto Classic')
    expect(loc('#autoClassic')).to_have_attribute('aria-current', 'true')
    page.click('#close')
    page.click('#undo')
    expect(loc('#mediaInfo')).not_to_contain_text('Mosaico')
    page.click('#profile')
    expect(loc('#autoAdaptive')).to_have_attribute('aria-current', 'true')
    page.click('#close')

    # A hand edit should keep the rest of the proposal and remove the active check.
    page.click('[data-tab=light]')
    rev = int(loc('body').get_attribute('data-revision'))
    loc(GAMMA).fill('1.14')
    edited = ready(page, rev)
    options = edited['recipe']['options']
    assert options['finish']['gamma'] == 1.14
    for key, value in adaptive['options'].items():
        assert options[key] == value, key
    page.click('#profile')
    expect(loc('#content [aria-current=true]')).to_have_count(0)
    page.click('#autoClassic')
    expect(loc('#toast')).to_have_text('Auto Classic selezionato')
    reverted = ready(page, edited['seq'])
    assert reverted['recipe'] == classic

    # A newly opened file must start in Classic, even after an explicit opt-in.
    page.click('#profile')
    page.click('#autoAdaptive')
    page.click('#open')
    page.get_by_text('Esempio incluso', exact=True).click()
    expect(loc('#loading')).to_be_hidden(timeout=60000)
    reopened = ready(page, reverted['seq'])
    assert reopened['frame'] != initial['frame'] and reopened['recipe'] == classic
    expect(loc('#undo')).to_be_disabled()


def main():
    with TemporaryDirectory() as root, patch.dict(os.environ, SKYCROME_LANG=''), sync_playwright() as pw:
        with pw.chromium.launch(executable_path=os.environ.get('CHROME'), args=['--disable-webgl']) as browser:
            with editor(browser, root) as page:
                run(page)
    print('OK · Classic default, adaptive opt-in, type fallback, EN/IT, responsive layout and editing')


if __name__ == '__main__':
    main()
