#include "esp_camera.h"
#include <WiFi.h>
#include <WiFiUdp.h>
#include <HTTPClient.h>

// Enter your hotspot credentials here
const char* ssid = "Amir";
const char* password = "Amir2006";

// Dynamically discovered endpoint (no hardcoded IP)
String serverUrl = "";
const int DISCOVERY_PORT = 4210;

#define BUTTON_PIN 1
#define MOTOR_PIN  2

// Camera Pins
#define PWDN_GPIO_NUM     -1
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM     15
#define SIOD_GPIO_NUM      4
#define SIOC_GPIO_NUM      5

#define Y9_GPIO_NUM       16
#define Y8_GPIO_NUM       17
#define Y7_GPIO_NUM       18
#define Y6_GPIO_NUM       12
#define Y5_GPIO_NUM       10
#define Y4_GPIO_NUM        8
#define Y3_GPIO_NUM        9
#define Y2_GPIO_NUM       11

#define VSYNC_GPIO_NUM     6
#define HREF_GPIO_NUM      7
#define PCLK_GPIO_NUM     13

WiFiUDP udp;

void setupCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_VGA;
  config.jpeg_quality = 12;
  config.fb_count = 2;
  config.fb_location = CAMERA_FB_IN_PSRAM;
  config.grab_mode = CAMERA_GRAB_LATEST;

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed: 0x%x\n", err);
    return;
  }
  Serial.println("Camera Init OK!");
}

bool discoverServer() {
  Serial.println("[UDP] Discovering laptop server...");
  udp.begin(DISCOVERY_PORT);

  char incomingPacket[255];
  int attempts = 0;

  while (attempts < 10) {
    // Broadcast inquiry to everyone on the subnet
    udp.beginPacket(IPAddress(255, 255, 255, 255), DISCOVERY_PORT);
    udp.print("DISCOVER_SERVER");
    udp.endPacket();

    unsigned long start = millis();
    while (millis() - start < 1000) {
      int packetSize = udp.parsePacket();
      if (packetSize > 0) {
        int len = udp.read(incomingPacket, 254);
        incomingPacket[len] = '\0';
        String msg = String(incomingPacket);

        if (msg.startsWith("SERVER_IP:")) {
          // Format: "SERVER_IP:192.168.x.x:8000"
          String hostPort = msg.substring(10);
          serverUrl = "http://" + hostPort + "/upload";
          Serial.printf("[+] Discovered Server URL: %s\n", serverUrl.c_str());
          
          // Double buzz indicating paired successfully
          digitalWrite(MOTOR_PIN, HIGH); delay(80); digitalWrite(MOTOR_PIN, LOW);
          delay(80);
          digitalWrite(MOTOR_PIN, HIGH); delay(80); digitalWrite(MOTOR_PIN, LOW);
          return true;
        }
      }
      delay(20);
    }
    attempts++;
    Serial.print(".");
  }

  Serial.println("\n[-] Discovery timed out. Retrying on trigger.");
  return false;
}

void setup() {
  Serial.begin(115200);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(MOTOR_PIN, OUTPUT);
  digitalWrite(MOTOR_PIN, LOW);

  setupCamera();

  WiFi.begin(ssid, password);
  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.print("\nConnected! ESP32 IP: ");
  Serial.println(WiFi.localIP());

  discoverServer();
}

// Haptic vibration helper: parses simple integer from JSON string
int parseJsonInt(const String& json, const String& key) {
  int keyIndex = json.indexOf("\"" + key + "\"");
  if (keyIndex == -1) return 0;
  int colonIndex = json.indexOf(':', keyIndex);
  if (colonIndex == -1) return 0;
  int start = colonIndex + 1;
  while (start < (int)json.length() && (json[start] == ' ' || json[start] == '\"')) {
    start++;
  }
  int end = start;
  while (end < (int)json.length() && isDigit(json[end])) {
    end++;
  }
  if (start == end) return 0;
  return json.substring(start, end).toInt();
}

// Executes vibration sequence:
// 1. 'questionNumber' fast-medium vibrations
// 2. 1 long vibration (separator)
// 3. 'optionNumber' fast vibrations
void executeHapticPattern(int questionNumber, int optionNumber) {
  Serial.printf("[HAPTIC] Pattern: Question %d, Option %d\n", questionNumber, optionNumber);

  // 1. Question number vibrations (fast-medium)
  if (questionNumber > 0) {
    for (int i = 0; i < questionNumber; i++) {
      digitalWrite(MOTOR_PIN, HIGH);
      delay(180);
      digitalWrite(MOTOR_PIN, LOW);
      delay(180);
    }
    delay(300); // Pause before separator
  }

  // 2. One long vibration (separator)
  digitalWrite(MOTOR_PIN, HIGH);
  delay(700);
  digitalWrite(MOTOR_PIN, LOW);
  delay(400); // Pause before option vibrations

  // 3. Option vibrations (fast)
  if (optionNumber > 0) {
    for (int i = 0; i < optionNumber; i++) {
      digitalWrite(MOTOR_PIN, HIGH);
      delay(120);
      digitalWrite(MOTOR_PIN, LOW);
      delay(120);
    }
  }
}

void loop() {
  if (digitalRead(BUTTON_PIN) == LOW) {
    // If the server IP is not yet resolved, discover it first
    if (serverUrl == "") {
      if (!discoverServer()) {
        delay(500);
        return;
      }
    }

    Serial.println("Button pressed. Capturing frame...");
    
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) {
      Serial.println("Capture failed");
      delay(300);
      return;
    }

    if (WiFi.status() == WL_CONNECTED) {
      HTTPClient http;
      http.begin(serverUrl);
      http.setTimeout(25000); // Allow sufficient timeout for AI processing
      http.addHeader("Content-Type", "image/jpeg");

      int httpResponseCode = http.POST(fb->buf, fb->len);
      if (httpResponseCode == 200) {
        String response = http.getString();
        Serial.printf("[+] Server Response: %s\n", response.c_str());

        int questionNumber = parseJsonInt(response, "number");
        int optionNumber = parseJsonInt(response, "option");
        Serial.printf("[+] Haptic Target -> Question: %d, Option: %d\n", questionNumber, optionNumber);

        // Execute haptic feedback: number times -> 1 long -> option times
        executeHapticPattern(questionNumber, optionNumber);
      } else if (httpResponseCode > 0) {
        String response = http.getString();
        Serial.printf("[-] Server returned error code (%d): %s\n", httpResponseCode, response.c_str());
        // Warning buzz (3 short bursts)
        for (int i = 0; i < 3; i++) {
          digitalWrite(MOTOR_PIN, HIGH); delay(70); digitalWrite(MOTOR_PIN, LOW); delay(70);
        }
      } else {
        Serial.printf("[-] POST failed, error: %d\n", httpResponseCode);
        // If connection dropped/IP changed, invalidate cached URL
        if (httpResponseCode < 0) {
          serverUrl = "";
        }
      }
      http.end();
    }
    
    esp_camera_fb_return(fb);
    delay(1000); // Debounce
  }
}