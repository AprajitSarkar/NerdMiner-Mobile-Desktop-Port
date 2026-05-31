echo "deb https://grimler.se/termux/termux-main stable main" > $PREFIX/etc/apt/sources.list
rm -rf $PREFIX/etc/apt/sources.list.d/*
rm -rf $PREFIX/var/lib/apt/lists/*
apt clean
pkg update -y
pkg install python clang make ncurses-utils -y
cp /sdcard/Download/nerdminer_laptop.zip .
unzip -o nerdminer_laptop.zip
cd nerdminer_laptop
clang++ -O3 -shared -fPIC -o libhash.so libhash.cpp
chmod +x run_miner.sh
python termux_gui.py
