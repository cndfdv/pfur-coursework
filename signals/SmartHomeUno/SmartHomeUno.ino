// Умный дом, Arduino Uno R3 (ATmega328P). Подключения см. в README.md.
#include <Wire.h>
#include <hd44780.h>
#include <hd44780ioClass/hd44780_I2Cexp.h>

const byte BUTTON = 2, MIC_DO = 3, ECHO = 4, BUZZER = 5;
const byte SOUND_LED = 11, TRIG = 8, RGB_R = 9, RGB_G = 10, RGB_B = 6;
const byte LIGHT = A0, RGB_BRIGHTNESS = A1;
const unsigned long CLAP_GAP_MS = 300, MIC_QUIET_MS = 180;
const unsigned long MIC_BURST_GAP_MS = 55, MIC_BURST_MAX_MS = 150;
const unsigned long LCD_REFRESH_MS = 250;

// Настройки конкретных модулей.
const bool LIGHT_USE_INTERNAL_PULLUP = true;  // Фоторезистор между A0 и GND.
const bool DARK_READS_LOW = false;
const int DARK_ON = 350, DARK_OFF = 450;  // После учёта направления шкалы.
const bool MIC_ACTIVE_LOW = true;
const bool RGB_COMMON_ANODE = false;
const bool ACTIVE_BUZZER = false;  // true: активный модуль с логическим входом HIGH.

hd44780_I2Cexp lcd;
bool lcdReady;
volatile bool micBurstPending = false;
volatile unsigned long micBurstAt, micLastEdgeAt;
bool buzzerOn = false;
unsigned long buzzerChangedAt;

void onMicEdge() {
  unsigned long now = millis();
  if (!micBurstPending || now - micLastEdgeAt >= MIC_BURST_GAP_MS) micBurstAt = now;
  micLastEdgeAt = now;
  micBurstPending = true;
}

void setBuzzer(bool on, unsigned long now) {
  if (on == buzzerOn) return;
  buzzerOn = on;
  if (ACTIVE_BUZZER) {
    digitalWrite(BUZZER, on);
  } else if (on) {
    tone(BUZZER, 880);
  } else {
    noTone(BUZZER);
  }
  buzzerChangedAt = now;
}

