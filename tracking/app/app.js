(() => {
"use strict";
const {createScene,dot} = globalThis.FinLabScene;
const {blendPose,identity,poseFromAcceleration,readMpuLine} = globalThis.FinLabTelemetry;
const $ = id => document.getElementById(id);
const pins = [3,9,5,6];
// Upright CAD, MPU side facing the operator (+Z). Fin indices follow scene.js.
const finNames = ["Left","Front","Right","Back"];
const pinName = channel => "D" + pins[channel];
const clamp = (value,min,max) => Math.max(min,Math.min(max,value));
const storageKey = "fin-lab:bench-v2";
let selectedFin = -1;
let selectedChannel = 0;
let benchEnabled = false;
let liveMpu = null;
let uprightAcceleration = null;
let filteredGravity = null;
let lastGravityAt = null;
let pose = identity;
let visualPose = null;
let poseTransition = null;
let animationFrame = 0;
let dirty = true;
let inBench = false;
let inTrack = false;
let observing = false;
let replacement = null;
let switchingOutput = false;
let jogging = false;
let generation = 0;
let pendingWrite = Promise.resolve();
const revisions = [0,0,0,0];
const commands = [90,90,90,90];

function loadSettings() {
  let saved;
  try { saved = JSON.parse(localStorage.getItem(storageKey)); } catch { saved = null; }
  const usedChannels = new Set();
  return finNames.map((_,index) => {
    const fin = saved?.[index] ?? {};
    const valid = Number.isInteger(fin.channel) && fin.channel >= 0 && fin.channel < 4 && !usedChannels.has(fin.channel);
    if (valid) usedChannels.add(fin.channel);
    return {channel:valid ? fin.channel : null,neutral:Number.isInteger(fin.neutral) && fin.neutral >= 60 && fin.neutral <= 120 ? fin.neutral : 90,reverse:fin.reverse === true};
  });
}
const fins = loadSettings();
globalThis.FinLabTrackingChannels = () => {
  const unused = [0,1,2,3].filter(channel => !fins.some(fin => fin.channel === channel));
  return fins.map((fin,index) => {
    if (fin.channel !== null) return fin.channel + 1;
    const slot = unused.includes(index) ? unused.indexOf(index) : 0;
    return unused.splice(slot,1)[0] + 1;
  });
};
const mappedFin = channel => fins.findIndex(fin => fin.channel === channel);
selectedFin = mappedFin(selectedChannel);
function saveSettings() {
  try { localStorage.setItem(storageKey,JSON.stringify(fins)); return true; }
  catch { $("bench-status").textContent = "Browser storage is unavailable. Changes last for this session only."; return false; }
}

function graphicsError(message) {
  $("scene-message").textContent = message;
  $("scene-message").hidden = false;
  $("zoom-in").disabled = true;
  $("view-edges").disabled = true;
  for (const view of ["front","side","reset"]) $("view-" + view).disabled = true;
  $("zoom-out").disabled = true;
}
let scene;
try { scene = createScene($("scene"),selectedFin,selectFin,graphicsError); }
catch (error) { graphicsError("3D renderer unavailable. " + error.message); }
$("zoom-in").onclick = () => scene?.zoom(.87);
$("view-edges").onclick = ({currentTarget:button}) => {
  const visible = button.getAttribute("aria-pressed") !== "true";
  button.setAttribute("aria-pressed",String(visible));
  scene?.setEdges(visible);
};
for (const view of ["front","side","reset"]) {
  $("view-" + view).onclick = () => scene?.setView(view);
}
$("zoom-out").onclick = () => scene?.zoom(1.15);

const channelButtons = [];
const finButtons = [];
for (let index = 0; index < 4; index++) {
  const channel = document.createElement("button");
  channel.type = "button";
  channel.innerHTML = "<strong>" + pinName(index) + "</strong><small></small>";
  channel.onclick = () => choosePin(index);
  $("channel-grid").append(channel);
  channelButtons.push(channel);
  const fin = document.createElement("button");
  fin.type = "button";
  fin.textContent = finNames[index];
  fin.style.gridArea = finNames[index].toLowerCase();
  fin.onclick = () => recordObservation(index);
  $("fin-grid").append(fin);
  finButtons.push(fin);
}

function choosePin(channel, message) {
  observing = false;
  replacement = null;
  selectedChannel = channel;
  selectedFin = mappedFin(channel);
  $("bench-status").textContent = message || (benchEnabled ? "Watch the physical fins as you wiggle " + pinName(channel) + "." : "Enable physical servos to test the selected pin.");
  renderBench();
  scheduleRender();
}
function recordObservation(index, confirmed = false) {
  if (!inBench || !benchEnabled || !observing || jogging) return;
  const previous = mappedFin(selectedChannel);
  const occupied = fins[index].channel;
  const changes = [];
  if (previous !== -1 && previous !== index) changes.push(pinName(selectedChannel) + " → " + finNames[previous]);
  if (occupied !== null && occupied !== selectedChannel) changes.push(pinName(occupied) + " → " + finNames[index]);
  if (changes.length && !confirmed) {
    replacement = index;
    $("replace-message").textContent = "Replace " + changes.join(" and ") + " with " + pinName(selectedChannel) + " → " + finNames[index] + "?";
    renderBench();
    return;
  }
  if (previous !== -1) fins[previous].channel = null;
  fins[index].channel = selectedChannel;
  const message = pinName(selectedChannel) + " → " + finNames[index] + ".";
  const next = pins.findIndex((_,ch) => mappedFin(ch) < 0);
  choosePin(next < 0 ? selectedChannel : next, "Saved " + message + (next < 0 ? " All four pins are mapped." : " Next up: " + pinName(next) + "."));
  saveSettings();
}
function selectFin(index) {
  if (jogging || switchingOutput || replacement !== null) return;
  if (observing) { recordObservation(index); return; }
  const channel = fins[index].channel;
  if (channel !== null) { choosePin(channel); return; }
  if (inBench && benchEnabled) {
    $("bench-status").textContent = finNames[index] + " is unidentified. Wiggle a pin first.";
    return;
  }
  // An explicit CAD pick can preview an unassigned fin without claiming a wire.
  if (mappedFin(selectedChannel) !== -1) selectedChannel = pins.findIndex((_,ch) => mappedFin(ch) === -1);
  selectedFin = index;
  renderBench();
  scheduleRender();
}
function renderBench() {
  const fin = fins[selectedFin];
  $("active-channel").textContent = pinName(selectedChannel) + " · CH " + (selectedChannel+1);
  $("angle-readout").textContent = commands[selectedChannel] + "°";
  $("servo-angle").value = commands[selectedChannel];
  $("active-fin").textContent = fin ? finNames[selectedFin] + (fin.channel === null ? " · CAD preview only" : " · saved fin") : benchEnabled ? "Unidentified pin. Watch the physical fin." : "Click a fin on the model to preview its angle.";
  $("map-count").textContent = fins.filter(item => item.channel !== null).length + "/4 saved";
  $("neutral").value = fin?.neutral ?? 90;
  $("reverse").checked = fin?.reverse ?? false;
  $("reverse").disabled = $("neutral").disabled = !fin || jogging || observing || switchingOutput;
  $("bench-enable").checked = benchEnabled;
  $("bench-enable").disabled = switchingOutput || location.protocol === "file:";
  $("servo-angle").disabled = switchingOutput || jogging || observing || (!benchEnabled && !fin);
  $("jog").disabled = !benchEnabled || switchingOutput || jogging;
  $("jog").textContent = (jogging ? "Wiggling " : observing ? "Wiggle again · " : "Wiggle ") + pinName(selectedChannel);
  $("observation").hidden = !observing;
  $("observe-title").textContent = "Which fin moved on " + pinName(selectedChannel) + "?";
  $("replace-pair").hidden = replacement === null;
  $("no-motion").hidden = replacement !== null;
  $("center").disabled = switchingOutput;
  $("forget-pin").hidden = mappedFin(selectedChannel) < 0;
  $("forget-pin").disabled = jogging || observing || switchingOutput;
  $("forget-pin").textContent = "Forget saved fin for " + pinName(selectedChannel);
  channelButtons.forEach((button,index) => {
    button.setAttribute("aria-pressed",String(selectedChannel === index));
    button.querySelector("small").textContent = finNames[mappedFin(index)] ?? "Unknown";
    button.disabled = jogging || switchingOutput;
  });
  finButtons.forEach(button => { button.disabled = replacement !== null; });
}

function setMode(mode) {
  const wasTrack = inTrack;
  inBench = mode === "bench";
  inTrack = mode === "track";
  observing = false;
  replacement = null;
  $("live-mode").setAttribute("aria-selected",String(mode === "live"));
  $("bench-mode").setAttribute("aria-selected",String(mode === "bench"));
  $("track-mode").setAttribute("aria-selected",String(mode === "track"));
  $("live-panel").hidden = mode === "bench";
  $("live-panel").setAttribute("aria-labelledby",mode === "track" ? "track-mode" : "live-mode");
  $("bench-panel").hidden = mode !== "bench";
  $("track-panel").hidden = mode !== "track";
  $("tracking-status-panel").hidden = mode !== "track";
  $("scene").closest(".viewer").hidden = mode === "track";
  if (mode !== "track") stopCamera();
  if (!inBench) {
    if (benchEnabled || switchingOutput || (wasTrack && mode === "live")) switchOutput(false);
    else {
      resetCommands();
      // A refreshed page may inherit a camera hold from the running bridge.
      // Only an explicit Live selection hands that output back to the MPU.
      if (mode === "live" && location.protocol !== "file:") {
        void fetch("/vision-status",{cache:"no-store"}).then(response => response.json()).then(status => {
          if (status.controlSource === "camera" && !inTrack && !inBench) return switchOutput(false);
        }).catch(() => {});
      }
    }
  }
  renderBench();
  scheduleRender();
  if (inTrack) void pendingWrite.then(() => {
    if (inTrack) return globalThis.FinLabBalloon?.claim?.();
  });
  if (inTrack && !cameraOpening && !cameraStream) void startCamera();
}
$("live-mode").onclick = () => setMode("live");
$("bench-mode").onclick = () => setMode("bench");
$("track-mode").onclick = () => setMode("track");

let cameraStream = null;
let cameraRequest = 0;
let cameraOpening = false;
let cameraTimeout;
function stopCamera() {
  cameraRequest++;
  cameraOpening = false;
  clearTimeout(cameraTimeout);
  globalThis.FinLabBalloon?.stop();
  cameraStream?.getTracks().forEach(track => track.stop());
  cameraStream = null;
  $("balloon-video").srcObject = null;
  $("camera-device").hidden = true;
  $("camera-toggle").textContent = "Start camera";
  $("camera-status").hidden = false;
  $("camera-status").textContent = "Start the camera to view the feed.";
}

function preferredCamera(devices) {
  const cameras = devices.filter(device => device.kind === "videoinput");
  const usb = cameras.find(device => /usb|uvc|external/i.test(device.label));
  if (usb) return usb;
  const builtIn = /integrated|internal|built.?in|facetime/i;
  if (cameras.some(device => builtIn.test(device.label))) {
    const external = cameras.find(device => device.label && !builtIn.test(device.label));
    if (external) return external;
  }
  // Some cameras have generic/hidden labels. Match the desktop tracker's
  // external-camera convention (second camera) when no USB label is available.
  return cameras[1] ?? cameras[0];
}

async function startCamera(deviceId) {
  stopCamera();
  const request = cameraRequest;
  cameraOpening = true;
  $("camera-toggle").textContent = "Cancel";
  $("camera-status").textContent = "Requesting camera access… Allow the camera if your browser asks.";
  cameraTimeout = setTimeout(() => {
    stopCamera();
    $("camera-status").textContent = "Camera startup timed out. Check camera access and retry.";
  }, 30000);
  let stream = null;
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Open the dashboard on localhost to use the camera.");
    const open = id => {
      const video = {width:{ideal:1280},height:{ideal:720}};
      if (id) video.deviceId = {exact:id};
      return navigator.mediaDevices.getUserMedia({video,audio:false});
    };
    let preferred = deviceId;
    if (!preferred) {
      const devices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
      if (request !== cameraRequest) return;
      preferred = preferredCamera(devices)?.deviceId;
    }
    stream = await open(preferred);
    // Permission may reveal labels that were hidden before the first open.
    // Select the USB camera before attaching a stream to the tracking preview.
    if (!deviceId && request === cameraRequest) {
      const devices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
      const usbId = preferredCamera(devices)?.deviceId;
      if (request === cameraRequest && usbId && usbId !== stream.getVideoTracks()[0].getSettings().deviceId) {
        stream.getTracks().forEach(track => track.stop());
        stream = await open(usbId);
      }
    }
    if (request !== cameraRequest) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    cameraStream = stream;
    const track = stream.getVideoTracks()[0];
    track.addEventListener("ended", () => {
      if (request !== cameraRequest) return;
      stopCamera();
      $("camera-status").textContent = "Camera disconnected.";
    }, {once:true});
    const preview = $("balloon-video");
    preview.srcObject = stream;
    $("camera-status").textContent = "Waiting for the first camera frame…";
    await preview.play();
    if (request !== cameraRequest) return;
    clearTimeout(cameraTimeout);
    cameraOpening = false;
    $("camera-toggle").textContent = "Stop camera";
    $("camera-status").hidden = true;
    if (globalThis.FinLabBalloon) globalThis.FinLabBalloon.start(preview);
    else $("balloon-readout").textContent = "Tracking script unavailable. Restart run_fin_lab.py and refresh this page.";
    const devices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
    if (request !== cameraRequest) return;
    const cameras = devices.filter(device => device.kind === "videoinput");
    const picker = $("camera-device");
    picker.replaceChildren(...cameras.map((device,index) =>
      new Option(device.label || "Camera " + (index+1),device.deviceId)));
    picker.value = track.getSettings().deviceId;
    picker.hidden = cameras.length < 2;
  } catch (error) {
    stream?.getTracks().forEach(track => track.stop());
    if (request !== cameraRequest) return;
    stopCamera();
    $("camera-status").textContent = error.name === "NotAllowedError" ? "Allow camera access in the browser, then retry." :
      error.name === "NotFoundError" ? "No camera found. Connect one and retry." :
      error.name === "NotReadableError" ? "The camera could not open. Close other camera apps and retry." : error.message;
  }
}
$("camera-toggle").onclick = () => {
  if (!cameraOpening && !cameraStream) void startCamera();
  else stopCamera();
};
$("camera-device").onchange = event => void startCamera(event.target.value);
window.addEventListener("pagehide",stopCamera);

function sendServo(command, valid = () => true) {
  const task = pendingWrite.then(async () => {
    if (!valid()) return null;
    const response = await fetch("/servo",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(command)});
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || "Command rejected");
    const expected = command.action === "mode" ? "MODE " + command.mode.toUpperCase()
      : command.action === "center" ? "CENTERED" : "SET CH" + command.channel + " " + command.angle;
    if (result.reply !== expected) throw new Error("Missing board reply. Restart the updated Python launcher.");
    return result.reply;
  });
  pendingWrite = task.catch(() => {});
  return task;
}
function resetCommands() {
  generation++;
  jogging = false;
  observing = false;
  replacement = null;
  commands.fill(90);
}
async function renderServoValue(channel,value) {
  const angle = clamp(Math.round(value),60,120);
  commands[channel] = angle;
  const version = ++revisions[channel];
  const epoch = generation;
  const current = () => generation === epoch && revisions[channel] === version && benchEnabled;
  renderBench();
  scheduleRender();
  if (!benchEnabled) return;
  try {
    const reply = await sendServo({action:"set",channel:channel+1,angle}, current);
    if (reply && current() && !jogging) $("bench-status").textContent = "Board accepted " + pinName(channel) + " at " + angle + "°.";
  } catch (error) {
    if (generation === epoch) await switchOutput(false, error.message);
  }
}
$("servo-angle").oninput = event => renderServoValue(selectedChannel,Number(event.target.value));
async function switchOutput(enable, reason = "") {
  resetCommands();
  selectedFin = mappedFin(selectedChannel);
  const epoch = generation;
  benchEnabled = false;
  switchingOutput = true;
  renderBench();
  scheduleRender();
  let modeSent = false;
  try {
    if (enable) {
      const info = await fetch("/bench-info",{cache:"no-store"});
      if (!info.ok || !(await info.json()).acknowledgements) throw new Error("Restart run_fin_lab.py in PyCharm, then enable physical servos again.");
      if (epoch !== generation) return;
    }
    modeSent = true;
    await sendServo({action:"mode",mode:enable ? "bench" : "live"});
    if (epoch !== generation) return;
    benchEnabled = enable;
    $("bench-status").textContent = reason || (enable ? "Board ready. Press Wiggle and watch the physical model." : "Physical output off. Board accepted 90° on all four pins.");
  } catch (error) {
    if (epoch !== generation) return;
    if (enable && modeSent) return await switchOutput(false, error.message);
    $("bench-status").textContent = "CAD preview. " + (reason ? reason + " " : "") + error.message;
  } finally {
    if (epoch === generation) { switchingOutput = false; renderBench(); }
  }
}
$("bench-enable").onchange = event => switchOutput(event.target.checked);
$("jog").onclick = async () => {
  if (!inBench || !benchEnabled || jogging || switchingOutput) return;
  const channel = selectedChannel;
  const center = commands[channel];
  const epoch = generation;
  observing = false;
  replacement = null;
  jogging = true;
  $("bench-status").textContent = "Watch the model. Testing " + pinName(channel) + " only.";
  for (const offset of [6,-6,0]) {
    if (generation !== epoch) return;
    await renderServoValue(channel,center+offset);
    if (offset && generation === epoch) await new Promise(resolve => setTimeout(resolve,500));
  }
  if (generation !== epoch) return;
  jogging = false;
  observing = true;
  $("bench-status").textContent = pinName(channel) + " returned to its starting command. Choose the fin you saw move.";
  renderBench();
};
$("center").onclick = async () => {
  resetCommands();
  const epoch = generation;
  renderBench();
  scheduleRender();
  if (benchEnabled) {
    try {
      await sendServo({action:"center"});
      if (generation === epoch) $("bench-status").textContent = "Board accepted 90° on all four channels.";
    } catch (error) {
      if (generation === epoch) await switchOutput(false, error.message);
    }
  }
};
$("confirm-pair").onclick = () => { if (replacement !== null) recordObservation(replacement,true); };
$("cancel-pair").onclick = () => { replacement = null; renderBench(); };
$("no-motion").onclick = () => choosePin(selectedChannel, "No movement recorded. Check servo power, a shared ground and the signal lead on " + pinName(selectedChannel) + ". Retry or select another pin. Your saved map is unchanged.");
$("forget-pin").onclick = () => {
  const index = mappedFin(selectedChannel);
  if (index < 0) return;
  fins[index].channel = null;
  choosePin(selectedChannel, pinName(selectedChannel) + " is now unknown. Wiggle it to identify it again.");
  saveSettings();
};
$("neutral").onchange = event => {
  const value = event.target.valueAsNumber;
  if (Number.isFinite(value)) fins[selectedFin].neutral = clamp(Math.round(value),60,120);
  saveSettings();
  renderBench();
  scheduleRender();
};
$("reverse").onchange = event => {
  fins[selectedFin].reverse = event.target.checked;
  saveSettings();
  scheduleRender();
};

