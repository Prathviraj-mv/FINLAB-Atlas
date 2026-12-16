(() => {
"use strict";

const overlay = document.getElementById("balloon-overlay");
const offset = document.getElementById("balloon-offset");
const readout = document.getElementById("balloon-readout");
const yawReadout = document.getElementById("balloon-yaw");
const pitchReadout = document.getElementById("balloon-pitch");
const output = document.getElementById("balloon-output");
const capture = document.createElement("canvas");
let active = null;
const targetWidth = 320;
const hfovDeg = 70;
const {findRegions, TargetTracker, PositionSmoother, targetHoldMs, visionIntervalMs} = globalThis.FinLabBalloonTracking;
let visionSent = false;
let pendingVision = null;
let sendingVision = false;
function formatDeg(value) { return (value >= 0 ? "+" : "") + value.toFixed(1) + "°"; }

async function flushVision() {
  if (sendingVision) return;
  sendingVision = true;
  try {
    while (pendingVision) {
      const command = pendingVision;
      pendingVision = null;
      try {
        const response = await fetch("/servo", {method:"POST", keepalive:true,
          headers:{"Content-Type":"application/json"}, body:JSON.stringify(command)});
        const result = await response.json();
        if (!response.ok || !result.ok) throw new Error(result.error || "Command rejected");
        output.textContent = command.action === "vision" ? "Balloon servo control active · MPU display only" : "Holding last servo positions · MPU display only";
      } catch (error) {
        output.textContent = "Pitch/roll output interrupted: " + error.message;
      }
    }
  } finally {
    sendingVision = false;
  }
}
function sendVision(pitch, roll) {
  visionSent = true;
  // One request in flight; replace unsent targets instead of replaying old ones.
  pendingVision = {action:"vision", pitch, roll, cameraOnly:true,
    channels:globalThis.FinLabTrackingChannels?.() ?? [1,2,3,4]};
  void flushVision();
}
function claim() {
  visionSent = true;
  pendingVision = {action:"tracking_start", channels:globalThis.FinLabTrackingChannels?.() ?? [1,2,3,4]};
  return flushVision();
}
function sendVisionHold() {
  if (!visionSent) return;
  pendingVision = {action:"vision_hold"};
  void flushVision();
}

function draw(canvas, center, drawGrid, held = false) {
  const ctx = canvas.getContext("2d");
  const {width,height} = canvas;
  const x = width / 2, y = height / 2;
  ctx.clearRect(0,0,width,height);
  ctx.lineWidth = 1.5;
  if (drawGrid) {
    ctx.strokeStyle = "#606060";
    ctx.beginPath();
    ctx.moveTo(0,y); ctx.lineTo(width,y);
    ctx.moveTo(x,0); ctx.lineTo(x,height);
    ctx.stroke();
  }
  if (!center) return;
  ctx.strokeStyle = held ? "#82909b" : "#85c8ff";
  ctx.lineWidth = 1;
  ctx.beginPath();
  if (drawGrid) {
    ctx.moveTo(x,y); ctx.lineTo(...center);
    ctx.stroke();
  }
  // Fixed-size crosshair: its size never expands with background blue pixels.
  const arm = drawGrid ? 6 : 4;
  ctx.beginPath();
  ctx.moveTo(center[0]-arm,center[1]); ctx.lineTo(center[0]+arm,center[1]);
  ctx.moveTo(center[0],center[1]-arm); ctx.lineTo(center[0],center[1]+arm);
  ctx.lineWidth = drawGrid ? 4 : 3;
  const color = ctx.strokeStyle;
  ctx.strokeStyle = "#101010";
  ctx.stroke();
  ctx.lineWidth = drawGrid ? 2 : 1;
  ctx.strokeStyle = color;
  ctx.stroke();
}

function stop() {
  if (active?.frame) cancelAnimationFrame(active.frame);
  if (active?.timer) clearInterval(active.timer);
  active = null;
  sendVisionHold();
  draw(overlay,null,false);
  draw(offset,null,true);
  if (!visionSent) yawReadout.textContent = pitchReadout.textContent = "—";
  readout.textContent = visionSent ? "Camera stopped · holding last angle command" : "Camera stopped";
}

function start(video) {
  stop();
  const session = {frame:0, timer:0, target:null, detected:false, mediaTime:null,
    frameAt:performance.now(), tracker:new TargetTracker(), visual:new PositionSmoother()};
  let lastCenter = null;
  function paintPosition(held) {
    const center = session.visual.update(lastCenter, performance.now());
    const point = center && [center[0] * offset.width / overlay.width,
      center[1] * offset.height / overlay.height];
    draw(overlay,center,false,held);
    draw(offset,point,true,held);
  }
  active = session;
  readout.textContent = "Waiting for camera frames";
  output.textContent = visionSent ? "Holding last angle command until a target is detected" : "Waiting for a target before sending pitch/roll";

  // Refresh independently of rendering and camera FPS. On loss, Python freezes
  // and keeps retransmitting the last output until a new detection arrives.
  session.timer = setInterval(() => {
    if (active !== session) return;
    const now = performance.now();
    if (session.target && session.detected && now - session.tracker.lastSeen <= targetHoldMs &&
        now - session.frameAt <= targetHoldMs) {
      sendVision(session.target.pitch, session.target.roll);
    } else {
      sendVisionHold();
    }
  }, visionIntervalMs);

  function processFrame() {
    if (active !== session) return;
    const now = performance.now();
    const presentedFrames = video.getVideoPlaybackQuality?.().totalVideoFrames;
    const mediaTime = presentedFrames > 0 ? presentedFrames : video.currentTime;
    if (video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && video.videoWidth && video.videoHeight &&
        mediaTime !== session.mediaTime) {
        session.mediaTime = mediaTime;
        session.frameAt = now;
        const scale = Math.min(1,targetWidth/video.videoWidth);
        const width = Math.round(video.videoWidth * scale), height = Math.round(video.videoHeight*scale);
        if (capture.width !== width || capture.height !== height) {
          capture.width = width; capture.height = height;
          session.tracker.reset();
          session.visual.reset();
          lastCenter = null;
        }
        const ctx = capture.getContext("2d");
        ctx.setTransform(-1,0,0,1,capture.width,0);
        ctx.drawImage(video,0,0,capture.width,capture.height);
        const regions = findRegions(ctx.getImageData(0,0,width,height).data,width,height);
        const target = session.tracker.update(regions,now);
        const detected = target?.detected;
        session.detected = Boolean(detected);
        if (detected) lastCenter = target.center;
        const statusText = visionSent ? "Target lost · holding last angle command" : "Searching for sky-blue target";
        if (overlay.width !== width || overlay.height !== height) {
          overlay.width = width; overlay.height = height;
        }
        const dx = target ? target.center[0] - capture.width / 2 : 0;
        const dy = target ? capture.height / 2 - target.center[1] : 0;
        const vfovDeg = 2 * Math.atan(Math.tan(hfovDeg * Math.PI / 360) * capture.height / capture.width) * 180 / Math.PI;
        const rollDeg = dx * hfovDeg / capture.width;
        const pitchDeg = dy * vfovDeg / capture.height;
        if (detected) {
          session.target = {pitch:pitchDeg, roll:rollDeg};
          yawReadout.textContent = formatDeg(rollDeg);
          pitchReadout.textContent = formatDeg(pitchDeg);
        }
        readout.textContent = detected
          ? "Tracking target · Roll " + formatDeg(rollDeg) + " (" + Math.round(dx) + " px) · Pitch " + formatDeg(pitchDeg) + " (" + Math.round(dy) + " px)"
          : statusText;
    } else if (now - session.frameAt > targetHoldMs) {
        session.tracker.reset();
        session.detected = false;
        readout.textContent = lastCenter
          ? "Waiting for camera frames · holding last seen position" : "Waiting for camera frames";
    }
    // Keep the crosshair moving at display refresh rate, including the frames
    // between camera samples. Detection and command freshness stay unchanged.
    paintPosition(!session.detected);
    session.frame = requestAnimationFrame(processFrame);
  }

  processFrame();
}

stop();
globalThis.FinLabBalloon = {start,stop,claim};
})();
