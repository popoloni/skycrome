/* node mobile-tests/test_green_preview.js [directory containing mobile-app]
 * Exercise the real Canvas 2D renderer with a single RGBA pixel. All levels
 * of the blur pyramid fit that pixel, so the canvas needs no interpolation.
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const app = process.argv[2] || path.join(__dirname, '..');
const pixel = rgb => ({width:1, height:1, data:new Uint8ClampedArray([...rgb, 255])});
function canvas() {
  const c = pixel([0, 0, 0]);
  const ctx = {
    canvas:c,
    drawImage(image) {
      assert(!image.closed, 'Attempted to draw a released ImageBitmap');
      c.data.set(image.data);
    },
    getImageData() {return {data:c.data.slice()}},
    createImageData() {return {data:new Uint8ClampedArray(4)}},
    putImageData(image) {c.data.set(image.data)}
  };
  c.getContext = name => name === '2d' ? ctx : null;
  c.removeEventListener = () => {};
  return c;
}
const context = {window:{}, innerWidth:390, document:{createElement:canvas}};
vm.runInNewContext(fs.readFileSync(path.join(app, 'mobile-app/web/preview.js'), 'utf8'), context);
const target = canvas(), preview = new context.window.SkyPreview(target);
let images;
const options = (green, saturation=0) => ({advanced:{suppress_green:green}, saturation});
function accept(opts, diffuse, stars, original, greenOnly) {
  const final = diffuse.map((v,i) => v + stars[i]);
  const next = {final:pixel(final), diffuse:pixel(diffuse), stars:pixel(stars), original:pixel(original)};
  preview.setImages(next, opts, greenOnly);
  for (const old of Object.values(images || {})) old.closed = true;
  images = next;
}
function check(opts, layer, rgb) {
  preview.draw(opts, layer);
  assert.deepEqual([...target.data], [...rgb, 255],
    layer + ' at ' + opts.advanced.suppress_green + '% green suppression');
}

// 200 units of green excess. Full suppression redistributes 143 to R and B
// and removes 57 from G. The stellar contribution must stay untouched.
accept(options(0), [20,220,10], [5,8,7], [8,17,13]);
check(options(100), 'diffuse', [163,163,153]);
check(options(100), 'final', [168,171,160]);
accept(options(100), [163,163,153], [5,8,7], [8,17,13], true);
check(options(40), 'diffuse', [77,197,67]);
check(options(0), 'diffuse', [20,220,10]);
check(options(0), 'final', [25,228,17]);
check(options(0), 'stars', [5,8,7]);
check(options(0), 'original', [8,17,13]);
check(options(100), 'diffuse', [163,163,153]);

// Changing another option must replace the reference, even at nonzero
// suppression. Then 50 → 100 removes all 80 units of remaining excess.
accept(options(50,.3), [40,120,20], [5,8,7], [8,17,13], false);
check(options(100,.3), 'diffuse', [97,97,77]);
accept(options(100,.3), [97,97,77], [5,8,7], [8,17,13], true);
check(options(50,.3), 'diffuse', [40,120,20]);

// A new photo can have exactly the same settings, but different pixels.
accept(options(100,.3), [140,70,30], [1,2,3], [65,34,11]);
check(options(100,.3), 'final', [141,72,33]);
check(options(0,.3), 'diffuse', [140,70,30]);
check(options(0,.3), 'original', [65,34,11]);
preview.destroy();
console.log('Reduce green CPU preview recovery OK');
