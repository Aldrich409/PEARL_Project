#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <ArduinoJson.h>
#include <FS.h>
#include <SPIFFS.h>
#include <Wire.h>

const char* ssid = "Honor 90";
const char* password = "keith409";
const char* serverUrl = "http://10.75.64.192:8000/api/telemetry"; 
const String deviceSN = "PEARL-ESP32S3-001";

// Interval in milliseconds (2 seconds for live telemetry streaming)
const unsigned long TELEMETRY_INTERVAL_MS = 2000;
const unsigned long WIFI_RETRY_INTERVAL_MS = 10000; // Non-blocking Wi-Fi reconnect check every 10s

// ESP32-S3 safe GPIO mapping
#define ONE_WIRE_BUS 4
#define PH_PIN 1     
#define TURB_PIN 2
#define TRIG_PIN 5
#define ECHO_PIN 18

// LCD1602 IIC (I2C) custom pins on ESP32-S3
#define LCD_SDA_PIN 9
#define LCD_SCL_PIN 10
#define LCD_COLS 16
#define LCD_ROWS 2

// =========================================================
// BUILT-IN LCD1602 I2C (PCF8574) DRIVER (AUTO-ADDRESS)
// =========================================================
uint8_t lcdAddr = 0x27; // Default I2C address (auto-detected on boot: 0x27 or 0x3F)
bool lcdConnected = false;
const uint8_t LCD_BACKLIGHT = 0x08;
const uint8_t LCD_ENABLE = 0x04;

void lcdWriteI2C(uint8_t data) {
  if (!lcdConnected) return;
  Wire.beginTransmission(lcdAddr);
  Wire.write(data | LCD_BACKLIGHT);
  Wire.endTransmission();
}

void lcdPulseEnable(uint8_t data) {
  lcdWriteI2C(data | LCD_ENABLE);
  delayMicroseconds(1);
  lcdWriteI2C(data & ~LCD_ENABLE);
  delayMicroseconds(50);
}

void lcdWrite4Bits(uint8_t value) {
  lcdWriteI2C(value);
  lcdPulseEnable(value);
}

void lcdSend(uint8_t value, uint8_t mode) {
  uint8_t highNib = value & 0xF0;
  uint8_t lowNib = (value << 4) & 0xF0;
  lcdWrite4Bits(highNib | mode);
  lcdWrite4Bits(lowNib | mode);
}

void lcdCommand(uint8_t cmd) {
  lcdSend(cmd, 0x00);
  if (cmd == 0x01 || cmd == 0x02) delay(2);
}

void lcdPrintLine(uint8_t row, const char* text) {
  if (!lcdConnected) return;
  lcdCommand(row == 0 ? 0x80 : 0xC0);
  bool ended = false;
  for (int i = 0; i < LCD_COLS; i++) {
    char c = ' ';
    if (!ended && text[i] != '\0') {
      c = text[i];
    } else {
      ended = true;
    }
    lcdSend((uint8_t)c, 0x01);
  }
}

void initLCD() {
  Wire.begin(LCD_SDA_PIN, LCD_SCL_PIN);
  Wire.setClock(100000); // Standard 100kHz I2C clock for reliable LCD communication

  // Auto-scan common PCF8574 I2C addresses (0x27, 0x3F, 0x20..0x26, 0x38..0x3E)
  const uint8_t candidateAddrs[] = {0x27, 0x3F, 0x26, 0x25, 0x24, 0x23, 0x22, 0x21, 0x20, 0x3E, 0x3D, 0x3C, 0x3B, 0x3A, 0x39, 0x38};
  lcdConnected = false;
  for (uint8_t addr : candidateAddrs) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      lcdAddr = addr;
      lcdConnected = true;
      break;
    }
  }

  if (!lcdConnected) {
    Serial.printf("⚠️ LCD1602 I2C not detected on SDA=GPIO %d, SCL=GPIO %d (Check VCC/GND/SDA/SCL wiring)\n",
                  LCD_SDA_PIN, LCD_SCL_PIN);
    return;
  }

  Serial.printf("🖥️ LCD1602 I2C detected at address 0x%02X (SDA=GPIO %d, SCL=GPIO %d)\n",
                lcdAddr, LCD_SDA_PIN, LCD_SCL_PIN);

  // HD44780 4-bit initialization sequence
  delay(50);
  lcdWriteI2C(0x00);
  delay(20);
  lcdWrite4Bits(0x30);
  delayMicroseconds(4500);
  lcdWrite4Bits(0x30);
  delayMicroseconds(4500);
  lcdWrite4Bits(0x30);
  delayMicroseconds(150);
  lcdWrite4Bits(0x20); // Set 4-bit interface

  lcdCommand(0x28); // 4-bit mode, 2 lines, 5x8 font
  lcdCommand(0x0C); // Display ON, cursor OFF, blink OFF
  lcdCommand(0x06); // Entry mode: increment cursor, no shift
  lcdCommand(0x01); // Clear screen

  lcdPrintLine(0, "PEARL ESP32-S3");
  lcdPrintLine(1, "Booting Node...");
}

