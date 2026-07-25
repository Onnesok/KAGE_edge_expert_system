
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include "blink.h"
#include "sus.h"
#include "vengano.h"
#include "sleepy.h"
#include "sleep.h"
#include "excited.h"
#include "bored.h"
#include "love.h"
#include "headlight.h"

Adafruit_SSD1306 display(128,64,&Wire,-1);

// WiFi Configuration
const char* ssid = "Grax_server";
const char* password = "12345678";
const char* serverIP = "192.168.4.1";
const char* apiEndpoint = "/api/sensors/json";

// Sensor Data Structure
struct SensorData {
  float temperature;
  float humidity;
  float pm25;
  float pm10;
  float co2;
  float tvoc;
  float airQuality;
  unsigned long timestamp;
  unsigned long uptime;
};

SensorData sensorData;
unsigned long lastSensorUpdate = 0;
const unsigned long SENSOR_UPDATE_INTERVAL = 5000;
int wifiStatus = 0; // 0=disconnected, 1=connected

// Sensor display variables
bool playingSensorDisplay = false;
int sensorPage = 1; // 1 or 2
unsigned long lastSensorPageSwitch = 0;
const unsigned long SENSOR_PAGE_ROTATION_INTERVAL = 5000;

byte currentFrame = 1;
bool isTouched = false;
bool wasTouched = false;
bool playingSusAnimation = false;
bool playingVenganoAnimation = false;
bool playingSleepyAnimation = false;
bool playingSleepAnimation = false;
bool playingHeadlightAnimation = false;
byte susFrame = 1;
byte venganoFrame = 1;
byte sleepyFrame = 1;
byte sleepAnimFrame = 1;
byte headlightFrame = 1;
unsigned long lastTouchTime = 0;
unsigned long startupTime = 0;
const unsigned long touchThreshold = 1000; // 1 second touch threshold
const unsigned long touchDelay = 2000; // 2 seconds before touch is active
const int TOUCH_PIN = 1;
const int BUZZER_PIN = 2;

// New animation variables
bool playingExcitedAnimation = false;
bool playingBoredAnimation = false;
bool playingLoveAnimation = false;
byte excitedFrame = 1;
byte boredFrame = 1;
byte loveFrame = 1;

// Random animation variables (sus, vengano, sleepy, sleep, and headlight)
unsigned long nextRandomAnimTime = 0;
const unsigned long RANDOM_ANIM_MIN_INTERVAL = 10000; // Minimum 10 seconds between random animations
const unsigned long RANDOM_ANIM_MAX_INTERVAL = 30000; // Maximum 30 seconds between random animations
bool returnToBlink = false;

// Tap detection variables
unsigned long touchStartTime = 0;
unsigned long touchEndTime = 0;
unsigned long lastTapTime = 0;
bool touchActive = false;
int tapCount = 0;
const unsigned long TAP_MAX_DURATION = 500; // Max duration for a single tap (0.5 seconds)
const unsigned long MULTI_TAP_WINDOW = 400; // Time window for multiple taps (0.4 seconds)

// Asynchronous sound variables
bool playingSound = false;
unsigned long soundStartTime = 0;
unsigned long soundNoteStartTime = 0;
int currentNoteIndex = 0;
int currentSoundType = 0; // 0=none, 1=excited, 2=bored, 3=love
int soundNoteCount = 0;
int soundNoteDuration = 0;
int soundNoteFrequency = 0;

// Touch sensor debounce variables
unsigned long lastTouchStateChange = 0;
bool lastRawTouchState = false;
bool stableTouchState = false;
const unsigned long TOUCH_DEBOUNCE_TIME = 30; // 30ms debounce
const unsigned long MIN_TOUCH_DURATION = 50; // Minimum 50ms touch to be valid tap

// Touch state machine
enum TouchState {
  IDLE,           // No touch detected
  TOUCH_STARTED,  // Touch just started
  TOUCHING,       // Touch is stable and ongoing
  TOUCH_ENDED     // Touch just ended
};
TouchState touchState = IDLE;

