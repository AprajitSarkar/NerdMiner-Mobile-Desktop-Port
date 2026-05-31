cd ~/nerdminer_laptop
unzip -o /sdcard/Download/nerdminer_laptop.zip nerdminer_laptop/termux_gui.py
killall python 2>/dev/null || true
python termux_gui.py
