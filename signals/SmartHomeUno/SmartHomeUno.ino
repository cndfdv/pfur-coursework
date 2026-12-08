// Умный дом, Arduino Uno R3 (ATmega328P). Подключения см. в README.md.
#include <Wire.h>
#include <hd44780.h>
#include <hd44780ioClass/hd44780_I2Cexp.h>

const byte BUTTON = 2, MIC_DO = 3, ECHO = 4, BUZZER = 5, INDICATOR = 6;
const byte TRIG = 8, RGB_R = 9, RGB_G = 10, RGB_B = 11, LIGHT = A0;

// Настройки конкретных модулей.
const bool LIGHT_USE_INTERNAL_PULLUP = true;  // Фоторезистор между A0 и GND.
const bool DARK_READS_LOW = false;
const int DARK_ON = 350, DARK_OFF = 450;  // После учёта направления шкалы.
const bool MIC_ACTIVE_LOW = true;
const bool RGB_COMMON_ANODE = false;
const bool ACTIVE_BUZZER = false;  // true: активный зуммер с управлением HIGH.

hd44780_I2Cexp lcd;
bool lcdReady;
volatile bool micEdge = false;
bool buzzing = false;
unsigned long buzzStoppedAt;

void onMicEdge() {
  micEdge = true;
}

void setBuzzer(bool on) {
  if (on == buzzing) return;
  buzzing = on;
  if (ACTIVE_BUZZER) {
    digitalWrite(BUZZER, on);
  } else if (on) {
    tone(BUZZER, 880);
  } else {
    noTone(BUZZER);
  }
  if (!on) buzzStoppedAt = millis();
}

unsigned long measureEcho() {
  digitalWrite(TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  return pulseIn(ECHO, HIGH, 25000UL);  // 0 при отсутствии отражения.
}

void setup() {
  Serial.begin(9600);
  pinMode(LIGHT, LIGHT_USE_INTERNAL_PULLUP ? INPUT_PULLUP : INPUT);
  pinMode(BUTTON, INPUT_PULLUP);
  pinMode(MIC_DO, INPUT_PULLUP);
  pinMode(ECHO, INPUT);
  pinMode(TRIG, OUTPUT);
  pinMode(BUZZER, OUTPUT);
  pinMode(INDICATOR, OUTPUT);
  const byte rgbPins[] = {RGB_R, RGB_G, RGB_B};
  for (byte pin : rgbPins) {
    digitalWrite(pin, RGB_COMMON_ANODE ? HIGH : LOW);
    pinMode(pin, OUTPUT);
  }
  lcdReady = (lcd.begin(16, 2) == 0);
  if (lcdReady) lcd.backlight();
  else Serial.println(F("LCD not found: check SDA, SCL, power"));
  attachInterrupt(digitalPinToInterrupt(MIC_DO), onMicEdge,
                  MIC_ACTIVE_LOW ? FALLING : RISING);
  buzzStoppedAt = millis();
}

void loop() {
  static bool dark = false, sound = false;
  static unsigned long clapAt, lastReport;
  static int previous = -1;
  int light = analogRead(LIGHT);
  int brightness = DARK_READS_LOW ? light : 1023 - light;
  if (brightness < DARK_ON) dark = true;
  if (brightness > DARK_OFF) dark = false;

  unsigned long echoUs = measureEcho();
  bool nearObject = echoUs > 0 && echoUs < 1166UL;  // Примерно 20 см.
  bool key = digitalRead(BUTTON) == LOW;
  unsigned long now = millis();
  noInterrupts();
  bool clap = micEdge;
  micEdge = false;
  interrupts();
  // Короткий хлопок сохраняется; собственный писк и его эхо игнорируются.
  if (clap && !buzzing && now - buzzStoppedAt >= 180) {
    sound = true;
    clapAt = now;
  }
  if (now - clapAt >= 300) sound = false;
  bool lamp = dark || key, indicator = nearObject || key;
  bool rgbLevel = RGB_COMMON_ANODE ? !lamp : lamp;
  digitalWrite(RGB_R, rgbLevel);
  digitalWrite(RGB_G, rgbLevel);
  digitalWrite(RGB_B, rgbLevel);
  digitalWrite(INDICATOR, indicator);
  setBuzzer(sound || key);

  int state = dark + 2 * sound + 4 * nearObject + 8 * key;
  if (state != previous || now - lastReport >= 1000) {
    char inputs[17], outputs[17];
    snprintf(inputs, sizeof(inputs), "D%d S%d N%d K%d", dark, sound, nearObject, key);
    snprintf(outputs, sizeof(outputs), "RGB%d BZ%d LED%d", lamp, buzzing, indicator);
    if (lcdReady && state != previous) {
      lcd.setCursor(0, 0);
      lcd.print(inputs);
      lcd.setCursor(0, 1);
      lcd.print(outputs);
    }
    Serial.print(inputs); Serial.print(' '); Serial.print(outputs);
    Serial.print(F("  A0=")); Serial.print(light);
    Serial.print(F("  DO=")); Serial.print(digitalRead(MIC_DO));
    Serial.print(F("  cm="));
    if (echoUs) Serial.println(echoUs / 58.3, 1);
    else Serial.println('-');
    lastReport = now;
    previous = state;
  }
  delay(60);  // Пауза между запусками HC-SR04.
}
