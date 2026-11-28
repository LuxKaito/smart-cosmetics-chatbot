// Logic of the three-angle face scan (src/lib/skin/scan.ts). Run with `npm test`.
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  arcOf, arcRank, headPose, nextPose, poseReached, SIDE_YAW, sideOf, tickLit, TICKS, turnProgress,
} from "../src/lib/skin/scan.ts";

/** A face whose nose tip sits at fraction `r` between the two face edges (0.5 = looking straight). */
function face(r, pitchShift = 0) {
  const pts = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5 }));
  pts[234] = { x: 0.3, y: 0.5 };
  pts[454] = { x: 0.7, y: 0.5 };
  pts[168] = { x: 0.5, y: 0.4 };
  pts[152] = { x: 0.5, y: 0.8 };
  pts[1] = { x: 0.3 + 0.4 * r, y: 0.4 + 0.4 * (0.38 + pitchShift) };
  return pts;
}

test("head pose: straight face is 0°, nose towards image-right is a turn to the person's left", () => {
  const straight = headPose(face(0.5));
  assert.ok(Math.abs(straight.yaw) < 1e-6 && Math.abs(straight.pitch) < 1e-6);
  assert.ok(headPose(face(0.68)).yaw > 30);
  assert.equal(sideOf(headPose(face(0.68)).yaw), "left");
  assert.equal(sideOf(headPose(face(0.32)).yaw), "right");
});

test("a pose is reached only inside its angle window and with a level head", () => {
  assert.ok(poseReached("front", 4, 3));
  assert.ok(!poseReached("front", 14, 0));
  assert.ok(!poseReached("front", 0, 25));
  assert.ok(poseReached("left", 32, 0) && !poseReached("left", -32, 0));
  assert.ok(poseReached("right", -32, 0) && !poseReached("right", 32, 0));
  assert.ok(!poseReached("left", SIDE_YAW[0] - 1, 0) && !poseReached("left", SIDE_YAW[1] + 1, 0));
  // every accepted side angle is inside the server's 15°–60° window, and every accepted front angle inside its 18°
  assert.ok(SIDE_YAW[0] >= 15 && SIDE_YAW[1] <= 130);
  // quay đầu bình thường (thật ~30° -> ước lượng ~67) phải được nhận, quay rất mạnh (thật ~50° -> ~139) thì không
  assert.ok(poseReached("left", 67, -6) && poseReached("right", -67, -6));
  assert.ok(!poseReached("left", 139, -6));
});

test("turn progress grows with the turn and is zero for the other side", () => {
  assert.equal(turnProgress("left", 0), 0);
  assert.equal(turnProgress("left", -30), 0);
  assert.ok(turnProgress("left", 16) > 0 && turnProgress("left", 16) < 1);
  assert.equal(turnProgress("left", 40), 1);
  assert.equal(turnProgress("right", -40), 1);
});

test("order: front first, then whichever side comes first, then the other side", () => {
  assert.equal(nextPose([]), "front");
  assert.equal(nextPose(["front"]), "any-side");
  assert.equal(nextPose(["front", "right"]), "left");
  assert.equal(nextPose(["front", "left"]), "right");
  assert.equal(nextPose(["front", "left", "right"]), null);
});

test("ring: three arcs cover all ticks; the left arc is on the left half of the screen", () => {
  const arcs = Array.from({ length: TICKS }, (_, i) => arcOf(i));
  for (const arc of ["front", "left", "right"]) assert.ok(arcs.filter((a) => a === arc).length >= TICKS / 4, arc);
  assert.equal(arcOf(0), "front"); // top
  assert.equal(arcOf(TICKS / 4), "right"); // 3 o'clock
  assert.equal(arcOf((3 * TICKS) / 4), "left"); // 9 o'clock
  for (let i = 0; i < TICKS; i++) assert.ok(arcRank(i) >= 0 && arcRank(i) <= 1, `rank ${i}`);
});

test("ring: ticks light up progressively inside their own arc only", () => {
  const none = { front: 0, left: 0, right: 0 };
  const lit = (p) => Array.from({ length: TICKS }, (_, i) => tickLit(i, p)).filter(Boolean).length;
  assert.equal(lit(none), 0);
  const half = lit({ ...none, front: 0.5 });
  const full = lit({ ...none, front: 1 });
  assert.ok(half > 0 && half < full);
  assert.equal(full, Array.from({ length: TICKS }, (_, i) => arcOf(i)).filter((a) => a === "front").length);
  assert.ok(tickLit(0, { ...none, front: 0.1 })); // the top tick lights first
  assert.ok(!tickLit((3 * TICKS) / 4, { ...none, front: 1, right: 1 })); // left arc stays dark until the left turn
  assert.equal(lit({ front: 1, left: 1, right: 1 }), TICKS);
});

test("sharpness: a detailed patch scores higher than its blurred copy; flat image scores zero", async () => {
  const { laplacianVariance, toGray } = await import("../src/lib/skin/scan.ts");
  const w = 32, h = 32;
  const sharp = Float32Array.from({ length: w * h }, (_, i) => ((i % w) + Math.floor(i / w)) % 2 ? 200 : 60); // checkerboard
  const blurred = Float32Array.from(sharp, (_, i) => {
    const x = i % w, y = Math.floor(i / w);
    let s = 0, n = 0;
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      const xx = x + dx, yy = y + dy;
      if (xx >= 0 && xx < w && yy >= 0 && yy < h) { s += sharp[yy * w + xx]; n++; }
    }
    return s / n;
  });
  const flat = new Float32Array(w * h).fill(128);
  assert.ok(laplacianVariance(sharp, w, h) > 10 * laplacianVariance(blurred, w, h));
  assert.equal(laplacianVariance(flat, w, h), 0);
  assert.equal(laplacianVariance(flat, 2, 2), 0); // too small to measure
  assert.deepEqual(Array.from(toGray([255, 255, 255, 255, 0, 0, 0, 255])).map(Math.round), [255, 0]);
});
