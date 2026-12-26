// The board layer: only this file touches a pin. So far it sends no step.
#include <Arduino.h>

#include "pins.h"

void setup() {
  // No step comes first. Nothing moves after power-up.
  for (int joint = 0; joint < 3; joint++) {
    pinMode(pins::kStep[joint], OUTPUT);
    digitalWrite(pins::kStep[joint], LOW);
    pinMode(pins::kDirection[joint], OUTPUT);
    digitalWrite(pins::kDirection[joint], LOW);
    pinMode(pins::kAngleSelect[joint], OUTPUT);
    digitalWrite(pins::kAngleSelect[joint], HIGH);
  }
  pinMode(pins::kStopContact, INPUT_PULLUP);
}

void loop() {}
