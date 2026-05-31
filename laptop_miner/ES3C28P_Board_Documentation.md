# ES3C28P / ES2N28P — Complete Board Documentation
## NerdMiner v2 Bitcoin Solo Miner — Headless Operation Guide

> **Board:** ShenZhen QDtech ES3C28P (also ES2N28P)  
> **SoC:** ESP32-S3 — Dual-core 240 MHz LX7, 16MB Flash, 8MB PSRAM  
> **Form Factor:** 2.8-inch all-in-one module (display + touch + audio + SD)

---

## 1. Board Architecture Overview

The ES3C28P is a highly integrated ESP32-S3 module that packs **five subsystems** onto a single PCB:

| Subsystem | IC | Interface | Notes |
|---|---|---|---|
| **Microcontroller** | ESP32-S3 | — | 240 MHz, 16MB Flash, 8MB PSRAM |
| **Display** | ILI9341V | SPI (HSPI) | 320×240 IPS, 2.8" |
| **Touch** | FT6336G | I2C @ 0x38 | Capacitive, shares bus with audio |
| **Audio Codec** | ES8311 | I2S + I2C @ 0x18 | Speaker out + mic in |
| **Storage** | SD_MMC | 1-bit SDMMC | MicroSD slot |
| **LED** | WS2812 | NeoPixel | GPIO 42 |
| **Battery ADC** | Internal | ADC GPIO 9 | V = (raw/4095)×3.3×2.0 |

---

## 2. Complete GPIO Pin Map

```
┌─────────────────────────────────────────────────────────────┐
│                    ES3C28P GPIO MAP                          │
├──────┬────────────────────────────────────────────────────┤
│ GPIO │ Function                                           │
├──────┼────────────────────────────────────────────────────┤
│  0   │ BOOT button (INPUT_PULLUP) — factory reset trigger │
│  2   │ I2S MCLK — ES8311 audio master clock              │
│  3   │ I2S BCLK — ES8311 audio bit clock                 │
│  4   │ I2S WS   — ES8311 word select (L/R channel)       │
│  5   │ I2S DOUT — ESP32 → ES8311 → Speaker/Amp           │
│  6   │ I2S DIN  — Microphone → ES8311 → ESP32            │
│  9   │ Battery ADC (V = raw/4095 × 3.3 × 2.0 volts)     │
│ 10   │ TFT CS   — ILI9341 SPI chip select                │
│ 11   │ TFT MOSI — ILI9341 SPI data out (HSPI bus)        │
│ 12   │ TFT SCLK — ILI9341 SPI clock (HSPI bus)          │
│ 15   │ I2C SCL  — Shared: FT6336G touch + ES8311 codec   │
│ 16   │ I2C SDA  — Shared: FT6336G touch + ES8311 codec   │
│ 17   │ Touch INT — FT6336G interrupt (active LOW)         │
│ 18   │ Touch RST — FT6336G hardware reset (active LOW)    │
│ 38   │ SD_MMC CLK                                         │
│ 39   │ SD_MMC D0                                          │
│ 40   │ SD_MMC CMD                                         │
│ 42   │ NeoPixel WS2812 LED data                           │
│ 45   │ TFT Backlight PWM (HIGH = ON)                      │
│ 46   │ TFT DC ⚠️ STRAPPING PIN — use raw HSPI driver     │
└──────┴────────────────────────────────────────────────────┘
```

### Free / Expansion Pins
The following GPIOs are **unassigned** by core firmware and available for custom modules:
`GPIO 1, 7, 8, 13, 14, 21, 41, 47, 48`

---

## 3. Subsystem Deep-Dives

### 3.1 Display — ILI9341V
- **Resolution:** 320×240, landscape orientation
- **Bus:** HSPI (Hardware SPI 2) at 40 MHz
- **Init sequence:** Requires extended power sequencing commands:
  `0xCF, 0xED, 0xCB, 0xF7, 0xEA` plus 150ms power-on delay
- **Color order:** BGR (MADCTL = 0xE8 for MX+MY+MV+BGR landscape)
- **Reset:** GPIO 46 is a **strapping pin** — NEVER use TFT_eSPI library directly;
  always use raw `SPIClass HSPI` to avoid boot loops
