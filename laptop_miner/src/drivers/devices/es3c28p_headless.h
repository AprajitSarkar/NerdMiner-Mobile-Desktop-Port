/**
 * @file es3c28p_headless.h
 * @brief ES3C28P / ES2N28P — Headless Mining Configuration
 *
 * Board: ShenZhen QDtech ES3C28P (ESP32-S3, 16MB Flash, 8MB PSRAM)
 *
 * This configuration runs NerdMiner v2 on the ES3C28P WITHOUT initializing
 * the display (ILI9341), touch controller (FT6336G), or audio codec (ES8311).
 *
 * All mining stats are printed to Serial (USB-CDC @ /dev/ttyACM0, 115200 baud).
 * Status is indicated via the onboard WS2812 NeoPixel LED on GPIO 42:
 *   - Solid ON    → Waiting for WiFi config
 *   - 0.5s blink  → Connecting to WiFi
 *   - 0.1s blink  → Actively mining (hashing)
 *
 * WHY HEADLESS?
 *   - Avoids boot loops caused by GPIO 46 (TFT_DC) strapping pin
 *   - Prevents I2C contention between FT6336G (0x38) and ES8311 (0x18)
 *   - Lower power consumption and more CPU time for hashing
 *   - Safer for initial flashing and validation before enabling peripherals
 *
 * GPIO REFERENCE (ES3C28P):
 *   GPIO  0  → BOOT button (used here as config reset trigger)
 *   GPIO  2  → I2S MCLK    [NOT USED in headless]
 *   GPIO  3  → I2S BCLK    [NOT USED in headless]
 *   GPIO  4  → I2S WS      [NOT USED in headless]
 *   GPIO  5  → I2S DOUT    [NOT USED in headless]
 *   GPIO  6  → I2S DIN     [NOT USED in headless]
 *   GPIO  9  → Battery ADC [optional, not used here]
 *   GPIO 10  → TFT CS      [NOT USED in headless]
 *   GPIO 11  → TFT MOSI    [NOT USED in headless]
 *   GPIO 12  → TFT SCLK    [NOT USED in headless]
 *   GPIO 15  → I2C SCL     [NOT USED in headless]
 *   GPIO 16  → I2C SDA     [NOT USED in headless]
 *   GPIO 17  → Touch INT   [NOT USED in headless]
 *   GPIO 18  → Touch RST   [NOT USED in headless]
 *   GPIO 38  → SD_MMC CLK  [NOT USED in headless]
 *   GPIO 39  → SD_MMC D0   [NOT USED in headless]
 *   GPIO 40  → SD_MMC CMD  [NOT USED in headless]
 *   GPIO 42  → NeoPixel WS2812 ← STATUS LED (USED)
 *   GPIO 45  → TFT BL      [NOT USED in headless]
 *   GPIO 46  → TFT DC      [NOT USED in headless - avoids strapping pin issue]
 */

#ifndef _ES3C28P_HEADLESS_H
#define _ES3C28P_HEADLESS_H

// ─── BOOT BUTTON ────────────────────────────────────────────────────────────
// GPIO 0 is the physical BOOT button on the ES3C28P
// Long press (5s) → resets WiFi config (wipes NVRAM)
#define PIN_BUTTON_1    0

// ─── STATUS LED ─────────────────────────────────────────────────────────────
// WS2812 NeoPixel on GPIO 42 — used to show mining status
// Requires fastled/FastLED library
#define RGB_LED_PIN     42
#define RGB_LED_CLASS   WS2812B
#define RGB_LED_ORDER   GRB     // WS2812 standard is GRB

// ─── DISPLAY CONFIGURATION ──────────────────────────────────────────────────
// Use the LED-only display driver (no TFT). All stats go to Serial.
// This prevents ANY SPI init on GPIO 10/11/12/46 — critical for avoiding
// the GPIO 46 strapping pin boot loop on ES3C28P.
#define LED_DISPLAY
#define USE_LED

// ─── EXPLICITLY DISABLED PERIPHERALS ────────────────────────────────────────
// These defines are intentionally NOT set in this headless config:
//   NO #define TOUCH_ENABLE     → FT6336G I2C @ 0x38 never initialized
//   NO #define ENABLE_AUDIO     → ES8311 I2S + I2C @ 0x18 never initialized
//   NO #define SD_CARD_ENABLE   → SD_MMC pins 38/39/40 never initialized
//   NO #define TFT_ENABLE       → ILI9341 SPI never initialized

#endif // _ES3C28P_HEADLESS_H
