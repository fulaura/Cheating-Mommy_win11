#include "esp_camera.h"
#include <WiFi.h>
#include <WiFiUdp.h>

// ==============================================================================
// WIFI & SERVER CONFIGURATION
// ==============================================================================
// Enter your hotspot credentials here
const char *ssid = "Baby Netanyahu";
const char *password = "43421213gogo";

// Dynamic discovery & streaming ports
String serverHost = "";
const int DISCOVERY_PORT = 4210;
const int STREAM_PORT = 8001;

// Pins
#define BUTTON_PIN 1
#define MOTOR_PIN 2
#define DEBOUNCE_MS 15

// ==============================================================================
// CAMERA PIN DEFINITIONS (ESP32-S3 Camera Board)
// ==============================================================================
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
WiFiClient streamClient;

// Frame statistics
unsigned long lastFpsTime = 0;
int frameCounter = 0;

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

  // Resolution selection:
  // FRAMESIZE_VGA  (640x480) -> recommended for reading text & exam questions
  // FRAMESIZE_QVGA (320x240) -> ultra-smooth high FPS (25-30 FPS)
  // FRAMESIZE_SVGA (800x600) -> higher detail
  config.frame_size = FRAMESIZE_VGA;
  config.jpeg_quality = 12; // 10-63 (lower is better quality)
  config.fb_count = 2;
  config.fb_location = CAMERA_FB_IN_PSRAM;
  config.grab_mode = CAMERA_GRAB_LATEST; // Always grab the newest live frame

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("[-] Camera init failed: 0x%x\n", err);
    return;
  }
  Serial.println("[+] Camera Init OK!");

  // Tune sensor for crisp live stream & reduced motion blur
  sensor_t *s = esp_camera_sensor_get();
  if (s != NULL) {
    s->set_exposure_ctrl(s, 1);
    s->set_aec2(s, 1);
    s->set_ae_level(s, 0);
    s->set_gainceiling(s, (gainceiling_t)GAINCEILING_4X);
    s->set_contrast(s, 1); // Sharper text
    s->set_bpc(s, 1);
    s->set_wpc(s, 1);
    s->set_lenc(s, 1);
  }
}

bool discoverServer() {
  Serial.println("[UDP] Discovering laptop server_2 on port 4210...");
  udp.begin(DISCOVERY_PORT);

  char incomingPacket[255];
  int attempts = 0;

  while (attempts < 15) {
    // Broadcast inquiry packet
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
          int colonIdx = msg.indexOf(':', 10);
          if (colonIdx != -1) {
            serverHost = msg.substring(10, colonIdx);
          } else {
            serverHost = msg.substring(10);
          }
          Serial.printf("[+] Discovered Server Host: %s\n", serverHost.c_str());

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

  Serial.println("\n[-] Discovery timed out. Retrying in loop.");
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
    delay(400);
    Serial.print(".");
  }
  Serial.print("\nConnected! ESP32 IP: ");
  Serial.println(WiFi.localIP());

  discoverServer();
}

void loop() {
  // If server host is unknown, discover it
  if (serverHost == "") {
    if (!discoverServer()) {
      delay(800);
      return;
    }
  }

  // Ensure high-speed streaming TCP connection is active
  if (!streamClient.connected()) {
    Serial.printf("[Stream] Connecting to %s:%d...\n", serverHost.c_str(), STREAM_PORT);
    if (!streamClient.connect(serverHost.c_str(), STREAM_PORT)) {
      Serial.println("[-] Stream connect failed. Will retry...");
      delay(500);
      return;
    }
    Serial.println("[+] Stream Connected! Streaming video frames...");
  }

  // Capture live camera frame
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    delay(20);
    return;
  }

  // Send packet header:
  // 4-byte Magic "CMFR" + 4-byte uint32 little-endian length
  uint32_t frameLen = fb->len;
  streamClient.write((const uint8_t *)"CMFR", 4);
  streamClient.write((const uint8_t *)&frameLen, 4);

  // Send JPEG frame payload
  size_t written = streamClient.write(fb->buf, fb->len);
  esp_camera_fb_return(fb);

  if (written != frameLen) {
    Serial.println("[!] Frame transmission truncated or socket dropped.");
    streamClient.stop();
  }

  // Track FPS in serial monitor
  frameCounter++;
  if (millis() - lastFpsTime >= 2000) {
    float fps = (frameCounter * 1000.0) / (millis() - lastFpsTime);
    Serial.printf("[Stream] Active | %.1f FPS\n", fps);
    frameCounter = 0;
    lastFpsTime = millis();
  }

  // Check button press (instant tactile buzz on touch)
  if (digitalRead(BUTTON_PIN) == LOW) {
    Serial.println("[Button] Test press detected! Buzzing motor...");
    digitalWrite(MOTOR_PIN, HIGH);
    delay(100);
    digitalWrite(MOTOR_PIN, LOW);
    delay(300); // Cooldown
  }
}