function updateTelemetry(now) {
  $("roll").textContent = liveMpu?.tilt ? liveMpu.tilt.roll + "°" : "—";
  $("pitch").textContent = liveMpu?.tilt ? liveMpu.tilt.pitch + "°" : "—";
  if (filteredGravity && uprightAcceleration) {
    const next = poseFromAcceleration(filteredGravity,uprightAcceleration);
    if (visualPose && Math.abs(dot(pose,next)) < 1-1e-9) poseTransition = {from:visualPose,startedAt:now};
    pose = next;
  }
}
function visualFinAngles() {
  if (!inBench) {
    const tilt = liveMpu?.tilt;
    const pitch = clamp(Number(tilt?.pitch ?? 0),-30,30);
    const roll = clamp(Number(tilt?.roll ?? 0),-30,30);
    const angles = [pitch,roll,-pitch,-roll];
    $("sim-fin-angles").textContent = tilt
      ? "Simulated fins · " + finNames.map((name,i) => name + " " + angles[i] + "°").join(" · ")
      : "Simulated fins · Waiting for pitch and roll";
    return angles;
  }
  return fins.map((fin,i) => {
    const channel = fin.channel ?? (!benchEnabled && i === selectedFin ? selectedChannel : null);
    return channel === null ? 0 : (commands[channel] - fin.neutral) * (fin.reverse ? -1 : 1);
  });
}
function scheduleRender() {
  dirty = true;
  if (!animationFrame) animationFrame = requestAnimationFrame(render);
}
function render(now) {
  animationFrame = 0;
  if (dirty) updateTelemetry(now);
  if (poseTransition) {
    const fraction = clamp((now-poseTransition.startedAt)/70,0,1);
    visualPose = blendPose(poseTransition.from,pose,fraction);
    if (fraction === 1) poseTransition = null;
  } else visualPose = pose;
  scene?.update(selectedFin,visualFinAngles(),visualPose);
  dirty = false;
  if (poseTransition) animationFrame = requestAnimationFrame(render);
}