void updateLCDSensors(float tempC, float phValue, float turbValue, float distanceCm, bool isOnline) {
  if (!lcdConnected) {
    // Allow hot-plug detection if LCD wires are connected after ESP32-S3 boots
    Wire.beginTransmission(0x27);
    if (Wire.endTransmission() == 0) {
      initLCD();
    } else {
      Wire.beginTransmission(0x3F);
      if (Wire.endTransmission() == 0) initLCD();
    }
    if (!lcdConnected) return;
  }
  char line0[20];
  char line1[20];
  // Line 0 (16 chars): e.g. "T:28.5C pH:7.40*" (* = Online, O = Offline)
  snprintf(line0, sizeof(line0), "T:%.1fC pH:%.2f%c", tempC, phValue, isOnline ? '*' : 'O');
  // Line 1 (16 chars): e.g. "Tb:0.0  L:15.0cm"
  snprintf(line1, sizeof(line1), "Tb:%.1f L:%.1fcm", turbValue, distanceCm);
  lcdPrintLine(0, line0);
  lcdPrintLine(1, line1);
}

OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature tempSensor(&oneWire);

unsigned long lastSendTime = 0;
unsigned long lastWiFiRetryTime = 0;
bool spiffsMounted = false;
bool wasConnected = false;
int consecutiveHttpFailures = 0;

// =========================================================
// OFFLINE STORE-AND-FORWARD ENGINE (SPIFFS FLASH + RAM)
// =========================================================
const char* OFFLINE_FILE_PATH = "/offline_queue.jsonl";
const int MAX_RAM_QUEUE = 300;
const int MAX_SPIFFS_QUEUE = 150;

struct OfflineRecord {
  float tempC;
  float phValue;
  float turbValue;
  float distanceCm;
  unsigned long capturedMillis;
};

OfflineRecord ramQueue[MAX_RAM_QUEUE];
int ramQueueHead = 0;
int ramQueueTail = 0;
int ramQueueCount = 0;
int spiffsPendingCount = 0;

int countSpiffsOfflineRecords() {
  if (!spiffsMounted || !SPIFFS.exists(OFFLINE_FILE_PATH)) return 0;
  File f = SPIFFS.open(OFFLINE_FILE_PATH, FILE_READ);
  if (!f) return 0;
  int count = 0;
  while (f.available()) {
    String line = f.readStringUntil('\n');
    line.trim();
    if (line.length() > 5) count++;
  }
  f.close();
  return count;
}

void saveReadingOffline(float tempC, float phValue, float turbValue, float distanceCm, const char* reason) {
  unsigned long nowMs = millis();

  // 1. Save to non-volatile SPIFFS Flash (survives power loss / reset)
  bool savedToFlash = false;
  if (spiffsMounted && spiffsPendingCount < MAX_SPIFFS_QUEUE) {
    File f = SPIFFS.open(OFFLINE_FILE_PATH, FILE_APPEND);
    if (f) {
      StaticJsonDocument<256> doc;
      doc["device_sn"] = deviceSN;
      doc["temperature"] = tempC;
      doc["ph"] = phValue;
      doc["turbidity"] = turbValue;
      doc["water_level_cm"] = distanceCm;
      doc["captured_ms"] = nowMs;
      String line;
      serializeJson(doc, line);
      f.println(line);
      f.close();
      spiffsPendingCount++;
      savedToFlash = true;
    }
  }

  // 2. Fallback / Mirror in fast RAM Ring Buffer if Flash wasn't available
  if (!savedToFlash) {
    ramQueue[ramQueueTail] = {tempC, phValue, turbValue, distanceCm, nowMs};
    ramQueueTail = (ramQueueTail + 1) % MAX_RAM_QUEUE;
    if (ramQueueCount < MAX_RAM_QUEUE) {
      ramQueueCount++;
    } else {
      ramQueueHead = (ramQueueHead + 1) % MAX_RAM_QUEUE; // Overwrite oldest if full
    }
  }

  int totalOffline = spiffsPendingCount + ramQueueCount;
  Serial.printf("💾 [OFFLINE SAVED #%d] (%s) | Temp: %.1f°C | pH: %.2f | Turb: %.1f | Lvl: %.1fcm\n",
                totalOffline, reason, tempC, phValue, turbValue, distanceCm);
}