// Function to play longer harmony sound
void playHarmony() {
  // Play a longer harmony sequence (6+ seconds)
  tone(BUZZER_PIN, 523, 400); // C5 - 0.4s
  delay(400);
  tone(BUZZER_PIN, 659, 400); // E5 - 0.4s
  delay(400);
  tone(BUZZER_PIN, 784, 400); // G5 - 0.4s
  delay(400);
  tone(BUZZER_PIN, 1047, 400); // C6 - 0.4s
  delay(400);
  tone(BUZZER_PIN, 1319, 400); // E6 - 0.4s
  delay(400);
  tone(BUZZER_PIN, 1568, 400); // G6 - 0.4s
  delay(400);
  tone(BUZZER_PIN, 2093, 400); // C7 - 0.4s
  delay(400);
  tone(BUZZER_PIN, 2637, 400); // E7 - 0.4s
  delay(400);
  tone(BUZZER_PIN, 3136, 400); // G7 - 0.4s
  delay(400);
  tone(BUZZER_PIN, 4186, 600); // C8 - 0.6s (final note)
  delay(600);
  noTone(BUZZER_PIN);
}

// Function to start excited harmony (non-blocking)
void startExcitedHarmony() {
  if (!playingSound) {
    playingSound = true;
    currentSoundType = 1; // excited
    currentNoteIndex = 0;
    soundNoteCount = 10; // Number of notes in excited harmony
    soundStartTime = millis();
    soundNoteStartTime = millis();
    // Start first note immediately
    tone(BUZZER_PIN, 523); // C5
  }
}

// Function to start bored harmony (non-blocking)
void startBoredHarmony() {
  if (!playingSound) {
    playingSound = true;
    currentSoundType = 2; // bored
    currentNoteIndex = 0;
    soundNoteCount = 7; // Number of notes in bored harmony
    soundStartTime = millis();
    soundNoteStartTime = millis();
    // Start first note immediately
    tone(BUZZER_PIN, 523); // C5
  }
}

// Function to start love harmony (non-blocking)
void startLoveHarmony() {
  if (!playingSound) {
    playingSound = true;
    currentSoundType = 3; // love
    currentNoteIndex = 0;
    soundNoteCount = 11; // Number of notes in love harmony
    soundStartTime = millis();
    soundNoteStartTime = millis();
    // Start first note immediately
    tone(BUZZER_PIN, 262); // C4
  }
}

// Function to update asynchronous sound playback
void updateSound() {
  if (!playingSound) return;
  
  unsigned long currentTime = millis();
  
  // Define note sequences for each sound type
  if (currentSoundType == 1) { // Excited harmony
    int frequencies[] = {523, 659, 784, 1047, 1319, 1568, 2093, 2637, 3136, 4186};
    int durations[] = {200, 200, 200, 300, 200, 200, 400, 200, 200, 500};
    
    if (currentNoteIndex < soundNoteCount) {
      if (currentTime - soundNoteStartTime >= durations[currentNoteIndex]) {
        // Move to next note
        currentNoteIndex++;
        if (currentNoteIndex < soundNoteCount) {
          soundNoteStartTime = currentTime;
          tone(BUZZER_PIN, frequencies[currentNoteIndex]);
        } else {
          // Sound sequence complete
          noTone(BUZZER_PIN);
          playingSound = false;
          currentSoundType = 0;
        }
      }
    }
  }
  else if (currentSoundType == 2) { // Bored harmony
    int frequencies[] = {523, 466, 415, 370, 330, 294, 262};
    int durations[] = {400, 400, 400, 600, 400, 400, 800};
    
    if (currentNoteIndex < soundNoteCount) {
      if (currentTime - soundNoteStartTime >= durations[currentNoteIndex]) {
        // Move to next note
        currentNoteIndex++;
        if (currentNoteIndex < soundNoteCount) {
          soundNoteStartTime = currentTime;
          tone(BUZZER_PIN, frequencies[currentNoteIndex]);
        } else {
          // Sound sequence complete
          noTone(BUZZER_PIN);
          playingSound = false;
          currentSoundType = 0;
        }
      }
    }
  }
  else if (currentSoundType == 3) { // Love harmony
    int frequencies[] = {262, 294, 330, 349, 392, 440, 494, 523, 659, 784, 1047};
    int durations[] = {300, 300, 300, 300, 300, 300, 300, 500, 400, 400, 600};
    
    if (currentNoteIndex < soundNoteCount) {
      if (currentTime - soundNoteStartTime >= durations[currentNoteIndex]) {
        // Move to next note
        currentNoteIndex++;
        if (currentNoteIndex < soundNoteCount) {
          soundNoteStartTime = currentTime;
          tone(BUZZER_PIN, frequencies[currentNoteIndex]);
        } else {
          // Sound sequence complete
          noTone(BUZZER_PIN);
          playingSound = false;
          currentSoundType = 0;
        }
      }
    }
  }
}

