# NerdMiner v2 - Mobile & Desktop Port

This repository is a port of the official [NerdMiner v2](https://github.com/bitmaker-hub/nerdminer_v2) project, bringing the highly efficient lottery mining experience from ESP32 microcontrollers directly to your Mobile (Termux) and Desktop/Laptop environments.

## Overview

The original NerdMiner v2 project by Bitmaker-hub is a fantastic standalone Bitcoin solo miner designed for ESP32 hardware. This project adapts that same core functionality to run on standard ARM and x86 architectures, using high-performance C++ hashing optimizations along with an intuitive Python-based Graphical User Interface.

**Key Features:**
*   **Mobile Version (`termux_miner`):** Run a NerdMiner directly on your Android device using the Termux environment. Optimized for ARM architectures.
*   **Laptop/Desktop Version (`laptop_miner`):** Run the miner natively on Linux distributions using x86/x64 processing power.
*   **Performance:** Uses native C++ (clang++/g++) compilation with `-O3` optimizations for the hashing engine, maximizing your hashrate.
*   **Web Dashboard:** Features a modern, responsive web-based UI that mirrors the original project but optimized for screens.

### Screenshots

**Android (Termux) Version:**
![Android Screenshot](images/android_screenshot.jpg)

**Linux (Desktop) Version:**
![Linux Screenshot](images/linux_screenshot.png)

## Installation and Usage

### Prerequisites
*   **For Mobile:** Install [Termux](https://termux.dev/en/) from F-Droid (do not use the Google Play Store version).
*   **For Laptop:** Any modern Linux distribution with `g++`, `python3`, and standard build essentials installed.

### Mobile Version (Termux)

1.  Open Termux and navigate to the `termux_miner` directory.
2.  Install required dependencies (if you haven't already):
    ```bash
    pkg update && pkg upgrade
    pkg install clang python libcrypt
    ```
3.  Run the installation script to compile the native hash engine:
    ```bash
    ./install_termux.sh
    ```
4.  Once compiled, the script will automatically launch the web GUI. You can access it via your phone's browser at `http://127.0.0.1:5000` (or whatever port is specified).

### Desktop/Laptop Version (Linux)

1.  Open your terminal and navigate to the `laptop_miner` directory.
2.  Ensure you have build tools and python installed:
    ```bash
    sudo apt update
    sudo apt install build-essential python3
    ```
3.  Run the miner script to compile and launch:
    ```bash
    ./run_miner.sh
    ```
4.  The script will compile the native C++ hash engine and start the local web GUI dashboard.

## Acknowledgements and Credits

This project is a derivative work. All core mining concepts and original designs belong to the **[Bitmaker-hub/nerdminer_v2](https://github.com/bitmaker-hub/nerdminer_v2)** team. We simply ported the environment to allow mining on mobile phones and PCs.

If you enjoy the NerdMiner ecosystem, please consider supporting the original authors!

## License

This project inherits and follows the open-source spirit of the original NerdMiner. See the [LICENSE](LICENSE) file for more details.