bool postPayloadToServer(float tempC, float phValue, float turbValue, float distanceCm, int ageSeconds, bool isOfflineSync, int* outHttpCode) {
  WiFiClient client;
  HTTPClient http;
  http.setConnectTimeout(1200); // Fast 1.2s timeout so offline mode never freezes sensor loop
  http.setTimeout(1200);
  http.setReuse(false);
  http.begin(client, serverUrl);
  http.addHeader("Content-Type", "application/json");

  StaticJsonDocument<256> doc;
  doc["device_sn"] = deviceSN;
  doc["temperature"] = tempC;
  doc["ph"] = phValue;
  doc["turbidity"] = turbValue;
  doc["water_level_cm"] = distanceCm;
  if (isOfflineSync) {
    doc["age_seconds"] = ageSeconds;
    doc["offline_synced"] = true;
  }

  String requestBody;
  serializeJson(doc, requestBody);
  int code = http.POST(requestBody);
  http.end();
  if (outHttpCode) *outHttpCode = code;
  return (code == 200 || code == 201);
}

void syncOfflineDataToServer() {
  if (WiFi.status() != WL_CONNECTED) return;
  int totalPending = spiffsPendingCount + ramQueueCount;
  if (totalPending <= 0) return;

  Serial.printf("\n🔄 [AUTO-SYNC] Connection active! Uploading %d offline saved records to server...\n", totalPending);

  // Sync at most 2 records per 2s cycle to prevent lwIP TCP socket TIME_WAIT exhaustion
  int syncedNow = 0;
  while (ramQueueCount > 0 && syncedNow < 2) {
    OfflineRecord rec = ramQueue[ramQueueHead];
    unsigned long nowMs = millis();
    int ageSec = (nowMs >= rec.capturedMillis) ? (int)((nowMs - rec.capturedMillis) / 1000UL) : 60;
    if (ageSec < 10) ageSec = 10;
    int httpCode = 0;
    if (postPayloadToServer(rec.tempC, rec.phValue, rec.turbValue, rec.distanceCm, ageSec, true, &httpCode)) {
      ramQueueHead = (ramQueueHead + 1) % MAX_RAM_QUEUE;
      ramQueueCount--;
      syncedNow++;
      Serial.printf("  ✅ [RAM AUTO-SYNC] Saved offline record (age: %ds) -> HTTP %d | Remaining: %d\n",
                    ageSec, httpCode, spiffsPendingCount + ramQueueCount);
    } else {
      Serial.println("  ⚠️ [AUTO-SYNC PAUSED] Server temporarily unreachable during RAM sync. Will retry next cycle.");
      return;
    }
  }

  // 2. Sync SPIFFS Flash file records (if we haven't used our 2-socket budget yet)
  if (syncedNow < 2 && spiffsMounted && spiffsPendingCount > 0 && SPIFFS.exists(OFFLINE_FILE_PATH)) {
    File f = SPIFFS.open(OFFLINE_FILE_PATH, FILE_READ);
    if (!f) return;

    String remainingContent = "";
    int remainingLines = 0;
    bool connectionFailedMidSync = false;

    while (f.available()) {
      String line = f.readStringUntil('\n');
      line.trim();
      if (line.length() <= 5) continue;

      if (!connectionFailedMidSync && syncedNow < 2) {
        StaticJsonDocument<256> doc;
        DeserializationError err = deserializeJson(doc, line);
        if (!err) {
          float t = doc["temperature"] | 28.5f;
          float p = doc["ph"] | 7.40f;
          float tb = doc["turbidity"] | 0.0f;
          float wl = doc["water_level_cm"] | 15.0f;
          unsigned long capMs = doc["captured_ms"] | 0UL;
          unsigned long nowMs = millis();
          int ageSec = (capMs > 0 && nowMs >= capMs) ? (int)((nowMs - capMs) / 1000UL) : ((int)(nowMs / 1000UL) + 60);
          if (ageSec < 10) ageSec = 10;
          int httpCode = 0;

          if (postPayloadToServer(t, p, tb, wl, ageSec, true, &httpCode)) {
            syncedNow++;
            Serial.printf("  ✅ [FLASH AUTO-SYNC] Saved offline record (age: %ds) -> HTTP %d\n", ageSec, httpCode);
            continue; // Successfully synced, do not keep in file
          } else {
            connectionFailedMidSync = true;
          }
        }
      }

      // Keep unsynced line for next cycle
      remainingContent += line + "\n";
      remainingLines++;
    }
    f.close();

    if (remainingLines == 0) {
      SPIFFS.remove(OFFLINE_FILE_PATH);
      spiffsPendingCount = 0;
      Serial.println("🎉 [AUTO-SYNC COMPLETE] All offline records have been saved to the database!\n");
    } else {
      File fw = SPIFFS.open(OFFLINE_FILE_PATH, FILE_WRITE);
      if (fw) {
        fw.print(remainingContent);
        fw.close();
      }
      spiffsPendingCount = remainingLines;
      Serial.printf("⏳ [AUTO-SYNC PROGRESS] %d records synced this cycle, %d remaining in queue.\n\n", syncedNow, spiffsPendingCount);
    }
  }
}

