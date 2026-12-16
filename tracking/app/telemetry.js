(() => {
"use strict";
const {cross,dot,unit} = globalThis.FinLabScene;
const identity = [0,0,0,1];

function blendPose(from,to,fraction) {
  const sign = dot(from,to) < 0 ? -1 : 1;
  return unit(from.map((value,i) => (1-fraction)*value+fraction*sign*to[i]));
}

const number = "([-+]?(?:\\d+(?:\\.\\d*)?|\\.\\d+)(?:[eE][-+]?\\d+)?)";
const accelFields = new RegExp(
  "Acc\\[g\\]\\s+X:\\s*" + number +
  "\\s+Y:\\s*" + number +
  "\\s+Z:\\s*" + number +
  "(?=\\s|\\||$)"
);
const tiltFields = new RegExp("Tilt\\[deg\\]\\s+roll:\\s*"+number+"\\s+pitch:\\s*"+number+"(?=\\s|$)");

function modelAxesFromMpu([x,y,z]) {
  // Confirmed from the MPU6050 board silkscreen while its face looks at us:
  // +X = vehicle-left, +Y = down, +Z = forward toward the viewer.
  // Model local frame: +X nose/up, +Y vehicle-left, +Z forward.
  return [-y,x,z];
}

function poseFromAcceleration(acceleration, uprightAcceleration) {
  const current = unit(modelAxesFromMpu(acceleration));
  const upright = unit(modelAxesFromMpu(uprightAcceleration));
  const alignment = dot(current,upright);
  if (alignment < -.999999) return [0,0,1,0];
  return unit([...cross(current,upright),1+alignment]);
}

function readTilt(line) {
  const fields = line.match(tiltFields);
  if (!fields) return null;
  const [,roll,pitch] = fields;
  return Number.isFinite(Number(roll)) && Number.isFinite(Number(pitch)) ? {roll,pitch} : null;
}

function readMpuLine(line) {
  const accel = line.match(accelFields);
  if (!accel) return null;
  const acceleration = accel.slice(1).map(Number);
  if (!acceleration.every(Number.isFinite)) return null;
  return {acceleration,tilt:readTilt(line)};
}

globalThis.FinLabTelemetry = {
  blendPose,
  identity,
  modelAxesFromMpu,
  poseFromAcceleration,
  readMpuLine,
};
})();
