const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {findRegions, TargetTracker} = require('../app/balloon-tracking.js');

function image(blobs, width = 320, height = 180) {
  const pixels = new Uint8ClampedArray(width * height * 4);
  for (const [cx, cy, r] of blobs) {
    for (let y = Math.max(0,cy-r); y <= Math.min(height-1,cy+r); y++) {
      for (let x = Math.max(0,cx-r); x <= Math.min(width-1,cx+r); x++) {
        if ((x-cx)**2 + (y-cy)**2 <= r*r) pixels.set([70,170,235,255], (y*width+x)*4);
      }
    }
  }
  return pixels;
}
const region = (x,y=90) => ({center:[x,y], count:300, radius:10});

test('isolated regions keep a distant blue object from pulling the center', () => {
  const regions = findRegions(image([[80,90,14],[260,90,8],[10,10,1]]),320,180);
  assert.equal(regions.length,2);
  const tracker = new TargetTracker();
  assert.deepEqual(tracker.update(regions,0).center,[80,90]);
  const next = findRegions(image([[81,90,14],[260,90,26]]),320,180);
  assert.ok(tracker.update(next,33).center[0] < 82);
});

test('stationary noise is suppressed while sustained motion remains responsive', () => {
  const tracker = new TargetTracker();
  tracker.update([region(100)],0);
  const samples = [];
  for (let i=1;i<=90;i++) samples.push(tracker.update([region(100 + (i%2 ? 2 : -2))],i*1000/30).center[0]);
  const span = Math.max(...samples.slice(10))-Math.min(...samples.slice(10));
  assert.ok(span < 1, `filtered span ${span} versus 4 raw pixels`);
  for (let i=1;i<=30;i++) tracker.update([region(100+i*2)],3000+i*1000/30);
  assert.ok(tracker.center[0] > 148, `moving position ${tracker.center[0]}`);
});

test('dropout holds briefly, rejects distractors, then reacquires cleanly', () => {
  const tracker = new TargetTracker();
  tracker.update([region(80)],0);
  const held = tracker.update([region(260)],100);
  assert.equal(held.detected,false);
  assert.deepEqual(held.center,[80,90]);
  assert.equal(tracker.update([],221),null);
  assert.deepEqual(tracker.update([region(260)],260).center,[260,90]);
});

test('time-based smoothing behaves consistently at different camera frame rates', () => {
  const run = fps => {
    const tracker = new TargetTracker(); tracker.update([region(100)],0);
    for (let i=1;i<=fps;i++) tracker.update([region(100+30*i/fps)],i*1000/fps);
    return tracker.center[0];
  };
  assert.ok(Math.abs(run(15)-run(60)) < 2);
});

test('camera view uses filtered commands, stops on loss/stall, and resets on restart', () => {
  let now = 100, pixels = image([[210,55,12]]), queued, frame = 0, reads = 0, presented = 1;
  const calls = [], strokes = [];
  const context = {
    clearRect(){}, beginPath(){}, moveTo(){}, lineTo(){}, setTransform(){}, drawImage(){},
    stroke(){ strokes.push(this.strokeStyle); },
    getImageData(){ reads++; return {data:pixels}; }
  };
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id,{width:480,height:360,getContext:()=>context});
    return elements.get(id);
  };
  const sandbox = {
    document:{getElementById:element,createElement:()=>({width:0,height:0,getContext:()=>context})},
    performance:{now:()=>now}, HTMLMediaElement:{HAVE_CURRENT_DATA:2},
    fetch:(url,request)=>{calls.push(JSON.parse(request.body));return Promise.resolve({ok:true});},
    requestAnimationFrame:callback=>{queued=callback;return ++frame;}, cancelAnimationFrame:()=>{},
    FinLabBalloonTracking:{findRegions,TargetTracker}
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../app/balloon-view.js'),'utf8'),sandbox);
  const video = {readyState:2,videoWidth:320,videoHeight:180,currentTime:0,
    getVideoPlaybackQuality:()=>({totalVideoFrames:presented})};
  const tick = (time, mediaTime) => {
    now=time;
    if (mediaTime !== video.currentTime) presented++;
    video.currentTime=mediaTime;queued();
  };
  sandbox.FinLabBalloon.start(video);
  assert.ok(calls.at(-1).roll > 0 && calls.at(-1).pitch > 0);
  tick(116,0); assert.equal(reads,1,'duplicate video frames must not update the filter');
  video.currentTime=.01; queued();
  assert.equal(reads,1,'advancing playback time alone is not a new camera frame');
  tick(133,.033);
  const stillAngle = element('balloon-yaw').textContent;
  for (let i=1; i<=60; i++) tick(133+i*33,.033+i*.033);
  assert.equal(element('balloon-yaw').textContent,stillAngle);
  assert.equal(element('balloon-state').textContent,'Tracking sky-blue target');
  pixels = image([]); tick(2200,2.1);
  assert.equal(calls.at(-1).action,'vision_off');
  assert.match(element('balloon-readout').textContent,/holding last seen/i);
  tick(20000,19);
  assert.match(element('balloon-readout').textContent,/holding last seen/i);
  assert.equal(element('balloon-yaw').textContent,stillAngle);
  assert.equal(strokes.at(-1),'#82909b');
  pixels = image([[90,110,12]]); tick(20100,19.1);
  assert.ok(calls.at(-1).roll < 0 && calls.at(-1).pitch < 0);
  const resumedAngle = element('balloon-yaw').textContent;
  tick(30000,19.1);
  assert.equal(calls.at(-1).action,'vision_off');
  assert.match(element('balloon-readout').textContent,/Waiting for camera/);
  assert.equal(element('balloon-yaw').textContent,resumedAngle);
  assert.equal(strokes.at(-1),'#82909b');
  sandbox.FinLabBalloon.stop();
  assert.equal(element('balloon-readout').textContent,'Camera stopped');
  assert.equal(element('balloon-yaw').textContent,'—');
  assert.ok(!strokes.includes('#ffe644'),'no yellow circles');
  sandbox.FinLabBalloon.start(video);
  assert.ok(calls.at(-1).roll < 0,'restart acquires without an old pointer');
});