const staleAfter = 1500;
let echoBusy = false;
let retryEchoAt = 0;
async function echoTilt(tilt) {
  if (!tilt || inBench || inTrack || echoBusy || performance.now() < retryEchoAt) return;
  echoBusy = true;
  try {
    const response = await fetch("/servo", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({action:"tilt",pitch:Number(tilt.pitch),roll:Number(tilt.roll)})});
    const result = await response.json();
    if (!response.ok || !result.ok || !result.reply?.startsWith("TILT ")) throw new Error();
    const [,pitch,roll] = result.reply.split(" ");
    $("board-echo").textContent = "Last Arduino echo · Pitch " + Number(pitch) + "° · Roll " + Number(roll) + "°";
  } catch {
    $("board-echo").textContent = "Echo unavailable. Check the updated Uno sketch and restart the Python launcher.";
    retryEchoAt = performance.now() + 5000;
  } finally {
    echoBusy = false;
  }
}
function showLiveState(label,message,active) {
  $("connection").setAttribute("data-live",active ? "active" : "idle");
  $("connection-text").textContent = label;
  $("live-status").textContent = message;
}
function connectTelemetry() {
  if (location.protocol === "file:") {
    $("open-live").hidden = false;
    showLiveState("No IMU feed","Start the COM7 bridge, then open the live view.",false);
    return;
  }
  let lastReceived = null;
  const source = new EventSource("/imu");
  const showAge = () => {
    if (lastReceived === null) return;
    if (performance.now()-lastReceived > staleAfter) showLiveState("IMU feed stale","Holding the last valid reading.",false);
    else showLiveState("Live IMU","Direct COM7 stream.",true);
  };
  source.onopen = () => showLiveState("Waiting for IMU","Waiting for MPU6050 data.",false);
  source.addEventListener("waiting",event => {
    const data = JSON.parse(event.data);
    $("serial-label").textContent = data.port;
    showLiveState("Waiting for IMU","Waiting for MPU6050 data.",false);
  });
  source.addEventListener("mpu",event => {
    const data = JSON.parse(event.data);
    $("serial-label").textContent = data.port;
    $("serial-line").textContent = data.text;
    const sample = readMpuLine(data.text);
    if (!sample) {
      showLiveState("Waiting for MPU","Acceleration fields are incomplete.",false);
      return;
    }
    const received = performance.now() - data.ageMs;
    const magnitude = Math.hypot(...sample.acceleration);
    if (data.ageMs < staleAfter && (lastGravityAt === null || received > lastGravityAt) && magnitude >= .8 && magnitude <= 1.2) {
      const gravity = sample.acceleration.map(value => value / magnitude);
      const elapsed = received - lastGravityAt;
      // Resume gradually after a gap so a transient sample cannot snap the model.
      const weight = lastGravityAt === null ? 1 : -Math.expm1(-Math.min(elapsed,500)/450);
      filteredGravity = gravity.map((value,i) => value*weight + (filteredGravity?.[i] ?? value)*(1-weight));
      uprightAcceleration ??= filteredGravity;
      lastGravityAt = received;
    }
    liveMpu = sample;
    if (data.ageMs < staleAfter) void echoTilt(sample.tilt);
    lastReceived = performance.now()-data.ageMs;
    scheduleRender();
    showAge();
  });
  source.addEventListener("serial-fault",event => {
    const data = JSON.parse(event.data);
    showLiveState("Reconnecting COM7",data.text + " Retrying automatically.",false);
  });
  source.onerror = () => showLiveState("IMU disconnected","Waiting for the COM7 bridge.",false);
  setInterval(showAge,250);
}

renderBench();
scheduleRender();
connectTelemetry();
})();
