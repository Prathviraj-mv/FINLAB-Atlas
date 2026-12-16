// Two positional servos mirror a fixed camera's image. The dashboard already
// mirrors the image horizontally. Change the signs to suit the horn mounting.
#include <Arduino.h>
#include <Servo.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

const byte PAN_PIN = 3, TILT_PIN = 9;
const int PAN_SIGN = 1, TILT_SIGN = 1;
const int NEUTRAL = 90, MIN_ANGLE = 60, MAX_ANGLE = 120;
const unsigned long TICK_MS = 20, FRAME_TIMEOUT_MS = 500;
const float DEGREES_PER_TICK = 2.0f;

Servo pan, tilt;
float panCommand = NEUTRAL, tiltCommand = NEUTRAL;
float panGoal = NEUTRAL, tiltGoal = NEUTRAL;
unsigned long lastSample, lastTick;
bool following = false;

// Silence and VISION OFF freeze the last output. Servo continues pulsing both pins.
void hold() {
  panGoal = panCommand;
  tiltGoal = tiltCommand;
  following = false;
}

int mirrorAngle(double offset, int direction, float previous) {
  double angle = constrain(NEUTRAL + direction * offset, MIN_ANGLE, MAX_ANGLE);
  // Hysteresis around the last whole-degree goal prevents rounding chatter.
  if (fabs(angle - previous) < 0.8) return lround(previous);
  return lround(angle);
}

void receiveCommand(char *line) {
  if (strcmp(line, "VISION OFF") == 0) {
    hold();
  } else if (strncmp(line, "VISION ", 7) == 0) {
    char *end;
    char *first = line + 7;
    double vertical = strtod(first, &end);
    if (end == first || *end != ' ') return;
    char *second = end + 1;
    double horizontal = strtod(second, &end);
    if (end == second || *end || !isfinite(vertical) || !isfinite(horizontal)) return;
    panGoal = mirrorAngle(horizontal, PAN_SIGN, panGoal);
    tiltGoal = mirrorAngle(vertical, TILT_SIGN, tiltGoal);
    lastSample = millis();
    following = true;
  } else {
    Serial.println(F("ERR COMMAND"));
    return;
  }
  Serial.println(line);
}

void setup() {
  Serial.begin(115200);
  pan.attach(PAN_PIN);
  tilt.attach(TILT_PIN);
  pan.write(NEUTRAL);
  tilt.write(NEUTRAL);
}

void loop() {
  static char line[48];
  static byte length = 0;
  static bool overflow = false;
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n') {
      line[length] = '\0';
      if (!overflow && length) receiveCommand(line);
      length = 0;
      overflow = false;
    } else if (ch != '\r') {
      if (length < sizeof(line) - 1) line[length++] = ch;
      else overflow = true;
    }
  }

  unsigned long now = millis();
  if (following && now - lastSample >= FRAME_TIMEOUT_MS) hold();
  if (!following || now - lastTick < TICK_MS) return;
  lastTick = now;
  float dx = panGoal - panCommand, dy = tiltGoal - tiltCommand;
  float distance = max(fabs(dx), fabs(dy));
  if (distance == 0) return;
  // Advance both axes by the same fraction so both commands finish together.
  float fraction = min(1.0f, DEGREES_PER_TICK / distance);
  panCommand += dx * fraction;
  tiltCommand += dy * fraction;
  pan.write(lround(panCommand));
  tilt.write(lround(tiltCommand));
}
