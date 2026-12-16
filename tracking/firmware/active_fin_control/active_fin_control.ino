
#include <Wire.h>
#include <Servo.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <ctype.h>
#include <string.h>

const uint8_t MPU = 0x68; // AD0 grounded; use 0x69 if AD0 is high
// Bench channels 1 through 4, in order. Identify the physical fin in the dashboard.
const uint8_t pins[4] = {3, 9, 5, 6};
const int neutral[4] = {99, 90, 82, 90};
const int minimum[4] = {60, 60, 60, 60};
const int maximum[4] = {120, 120, 120, 120};
const uint8_t servoCount = 4;
// Channel order is Left, Front, Right, Back. Pitch acts on the left/right
// pair and roll acts on the front/back pair, matching the dashboard preview.
const float pitchMix[4] = {1.0f, 0.0f, -1.0f, 0.0f};
const float rollMix[4] = {0.0f, 1.0f, 0.0f, -1.0f};
const float controlGain = 1.0f;

const float filterTau = 0.5f; // seconds; complementary filter time constant
Servo fins[4];
float bias[3] = {0, 0, 0};
float roll = 0, pitch = 0, rollReference = 0, pitchReference = 0;
unsigned long lastUpdate;
unsigned long lastPrint = 0;
int benchAngle[servoCount] = {90, 90, 90, 90};
enum ControlMode : uint8_t { LIVE_MODE, BENCH_MODE };
ControlMode controlMode = LIVE_MODE;
bool visionActive = false;
float visionPitch = 0.0f;
float visionRoll = 0.0f;
unsigned long lastVisionAt = 0;
char commandBuffer[40];
uint8_t commandLength = 0;

struct Measurement { float ax, ay, az, gx, gy, gz; };
bool readMPU(Measurement &m);
float accelRoll(const Measurement &m);
float accelPitch(const Measurement &m);
void readCommands();
void processCommand(char *command);
void printTelemetry(const Measurement &m);

