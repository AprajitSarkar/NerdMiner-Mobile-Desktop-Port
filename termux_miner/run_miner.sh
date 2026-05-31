#!/bin/bash

# Recompile the native C++ hashing library for Python
echo "Compiling Native C++ Hash Engine..."
clang++ -O3 -shared -fPIC -o libhash.so libhash.cpp ShaTests/nerdSHA256plus.cpp -lcrypto
clang++ -O3 -pthread -o termux_miner termux_miner.cpp ShaTests/nerdSHA256plus.cpp -lcrypto

# Run the Python Web GUI
echo "Starting Termux Miner GUI..."
python3 termux_gui.py
