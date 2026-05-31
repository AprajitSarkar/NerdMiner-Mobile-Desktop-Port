#!/bin/bash

# Recompile the native C++ hashing library for Python
echo "Compiling Native C++ Hash Engine..."
g++ -O3 -shared -fPIC -o libhash.so libhash.cpp src/ShaTests/nerdSHA256plus.cpp -lcrypto
g++ -O3 -pthread -o laptop_miner laptop_miner.cpp src/ShaTests/nerdSHA256plus.cpp -lcrypto

# Run the Python Web GUI
echo "Starting Laptop Miner GUI..."
python3 laptop_gui.py