unsigned long measureEcho() {
  digitalWrite(TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  return pulseIn(ECHO, HIGH, 25000UL);  // 0 при отсутствии отражения.
}

void showStatus(unsigned long echoUs, bool dark, const char* color, bool ledOn) {
  char row[17];
  const char* lightState = dark ? "DARK" : "LIGHT";
  if (echoUs) {
    snprintf(row, sizeof(row), "Dist %3lucm %-5s", (echoUs + 29) / 58, lightState);
  } else {
    snprintf(row, sizeof(row), "Dist  --cm %-5s", lightState);
  }
  lcd.setCursor(0, 0);
  lcd.print(row);

  snprintf(row, sizeof(row), "%-5s LED%c BEEP%c", color,
           ledOn ? '+' : '-', buzzerOn ? '+' : '-');
  lcd.setCursor(0, 1);
  lcd.print(row);
}

void setup() {
  Serial.begin(9600);
  pinMode(LIGHT, LIGHT_USE_INTERNAL_PULLUP ? INPUT_PULLUP : INPUT);
  pinMode(BUTTON, INPUT_PULLUP);
  pinMode(MIC_DO, INPUT_PULLUP);
  pinMode(ECHO, INPUT);
  pinMode(TRIG, OUTPUT);
  pinMode(BUZZER, OUTPUT);
  pinMode(SOUND_LED, OUTPUT);
  const byte rgbPins[] = {RGB_R, RGB_G, RGB_B};
  for (byte pin : rgbPins) {
    digitalWrite(pin, RGB_COMMON_ANODE ? HIGH : LOW);
    pinMode(pin, OUTPUT);
  }
  lcdReady = (lcd.begin(16, 2) == 0);
  if (lcdReady) {
    lcd.backlight();
    Serial.println(F("LCD ready"));
  } else {
    Serial.println(F("LCD not found: check SDA, SCL, power"));
  }
  attachInterrupt(digitalPinToInterrupt(MIC_DO), onMicEdge,
                  MIC_ACTIVE_LOW ? FALLING : RISING);
  buzzerChangedAt = millis();
}

void loop() {
  static bool dark = false, sound = false, ledLatched = false;
  static unsigned long clapAt, lastReport, lastLcdRefresh;
  static int previous = -1;
  static int previousRgbPercent = -1;
  int light = analogRead(LIGHT);
  int brightness = DARK_READS_LOW ? light : 1023 - light;
  if (brightness < DARK_ON) dark = true;
  if (brightness > DARK_OFF) dark = false;

  unsigned long echoUs = measureEcho();
  bool nearObject = echoUs > 0 && echoUs < 1166UL;  // Примерно 20 см.
  bool key = digitalRead(BUTTON) == LOW;
  noInterrupts();
  unsigned long now = millis();
  bool burstEnded = micBurstPending && now - micLastEdgeAt >= MIC_BURST_GAP_MS;
  bool clap = burstEnded && micLastEdgeAt - micBurstAt <= MIC_BURST_MAX_MS;
  if (burstEnded) micBurstPending = false;
  interrupts();
  setBuzzer(dark || key, now);
  if (sound && now - clapAt >= CLAP_GAP_MS) sound = false;
  // Принимаем короткий хлопок после паузы на переключение пищалки.
  if (clap && !sound && !key && now - buzzerChangedAt >= MIC_QUIET_MS) {
    sound = true;
    clapAt = now;
    ledLatched = !ledLatched;
  }
  bool ledOn = key || ledLatched;
  digitalWrite(SOUND_LED, ledOn);
  bool rgbRed = nearObject || key;
  byte rgbPwm = key ? 255 : analogRead(RGB_BRIGHTNESS) / 4;
  const byte rgbOff = RGB_COMMON_ANODE ? HIGH : LOW;
  byte rgbLevel = RGB_COMMON_ANODE ? 255 - rgbPwm : rgbPwm;
  if (rgbRed) {
    digitalWrite(RGB_G, rgbOff);
    analogWrite(RGB_R, rgbLevel);
  } else {
    digitalWrite(RGB_R, rgbOff);
    analogWrite(RGB_G, rgbLevel);
  }
  int state = dark + 2 * sound + 4 * nearObject + 8 * key + 16 * buzzerOn + 32 * ledOn;
  int rgbPercent = (rgbPwm * 100U + 127U) / 255U;
  bool stateChanged = state != previous;
  if (lcdReady && (stateChanged || now - lastLcdRefresh >= LCD_REFRESH_MS)) {
    const char* color = rgbRed ? "RED" : "GREEN";
    if (!rgbPwm) color = "OFF";
    showStatus(echoUs, dark, color, ledOn);
    lastLcdRefresh = now;
  }
  if (stateChanged || rgbPercent != previousRgbPercent || now - lastReport >= 1000) {
    char inputs[17], outputs[17];
    snprintf(inputs, sizeof(inputs), "D%d S%d N%d K%d", dark, sound, nearObject, key);
    snprintf(outputs, sizeof(outputs), "%c%3d%% B%d LED%d",
             rgbRed ? 'R' : 'G', rgbPercent, buzzerOn, ledOn);
    Serial.print(inputs); Serial.print(F(" RGB")); Serial.print(outputs);
    Serial.print(F("  A0=")); Serial.print(light);
    Serial.print(F("  DO=")); Serial.print(digitalRead(MIC_DO));
    Serial.print(F("  cm="));
    if (echoUs) Serial.println(echoUs / 58.3, 1);
    else Serial.println('-');
    lastReport = now;
    previous = state;
    previousRgbPercent = rgbPercent;
  }
  delay(60);  // Пауза между запусками HC-SR04.
}
