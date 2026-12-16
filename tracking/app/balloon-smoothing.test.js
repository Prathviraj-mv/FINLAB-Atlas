"use strict";
const assert = require("node:assert/strict");
const {test} = require("node:test");
const {TargetTracker, PositionSmoother} = require("./balloon-tracking.js");
const region = (x,y = 100) => ({center:[x,y], count:100, radius:6});
const deviation = values => {
  const mean = values.reduce((a,b) => a+b, 0) / values.length;
  return Math.sqrt(values.reduce((sum,x) => sum + (x-mean)**2, 0) / values.length);
};

test("stationary detection jitter is strongly reduced", () => {
  const tracker = new TargetTracker(), raw = [], filtered = [];
  for (let frame = 0; frame < 150; frame++) {
    const x = 100 + 2 * Math.sin(frame * 1.7);
    const result = tracker.update([region(x)], frame * 1000 / 30);
    if (frame > 30) { raw.push(x); filtered.push(result.center[0]); }
  }
  assert(deviation(filtered) < deviation(raw) * .25,
    `Jitter: raw=${deviation(raw)}, filtered=${deviation(filtered)}`);
});

test("subpixel slow motion moves smoothly through the former deadband", () => {
  const tracker = new TargetTracker();
  tracker.update([region(100)], 0);
  let previous = 100;
  for (let frame = 1; frame <= 60; frame++) {
    const result = tracker.update([region(100 + frame / 150)], frame * 1000 / 30);
    assert(result.center[0] > previous);
    previous = result.center[0];
  }
  assert(previous > 100.35);
});

test("moving balloon stays responsive at different camera frame rates", () => {
  for (const fps of [15, 30, 60]) {
    const tracker = new TargetTracker();
    let result;
    for (let frame = 0; frame <= fps; frame++) {
      result = tracker.update([region(50 + frame * 100 / fps)], frame * 1000 / fps);
      assert(result.detected);
    }
    assert(150 - result.center[0] < 6, `${fps} FPS lag: ${150-result.center[0]}px`);
  }
});

test("crosshair interpolates between samples without overshooting a fixed target", () => {
  const smooth = new PositionSmoother();
  smooth.update([0,0], 0);
  let previous = [0,0];
  for (let time = 16; time <= 320; time += 16) {
    const center = smooth.update([20,40], time);
    assert(center[0] > previous[0] && center[0] < 20);
    assert(center[1] > previous[1] && center[1] < 40);
    previous = center;
  }
  assert(previous[0] > 19.9);
});

test("crosshair easing has the same timing at different display refresh rates", () => {
  const positions = [30,60,120].map(fps => {
    const smooth = new PositionSmoother();
    smooth.update([0,0], 0);
    let center;
    for (let frame = 1; frame <= fps/5; frame++) center = smooth.update([20,40], frame * 1000/fps);
    return center;
  });
  for (const center of positions) assert(Math.abs(center[0] - positions[0][0]) < 1e-9);
});
