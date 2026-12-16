#include <Servo.h>

// Connect the four servo signal wires to these Arduino pins.
const byte SERVO_PINS[4] = {3, 5, 6, 9};
Servo servos[4];

void setup() {
  Serial.begin(115200);
  for (byte i = 0; i < 4; ++i) {
    // Set the initial pulse before attaching to avoid a default-position jump.
    servos[i].write(90);
    servos[i].attach(SERVO_PINS[i]);
  }
  Serial.println(F("All four servos set to 90 degrees."));
}

void loop() {
  // Servo library continues generating the holding pulses in the background.
}
