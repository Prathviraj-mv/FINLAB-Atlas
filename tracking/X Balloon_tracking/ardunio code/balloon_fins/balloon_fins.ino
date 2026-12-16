#include <Wire.h>
#include <Servo.h>
#include <math.h>

// Arduino Uno/Nano: MPU6050 SDA = A4, SCL = A5, AD0 = GND (address 0x68).
// Four servo signal wires connect to the pins below. Use a separate servo supply
// rated for all four servos, and connect its ground to the Arduino ground.
const byte SERVO_PINS[4] = {3, 5, 6, 9};
const byte MPU_ADDRESS = 0x68;
// Adjust these individually until all fins physically point toward the nose.
const int NEUTRAL_ANGLES[4] = {90, 90, 90, 90};
const unsigned long COMMAND_TIMEOUT_MS = 2000;
const unsigned long TELEMETRY_INTERVAL_MS = 100;

Servo fins[4];
char command[64];
byte commandLength = 0;
bool overflowed = false;
unsigned long lastCommandMs = 0;
unsigned long lastTelemetryMs = 0;
float filteredAccel[3] = {0, 0, 0};
bool filterReady = false;

void neutralize() {
  for (byte i = 0; i < 4; ++i) fins[i].write(constrain(NEUTRAL_ANGLES[i], 0, 180));
}

bool readImu(int16_t values[7]) {
  Wire.beginTransmission(MPU_ADDRESS);
  Wire.write(0x3B);  // Accelerometer, temperature, and gyroscope registers.
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(MPU_ADDRESS, (byte)14, (byte)true) != 14) return false;
  for (byte i = 0; i < 7; ++i) {
    uint16_t highByte = Wire.read();
    uint16_t lowByte = Wire.read();
    values[i] = (int16_t)((highByte << 8) | lowByte);
  }
  return true;
}

void processCommand() {
  command[commandLength] = '\0';
  int a, b, c, d;
  char extra;
  // Send C,90,90,90,90 followed by a newline at 115200 baud.
  if (sscanf(command, "C,%d,%d,%d,%d %c", &a, &b, &c, &d, &extra) == 4 &&
      a >= 0 && a <= 180 && b >= 0 && b <= 180 &&
      c >= 0 && c <= 180 && d >= 0 && d <= 180) {
    const int angles[4] = {a, b, c, d};
    for (byte i = 0; i < 4; ++i) fins[i].write(angles[i]);
    lastCommandMs = millis();
    Serial.println(F("OK"));
  } else {
    Serial.println(F("ERR: use C,angle1,angle2,angle3,angle4 (0-180)"));
  }
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  for (byte i = 0; i < 4; ++i) {
    fins[i].attach(SERVO_PINS[i]);
    fins[i].write(constrain(NEUTRAL_ANGLES[i], 0, 180));
  }
  Wire.beginTransmission(MPU_ADDRESS);
  Wire.write(0x6B);  // PWR_MGMT_1: wake the MPU6050.
  Wire.write(0);
  if (Wire.endTransmission() != 0) Serial.println(F("ERR: MPU6050 not responding"));
  lastCommandMs = millis();
  Serial.println(F("Ready. Send C,90,90,90,90; repeat within 2 seconds."));
  Serial.println(F("IMU,ax_g,ay_g,az_g,gx_deg_s,gy_deg_s,gz_deg_s,roll_deg,pitch_deg"));
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      if (overflowed) Serial.println(F("ERR: command too long"));
      else if (commandLength) processCommand();
      commandLength = 0;
      overflowed = false;
    } else if (c != '\r' && !overflowed) {
      if (commandLength < sizeof(command) - 1) command[commandLength++] = c;
      else overflowed = true;
    }
  }

  unsigned long now = millis();
  if (now - lastCommandMs > COMMAND_TIMEOUT_MS) neutralize();
  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    int16_t raw[7];
    if (readImu(raw)) {
      // Low-pass accelerometer readings for a steadier gravity-based tilt display.
      // Tilt is unreliable during acceleration; yaw cannot be determined here.
      for (byte i = 0; i < 3; ++i) {
        float sample = raw[i] / 16384.0f;
        filteredAccel[i] = filterReady ? 0.2f * sample + 0.8f * filteredAccel[i] : sample;
      }
      filterReady = true;
      float roll = atan2(filteredAccel[1], filteredAccel[2]) * 180.0f / PI;
      float pitch = atan2(-filteredAccel[0], sqrt(filteredAccel[1] * filteredAccel[1] +
                                                  filteredAccel[2] * filteredAccel[2])) * 180.0f / PI;
      Serial.print(F("IMU"));
      for (byte i = 0; i < 3; ++i) { Serial.print(','); Serial.print(filteredAccel[i], 3); }
      for (byte i = 4; i < 7; ++i) { Serial.print(','); Serial.print(raw[i] / 131.0f, 2); }
      Serial.print(','); Serial.print(roll, 1);
      Serial.print(','); Serial.print(pitch, 1);
      Serial.println();
    } else {
      Serial.println(F("ERR: MPU6050 read failed"));
    }
  }
}
