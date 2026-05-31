# unMineable Advanced Configuration (SHA-256)

This document contains the optimized, officially supported configurations for mining on **unMineable (SHA-256)** using the NerdMiner ecosystem (Laptop, Android/Termux, and ESP32).

## 1. Network / Pool Settings
For SHA-256 CPU mining or low-hashrate ASIC devices, it is highly recommended to use the **Low Difficulty** pool. This ensures your shares are accepted by the pool quickly and not rejected due to timeouts.

*   **Pool URL/IP:** `sha256.unmineable.com`
*   **Port:** `5555` (Low-difficulty TCP port)
*   **Alternate Port:** `15555` (SSL, if required)

## 2. Advanced Mode Wallet Configuration
Instead of using your raw cryptocurrency address (e.g., `XNO:nano_address...`), **Advanced Mode** allows you to use a simpler, abstract **User Alias**. You can link your coin addresses directly on the unMineable website using this alias.

**Format for Miner Configuration:**
`[UserAlias].[WorkerName]`

*Example:*
*   **Wallet (UserAlias):** `Alias` (or your chosen alias)
*   **Worker:** `Esp32s3N16R8` (or `laptop`, `phone`)

## 3. Firmware & Code Corrections Applied
To ensure compatibility across all our custom miners, the stratum subscription payload has been modified. UnMineable strictly requires an empty `params: []` array on `mining.subscribe`.

### ESP32 (NerdMiner V2) Firmware Fixes
In `src/stratum.cpp`, the subscription payload has been updated:
```cpp
// Old (Failed with 'Not supported' on unMineable)
sprintf(payload, "{\"id\": %u, \"method\": \"mining.subscribe\", \"params\": [\"NerdMinerV2/%s\"]}\n", id, CURRENT_VERSION);

// New (100% Compatible)
sprintf(payload, "{\"id\": %u, \"method\": \"mining.subscribe\", \"params\": []}\n", id);
```

### Laptop Miner (Python & C++) Fixes
Both `laptop_miner.cpp` and `laptop_gui.py` have been patched with:
1. Empty `params: []` in the `mining.subscribe` payload.
2. Improved JSON array parsing to handle unquoted extranonce integers and flattened stratum responses correctly.

## 4. Current Status
*   **Laptop Miner:** Configured to port `5555`, running and successfully submitting shares at ~9.8 kHz.
*   **ESP32 Firmware:** Patched and ready for flashing to the ES3C28P hardware.
*   **Termux Miner:** Configuration in `termux_miner/config.json` should be updated to port `5555` and use your alias.
