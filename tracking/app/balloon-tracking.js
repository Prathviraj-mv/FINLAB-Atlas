/* Color regions and a time-based filter shared by the camera view and tests. */
(() => {
"use strict";
const targetHoldMs = 220;
const visionIntervalMs = 50;

function findRegions(pixels, width, height) {
  const mask = new Uint8Array(width * height);
  const queue = new Int32Array(mask.length);
  for (let p = 0; p < mask.length; p++) {
    const i = p * 4, r = pixels[i], g = pixels[i+1], b = pixels[i+2];
    mask[p] = b >= 105 && g >= 65 && r <= 175 && b >= r * 1.35 &&
      g >= r * 1.12 && b >= g * 1.04 ? 1 : 0;
  }
  const regions = [];
  for (let seed = 0; seed < mask.length; seed++) {
    if (!mask[seed]) continue;
    let head = 0, tail = 1, sx = 0, sy = 0;
    queue[0] = seed;
    mask[seed] = 0;
    while (head < tail) {
      const p = queue[head++], x = p % width, y = Math.floor(p / width);
      sx += x; sy += y;
      const visit = n => {
        if (mask[n]) { mask[n] = 0; queue[tail++] = n; }
      };
      if (x > 0) visit(p - 1);
      if (x + 1 < width) visit(p + 1);
      if (y > 0) visit(p - width);
      if (y + 1 < height) visit(p + width);
    }
    if (tail >= 20) regions.push({center:[sx / tail, sy / tail], count:tail,
      radius:Math.sqrt(tail / Math.PI)});
  }
  return regions;
}

class TargetTracker {
  constructor() { this.reset(); }
  reset() {
    this.raw = null; this.center = null; this.lastSeen = null; this.lastTime = null;
    this.velocity = [0, 0];
  }
  update(regions, now) {
    if (this.lastSeen !== null && now - this.lastSeen > targetHoldMs) this.reset();
    let target = null;
    if (this.raw) {
      const gate = Math.max(24, this.raw.radius * 1.6);
      let nearest = Infinity;
      for (const region of regions) {
        const distance = Math.hypot(...region.center.map((v,i) => v - this.raw.center[i]));
        const ratio = region.count / this.raw.count;
        if (distance < gate && distance < nearest && ratio >= .25 && ratio <= 4) {
          target = region; nearest = distance;
        }
      }
    } else {
      for (const region of regions) if (!target || region.count > target.count) target = region;
    }
    if (!target) return this.center ? {center:[...this.center], detected:false} : null;
    const dt = this.lastTime === null ? 0 : Math.min(100, Math.max(1, now - this.lastTime));
    if (!this.center) this.center = [...target.center];
    else {
      const elapsed = Math.max(1, now - this.lastTime);
      const velocityAlpha = 1 - Math.exp(-elapsed / 80);
      this.velocity = this.velocity.map((v,i) => v + velocityAlpha *
        ((target.center[i] - this.raw.center[i]) * 1000 / elapsed - v));
      // Filter tiny camera jitter strongly, then respond faster to deliberate
      // motion. No hard deadband: slow movement never sticks and catches up.
      const speed = Math.hypot(...this.velocity);
      const tau = Math.max(35, 160 / (1 + speed / 40));
      const alpha = 1 - Math.exp(-dt / tau);
      this.center = this.center.map((v,i) => v + alpha * (target.center[i] - v));
    }
    this.raw = target;
    this.lastTime = now;
    this.lastSeen = now;
    return {center:[...this.center], detected:true};
  }
}

class PositionSmoother {
  constructor() { this.reset(); }
  reset() { this.center = null; this.velocity = [0, 0]; this.time = null; }
  update(target, now) {
    if (!target) return null;
    if (!this.center) { this.center = [...target]; this.time = now; return [...this.center]; }
    const dt = Math.min(.1, Math.max(0, (now - this.time) / 1000));
    this.time = now;
    // Exact critically damped spring: animate between camera frames without
    // oscillation, and preserve velocity as the target moves.
    const omega = 2 / .07, decay = Math.exp(-omega * dt);
    this.center = this.center.map((value,i) => {
      const delta = value - target[i], motion = this.velocity[i] + omega * delta;
      this.velocity[i] = (this.velocity[i] - omega * motion * dt) * decay;
      return target[i] + (delta + motion * dt) * decay;
    });
    return [...this.center];
  }
}

const api = {findRegions, TargetTracker, PositionSmoother, targetHoldMs, visionIntervalMs};
if (typeof module !== "undefined" && module.exports) module.exports = api;
else globalThis.FinLabBalloonTracking = api;
})();
