"use strict";
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");
const settle = () => new Promise(resolve => setImmediate(resolve));

function dashboard(saved = null, controlSource = "live", cameraOptions = {}) {
  const elements = new Map(), requests = [], listeners = new Map(), mediaRequests = [], streams = [];
  const devices = cameraOptions.devices ?? [
    {kind:"videoinput",deviceId:"built-in",label:"Integrated Camera"},
    {kind:"videoinput",deviceId:"usb",label:"USB Camera"}
  ];
  let permission = false, trackingStarts = 0;
  let now = 100, created = 0, claims = 0;
  function element(id) {
    if (!elements.has(id)) elements.set(id, {style:{}, textContent:"", hidden:false,
      setAttribute(){}, append(){}, querySelector:() => element(id + "-label"),
      closest:() => element(id + "-parent"), play:async () => {}, replaceChildren(){}});
    return elements.get(id);
  }
  const context = vm.createContext({
    document:{getElementById:element, createElement:tag => element(tag + ++created)},
    localStorage:{getItem:() => saved && JSON.stringify(saved)}, location:{protocol:"http:"},
    performance:{now:() => now}, window:{addEventListener(){}},
    requestAnimationFrame:() => 1, setInterval:() => 1, setTimeout:() => 1, clearTimeout(){},
    Option:class { constructor(label,value) { this.label=label; this.value=value; } },
    navigator:{mediaDevices:{
      enumerateDevices:async () => !permission && cameraOptions.hideLabels ? [] : devices,
      getUserMedia:async constraints => {
        mediaRequests.push(constraints);
        permission = true;
        const id = constraints.video.deviceId?.exact ?? "built-in";
        const track = {stopped:false, stop(){ this.stopped=true; }, addEventListener(){}, getSettings:() => ({deviceId:id})};
        const stream = {id, track, getTracks:() => [track], getVideoTracks:() => [track]};
        streams.push(stream);
        return stream;
      }
    }},
    FinLabScene:{createScene:() => ({}), dot:() => 1},
    FinLabTelemetry:{identity:[0,0,0,1], readMpuLine:() => ({acceleration:[0,0,1], tilt:{roll:"0",pitch:"0"}})},
    FinLabBalloon:{stop(){}, claim(){ claims++; }, start(){ trackingStarts++; }},
    EventSource:class {
      addEventListener(name, callback) { listeners.set(name, callback); }
    },
    fetch:async (url, options) => {
      if (url === "/vision-status") return {ok:true, json:async () => ({controlSource})};
      const command = JSON.parse(options.body);
      requests.push(command);
      const reply = command.action === "mode" ? "MODE " + command.mode.toUpperCase()
        : `TILT ${command.pitch.toFixed(3)} ${command.roll.toFixed(3)}`;
      return {ok:true, json:async () => ({ok:true, reply})};
    }
  });
  vm.runInContext(readFileSync(join(__dirname, "app.js"), "utf8"), context, {filename:"app.js"});
  return {requests, element, mediaRequests, streams, trackingStarts:() => trackingStarts,
    claims:() => claims, channels:() => Array.from(context.FinLabTrackingChannels()),
    async mpu() {
      now += 20;
      listeners.get("mpu")({data:JSON.stringify({port:"TEST", text:"synthetic IMU", ageMs:0})});
      await settle();
    }
  };
}

test("real dashboard IMU handler stops TILT echoes in Track Balloon", async () => {
  const app = dashboard();
  await app.mpu();
  assert.equal(app.requests.length, 1);
  assert.equal(app.requests[0].action, "tilt");
  app.element("track-mode").onclick();
  for (let sample = 0; sample < 20; sample++) await app.mpu();
  assert.equal(app.requests.length, 1, "Tracking must not compete with the live IMU echo writer");
  assert.equal(app.claims(), 1);
});

test("returning from Track Balloon restores Live mode and live IMU echoes", async () => {
  const app = dashboard();
  app.element("track-mode").onclick();
  await settle();
  app.element("live-mode").onclick();
  await settle();
  await app.mpu();
  assert.deepEqual(app.requests.map(command => command.action), ["mode", "tilt"]);
  assert.equal(app.requests[0].mode, "live");
});

test("tracking uses saved fin channels without changing bench calibration", () => {
  const app = dashboard([2,0,3,1].map(channel => ({channel,neutral:100,reverse:true})));
  assert.deepEqual(app.channels(), [3,1,4,2]);
  assert.deepEqual(app.requests, []);
});

test("explicit Live selection releases a camera hold inherited after refresh", async () => {
  const app = dashboard(null, "camera");
  assert.deepEqual(app.requests, []);
  app.element("live-mode").onclick();
  await settle();
  assert.equal(app.requests[0].mode, "live");
});

test("ordinary Live selection does not reset an already live controller", async () => {
  const app = dashboard();
  app.element("live-mode").onclick();
  await settle();
  assert.deepEqual(app.requests, []);
});

test("entering Track Balloon automatically opens the USB camera even when it is listed first", async () => {
  const app = dashboard(null,"live",{devices:[
    {kind:"videoinput",deviceId:"usb",label:"USB2.0 Camera"},
    {kind:"videoinput",deviceId:"built-in",label:"Integrated Camera"}
  ]});
  assert.equal(app.mediaRequests.length, 0);
  app.element("track-mode").onclick();
  await settle();
  assert.equal(app.mediaRequests.length, 1);
  assert.equal(app.mediaRequests[0].video.deviceId.exact, "usb");
  assert.equal(app.element("balloon-video").srcObject.id, "usb");
  assert.equal(app.trackingStarts(), 1);
});

test("hidden device labels are resolved after permission before tracking starts", async () => {
  const app = dashboard(null,"live",{hideLabels:true});
  app.element("track-mode").onclick();
  await settle();
  assert.equal(app.mediaRequests.length, 2);
  assert.equal(app.streams[0].id, "built-in");
  assert.equal(app.streams[0].track.stopped, true);
  assert.equal(app.element("balloon-video").srcObject.id, "usb");
  assert.equal(app.trackingStarts(), 1);
});

test("manual camera selection remains available and repeated Track clicks do not reopen the camera", async () => {
  const app = dashboard();
  app.element("track-mode").onclick();
  await settle();
  app.element("track-mode").onclick();
  await settle();
  assert.equal(app.mediaRequests.length, 1);
  app.element("camera-device").onchange({target:{value:"built-in"}});
  await settle();
  assert.equal(app.mediaRequests.at(-1).video.deviceId.exact, "built-in");
  assert.equal(app.streams[0].track.stopped, true);
  assert.equal(app.element("balloon-video").srcObject.id, "built-in");
});
