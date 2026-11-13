#include "esp_camera.h"
#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiUdp.h>

// Enter your hotspot credentials here
const char *ssid = "Baby Netanyahu";
const char *password = "43421213gogo";

// Dynamically discovered endpoint (no hardcoded IP)
String serverUrl = "";
const int DISCOVERY_PORT = 4210;

#define BUTTON_PIN 1
#define MOTOR_PIN 2

// Exposure & Motion Blur Tuning:
// Set MANUAL_EXPOSURE to true if you want fixed fast shutter speed (freezes
// motion)
#define MANUAL_EXPOSURE true
#define MANUAL_EXPOSURE_VAL                                                    \
  340 // 0 to 1200 (lower = faster shutter/darker, higher = brighter/slower)
#define CONTRAST_BOOST 1 // -2 to 2 (1 = crisp text contrast on white paper)

// Camera Pins
#define PWDN_GPIO_NUM -1
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM 15
#define SIOD_GPIO_NUM 4
#define SIOC_GPIO_NUM 5

#define Y9_GPIO_NUM 16
#define Y8_GPIO_NUM 17
#define Y7_GPIO_NUM 18
#define Y6_GPIO_NUM 12
#define Y5_GPIO_NUM 10
#define Y4_GPIO_NUM 8
#define Y3_GPIO_NUM 9
#define Y2_GPIO_NUM 11

#define VSYNC_GPIO_NUM 6
#define HREF_GPIO_NUM 7
#define PCLK_GPIO_NUM 13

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

  // Fine-tune camera sensor registers for anti-smear & sharp text reading
  sensor_t *s = esp_camera_sensor_get();
  if (s != NULL) {
    if (MANUAL_EXPOSURE) {
      // Manual fixed-speed shutter: freezes motion completely
      s->set_exposure_ctrl(s, 0);               // Disable auto exposure
      s->set_aec_value(s, MANUAL_EXPOSURE_VAL); // Fixed shutter speed
      s->set_gain_ctrl(s, 1); // Auto gain to compensate brightness
    } else {
      // Fast-reacting auto-exposure with constrained gain ceiling
      s->set_exposure_ctrl(s, 1); // Enable auto exposure
      s->set_aec2(s, 1);          // Enable DSP auto exposure algorithm
      s->set_ae_level(s, 0);      // Exposure target level (-2 to 2)
      // Restrict gain ceiling to 4X or 8X so the sensor doesn't drag shutter
      // speed down into severe blur territory
      s->set_gainceiling(s, (gainceiling_t)GAINCEILING_4X);
    }

    // Text & document clarity enhancements
    s->set_contrast(s, CONTRAST_BOOST); // Sharp text edges
    s->set_brightness(s, 0);
    s->set_saturation(s, 0);
    s->set_bpc(s, 1);  // Black pixel correction
    s->set_wpc(s, 1);  // White pixel correction
    s->set_lenc(s, 1); // Lens shading correction
  }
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
          digitalWrite(MOTOR_PIN, HIGH);
          delay(80);
          digitalWrite(MOTOR_PIN, LOW);
          delay(80);
          digitalWrite(MOTOR_PIN, HIGH);
          delay(80);
          digitalWrite(MOTOR_PIN, LOW);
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
int parseJsonInt(const String &json, const String &key) {
  int keyIndex = json.indexOf("\"" + key + "\"");
  if (keyIndex == -1)
    return 0;
  int colonIndex = json.indexOf(':', keyIndex);
  if (colonIndex == -1)
    return 0;
  int start = colonIndex + 1;
  while (start < (int)json.length() &&
         (json[start] == ' ' || json[start] == '\"')) {
    start++;
  }
  int end = start;
  while (end < (int)json.length() && isDigit(json[end])) {
    end++;
  }
  if (start == end)
    return 0;
  return json.substring(start, end).toInt();
}

