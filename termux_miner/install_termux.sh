#!/data/data/com.termux/files/usr/bin/bash

echo "Compiling Native C++ Hash Engine for ARM..."
clang++ -O3 -shared -fPIC -o libhash.so libhash.cpp ShaTests/nerdSHA256plus.cpp -lcrypto
clang++ -O3 -pthread -o termux_miner termux_miner.cpp ShaTests/nerdSHA256plus.cpp -lcrypto

echo "Starting Termux Miner GUI..."
python3 termux_gui.py