- **Backlight:** GPIO 45, write HIGH to enable

### 3.2 Touch — FT6336G Capacitive
- **I2C Address:** 0x38 (fixed, hardware)
- **Bus:** Shared I2C bus with ES8311 audio codec on GPIO 15/16
- **Coordinate mapping (landscape):**
  ```
  display_x = 319 - rawY
  display_y = rawX
  ```
- **INT pin:** GPIO 17 — triggers on touch event (active LOW)
- **RST pin:** GPIO 18 — reset by pulling LOW then HIGH

### 3.3 Audio Codec — ES8311
- **I2C Address:** 0x18 (config/control)
- **I2C Bus:** Shared with FT6336G touch (GPIO 15 SCL, GPIO 16 SDA)
- **I2S Pins:** MCLK=2, BCLK=3, WS=4, DOUT=5 (to speaker), DIN=6 (from mic)
- **Outputs:** Speaker amplifier, Headphone jack
- **Inputs:** MEMS microphone (via I2S DIN)
- ⚠️ **I2S must be dynamically init/deinit** when switching between playback and
  recording modes to prevent buffer underruns and stack corruption

### 3.4 SD Card — SD_MMC 1-bit Mode
- **Pins:** CLK=GPIO38, CMD=GPIO40, D0=GPIO39
- **Mode:** 1-bit SDMMC (not full 4-bit mode, not SPI mode)
- **Supported formats:** FAT32, exFAT
- **Note:** On first boot with SD card, use `SDMMC_1BIT_FIX` build flag

### 3.5 Battery Management
- **ADC Pin:** GPIO 9
- **Voltage formula:** `V_batt = (analogRead(9) / 4095.0) × 3.3 × 2.0`
- Provides ~0%–100% charge estimation based on 3.0V–4.2V LiPo range

### 3.6 USB / Serial
- **Type:** Native USB-C via ESP32-S3 internal USB peripheral
- **Port:** `/dev/ttyACM0` (CDC-ACM class)
- **Baud:** 115200
- **Flashing:** Requires ROM bootloader mode (BOOT + RST sequence)

---

## 4. Known Hardware Issues & Fixes

| Issue | Root Cause | Fix Applied |
|---|---|---|
| **Boot loop with TFT_eSPI** | GPIO 46 is a strapping pin; library drives it during SPI init before boot | Use raw `SPIClass hspi(HSPI)` driver instead of TFT_eSPI |
| **Black screen on boot** | ILI9341 needs extended power-on sequence after EN reset | Add `delay(150)` + extended init cmds: `0xCF, 0xED, 0xCB, 0xF7, 0xEA` |
| **Wrong touch coordinates** | FT6336G outputs portrait raw coords; board is used landscape | Apply `sx=319-rawY, sy=rawX` remapping |
| **I2C contention crash** | Touch and codec share bus; simultaneous access causes lockup | Use mutex/semaphore on shared I2C bus; never init both simultaneously |
| **OTA black screen** | OTA binary compiled for different board | Always specify correct env in `pio run -e ES3C28P-headless` |
| **SD card not detected** | 1-bit SDMMC mode requires explicit mode flag | Define `SDMMC_1BIT_FIX` in build flags |

---

## 5. How NerdMiner v2 Works on This Board

### 5.1 Software Architecture

```
[FreeRTOS Scheduler]
├── Core 0 (PRO_CPU)
│   ├── WiFi / TCP stack (handled by IDF)
│   ├── Monitor task (priority 5) — screen updates, API calls
│   └── Stratum task (priority 4)  — pool connection, job management
├── Core 1 (APP_CPU)
│   ├── MinerSw-0 task (priority 1) — SHA256 hashing thread 1
│   └── MinerSw-1 task (priority 1) — SHA256 hashing thread 2
└── Main loop (priority 4)
    └── Button tick / WiFiManager process
```

### 5.2 Mining Flow
1. **Boot** → `setup()` → `initDisplay()` → `drawLoadingScreen()` → `init_WifiManager()`
2. **WiFi** → Connects to saved AP or opens captive portal for config
3. **Stratum** → Connects to mining pool, fetches job template
4. **Mining** → Double SHA256 on block header; compares result to pool difficulty
5. **Monitor** → Periodically fetches BTC price, block height, pool stats via HTTPS
6. **Screen** → Renders mining stats (hashrate, shares, time, temp, difficulty)