bool writeReg(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(MPU); Wire.write(reg); Wire.write(val);
  return Wire.endTransmission() == 0;
}
bool readMPU(Measurement &m) {
  Wire.beginTransmission(MPU); Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(MPU, (uint8_t)14) != 14) return false;
  int16_t v[7];
  for (uint8_t i = 0; i < 7; ++i) {
    uint16_t hi = Wire.read();
    v[i] = (int16_t)((hi << 8) | Wire.read());
  }
  m.ax = v[0] / 16384.0f; m.ay = v[1] / 16384.0f; m.az = v[2] / 16384.0f;
  m.gx = v[4] / 131.0f; m.gy = v[5] / 131.0f; m.gz = v[6] / 131.0f;
  return true;
}
void centerFins() {
  for (uint8_t i = 0; i < servoCount; ++i) {
    benchAngle[i] = neutral[i];
    fins[i].write(neutral[i]);
  }
}
float wrap180(float a);
float clampServoAngle(uint8_t index, float angle) {
  if (angle < minimum[index]) return minimum[index];
  if (angle > maximum[index]) return maximum[index];
  return angle;
}
void applyTiltControl() {
  float pitchError;
  float rollError;
  if (visionActive) {
    // Keep MPU control out of a vision session, even if updates are delayed.
    // Center on stale input until a fresh update or VISION OFF arrives.
    bool freshVision = (millis() - lastVisionAt) < 500UL;
    pitchError = freshVision ? visionPitch : 0.0f;
    rollError = freshVision ? visionRoll : 0.0f;
  } else {
    pitchError = pitch - pitchReference;
    rollError = wrap180(roll - rollReference);
  }
  for (uint8_t i = 0; i < servoCount; ++i) {
    float offset = controlGain * (pitchError * pitchMix[i] + rollError * rollMix[i]);
    int angle = (int)(neutral[i] + offset + (offset >= 0.0f ? 0.5f : -0.5f));
    angle = (int)clampServoAngle(i, angle);
    if (fins[i].read() != angle) fins[i].write(angle);
  }
}
float wrap180(float a) {
  while (a > 180.0f) a -= 360.0f;
  while (a < -180.0f) a += 360.0f;
  return a;
}
// Mounted frame: +X left, +Y down, +Z toward the front.
// Roll is the left/right lean; pitch is the toward/away lean.
float accelRoll(const Measurement &m) { return atan2(m.ax, -m.ay) * RAD_TO_DEG; }
float accelPitch(const Measurement &m) {
  return atan2(m.az, sqrt(m.ax * m.ax + m.ay * m.ay)) * RAD_TO_DEG;
}
void printTelemetry(const Measurement &m) {
  Serial.print(F("Acc[g] X:")); Serial.print(m.ax, 2);
  Serial.print(F(" Y:")); Serial.print(m.ay, 2);
  Serial.print(F(" Z:")); Serial.print(m.az, 2);
  Serial.print(F(" | Gyro[deg/s] X:")); Serial.print(m.gx - bias[0], 1);
  Serial.print(F(" Y:")); Serial.print(m.gy - bias[1], 1);
  Serial.print(F(" Z:")); Serial.print(m.gz - bias[2], 1);
  Serial.print(F(" | Tilt[deg] roll:")); Serial.print(wrap180(roll - rollReference), 1);
  Serial.print(F(" pitch:")); Serial.print(pitch - pitchReference, 1);
  Serial.print(F(" | Servo[deg] pin3:")); Serial.print(fins[0].read());
  Serial.print(F(" pin9:")); Serial.print(fins[1].read());
  Serial.print(F(" pin5:")); Serial.print(fins[2].read());
  Serial.print(F(" pin6:")); Serial.println(fins[3].read());
}
void processCommand(char *command) {
  // Echo host-generated angles for serial verification.
  if (strncmp(command, "ANGLES ", 7) == 0 || strncmp(command, "TILT ", 5) == 0) {
    Serial.println(command);
    return;
  }
  if (strncmp(command, "VISION ", 7) == 0) {
    if (strcmp(command, "VISION OFF") == 0) {
      visionActive = false;
      Serial.println(command);
      return;
    }
    char *pitchEnd;
    char *rollEnd;
    const char *pitchStart = command + 7;
    float p = strtod(pitchStart, &pitchEnd);
    const char *rollStart = pitchEnd;
    float r = strtod(rollStart, &rollEnd);
    bool hasRoll = rollEnd != rollStart;
    while (isspace((unsigned char)*rollEnd)) ++rollEnd;
    if (pitchEnd != pitchStart && isspace((unsigned char)*pitchEnd) &&
        hasRoll && *rollEnd == '\0' &&
        isfinite(p) && isfinite(r) && p >= -360.0f && p <= 360.0f &&
        r >= -360.0f && r <= 360.0f) {
      visionPitch = p;
      visionRoll = r;
      visionActive = true;
      lastVisionAt = millis();
      Serial.println(command);
      return;
    }
    Serial.println(F("ERR VISION"));
    return;
  }
  if (strcmp(command, "MODE BENCH") == 0) {
    controlMode = BENCH_MODE;
    visionActive = false;
    centerFins();
    Serial.println(F("MODE BENCH"));
    return;
  }
  if (strcmp(command, "MODE LIVE") == 0) {
    controlMode = LIVE_MODE;
    visionActive = false;
    centerFins();
    Serial.println(F("MODE LIVE"));
    return;
  }
  if (strcmp(command, "CENTER") == 0) {
    centerFins();
    visionActive = false;
    Serial.println(F("CENTERED"));
    return;
  }
  int channel = 0;
  int angle = 0;
  if (sscanf(command, "SET %d %d", &channel, &angle) == 2) {
    if (controlMode != BENCH_MODE) {
      Serial.println(F("ERR BENCH REQUIRED"));
      return;
    }
    if (channel < 1 || channel > servoCount) {
      Serial.println(F("ERR CHANNEL"));
      return;
    }
    uint8_t index = channel - 1;
    benchAngle[index] = constrain(angle, minimum[index], maximum[index]);
    fins[index].write(benchAngle[index]);
    Serial.print(F("SET CH")); Serial.print(channel);
    Serial.print(F(" ")); Serial.println(benchAngle[index]);
    return;
  }
  Serial.println(F("ERR COMMAND"));
}
void readCommands() {
  while (Serial.available()) {
    char incoming = (char)Serial.read();
    if (incoming == '\r') continue;
    if (incoming == '\n') {
      commandBuffer[commandLength] = '\0';
      if (commandLength > 0) processCommand(commandBuffer);
      commandLength = 0;
      continue;
    }
    if (commandLength < sizeof(commandBuffer) - 1) {
      commandBuffer[commandLength++] = incoming;
    } else {
      commandLength = 0;
      Serial.println(F("ERR COMMAND TOO LONG"));
    }
  }
}
void haltCentered(const __FlashStringHelper *message) {
  Serial.println(message);
  while (true) { centerFins(); delay(100); }
}
void setup() {
  Serial.begin(115200);
  for (uint8_t i = 0; i < 4; ++i) fins[i].attach(pins[i]);
  centerFins();
  Wire.begin();
  Wire.setWireTimeout(3000, true);
  delay(100);
  // CONFIG=3 enables the MPU6050 digital low-pass filter (about 44 Hz
  // accelerometer and 42 Hz gyro bandwidth). The software complementary
  // filter below then combines the filtered measurements.
  if (!writeReg(0x6B, 0) || !writeReg(0x1B, 0) || !writeReg(0x1C, 0) ||
      !writeReg(0x1A, 3))
    haltCentered(F("MPU not detected. Check wiring and restart."));
  Serial.println(F("Calibration: hold the vehicle still in its desired position."));
  delay(1000);
  float ax = 0, ay = 0, az = 0;
  const int samples = 400;
  for (int i = 0; i < samples; ++i) {
    Measurement m;
    if (!readMPU(m)) haltCentered(F("Calibration failed. Check wiring and restart."));
    ax += m.ax; ay += m.ay; az += m.az;
    bias[0] += m.gx; bias[1] += m.gy; bias[2] += m.gz;
    delay(5);
  }
  for (uint8_t i = 0; i < 3; ++i) bias[i] /= samples;
  Measurement avg;
  avg.ax = ax / samples; avg.ay = ay / samples; avg.az = az / samples;
  roll = rollReference = accelRoll(avg);
  pitch = pitchReference = accelPitch(avg);
  lastUpdate = micros();
  Serial.println(F("Ready. Verify fin directions before operation."));
}
void loop() {
  readCommands();
  unsigned long now = micros();
  unsigned long elapsed = now - lastUpdate;
  if (elapsed < 10000UL) return;
  lastUpdate = now;
  float dt = elapsed * 0.000001f;
  Measurement m;
  if (!readMPU(m)) {
    if (controlMode == LIVE_MODE) centerFins();
    if (millis() - lastPrint >= 500) {
      lastPrint = millis();
      Serial.println(F("MPU read failed; servos centered."));
    }
    return;
  }
  // After a delayed read, retain the last estimate and resume on the next
  // sample. A single acceleration spike should not reset the orientation.
  if (dt > 0.1f) {
    if (controlMode == LIVE_MODE) centerFins();
    return;
  }
  // Signs match gravity-vector angles with X left, Y down, Z toward front.
  float rollRate = -(m.gz - bias[2]);
  float pitchRate = m.gx - bias[0];
  roll = wrap180(roll + rollRate * dt);
  pitch += pitchRate * dt;
  float magnitude = sqrt(m.ax*m.ax + m.ay*m.ay + m.az*m.az);
  // Acceleration and vibration can make gravity-based tilt unreliable.
  if (magnitude > 0.8f && magnitude < 1.2f) {
    float weight = dt / (filterTau + dt);
    roll = wrap180(roll + weight * wrap180(accelRoll(m) - roll));
    pitch += weight * (accelPitch(m) - pitch);
  }
  // LIVE mode closes the loop on the calibrated pitch/roll errors. BENCH mode
  // leaves the outputs under manual SET control.
  if (controlMode == LIVE_MODE) applyTiltControl();
  // Print at 4 Hz to keep serial output from overwhelming the control loop.
  if (millis() - lastPrint >= 250) {
    lastPrint = millis();
    printTelemetry(m);
  }
}









