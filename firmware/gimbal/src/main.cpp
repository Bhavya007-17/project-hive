// The board layer: only this file touches a pin. So far it sends no pulse to a servo.
#include <Arduino.h>

#include "pins.h"

void setup() {
  // No pulse comes first. Nothing moves after power-up.
  pinMode(pins::kServoRoll, OUTPUT);
  digitalWrite(pins::kServoRoll, LOW);
  pinMode(pins::kServoPitch, OUTPUT);
  digitalWrite(pins::kServoPitch, LOW);
}

void loop() {}