// Function to schedule next random animation (sus, vengano, sleepy, sleep, or headlight)
void scheduleNextRandomAnim() {
  unsigned long randomInterval = random(RANDOM_ANIM_MIN_INTERVAL, RANDOM_ANIM_MAX_INTERVAL);
  nextRandomAnimTime = millis() + randomInterval;
}

// Function to read touch sensor with proper debouncing
bool readTouchSensor() {
  unsigned long currentTime = millis();
  bool currentRawState = (digitalRead(TOUCH_PIN) == LOW);
  
  // If the state changed from last reading
  if (currentRawState != lastRawTouchState) {
    lastTouchStateChange = currentTime;
    lastRawTouchState = currentRawState;
  }
  
  // If the state has been stable for the debounce time, update stable state
  if ((currentTime - lastTouchStateChange) >= TOUCH_DEBOUNCE_TIME) {
    stableTouchState = currentRawState;
  }
  
  return stableTouchState;
}

// Function to handle tap detection (Single, Double, Triple, Quad+) with robust state machine
void handleTapDetection() {
  unsigned long currentTime = millis();
  
  // Block touch during tap-triggered animations or sensor display (not random animations)
  if (playingExcitedAnimation || playingBoredAnimation || playingLoveAnimation || playingSensorDisplay) {
    touchState = IDLE;
    touchActive = false;
    tapCount = 0;
    return;
  }
  
  // === STATE MACHINE FOR TOUCH DETECTION ===
  switch (touchState) {
    
    case IDLE:
      // Waiting for touch to begin
      if (isTouched && !wasTouched) {
        touchState = TOUCH_STARTED;
        touchStartTime = currentTime;
        touchActive = true;
      }
      
      // Check if we need to trigger animation based on accumulated taps
      if (tapCount > 0 && (currentTime - lastTapTime >= MULTI_TAP_WINDOW)) {
        // Time window expired, trigger animation based on tap count
        triggerAnimationFromTaps();
      }
      break;
    
    case TOUCH_STARTED:
      // Touch just started, verify it's stable
      if (!isTouched) {
        // Touch ended too quickly (glitch), ignore it
        touchState = IDLE;
        touchActive = false;
      } else if (currentTime - touchStartTime >= MIN_TOUCH_DURATION) {
        // Touch is stable and valid, move to TOUCHING state
        touchState = TOUCHING;
      }
      break;
    
    case TOUCHING:
      // Touch is ongoing, wait for release or timeout
      if (!isTouched && wasTouched) {
        // Touch released
        touchState = TOUCH_ENDED;
        touchEndTime = currentTime;
      } else if (currentTime - touchStartTime >= TAP_MAX_DURATION) {
        // Touch held too long to be a tap, ignore it
        touchState = IDLE;
        touchActive = false;
      }
      break;
    
    case TOUCH_ENDED:
      // Touch just ended, validate and count it
      unsigned long touchDuration = touchEndTime - touchStartTime;
      
      // Valid tap: between MIN_TOUCH_DURATION and TAP_MAX_DURATION
      if (touchDuration >= MIN_TOUCH_DURATION && touchDuration < TAP_MAX_DURATION) {
        tapCount++;
        lastTapTime = currentTime;
      }
      
      // Reset to IDLE to wait for next tap or timeout
      touchState = IDLE;
      touchActive = false;
      break;
  }
}

