"use strict";
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");

const settle = () => new Promise(resolve => setImmediate(resolve));

// Run the real detector, tracker and UI command loop with a synthetic camera.
function harness({deferRequests = false, rejected = false} = {}) {
  let now = 0, frameCallback = null, timerCallback = null, pixels;
  const requests = [], responses = [], elements = new Map();
  function image(x = 210, y = 70, visible = true) {
    pixels = new Uint8ClampedArray(320 * 240 * 4);
    if (visible) for (let row = y; row < y + 10; row++) for (let col = x; col < x + 10; col++) {
      pixels.set([50, 160, 220, 255], (row * 320 + col) * 4);
    }
  }
  image();
  const drawing = {clearRect(){}, beginPath(){}, moveTo(){}, lineTo(){}, stroke(){},
    setTransform(){}, drawImage(){}, getImageData:() => ({data:pixels})};
  function element(id) {
    if (!elements.has(id)) elements.set(id, {width:320, height:240, textContent:"", hidden:false,
      getContext:() => drawing});
    return elements.get(id);
  }
  const context = vm.createContext({
    document:{getElementById:element, createElement:() => ({width:0, height:0, getContext:() => drawing})},
    performance:{now:() => now}, HTMLMediaElement:{HAVE_CURRENT_DATA:2},
    requestAnimationFrame:callback => { frameCallback = callback; return 1; },
    cancelAnimationFrame:() => { frameCallback = null; },
    setInterval:callback => { timerCallback = callback; return 1; },
    clearInterval:() => { timerCallback = null; },
    fetch:(_url, options) => {
      requests.push({at:now, ...JSON.parse(options.body)});
      const response = {ok:!rejected, json:async () => ({ok:!rejected, error:"COM7 unavailable"})};
      return deferRequests ? new Promise(resolve => responses.push(() => resolve(response))) : Promise.resolve(response);
    }
  });
  for (const file of ["balloon-tracking.js", "balloon-view.js"]) {
    vm.runInContext(readFileSync(join(__dirname, file), "utf8"), context, {filename:file});
  }
  const video = {readyState:2, videoWidth:320, videoHeight:240, currentTime:0};
  context.FinLabBalloon.start(video);
  return {requests, responses, element, image,
    claim:() => context.FinLabBalloon.claim(),
    stop:() => context.FinLabBalloon.stop(),
    start:() => context.FinLabBalloon.start(video),
    async tick(time, {newFrame = true, render = true} = {}) {
      now = time;
      if (newFrame) video.currentTime += 1 / 30;
      if (render) frameCallback?.();
      timerCallback?.();
      await settle();
    }
  };
}

test("Track Balloon claims camera-only servo control before sending a target", async () => {
  const h = harness();
  await h.claim();
  assert.equal(h.requests[0].action, "tracking_start");
  assert.deepEqual(h.requests[0].channels, [1,2,3,4]);
  await h.tick(50);
  assert.equal(h.requests[1].action, "vision");
  assert.equal(h.requests[1].cameraOnly, true);
});

test("stationary target streams every 50ms, including between camera frames", async () => {
  const h = harness();
  for (let time = 50; time <= 1000; time += 50) {
    await h.tick(time, {newFrame:time % 100 === 0});
  }
  assert.equal(h.requests.length, 20);
  assert(h.requests.every(request => request.action === "vision"));
  assert(h.requests.every(request => request.pitch === h.requests[0].pitch));
  assert(h.requests.every(request => request.roll === h.requests[0].roll));
  assert(h.requests.every(request => request.cameraOnly === true));
  assert.match(h.element("balloon-output").textContent, /servo control active · MPU display only/);
});

test("brief detection misses keep pitch and roll flowing without OFF/ON cycling", async () => {
  const h = harness();
  await h.tick(50);
  h.image(0, 0, false);
  await h.tick(100);
  await h.tick(150);
  await h.tick(200);
  h.image(220, 80);
  await h.tick(250);
  assert.equal(h.requests.length, 5);
  assert.deepEqual(h.requests.map(request => request.action),
    ["vision", "vision_hold", "vision_hold", "vision_hold", "vision"]);
  assert.notEqual(h.requests[4].roll, h.requests[0].roll);
});

test("sustained target loss holds indefinitely, then reacquires without OFF or zero", async () => {
  const h = harness();
  await h.tick(50);
  h.image(0, 0, false);
  const lastPitch = h.element("balloon-pitch").textContent;
  for (let time = 100; time <= 5000; time += 50) await h.tick(time);
  assert(h.requests.every(request => request.action === "vision" || request.action === "vision_hold"));
  assert.equal(h.requests.at(-1).action, "vision_hold");
  assert.equal(h.element("balloon-pitch").textContent, lastPitch);
  assert.match(h.element("balloon-readout").textContent, /holding last angle command/);
  h.image(100, 170);
  await h.tick(5050);
  assert.equal(h.requests.at(-1).action, "vision");
  assert(h.requests.at(-1).roll < 0);
  assert(h.requests.at(-1).pitch < 0);
});

test("frozen camera holds even if the render loop stops", async () => {
  const h = harness();
  await h.tick(50);
  for (let time = 100; time <= 5000; time += 50) await h.tick(time, {newFrame:false, render:false});
  assert.equal(h.requests.at(-1).action, "vision_hold");
  assert.equal(h.requests.filter(request => request.action === "vision_off").length, 0);
  assert.match(h.element("balloon-output").textContent, /Holding last servo positions/);
});

test("slow HTTP keeps one request in flight and sends only the newest position", async () => {
  const h = harness({deferRequests:true});
  await h.tick(50);
  h.image(220, 80);
  await h.tick(100);
  h.image(230, 90);
  await h.tick(150);
  assert.equal(h.requests.length, 1);
  h.responses.shift()();
  await settle();
  assert.equal(h.requests.length, 2);
  assert(h.requests[1].roll > h.requests[0].roll);
  assert.equal(h.requests[1].at, 150);
  h.stop();
  h.responses.shift()();
  await settle();
  assert.equal(h.requests.at(-1).action, "vision_hold");
  h.responses.shift()();
  await settle();
  await h.tick(200);
  assert.equal(h.requests.length, 3);
});

test("camera stop and restart hold without sending a reset command", async () => {
  const h = harness();
  await h.tick(50);
  h.stop();
  await settle();
  await h.tick(100);
  assert.deepEqual(h.requests.map(request => request.action), ["vision", "vision_hold"]);
  h.start();
  await h.tick(150);
  assert.deepEqual(h.requests.map(request => request.action), ["vision", "vision_hold", "vision_hold", "vision"]);
});

test("searching before the first detection sends no angle, hold or reset commands", async () => {
  const h = harness();
  h.stop();
  h.image(0, 0, false);
  h.start();
  for (let time = 50; time <= 1000; time += 50) await h.tick(time);
  assert.deepEqual(h.requests, []);
});

test("serial/HTTP failure is shown instead of silently claiming successful output", async () => {
  const h = harness({rejected:true});
  await h.tick(50);
  assert.match(h.element("balloon-output").textContent, /interrupted: COM7 unavailable/);
});
