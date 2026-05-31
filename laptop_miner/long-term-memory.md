# NerdMiner_v2 Agentic Porting & Optimization Project
## Memory Capsule

### Overview
We successfully transformed the original ESP32-based NerdMiner firmware into a native, high-performance C++ implementation for both Android (JNI) and Linux (Laptop/Desktop). 

### Milestones Achieved
1. **Android Application**: 
   - Moved the slow Kotlin SHA256 mining loop into a highly optimized Android NDK C++ environment.
   - Refactored `MiningService.kt` and `StratumClient.kt` to natively parse Stratum v1 and submit valid Merkle root shares.
   - Modernized the Android UI to mimic the public-pool.io dark theme.
2. **Linux / Desktop GUI**:
   - Replicated the ESP32 hashing capabilities onto the laptop by compiling the `sha256.h` logic into a shared object library (`libhash.so`).
   - Built a custom `laptop_gui.py` Web Server Dashboard (port 8080) that completely bypasses Linux Wayland/Qt rendering bugs.
   - Integrated live API polling from `blockchain.info` to avoid IPv6/mempool.space firewall blocks.
   - Built a dynamic Chart.js hashrate graph and CPU throttling slider.

### Known Issues & Current State
- The public-pool.io server (38.51.144.240) currently appears to be rate-limiting or blocking the laptop's IP address (likely due to rapid disconnects during development). This causes `Network Unreachable` or `timeout` errors on port 21496. 
- The fallback pool is set to `solo.ckpool.org:3333` to verify the C++ hashing engine is running and the graph works.