### 5.3 Display Architecture (Driver Pattern)
The firmware uses a **strategy pattern** for displays:

```c
DisplayDriver *currentDisplayDriver = &<yourDriver>;
// All calls go through this pointer:
currentDisplayDriver->initDisplay();
currentDisplayDriver->loadingScreen();
currentDisplayDriver->cyclic_screens[n](mElapsed);
```

For **headless operation** (no display), `noDisplayDriver` is used, which:
- Outputs all mining stats to Serial (115200 baud)
- Blinks an LED to indicate status
- Requires `NO_DISPLAY` and `LED_PIN` defines

---

## 6. Headless Operation (Without Display/Touch/Mic)

When running the ES3C28P **without the display, touch, or microphone** active,
the firmware must be configured with `NO_DISPLAY` mode. All peripherals
**physically remain on the board** — only their software drivers are disabled.

### What still runs in headless mode:
- ✅ WiFi (full 802.11 b/g/n)
- ✅ Bitcoin mining (both CPU cores, ~80–100 KH/s)
- ✅ Stratum pool communication
- ✅ HTTPS API calls (BTC price, block height)
- ✅ Serial monitor output (all stats printed to USB-CDC)
- ✅ WDT (watchdog) protection
- ✅ Battery ADC monitoring (if needed)

### What is disabled in headless mode:
- ❌ ILI9341 display (no SPI init, no GPIO 45/46/10/11/12 usage)
- ❌ FT6336G touch controller (no I2C @ 0x38)
- ❌ ES8311 audio codec (no I2S, no I2C @ 0x18)
- ❌ SD card (no SD_MMC init)

> **Key benefit:** Disabling all peripherals reduces boot-time crashes,
> eliminates strapping-pin boot loops, and lowers idle power consumption.
```

---

## 7. NerdMiner v2 Repository File Structure

```
NerdMiner_v2/
├── platformio.ini              ← All board environments (30+ targets)
├── src/
│   ├── NerdMinerV2.ino.cpp     ← Main entry: setup(), loop(), task creation
│   ├── mining.cpp / .h         ← SHA256 hashing engine, job validation
│   ├── stratum.cpp / .h        ← Pool protocol (Stratum v1)
│   ├── monitor.cpp / .h        ← Stats display, HTTPS API calls
│   ├── wManager.cpp / .h       ← WiFiManager captive portal
│   ├── utils.cpp / .h          ← Shared utilities
│   ├── TouchHandler.cpp / .h   ← Touch event dispatcher (ifdef guarded)
│   ├── i2c_master.cpp / .h     ← Raw I2C bus driver
│   ├── timeconst.h             ← Timing constants (SECOND_MS, etc.)
│   └── drivers/
│       ├── displays/
│       │   ├── display.h / .cpp        ← Strategy pattern dispatcher
│       │   ├── displayDriver.h         ← DisplayDriver struct definition
│       │   ├── noDisplayDriver.cpp     ← Headless: serial output + LED blink
│       │   ├── ledDisplayDriver.cpp    ← RGB LED only
│       │   ├── oled042DisplayDriver.cpp← 0.42" OLED (U8g2)
│       │   ├── tDisplayDriver.cpp      ← LilyGo T-Display S3
│       │   ├── wt32DisplayDriver.cpp   ← WT32-SC01 (LovyanGFX)
│       │   ├── esp23_2432s028r.cpp     ← ESP32-2432S028R (TFT_eSPI)
│       │   └── ... (13 more drivers)
│       └── devices/
│           ├── device.h               ← #ifdef chain: pick correct header
│           ├── nerdMinerV2.h          ← Original NerdMiner v2 (T-Display)
│           ├── esp32DevKit.h          ← Generic ESP32: NO_DISPLAY + LED_PIN
│           ├── lilygoS3Dongle.h       ← S3 USB dongle
│           └── ... (20 more device headers)
├── boards/                     ← Custom board JSON definitions
├── bin/                        ← Pre-built firmware binaries
└── ES3C28P_Board_Documentation.md ← This file
```
