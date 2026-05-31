# NewOS - Music & Piano Firmware Documentation

## 1. Project Overview
This project is a dedicated **Music, Piano, and Voice Recording Operating System (NewOS)** tailored specifically for the ES3C28P hardware module.
Unlike previous iterations, **this is NOT a launcher.** It is a standalone, purpose-built firmware designed to bypass any intermediate launcher screens and boot directly into a highly responsive, low-latency musical interface.

The interface is built using **LVGL (Light and Versatile Graphics Library)**, optimized for immediate instrument interaction and media management.

## 2. Hardware Specifications (ES3C28P)
This firmware is heavily optimized for the 2.8-inch ESP32-S3 module (ShenZhen QDtech electronic technology Co., LTD), referencing the official `ES3C28P_ES2N28P_Specification_V1.0` and User Manuals.

- **Microcontroller:** ESP32-S3 (16MB Flash, 8MB PSRAM)
- **Display Driver:** ILI9341V (320x240 resolution, IPS, SPI Interface)
- **Touch Controller:** FT6336G (Capacitive touch, I2C Interface)
- **Audio Codec:** ES8311 (I2S for high-fidelity audio TX/RX, I2C for configuration)
- **Storage:** SD_MMC interface (1-bit mode) for audio files (`.wav`, `.mp3`, `.aac`)

### Hardware Optimizations Implemented
1.  **I2S Audio Pipeline:** The firmware dynamically initializes and de-initializes the I2S driver depending on the active application (Piano Synthesizer vs. Voice Recorder) to prevent buffer underruns and stack memory corruption.
2.  **Display Initialization Fixes:** Implemented a mandatory `delay(150)` and custom extended ILI9341 power sequence (`0xCF`, `0xED`, `0xCB`, `0xF7`, `0xEA`) to fix the hardware "black screen" issue tied to the shared ESP32 `EN` pin.
3.  **Strapping Pins:** `TFT_DC` is mapped to a strapping pin (GPIO 46). We use a custom raw SPI driver (`HSPI`) instead of standard libraries to prevent boot loops.

## 3. Hardware Pin Mapping (Array / Table)
Below is the structured layout of all assigned pins for the board (`esp32-s3-devkitc-1`).

| Component | Function | GPIO Pin | Notes |
| :--- | :--- | :--- | :--- |
| **Microphone** | I2S DIN | 6 | Codec → ESP32 |
| **Speaker** | I2S DOUT | 5 | ESP32 → Amp |
| **Audio Clock** | I2S MCLK, BCLK, WS | 2, 3, 4 | I2S Clocks |
| **Audio Config** | I2C SDA, SCL | 16, 15 | Shared with Touch |
| **Display (LCD)** | SPI MOSI, SCLK, CS | 11, 12, 10 | HSPI Bus |
| **Display (LCD)** | DC, BL, RST | 46, 45, (EN) | DC is a Strapping pin |
| **Touch Panel** | I2C SDA, SCL | 16, 15 | Shared with Audio |
| **Touch Panel** | INT, RST | 17, 18 | Interrupt & Reset |
| **Touch Panel (Alignment)** | Coordinate Map | N/A | `sx = 319 - rawY`, `sy = rawX` (For Landscape) |
| **RGB LED** | NeoPixel Data | 42 | WS2812 Compatible |
| **SD Card** | CLK, CMD, D0 | 38, 40, 39 | 1-bit SD_MMC Mode |
| **Misc** | BOOT, BAT ADC | 0, 9 | Boot Button & Battery |

### Free Pins (Available for Expansion)
The following ESP32-S3 GPIO pins are technically **unassigned** by the core firmware and can be used for custom modules, sensors, or extra LEDs (depending on which pins are broken out on your physical board header):
👉 `GPIO 1, 7, 8, 13, 14, 21, 41, 47, 48`

## 4. Core Features & Navigation
The firmware boots directly into the **Piano App** with no boot animations to ensure immediate readiness.

### A. Piano Synthesizer
- **Immediate Boot:** The system loads the Piano interface instantly on startup.
- **Low Latency Input:** Touch events map to `LV_EVENT_PRESSED` instead of `LV_EVENT_CLICKED` for instantaneous sound generation.
- **Memory Safe:** Note frequencies (`black_freqs`, `white_freqs`) are statically allocated to prevent stack pointer corruption during rapid multi-touch events.

### B. File Manager (Audio Focused)
- **Dedicated View:** Only displays supported audio formats (`.mp3`, `.wav`, `.aac`) and directories.
- **Click-to-Play:** Tapping an audio file directly plays it using the background `voice_play_task`. Tapping again stops playback.
- **Deletion:** Long-pressing an audio file brings up a modal to delete the file from the SD card.

### C. Universal Control Center
- **Persistent Global Layer:** The swipe-down status bar and Control Center are mounted on `lv_layer_top()`. This guarantees that system settings (like time, WiFi status, battery) and the pull-down drawer remain accessible regardless of the current active screen (Piano, File Explorer, etc.).
- **Time Synchronization:** Time is synced via a background FreeRTOS task making an HTTP call to `aisenseapi.com` over WiFi (auto-connecting to saved credentials).

## 4. Repository & File Structure
**`/home/aprajit/Cozmo/App/Music/NewOS`**

### Key Files:
*   **`src/main.cpp`**
    *   *Purpose:* The core monolithic firmware logic. Contains the LVGL initialization, Piano rendering, I2S audio tasks, File Manager, and universal Status Bar. ALL Launcher code has been stripped or bypassed.
*   **`include/display.h`**
    *   *Purpose:* Custom SPI display driver bypassing standard library strapping pin issues.
*   **`include/pin_config.h`**
    *   *Purpose:* Hardware pin mappings specifically for the ES3C28P module (Display, FT6336G, ES8311, SD_MMC).
*   **`platformio.ini`**
    *   *Purpose:* Compilation rules and LVGL flags (`LV_COLOR_DEPTH=16`, `LV_COLOR_16_SWAP=1`).
*   **`partitions.csv`**
    *   *Purpose:* Flash memory layout tailored for large audio buffers and OTA updates.

## 5. How to Flash the Firmware
Due to the Native USB CDC routing on the ESP32-S3, the board must be placed into **ROM Download (Bootloader) Mode** before flashing.

1.  Open a terminal in the `NewOS` directory.
2.  Run the build/upload command:
    ```bash
    pio run --target upload
    ```
3.  **Immediately** physically press the buttons on the board:
    *   **Press and hold** the `BOOT` button.
    *   While holding `BOOT`, **tap** the `RST` (Reset) button.
    *   **Release** the `BOOT` button.
4.  PlatformIO will detect the DFU/Bootloader port and flash the firmware successfully.