void printWiFiStatus(wl_status_t status) {
  switch (status) {
    case WL_NO_SSID_AVAIL:
      Serial.printf(" -> Error: SSID '%s' not found! (Check if router/hotspot is on 2.4 GHz)\n", ssid);
      break;
    case WL_CONNECT_FAILED:
      Serial.println(" -> Error: Connection/Password failed!");
      break;
    case WL_DISCONNECTED:
      Serial.println(" -> Waiting for connection / Disconnected...");
      break;
    case WL_IDLE_STATUS:
      Serial.println(" -> Wi-Fi Idle...");
      break;
    default:
      Serial.printf(" -> Status code: %d\n", status);
      break;
  }
}

void connectToWiFiStartup() {
  Serial.println("\nInitializing Wi-Fi in Station Mode (2.4 GHz)...");
  WiFi.persistent(false);
  WiFi.disconnect(true);
  delay(100);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setTxPower(WIFI_POWER_15dBm);
  WiFi.setSleep(false);

  Serial.printf("Connecting to SSID: '%s'...\n", ssid);
  lcdPrintLine(0, "Connecting WiFi:");
  lcdPrintLine(1, ssid);
  WiFi.begin(ssid, password);

  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 10) {
    delay(800);
    attempts++;
    Serial.printf("[%02d/10] Connecting to WiFi...", attempts);
    printWiFiStatus(WiFi.status());
  }

  if (WiFi.status() == WL_CONNECTED) {
    wasConnected = true;
    Serial.println("\n=================================");
    Serial.println("✅ WiFi Connected Successfully!");
    Serial.print("📡 IP Address: ");
    Serial.println(WiFi.localIP());
    Serial.print("📶 Signal Strength (RSSI): ");
    Serial.print(WiFi.RSSI());
    Serial.println(" dBm");
    Serial.println("=================================\n");
    lcdPrintLine(0, "WiFi Connected!");
    lcdPrintLine(1, WiFi.localIP().toString().c_str());
    delay(1000);
  } else {
    wasConnected = false;
    Serial.println("\n⚠️ Wi-Fi not available right now -> Starting in OFFLINE LOGGING MODE!");
    Serial.println("💾 Arduino will continue reading sensors every 2s and saving data offline.");
    Serial.println("🔄 Will automatically reconnect and upload all saved data once internet returns!\n");
    lcdPrintLine(0, "WiFi Offline!");
    lcdPrintLine(1, "Saving to Flash");
    delay(1000);
  }
}

void setup() {
  delay(1000);
  Serial.begin(115200);
  Serial.println("\nPEARL ESP32-S3 Node Booting...");

  // Initialize LCD1602 I2C on SDA=GPIO 9, SCL=GPIO 10
  initLCD();

  // Initialize SPIFFS Flash Storage for Offline Logging
  if (SPIFFS.begin(true)) {
    spiffsMounted = true;
    spiffsPendingCount = countSpiffsOfflineRecords();
    if (spiffsPendingCount > MAX_SPIFFS_QUEUE) {
      Serial.printf("🧹 Clearing oversized legacy offline queue (%d records) for clean live streaming...\n", spiffsPendingCount);
      SPIFFS.remove(OFFLINE_FILE_PATH);
      spiffsPendingCount = 0;
    }
    Serial.printf("💾 Offline Flash Storage Ready! Pending offline records from previous session: %d\n", spiffsPendingCount);
  } else {
    spiffsMounted = false;
    Serial.println("⚠️ SPIFFS Mount Failed — Using RAM Ring Buffer (300 records) for offline storage.");
  }

  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  tempSensor.begin();
  tempSensor.setResolution(9); // Fast 94ms conversion instead of 750ms blocking

  connectToWiFiStartup();
}

