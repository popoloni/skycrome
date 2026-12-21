'use strict';

const menu = document.getElementById('menu');
function closeMenu() {
  menu.setAttribute('aria-expanded', 'false');
}
menu.addEventListener('click', () => {
  menu.setAttribute('aria-expanded', String(menu.getAttribute('aria-expanded') !== 'true'));
});
document.addEventListener('click', event => {
  if (!menu.contains(event.target)) closeMenu();
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
    closeMenu();
    menu.focus();
  }
});
document.addEventListener('focusin', event => {
  if (!event.target.closest('nav')) closeMenu();
});

const links = [...document.querySelectorAll('nav a[href^="#"]:not(.brand)')];
function highlightSection() {
  const marker = document.querySelector('header').offsetHeight + 64;
  let active = links[0];
  for (const link of links) {
    if (document.querySelector(link.hash).getBoundingClientRect().top <= marker) active = link;
  }
  if (active.hasAttribute('aria-current')) return;
  links.forEach(link => link.removeAttribute('aria-current'));
  active.setAttribute('aria-current','location');
}
window.addEventListener('scroll', highlightSection, {passive: true});
window.addEventListener('resize', highlightSection);
highlightSection();

const stacked = window.matchMedia('(max-width: 800px)');
const steps = [...document.querySelectorAll('.steps details')];
const preview = document.getElementById('preview');
const shot = document.getElementById('shot');

function displayStep(step) {
  steps.forEach(item => { item.open = item === step; });
  preview.href = 'assets/tour-' + step.dataset.shot + '.webp';
  shot.alt = step.dataset.alt;
  shot.src = preview.href;
  if (stacked.matches) {
    // Keep the example beside its own explanation on a narrow display.
    step.append(preview);
  }
}
steps.forEach(step => {
  step.querySelector('summary').addEventListener('click', event => {
    event.preventDefault();
    displayStep(step);
    if (step.contains(preview)) step.scrollIntoView({block: 'start'});
  });
});
function layoutTour() {
  if (stacked.matches) {
    document.querySelector('.steps details[open]').append(preview);
  } else {
    document.querySelector('.tour').prepend(preview);
  }
}
layoutTour();
stacked.addEventListener('change', layoutTour);

const target = document.getElementById('target');
const divider = document.getElementById('divider');
const reveal = document.querySelector('.reveal');
const leftLabel = reveal.querySelector('.left');
const rightLabel = reveal.querySelector('.right');
const note = document.getElementById('note');
const lesson = document.getElementById('lesson');
const statusText = document.getElementById('load-status');
let choice = 0;
let shown = 'IC443';

function positionDivider() {
  const x = divider.valueAsNumber;
  reveal.style.setProperty('--x', x + '%');
  divider.setAttribute('aria-valuetext', x + '% before, ' + (100 - x) + '% after');
  const w = reveal.clientWidth;
  leftLabel.style.visibility = w * x / 100 < leftLabel.offsetWidth + 18 ? 'hidden' : 'visible';
  rightLabel.style.visibility = w * (100 - x) / 100 < rightLabel.offsetWidth + 18 ? 'hidden' : 'visible';
}
divider.addEventListener('input', positionDivider);
window.addEventListener('resize', positionDivider);
positionDivider();

function photograph(id, src, alt) {
  const photo = new Image();
  photo.id = id;
  photo.alt = alt;
  return new Promise((resolve, reject) => {
    photo.onload = () => resolve(photo);
    photo.onerror = reject;
    photo.src = src;
  });
}
async function selectTarget() {
  const ticket = ++choice;
  const option = target.selectedOptions[0];
  const id = option.value;
  const orion = id === 'M42';
  const prev = 'assets/' + id + '-input.' + option.dataset.ext;
  const edited = 'assets/' + id + '.png';
  // Keep the last complete pair while the next two files load.
  statusText.textContent = '';
  if (shown === id) return;
  const timer = setTimeout(() => {
    if (ticket === choice) statusText.textContent = 'Loading ' + option.text + '…';
  }, 200);
  try {
    const [before, after] = await Promise.all([
      photograph('before', prev, option.text + (orion ? ', stretched input preview' : ', original stack')),
      photograph('after', edited, option.text + ', Skycrome edit')
    ]);
    if (ticket !== choice) return;
    if (before.naturalWidth !== after.naturalWidth || before.naturalHeight !== after.naturalHeight)
      throw new Error('Unmatched photographs');
    document.getElementById('before').replaceWith(before);
    document.getElementById('after').replaceWith(after);
    reveal.style.setProperty('--ratio', after.naturalWidth / after.naturalHeight);
    leftLabel.textContent = orion ? 'Stretched' : 'Before';
    note.textContent = option.dataset.note;
    const page = Number(option.dataset.page);
    lesson.hash = 'page=' + page;
    lesson.textContent = 'Guide pp. ' + page + '–' + (page + 1);
    document.getElementById('recipe').href = 'https://github.com/popoloni/skycrome/tree/main/examples/' + id;
    const input = document.getElementById('input-file');
    input.href = orion ? 'downloads/M42.tif' : prev;
    input.textContent = orion ? '16-bit TIFF · 12 MB' : 'Download input';
    document.getElementById('final-file').href = edited;
    divider.value = 44;
    positionDivider();
    shown = id;
    statusText.textContent = '';
  } catch {
    if (ticket !== choice) return;
    target.value = shown;
    statusText.textContent = 'Could not load ' + option.text + '. Choose it again to retry.';
  } finally {
    clearTimeout(timer);
  }
}
target.addEventListener('change', selectTarget);
window.addEventListener('pageshow', () => { selectTarget(); positionDivider(); });

const desktop = document.getElementById('desktop');
function showSetup() {
  if (location.hash === '#desktop') desktop.open = true;
}
document.querySelector('a[href="#desktop"]').addEventListener('click', () => { desktop.open = true; });
window.addEventListener('hashchange', showSetup);
showSetup();
