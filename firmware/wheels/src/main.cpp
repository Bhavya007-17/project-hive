// The board layer: only this file touches a pin. So far it only keeps every motor off.
#include <Arduino.h>

#include "pins.h"

void setup() {
  // Off comes first. Nothing moves after power-up.
  pinMode(pins::kEnable, OUTPUT);
  digitalWrite(pins::kEnable, LOW);
  for (int wheel = 0; wheel < 4; wheel++) {
    pinMode(pins::kMotorPwm[wheel], OUTPUT);
    digitalWrite(pins::kMotorPwm[wheel], LOW);
    pinMode(pins::kMotorDir[wheel], OUTPUT);
    digitalWrite(pins::kMotorDir[wheel], LOW);
  }
}

void loop() {}
