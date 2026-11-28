// Browser-side photo sorting (src/lib/skin/photo-kind.ts). Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";
import { faceInFrame, kindOfFace, looksLikeSkin, skinCoverage } from "../src/lib/skin/photo-kind.ts";

/** A w×h RGBA image filled with `rgb`, with an optional rectangle [x1, y1, x2, y2) painted `inner`. */
function image(w, h, rgb, rect, inner) {
  const px = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const inside = rect && x >= rect[0] && y >= rect[1] && x < rect[2] && y < rect[3];
      const [r, g, b] = inside ? inner : rgb;
      px.set([r, g, b, 255], (y * w + x) * 4);
    }
  return px;
}

const SKIN = [198, 150, 128];
const BLUE = [40, 90, 200];

test("the angle follows the server: straight up to 18, a side beyond, and a near-profile is sent as a close-up", () => {
  assert.equal(kindOfFace(0), "front");
  assert.equal(kindOfFace(-18), "front");
  assert.equal(kindOfFace(40), "left");
  assert.equal(kindOfFace(-40), "right");
  assert.equal(kindOfFace(140), "closeup");
});

test("a selfie tilted up or down beyond the region limits is analysed as a close-up instead of refused", () => {
  assert.equal(kindOfFace(5, 15), "front");
  assert.equal(kindOfFace(5, 30), "closeup");
  assert.equal(kindOfFace(40, 30), "closeup");
});

test("a face cut off by the frame is sent as a close-up", () => {
  assert.ok(faceInFrame([{ x: 0.2, y: 0.1 }, { x: 1.03, y: 0.9 }]));
  assert.ok(!faceInFrame([{ x: 0.2, y: -0.18 }, { x: 0.8, y: 0.9 }]));
});

test("a skin-coloured photo passes the skin gate, a packaging-blue one does not", () => {
  assert.ok(looksLikeSkin(skinCoverage(image(64, 64, SKIN), 64, 64)));
  assert.ok(looksLikeSkin(skinCoverage(image(64, 64, [154, 153, 122]), 64, 64)));      // skin under a yellow-green cast
  const blue = skinCoverage(image(64, 64, BLUE), 64, 64);
  assert.equal(blue.ratio, 0);
  assert.ok(!looksLikeSkin(blue));
});

test("isolated skin-coloured pixels are removed, a connected patch is kept and measured", () => {
  const patch = skinCoverage(image(100, 100, BLUE, [20, 20, 60, 60], SKIN), 100, 100);
  assert.ok(Math.abs(patch.ratio - 0.16) < 0.01 && Math.abs(patch.blob - 0.16) < 0.01);
  assert.ok(!looksLikeSkin(patch));                                // 16 % of the frame: below the 25 % gate
  const dots = image(100, 100, BLUE);
  for (let y = 0; y < 100; y += 2) for (let x = 0; x < 100; x += 2) dots.set([...SKIN, 255], (y * 100 + x) * 4);
  assert.equal(skinCoverage(dots, 100, 100).ratio, 0);
});
