#include <Arduino.h>
#include <Arduino_LED_Matrix.h>
#include <Arduino_RouterBridge.h>

// Altere para 1 se desejar que o icone "X" de rejeito pisque
#define BLINK_REJECT 0

ArduinoLEDMatrix matrix;

const int POT_PIN = A0;
const int ADC_MAX_14BIT = 16383;

const unsigned long SYNC_PERIOD_MS = 1000;
const unsigned long BLINK_INTERVAL_MS = 500;
const unsigned long SENSITIVITY_OVERLAY_MS = 1200;

unsigned long lastSync = 0;
unsigned long lastBlink = 0;
unsigned long sensitivityOverlayUntil = 0;

float currentState = 0.0f;
int lastSensitivityPct = -1;
bool blinkState = true;

uint8_t FRAME_OFF[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

// 0.0 -> Aguardando (idle)
uint8_t FRAME_IDLE[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

// 1.0 -> Plastico ("PL")
uint8_t FRAME_PLASTIC[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,255,255,255,0,0,0,255,0,0,0,0,0,
  0,255,0,0,255,0,0,255,0,0,0,0,0,
  0,255,255,255,0,0,0,255,0,0,0,0,0,
  0,255,0,0,0,0,0,255,0,0,0,0,0,
  0,255,0,0,0,0,0,255,0,0,0,0,0,
  0,255,0,0,0,0,0,255,255,255,255,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

// 2.0 -> Papel ("PA")
uint8_t FRAME_PAPER[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,255,255,255,0,0,0,0,255,255,0,0,0,
  0,255,0,0,255,0,0,255,0,0,255,0,0,
  0,255,255,255,0,0,0,255,255,255,255,0,0,
  0,255,0,0,0,0,0,255,0,0,255,0,0,
  0,255,0,0,0,0,0,255,0,0,255,0,0,
  0,255,0,0,0,0,0,255,0,0,255,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

// 3.0 -> Vidro ("VD")
uint8_t FRAME_GLASS[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,255,0,0,0,255,0,255,255,255,0,0,0,
  0,255,0,0,0,255,0,255,0,0,255,0,0,
  0,255,0,0,0,255,0,255,0,0,255,0,0,
  0,0,255,0,255,0,0,255,0,0,255,0,0,
  0,0,255,0,255,0,0,255,0,0,255,0,0,
  0,0,0,255,0,0,0,255,255,255,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

// 4.0 -> Metal ("MT")
uint8_t FRAME_METAL[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,255,0,0,0,255,0,255,255,255,255,255,0,
  0,255,255,0,255,255,0,0,0,255,0,0,0,
  0,255,0,255,0,255,0,0,0,255,0,0,0,
  0,255,0,0,0,255,0,0,0,255,0,0,0,
  0,255,0,0,0,255,0,0,0,255,0,0,0,
  0,255,0,0,0,255,0,0,0,255,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

// 5.0 -> Organico ("OR")
uint8_t FRAME_ORGANIC[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,255,255,0,0,0,255,255,255,0,0,0,
  0,255,0,0,255,0,0,255,0,0,255,0,0,
  0,255,0,0,255,0,0,255,255,255,0,0,0,
  0,255,0,0,255,0,0,255,0,255,0,0,0,
  0,255,0,0,255,0,0,255,0,0,255,0,0,
  0,0,255,255,0,0,0,255,0,0,255,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

// 6.0 -> Rejeito ("X")
uint8_t FRAME_REJECT[104] = {
  0,0,255,255,0,0,0,0,0,255,255,0,0,
  0,0,0,255,255,0,0,0,255,255,0,0,0,
  0,0,0,0,255,255,0,255,255,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,255,255,0,255,255,0,0,0,0,
  0,0,0,255,255,0,0,0,255,255,0,0,0,
  0,0,255,255,0,0,0,0,0,255,255,0,0,
};

// 9.0 -> Processando (thinking)
uint8_t FRAME_THINKING[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,255,255,255,0,255,255,255,0,255,255,255,0,
  0,255,255,255,0,255,255,255,0,255,255,255,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

// -1.0 -> Erro ("?")
uint8_t FRAME_ERROR[104] = {
  0,0,0,0,255,255,255,255,255,0,0,0,0,
  0,0,0,255,255,0,0,0,255,255,0,0,0,
  0,0,0,0,0,0,0,0,255,255,0,0,0,
  0,0,0,0,0,0,255,255,255,0,0,0,0,
  0,0,0,0,0,0,255,255,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,255,255,0,0,0,0,0,
  0,0,0,0,0,0,255,255,0,0,0,0,0,
};

int readSensitivityPercent() {
  long sum = 0;
  for (int i = 0; i < 16; i++) {
    sum += analogRead(POT_PIN);
  }
  int adcValue = static_cast<int>(sum / 16);
  return constrain(map(adcValue, 0, ADC_MAX_14BIT, 1, 100), 1, 100);
}

void showSensitivityBar(int sensitivityPct) {
  uint8_t barFrame[104] = {0};
  int cols = constrain(map(sensitivityPct, 1, 100, 1, 13), 1, 13);
  for (int c = 0; c < cols; c++) {
    barFrame[3 * 13 + c] = 255;
    barFrame[4 * 13 + c] = 255;
  }
  matrix.draw(barFrame);
}

void showStateFrame(float stateCode) {
  if (stateCode == 9.0f) {
    matrix.draw(FRAME_THINKING);
  } else if (stateCode == 0.0f) {
    matrix.draw(FRAME_IDLE);
  } else if (stateCode == 1.0f) {
    matrix.draw(FRAME_PLASTIC);
  } else if (stateCode == 2.0f) {
    matrix.draw(FRAME_PAPER);
  } else if (stateCode == 3.0f) {
    matrix.draw(FRAME_GLASS);
  } else if (stateCode == 4.0f) {
    matrix.draw(FRAME_METAL);
  } else if (stateCode == 5.0f) {
    matrix.draw(FRAME_ORGANIC);
  } else if (stateCode == 6.0f) {
    matrix.draw(FRAME_REJECT);
  } else {
    matrix.draw(FRAME_ERROR);
  }
}

void setup() {
  analogReadResolution(14);
  matrix.begin();
  matrix.setGrayscaleBits(8);

  Bridge.begin();
  lastSensitivityPct = readSensitivityPercent();
  showStateFrame(currentState);
}

void loop() {
  unsigned long now = millis();

  int currentSens = readSensitivityPercent();
  if (abs(currentSens - lastSensitivityPct) >= 2) {
    lastSensitivityPct = currentSens;
    sensitivityOverlayUntil = now + SENSITIVITY_OVERLAY_MS;
    showSensitivityBar(currentSens);
    lastSync = 0;
  }

  bool showingOverlay = (sensitivityOverlayUntil > 0 && now < sensitivityOverlayUntil);
  if (sensitivityOverlayUntil > 0 && now >= sensitivityOverlayUntil) {
    sensitivityOverlayUntil = 0;
    showStateFrame(currentState);
  }

#if BLINK_REJECT
  if (!showingOverlay && currentState == 6.0f && (now - lastBlink >= BLINK_INTERVAL_MS)) {
    lastBlink = now;
    blinkState = !blinkState;
    matrix.draw(blinkState ? FRAME_REJECT : FRAME_OFF);
  }
#endif

  if (lastSync == 0 || (now - lastSync >= SYNC_PERIOD_MS)) {
    lastSync = now;

    float nextState = currentState;
    RpcCall rpc = Bridge.call("sync_state", static_cast<float>(currentSens), 0.0f);
    if (rpc.result(nextState) && nextState != currentState) {
      currentState = nextState;
      blinkState = true;
      lastBlink = now;
      if (!showingOverlay) {
        showStateFrame(currentState);
      }
    }
  }
}

