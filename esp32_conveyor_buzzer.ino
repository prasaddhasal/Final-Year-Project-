/*
 * Fast Conveyor Defect Alarm Firmware (ESP32-WROOM-32, 38-Pin)
 * ============================================================
 * Pinout:
 *   - Buzzer I/O (Signal) -> G18 (GPIO 18)
 *   - Buzzer VCC (+)      -> V5
 *   - Buzzer GND (-)      -> GND
 *
 * Optimizations:
 *   - 115200 baud with immediate single-byte ('F') trigger
 *   - Drains buffered bytes cleanly without blocking
 *   - Crisp 250 ms buzz duration so back-to-back defect bottles never lag
 */

#define BUZZER_PIN       18    // GPIO 18 (Pin 9 on Right Rail)
#define BUZZ_DURATION_MS 250   // Fast 250 ms alarm pulse per defect

unsigned long buzzerOffTime = 0;
bool isBuzzerOn = false;

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(5);
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);

  // Quick 80 ms power-on self-test beep
  digitalWrite(BUZZER_PIN, HIGH);
  delay(80);
  digitalWrite(BUZZER_PIN, LOW);

  Serial.println("[ESP32] Fast Conveyor Alarm Ready.");
}

void loop() {
  // Process every pending serial byte immediately without blocking
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();

    if (cmd == 'F') {  // 'F' = FAIL / Error bottle detected
      digitalWrite(BUZZER_PIN, HIGH);
      isBuzzerOn = true;
      buzzerOffTime = millis() + BUZZ_DURATION_MS;
    } else if (cmd == 'P') {  // 'P' = Ping / Handshake check
      Serial.println("[ESP32] PONG_OK");
    }
  }

  // Non-blocking auto-off timer
  if (isBuzzerOn && (long)(millis() - buzzerOffTime) >= 0) {
    digitalWrite(BUZZER_PIN, LOW);
    isBuzzerOn = false;
  }
}
