#!/data/data/com.termux/files/usr/bin/bash
cd $HOME
rm -rf termux_miner
cp -r /storage/emulated/0/termux_miner .
cd termux_miner
bash install_termux.sh