// Helper function to trigger animation based on tap count
void triggerAnimationFromTaps() {
  // Cancel any random animations in progress
  if (playingSusAnimation || playingVenganoAnimation || playingSleepyAnimation || playingSleepAnimation || playingHeadlightAnimation) {
    playingSusAnimation = false;
    playingVenganoAnimation = false;
    playingSleepyAnimation = false;
    playingSleepAnimation = false;
    playingHeadlightAnimation = false;
    susFrame = 1;
    venganoFrame = 1;
    sleepyFrame = 1;
    sleepAnimFrame = 1;
    headlightFrame = 1;
    returnToBlink = false;
    // Schedule next random animation
    scheduleNextRandomAnim();
  }
  
  if (tapCount == 1) {
    // SINGLE TAP - Play excited animation
    playingExcitedAnimation = true;
    excitedFrame = 1;
    startExcitedHarmony();
  } else if (tapCount == 2) {
    // DOUBLE TAP - Play bored animation
    playingBoredAnimation = true;
    boredFrame = 1;
    startBoredHarmony();
  } else if (tapCount == 3) {
    // TRIPLE TAP - Play love animation
    playingLoveAnimation = true;
    loveFrame = 1;
    startLoveHarmony();
  } else if (tapCount >= 4) {
    // 4+ TAPS - Show sensor display
    playingSensorDisplay = true;
    sensorPage = 1;
    lastSensorPageSwitch = millis();
    lastSensorUpdate = 0; // Force immediate update
  }
  
  // Reset tap count after triggering
  tapCount = 0;
  touchState = IDLE;
}

// Fetch sensor data from server
void fetchSensorData() {
  if (WiFi.status() != WL_CONNECTED) return;
  
  HTTPClient http;
  String url = "http://" + String(serverIP) + String(apiEndpoint);
  
  http.begin(url);
  http.setTimeout(3000);
  
  int httpCode = http.GET();
  
  if (httpCode == HTTP_CODE_OK) {
    String payload = http.getString();
    DynamicJsonDocument doc(1024);
    DeserializationError error = deserializeJson(doc, payload);
    
    if (!error) {
      sensorData.temperature = doc["temperature"] | 0.0;
      sensorData.humidity = doc["humidity"] | 0.0;
      sensorData.pm25 = doc["pm25"] | 0;
      sensorData.pm10 = doc["pm10"] | 0;
      sensorData.co2 = doc["co2"] | 0;
      sensorData.tvoc = doc["tvoc"] | 0;
      sensorData.airQuality = doc["airQuality"] | 0.0;
      sensorData.timestamp = doc["timestamp"] | 0;
      sensorData.uptime = doc["uptime"] | 0;
    }
  }
  
  http.end();
}

// Draw sensor page 1
void drawSensorPage1() {
  display.setTextSize(1);
  display.setCursor(4, 2);
  display.print("Temp");
  display.setCursor(50, 2);
  display.print("Humidity");
  
  display.setTextSize(1);
  display.setCursor(4, 12);
  display.print(sensorData.temperature, 1);
  display.print("o");
  display.print("C");
  
  display.setCursor(50, 12);
  display.print(sensorData.humidity, 0);
  display.print("%");
  
  display.drawLine(0, 22, 128, 22, WHITE);
  
  display.setTextSize(1);
  display.setCursor(4, 27);
  display.print("PM2.5");
  display.setCursor(70, 27);
  display.print(sensorData.pm25, 0);
  display.print(" ug/m3");
  
  display.setCursor(4, 36);
  display.print("PM10");
  display.setCursor(70, 36);
  display.print(sensorData.pm10, 0);
  display.print(" ug/m3");
  
  display.drawLine(0, 45, 128, 45, WHITE);
  
  display.setCursor(4, 49);
  display.print("Air Quality");
  display.setCursor(104, 49);
  display.print(sensorData.airQuality, 0);
  display.print("%");
}

// Draw sensor page 2
void drawSensorPage2() {
  display.setTextSize(1);
  display.setCursor(4, 2);
  display.print("Carbon Dioxide");
  
  display.setTextSize(3);
  display.setCursor(10, 14);
  display.print(sensorData.co2, 0);
  
  display.setTextSize(1);
  display.setCursor(80, 26);
  display.print("ppm");
  
  display.drawLine(0, 36, 128, 36, WHITE);
  
  display.setCursor(4, 40);
  display.print("TVOC");
  display.setCursor(88, 40);
  display.print(sensorData.tvoc, 0);
  display.print(" ppb");
  
  display.drawLine(0, 49, 128, 49, WHITE);
  
  int statusX = 4;
  int statusY = 55;
  
  if (sensorData.co2 < 400) {
    display.fillCircle(statusX + 2, statusY + 3, 3, WHITE);
    display.setCursor(statusX + 10, statusY);
    display.print("Excellent");
  } else if (sensorData.co2 < 1000) {
    display.fillCircle(statusX + 2, statusY + 3, 3, WHITE);
    display.setCursor(statusX + 10, statusY);
    display.print("Good");
  } else if (sensorData.co2 < 2000) {
    display.drawCircle(statusX + 2, statusY + 3, 3, WHITE);
    display.fillCircle(statusX + 2, statusY + 3, 1, WHITE);
    display.setCursor(statusX + 10, statusY);
    display.print("Fair");
  } else {
    display.drawCircle(statusX + 2, statusY + 3, 3, WHITE);
    display.setCursor(statusX + 10, statusY);
    display.print("Poor");
  }
}