// Executes vibration sequence:
// 1. 'questionNumber' fast-medium vibrations
// 2. 1 long vibration (separator)
// 3. 'optionNumber' fast vibrations
void executeHapticPattern(int questionNumber, int optionNumber) {
  Serial.printf("[HAPTIC] Pattern: Question %d, Option %d\n", questionNumber,
                optionNumber);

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

// Captures and uploads a frame with ?seq=X&total=Y
bool captureAndSendFrame(int seq, int total) {
  // If the server IP is not yet resolved, discover it first
  if (serverUrl == "") {
    if (!discoverServer()) {
      delay(300);
      return false;
    }
  }

  // 1. Flush stale pre-buffered DMA frame (captured while moving hand)
  camera_fb_t *fb = esp_camera_fb_get();
  if (fb) {
    esp_camera_fb_return(fb);
  }

  // 2. Capture the fresh, motionless frame
  fb = esp_camera_fb_get();
  if (!fb) {
    Serial.println("Capture failed");
    return false;
  }

  bool success = false;
  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    String targetUrl = serverUrl + "?seq=" + String(seq) + "&total=" + String(total);
    Serial.printf("[HTTP] Uploading frame %d/%d (%d bytes) to %s...\n", seq, total, fb->len, targetUrl.c_str());
    http.begin(targetUrl);
    http.setTimeout(25000); // Allow sufficient timeout for AI processing
    http.addHeader("Content-Type", "image/jpeg");

    int httpResponseCode = http.POST(fb->buf, fb->len);
    if (httpResponseCode == 200) {
      String response = http.getString();
      Serial.printf("[+] Server Response: %s\n", response.c_str());

      // If intermediate part of multi-photo sequence (seq < total)
      if (seq < total) {
        // 1 short pulse (120ms): Confirms Part 1 is saved on server! Move hand and tap.
        digitalWrite(MOTOR_PIN, HIGH);
        delay(120);
        digitalWrite(MOTOR_PIN, LOW);
        success = true;
      } else {
        // Final response: Parse question & option for haptic feedback
        int questionNumber = parseJsonInt(response, "number");
        int optionNumber = parseJsonInt(response, "option");
        Serial.printf("[+] Haptic Target -> Question: %d, Option: %d\n",
                      questionNumber, optionNumber);

        if (optionNumber <= 0) {
          // Warning/Recapture buzz (3 short bursts)
          Serial.println("[!] Option 0 received -> Warning buzz (recapture)");
          for (int i = 0; i < 3; i++) {
            digitalWrite(MOTOR_PIN, HIGH);
            delay(70);
            digitalWrite(MOTOR_PIN, LOW);
            delay(70);
          }
        } else {
          // Execute haptic feedback: number times -> 1 long -> option times
          executeHapticPattern(questionNumber, optionNumber);
        }
        success = true;
      }
    } else if (httpResponseCode > 0) {
      String response = http.getString();
      Serial.printf("[-] Server returned error code (%d): %s\n",
                    httpResponseCode, response.c_str());
      // Warning buzz (3 short bursts)
      for (int i = 0; i < 3; i++) {
        digitalWrite(MOTOR_PIN, HIGH);
        delay(70);
        digitalWrite(MOTOR_PIN, LOW);
        delay(70);
      }
    } else {
      Serial.printf("[-] POST failed, error: %d\n", httpResponseCode);
      if (httpResponseCode < 0) {
        serverUrl = "";
      }
    }
    http.end();
  }

  esp_camera_fb_return(fb);
  return success;
}

bool inMultiMode = false;
unsigned long multiModeStartTime = 0;

void loop() {
  // Safety timeout: if multi-mode was armed but 2nd tap never occurred within 30s, reset
  if (inMultiMode && (millis() - multiModeStartTime > 30000)) {
    Serial.println("[MULTI] 30s timeout elapsed without Shot 2. Resetting to single mode.");
    inMultiMode = false;
  }

  if (digitalRead(BUTTON_PIN) == LOW) {
    if (inMultiMode) {
      // Waiting for Shot 2: A quick tap captures Frame 2 and completes the sequence
      Serial.println("[MULTI] Tap detected for Shot 2/2!");
      
      // Debounce & wait for finger release
      while (digitalRead(BUTTON_PIN) == LOW) {
        delay(10);
      }
      delay(80); // 80ms settle time after release to eliminate motion blur

      captureAndSendFrame(2, 2);
      inMultiMode = false;
      delay(400); // Cooldown
      return;
    }

    // Single-mode: measure button hold duration
    unsigned long pressStart = millis();
    bool holdTriggered = false;

    while (digitalRead(BUTTON_PIN) == LOW) {
      if (!holdTriggered && (millis() - pressStart >= 750)) {
        holdTriggered = true;
        Serial.println("[MULTI] Hold detected (>=0.75s)! Arming 2-photo mode...");
        
        // Haptic feedback: 2 fast pulses (..) confirming multi-mode armed
        digitalWrite(MOTOR_PIN, HIGH); delay(60); digitalWrite(MOTOR_PIN, LOW); delay(60);
        digitalWrite(MOTOR_PIN, HIGH); delay(60); digitalWrite(MOTOR_PIN, LOW);
        break;
      }
      delay(10);
    }

    if (holdTriggered) {
      // Wait for user to release finger after hold buzz
      while (digitalRead(BUTTON_PIN) == LOW) {
        delay(10);
      }
      delay(100); // 100ms settle time after release

      // Capture and send Shot 1/2
      Serial.println("[MULTI] Capturing Shot 1/2 (Question header)...");
      if (captureAndSendFrame(1, 2)) {
        inMultiMode = true;
        multiModeStartTime = millis();
        Serial.println("[MULTI] Shot 1 sent. Waiting for Shot 2 (align and tap)...");
      }
      delay(400);
      return;
    }

    // Quick tap (< 0.75s) -> 1 Photo (Normal Single Mode)
    delay(50); // Settle time
    Serial.println("[SINGLE] Quick tap detected. Capturing single frame (1/1)...");
    captureAndSendFrame(1, 1);
    delay(400); // Cooldown
  }
}