void loop() {
  unsigned long now = millis();

  // 1. NON-BLOCKING BACKGROUND WI-FI RECONNECTION (Never freezes sensor readings!)
  if (WiFi.status() != WL_CONNECTED) {
    if (wasConnected) {
      Serial.println("⚠️ Wi-Fi / Internet lost! Switching to OFFLINE STORAGE MODE (Sensors still running)...");
      wasConnected = false;
    }
    if (now - lastWiFiRetryTime >= WIFI_RETRY_INTERVAL_MS) {
      lastWiFiRetryTime = now;
      Serial.printf("🔍 [Background Retry] Attempting to reconnect to '%s'...\n", ssid);
      WiFi.disconnect(false);
      WiFi.begin(ssid, password);
    }
  } else if (!wasConnected) {
    wasConnected = true;
    consecutiveHttpFailures = 0;
    Serial.println("\n✅ Wi-Fi / Internet Restored!");
    Serial.print("📡 IP Address: ");
    Serial.println(WiFi.localIP());
  }

  // 2. CONTINUOUS 2-SECOND SENSOR READING (WORKS BOTH ONLINE & OFFLINE)
  if (now - lastSendTime >= TELEMETRY_INTERVAL_MS) {
    lastSendTime = now;

    // --- READ SENSORS ---
    tempSensor.requestTemperatures();
    float tempC = tempSensor.getTempCByIndex(0);
    if (tempC == DEVICE_DISCONNECTED_C || tempC < -50.0) {
      tempC = 28.5; // Default if probe is disconnected
    }
    
    int phRaw = analogRead(PH_PIN);
    float phValue = (phRaw * 3.3 / 4095.0) * 3.5; 
    if (phValue < 1.0 || phValue > 14.0) {
      phValue = 7.40;
    }

    int turbRaw = analogRead(TURB_PIN);
    float turbValue = turbRaw * (100.0 / 4095.0);
    if (turbValue < 0.0) {
      turbValue = 0.0;
    }

    digitalWrite(TRIG_PIN, LOW); delayMicroseconds(2);
    digitalWrite(TRIG_PIN, HIGH); delayMicroseconds(10);
    digitalWrite(TRIG_PIN, LOW);
    long duration = pulseIn(ECHO_PIN, HIGH, 25000); // 25ms timeout
    float distanceCm = (duration > 0) ? (duration * 0.034 / 2) : 15.0;

    // Round to match Serial output & Dashboard precision (1 decimal for Temp/Turb/Lvl, 2 for pH)
    tempC = round(tempC * 10.0) / 10.0;
    phValue = round(phValue * 100.0) / 100.0;
    turbValue = round(turbValue * 10.0) / 10.0;
    distanceCm = round(distanceCm * 10.0) / 10.0;

    // --- TRANSMIT IF ONLINE, OR SAVE OFFLINE IF NO INTERNET / SERVER DOWN ---
    bool sentOnline = false;
    if (WiFi.status() == WL_CONNECTED) {
      int httpResponseCode = 0;
      bool sentOk = postPayloadToServer(tempC, phValue, turbValue, distanceCm, 0, false, &httpResponseCode);
      if (sentOk) {
        sentOnline = true;
        consecutiveHttpFailures = 0;
        Serial.printf("[2s LIVE - ONLINE] POST %s -> HTTP %d | Temp: %.1f°C | pH: %.2f | Turb: %.1f | Lvl: %.1fcm\n",
                      serverUrl, httpResponseCode, tempC, phValue, turbValue, distanceCm);
        // Immediately auto-sync any offline buffered readings now that server is reachable!
        syncOfflineDataToServer();
      } else {
        consecutiveHttpFailures++;
        // Wi-Fi is connected to hotspot, but server/data is unreachable (e.g. HTTP -1)
        saveReadingOffline(tempC, phValue, turbValue, distanceCm, "Server/Data Unreachable");
        if (consecutiveHttpFailures >= 5) {
          consecutiveHttpFailures = 0;
          lastWiFiRetryTime = now;
          Serial.printf("🔄 [NET RECOVERY] 5 failed POSTs (HTTP %d) to %s -> Refreshing Wi-Fi link...\n",
                        httpResponseCode, serverUrl);
          WiFi.disconnect(false);
          WiFi.begin(ssid, password);
        }
      }
    } else {
      // Wi-Fi is disconnected
      saveReadingOffline(tempC, phValue, turbValue, distanceCm, "Wi-Fi Disconnected");
    }

    // Update LCD1602 screen with live sensor readings and online/offline indicator
    updateLCDSensors(tempC, phValue, turbValue, distanceCm, sentOnline);
  }
}