// Draw WiFi status indicator
void drawWiFiStatus() {
  int wifiX = 114;
  int wifiY = 0;
  
  if (WiFi.status() == WL_CONNECTED) {
    display.fillRect(wifiX, wifiY + 5, 2, 2, WHITE);
    display.fillRect(wifiX + 3, wifiY + 3, 2, 4, WHITE);
    display.fillRect(wifiX + 6, wifiY + 1, 2, 6, WHITE);
  } else {
    display.drawLine(wifiX, wifiY, wifiX + 7, wifiY + 7, WHITE);
    display.drawLine(wifiX + 7, wifiY, wifiX, wifiY + 7, WHITE);
  }
  
  if ((millis() / 1000) % 2 == 0) {
    display.fillCircle(125, 3, 2, WHITE);
  } else {
    display.drawCircle(125, 3, 2, WHITE);
  }
}

// Draw page indicator dots
void drawPageIndicator() {
  int dotY = 60;
  int centerX = 64;
  
  if (sensorPage == 1) {
    display.fillCircle(centerX - 5, dotY, 2, WHITE);
  } else {
    display.drawCircle(centerX - 5, dotY, 2, WHITE);
  }
  
  if (sensorPage == 2) {
    display.fillCircle(centerX + 5, dotY, 2, WHITE);
  } else {
    display.drawCircle(centerX + 5, dotY, 2, WHITE);
  }
}
void setup() {
  // Initialize Serial first for debugging
  Serial.begin(115200);
  Serial.println("\n=== TheMochi Starting ===");
  
  Wire.setPins(20, 21);  // SDA=20, SCL=21
  display.begin(SSD1306_SWITCHCAPVCC,0x3C);
  display.clearDisplay();
  
  // Initialize touch pin
  pinMode(TOUCH_PIN, INPUT_PULLUP);
  
  // Initialize buzzer pin
  pinMode(BUZZER_PIN, OUTPUT);
  
  // Initialize variables
  isTouched = false;
  wasTouched = false;
  playingSusAnimation = false;
  playingVenganoAnimation = false;
  playingSleepyAnimation = false;
  playingSleepAnimation = false;
  playingHeadlightAnimation = false;
  susFrame = 1;
  venganoFrame = 1;
  sleepyFrame = 1;
  sleepAnimFrame = 1;
  headlightFrame = 1;
  currentFrame = 1;
  
  // Initialize new animation variables
  playingExcitedAnimation = false;
  playingBoredAnimation = false;
  playingLoveAnimation = false;
  playingSensorDisplay = false;
  excitedFrame = 1;
  boredFrame = 1;
  loveFrame = 1;
  sensorPage = 1;
  
  // Initialize tap detection variables
  touchStartTime = 0;
  touchEndTime = 0;
  lastTapTime = 0;
  touchActive = false;
  tapCount = 0;
  
  // Initialize debounce variables
  lastTouchStateChange = 0;
  lastRawTouchState = false;
  stableTouchState = false;
  touchState = IDLE;
  
  // Show GRAX text during startup
  display.setTextSize(4);
  display.setTextColor(WHITE);
  display.setCursor(20, 20);
  display.print("GRAX");
  display.display();
  
  // Play longer harmony sound during GRAX display
  playHarmony();
  
  // Wait for touch sensor to stabilize and initialize debounced state
  delay(200);
  
  // Record startup time
  startupTime = millis();
  
  // Read and initialize touch sensor state properly
  lastRawTouchState = (digitalRead(TOUCH_PIN) == LOW);
  stableTouchState = lastRawTouchState;
  lastTouchStateChange = millis();
  wasTouched = false;  // Ensure clean start for first tap detection
  
  // Initialize random seed and schedule first random animation
  randomSeed(analogRead(0));
  scheduleNextRandomAnim();
  
  // Initialize sensor data and timing variables
  memset(&sensorData, 0, sizeof(SensorData));
  lastSensorUpdate = 0;
  lastSensorPageSwitch = 0;
  wifiStatus = 0;
  
  // Connect to WiFi in the background (non-blocking)
  Serial.println("Connecting to WiFi...");
  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  
  Serial.println("Setup Complete! Starting animations...");
}
void loop() {
  static bool firstLoop = true;
  if (firstLoop) {
    Serial.println("Loop started!");
    firstLoop = false;
  }
  
  // Read touch sensor with debounce (LOW = touched, HIGH = not touched due to INPUT_PULLUP)
  isTouched = readTouchSensor();
  
  display.clearDisplay();
  
  // Check WiFi status (non-blocking)
  static unsigned long lastWiFiCheck = 0;
  if (millis() - lastWiFiCheck > 5000) { // Check every 5 seconds
    if (WiFi.status() == WL_CONNECTED && wifiStatus == 0) {
      wifiStatus = 1;
      Serial.println("\nWiFi Connected!");
      Serial.print("IP Address: ");
      Serial.println(WiFi.localIP());
    } else if (WiFi.status() != WL_CONNECTED && wifiStatus == 1) {
      wifiStatus = 0;
      Serial.println("\nWiFi Disconnected!");
    }
    lastWiFiCheck = millis();
  }
  
  // Handle sensor display mode
  if (playingSensorDisplay) {
    // Check for any tap to exit sensor display
    if (millis() - startupTime > touchDelay) {
      if (isTouched && !wasTouched) {
        // Exit sensor display on any touch
        playingSensorDisplay = false;
        sensorPage = 1;
        tapCount = 0;
        touchState = IDLE;
        wasTouched = isTouched;
        return;
      }
    }
    
    // Auto-rotate pages
    if (millis() - lastSensorPageSwitch >= SENSOR_PAGE_ROTATION_INTERVAL) {
      sensorPage = (sensorPage == 1) ? 2 : 1;
      lastSensorPageSwitch = millis();
    }
    
    // Update sensor data periodically
    if (millis() - lastSensorUpdate >= SENSOR_UPDATE_INTERVAL) {
      fetchSensorData();
      lastSensorUpdate = millis();
    }
    
    // Draw sensor pages
    if (sensorPage == 1) {
      drawSensorPage1();
    } else {
      drawSensorPage2();
    }
    
    drawWiFiStatus();
    drawPageIndicator();
    
    display.display();
    wasTouched = isTouched;
    delay(100);
    return;
  }
  
  // Only accept touch after startup delay
  if (millis() - startupTime > touchDelay) {
    // Handle tap detection
    handleTapDetection();
  }
  
  // Update asynchronous sound playback
  updateSound();
  
  wasTouched = isTouched;
  
  // Play excited animation (single tap)
  if (playingExcitedAnimation) {
    display.drawBitmap(0, 0, excited[excitedFrame - 1], 128, 64, 1);
    
    display.display();
    delay(30); // 30ms per frame
    
    // Advance excited frame
    excitedFrame++;
    
    // Check if excited animation is complete
    if (excitedFrame > 105) {
      playingExcitedAnimation = false;
      excitedFrame = 1; // Reset for next time
    }
  }
  // Play bored animation (double tap)
  else if (playingBoredAnimation) {
    display.drawBitmap(0, 0, bored[boredFrame - 1], 128, 64, 1);
    
    display.display();
    delay(30); // 30ms per frame
    
    // Advance bored frame
    boredFrame++;
    
    // Check if bored animation is complete
    if (boredFrame > 105) {
      playingBoredAnimation = false;
      boredFrame = 1; // Reset for next time
    }
  }
  // Play love animation (triple tap)
  else if (playingLoveAnimation) {
    display.drawBitmap(0, 0, love[loveFrame - 1], 128, 64, 1);
    
    display.display();
    delay(30); // 30ms per frame
    
    // Advance love frame
    loveFrame++;
    
    // Check if love animation is complete
    if (loveFrame > 105) {
      playingLoveAnimation = false;
      loveFrame = 1; // Reset for next time
    }
  }
  // Play SUS animation (random or triggered)
  else if (playingSusAnimation) {
    display.drawBitmap(0, 0, sus_h[susFrame - 1], 128, 64, 1);
    
    display.display();
    delay(30); // 30ms per frame
    
    // Advance SUS frame
    susFrame++;
    
    // Check if SUS animation is complete
    if (susFrame > 150) {
      playingSusAnimation = false;
      susFrame = 1; // Reset for next time
      
      // If this was a random animation, schedule the next one
      if (returnToBlink) {
        scheduleNextRandomAnim();
        returnToBlink = false;
      }
    }
  }
  // Play VENGANO animation (random)
  else if (playingVenganoAnimation) {
    display.drawBitmap(0, 0, vengano[venganoFrame - 1], 128, 64, 1);
    
    display.display();
    delay(30); // 30ms per frame
    
    // Advance VENGANO frame
    venganoFrame++;
    
    // Check if VENGANO animation is complete
    if (venganoFrame > 105) {
      playingVenganoAnimation = false;
      venganoFrame = 1; // Reset for next time
      
      // If this was a random animation, schedule the next one
      if (returnToBlink) {
        scheduleNextRandomAnim();
        returnToBlink = false;
      }
    }
  }
  // Play SLEEPY animation (random)
  else if (playingSleepyAnimation) {
    display.drawBitmap(0, 0, sleepy[sleepyFrame - 1], 128, 64, 1);
    
    display.display();
    delay(30); // 30ms per frame
    
    // Advance SLEEPY frame
    sleepyFrame++;
    
    // Check if SLEEPY animation is complete
    if (sleepyFrame > 120) {
      playingSleepyAnimation = false;
      sleepyFrame = 1; // Reset for next time
      
      // If this was a random animation, schedule the next one
      if (returnToBlink) {
        scheduleNextRandomAnim();
        returnToBlink = false;
      }
    }
  }
  // Play SLEEP animation (random)
  else if (playingSleepAnimation) {
    display.drawBitmap(0, 0, sleep_anim[sleepAnimFrame - 1], 128, 64, 1);
    
    display.display();
    delay(30); // 30ms per frame
    
    // Advance SLEEP frame
    sleepAnimFrame++;
    
    // Check if SLEEP animation is complete
    if (sleepAnimFrame > 251) {
      playingSleepAnimation = false;
      sleepAnimFrame = 1; // Reset for next time
      
      // If this was a random animation, schedule the next one
      if (returnToBlink) {
        scheduleNextRandomAnim();
        returnToBlink = false;
      }
    }
  }
  // Play HEADLIGHT animation (random)
  else if (playingHeadlightAnimation) {
    display.drawBitmap(0, 0, headlight[headlightFrame - 1], 128, 64, 1);
    
    display.display();
    delay(30); // 30ms per frame
    
    // Advance HEADLIGHT frame
    headlightFrame++;
    
    // Check if HEADLIGHT animation is complete
    if (headlightFrame > 251) {
      playingHeadlightAnimation = false;
      headlightFrame = 1; // Reset for next time
      
      // If this was a random animation, schedule the next one
      if (returnToBlink) {
        scheduleNextRandomAnim();
        returnToBlink = false;
      }
    }
  }
  // Play blink animation as default when no special animation is playing
  else {
    // Check if it's time to randomly trigger sus, vengano, sleepy, sleep, or headlight animation
    if (millis() >= nextRandomAnimTime) {
      // Randomly choose between sus, vengano, sleepy, sleep, and headlight (20% chance each)
      int randomChoice = random(0, 5);
      if (randomChoice == 0) {
        playingSusAnimation = true;
        susFrame = 1;
      } else if (randomChoice == 1) {
        playingVenganoAnimation = true;
        venganoFrame = 1;
      } else if (randomChoice == 2) {
        playingSleepyAnimation = true;
        sleepyFrame = 1;
      } else if (randomChoice == 3) {
        playingSleepAnimation = true;
        sleepAnimFrame = 1;
      } else {
        playingHeadlightAnimation = true;
        headlightFrame = 1;
      }
      returnToBlink = true;
    } else {
      display.drawBitmap(0, 0, blink[currentFrame - 1], 128, 64, 1);
      
      display.display();
      delay(25); // 25ms per frame
      
      // Cycle through blink frames (235 frames)
      currentFrame = (currentFrame % 235) + 1;
    }
  }
}
