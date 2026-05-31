cd ~/nerdminer_laptop
clang++ -O3 -shared -fPIC -o libhash.so libhash.cpp src/ShaTests/nerdSHA256plus.cpp
python termux_gui.py
