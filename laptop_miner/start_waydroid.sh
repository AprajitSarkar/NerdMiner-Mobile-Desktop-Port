cd ~/nerdminer_laptop
sed -i 's/"worker": ".*"/"worker": "waydroid"/' config.json
python termux_gui.py
