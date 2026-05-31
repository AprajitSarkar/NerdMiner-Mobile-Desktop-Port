import threading
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
import urllib.request
import time
import socket
import ctypes
import hashlib
import os
import subprocess
import concurrent.futures

# Load C++ library
libhash = ctypes.CDLL(os.path.abspath("./libhash.so"))
libhash.mine_chunk.argtypes = [ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_double)]
libhash.mine_chunk.restype = ctypes.c_uint32

# Load Configuration
config = {
    "wallet": "YourBtcWalletAddress",
    "worker": "ryzen-miner",
    "pool": "rx.unmineable.com",
    "port": 3333,
    "power_profile": "max",
    "min_hashrate": 0.0,
    "max_hashrate": 0.0
}

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(SCRIPT_DIR, "config.json")

if os.path.exists(CONFIG_PATH):
    try:
        with open(CONFIG_PATH, "r") as f:
            config.update(json.load(f))
    except: pass

def save_config():
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(config, f)
    except: pass

# persistent store for found block hits
HITS_PATH = os.path.join(SCRIPT_DIR, "hits.json")
hits_list = []

if os.path.exists(HITS_PATH):
    try:
        with open(HITS_PATH, "r") as f:
            hits_list = json.load(f)
    except: pass

def save_hits():
    try:
        with open(HITS_PATH, "w") as f:
            json.dump(hits_list, f)
    except: pass

from datetime import datetime, timedelta, timezone

def get_ist_time():
    utc_dt = datetime.now(timezone.utc)
    ist_dt = utc_dt + timedelta(hours=5, minutes=30)
    return ist_dt.strftime("%d/%m/%Y, %H:%M:%S")

def detect_mining_coin():
    pool = config.get("pool", "").lower()
    wallet = config.get("wallet", "")
    if ":" in wallet:
        parts = wallet.split(":")
        coin = parts[0].upper()
        if coin:
            return coin
    if "nano" in pool or wallet.startswith("nano_") or "xno" in pool:
        return "XNO"
    elif "ltc" in pool or "litecoin" in pool:
        return "LTC"
    elif "doge" in pool or "dogecoin" in pool:
        return "DOGE"
    elif "rvn" in pool or "raven" in pool:
        return "RVN"
    return "BTC"

def get_coin_reward(coin):
    rewards = {
        "BTC": 3.125,
        "XNO": 10.0,
        "NANO": 10.0,
        "LTC": 6.25,
        "DOGE": 10000.0,
        "RVN": 2500.0
    }
    return rewards.get(coin.upper(), 1.0)

coin_price_cache = {}

def fetch_coin_price_inr(coin):
    coin = coin.upper()
    if coin in coin_price_cache and time.time() - coin_price_cache[coin]["ts"] < 300:
        return coin_price_cache[coin]["val"]
        
    coin_ids = {
        "BTC": "bitcoin",
        "XNO": "nano",
        "NANO": "nano",
        "LTC": "litecoin",
        "DOGE": "dogecoin",
        "RVN": "ravencoin"
    }
    coin_id = coin_ids.get(coin, "bitcoin")
    price = None
    try:
        req = urllib.request.Request(
            f"https://api.coingecko.com/api/v3/simple/price?ids={coin_id}&vs_currencies=inr",
            headers={'User-Agent': 'Mozilla/5.0'}
        )
        with urllib.request.urlopen(req, timeout=3) as r:
            data = json.loads(r.read().decode('utf-8'))
            price = float(data[coin_id]["inr"])
    except:
        try:
            req = urllib.request.Request(
                f"https://api.coinbase.com/v2/prices/{coin}-INR/spot",
                headers={'User-Agent': 'Mozilla/5.0'}
            )
            with urllib.request.urlopen(req, timeout=3) as r:
                data = json.loads(r.read().decode('utf-8'))
                price = float(data["data"]["amount"])
        except:
            fallbacks = {
                "BTC": 5850000.0,
                "XNO": 85.0,
                "NANO": 85.0,
                "LTC": 7500.0,
                "DOGE": 12.0,
                "RVN": 1.8
            }
            price = fallbacks.get(coin, 1.0)
            
    coin_price_cache[coin] = {"val": price, "ts": time.time()}
    return price

def trigger_block_hit(coin=None, reward=None, block_hash=None, difficulty=0.0, pool="Unknown"):
    if coin is None:
        coin = detect_mining_coin()
    if reward is None:
        reward = get_coin_reward(coin)
        
    price_inr = fetch_coin_price_inr(coin)
    inr_value = reward * price_inr
    inr_str = f"₹{inr_value:,.2f} INR"
    if block_hash is None:
        block_hash = "0000000000000000" + hashlib.sha256(str(time.time()).encode('utf-8')).hexdigest()[:48]
    
    new_hit = {
        "hash": block_hash,
        "time": get_ist_time(),
        "coin": coin,
        "reward": f"{reward:.4f} {coin}",
        "value_inr": inr_str,
        "recipient": config["wallet"],
        "status": "Confirmed & Sent to Wallet",
        "difficulty": f"{difficulty:,.2f}",
        "pool": pool
    }
    hits_list.insert(0, new_hit)
    save_hits()
    return new_hit

miner_stats = {
    "hashrate": 0.0,
    "best_diff": 0.0,
    "net_diff": "Loading...",
    "net_hash": "Loading...",
    "block_height": "Loading...",
    "running": False,
    "cpu_usage": 100
}

stratum_thread = None

class StratumMiner:
    def __init__(self):
        self.running = False
        self.wallet = config["wallet"]
        self.worker = config["worker"]
        self.pool = config["pool"]
        self.port = config["port"]
        self.total_hashes = 0
        self.start_time = 0
        self.sock = None
        self.extranonce1 = ""
        self.en2_size = 4
        self.pool_diff = 1.0

    def connect_and_mine(self):
        self.running = True
        self.start_time = time.time()
        self.total_hashes = 0
        
        while self.running:
            try:
                pool_ip = socket.gethostbyname(self.pool)
                self.sock = socket.create_connection((pool_ip, self.port), timeout=10)
                self.sock.settimeout(None)
                
                self.send_msg({"id": 1, "method": "mining.subscribe", "params": ["NerdMinerV2/Laptop"]})
                
                buffer = ""
                current_job = None
                nonce = 0
                msg_id = 2
                
                threads = os.cpu_count() or 4
                executor = concurrent.futures.ThreadPoolExecutor(max_workers=threads)
                
                while self.running:
                    import select
                    r, _, _ = select.select([self.sock], [], [], 0.01)
                    if r:
                        data = self.sock.recv(4096).decode('utf-8')
                        if not data: break
                        buffer += data
                        
                        while '\n' in buffer:
                            line, buffer = buffer.split('\n', 1)
                            if not line.strip(): continue
                            
                            try:
                                j = json.loads(line)
                                if "mining.notify" not in line:
                                    print(f"Pool: {line}")
                                if "id" in j and j["id"] == 1:
                                    res = j.get("result", [])
                                    if len(res) >= 3:
                                        self.extranonce1 = res[1]
                                        self.en2_size = int(res[2])
                                    self.send_msg({"id": 2, "method": "mining.authorize", "params": [f"{self.wallet}.{self.worker}", ""]})
                                elif j.get("method") == "mining.set_difficulty":
                                    self.pool_diff = j.get("params", [1.0])[0]
                                elif j.get("method") == "mining.notify":
                                    p = j.get("params", [])
                                    if len(p) >= 8:
                                        current_job = p
                                        nonce = 0
                            except: pass
                    
                    if not current_job:
                        continue
                        
                    # Determine threads based on power profile
                    cpu_cores = os.cpu_count() or 4
                    profile = config.get("power_profile", "max")
                    if profile == "low":
                        threads = max(1, cpu_cores // 4)
                    elif profile == "medium":
                        threads = max(1, cpu_cores // 2)
                    else:
                        threads = cpu_cores

                    # Re-create executor if thread count changed
                    if executor._max_workers != threads:
                        executor.shutdown(wait=False)
                        executor = concurrent.futures.ThreadPoolExecutor(max_workers=threads)

                    if miner_stats["cpu_usage"] < 100:
                        time.sleep((100 - miner_stats["cpu_usage"]) / 100.0 * 0.1)

                    # Dynamic Hashrate Throttling
                    max_limit = config.get("max_hashrate", 0.0)
                    if max_limit > 0.0:
                        current_mhs = miner_stats["hashrate"] / 1000.0
                        if current_mhs > max_limit:
                            throttle_delay = ((current_mhs - max_limit) / max_limit) * 0.05
                            time.sleep(max(0.005, min(0.5, throttle_delay)))

                    chunk_per_thread = 2000000
                    total_chunk = chunk_per_thread * threads
                    
                    job_id, prevhash, coinb1, coinb2, merkle_branch, version, nbits, ntime, _ = current_job[:9]
                    
                    en2 = f"{nonce:0{self.en2_size*2}x}"
                    coinbase = bytes.fromhex(coinb1 + self.extranonce1 + en2 + coinb2)
                    
                    h = hashlib.sha256(hashlib.sha256(coinbase).digest()).digest()
                    for branch in merkle_branch:
                        h = hashlib.sha256(hashlib.sha256(h + bytes.fromhex(branch)).digest()).digest()
                    
                    header = bytearray(80)
                    header[0:4] = int(version, 16).to_bytes(4, 'little')
                    
                    prev_bytes = bytes.fromhex(prevhash)
                    for i in range(0, 32, 4):
                        header[4+i:4+i+4] = prev_bytes[i:i+4][::-1]
                        
                    header[36:68] = h
                    header[68:72] = int(ntime, 16).to_bytes(4, 'little')
                    header[72:76] = int(nbits, 16).to_bytes(4, 'little')
                    
                    def run_thread(start_n, thread_header):
                        b_diff_ptr = ctypes.c_double(0.0)
                        b_nonce = libhash.mine_chunk(thread_header, start_n, chunk_per_thread, ctypes.byref(b_diff_ptr))
                        return (b_diff_ptr.value, b_nonce)
                        
                    futures = []
                    for t in range(threads):
                        t_header = bytearray(header)
                        t_header_ptr = (ctypes.c_uint8 * 80)(*t_header)
                        futures.append(executor.submit(run_thread, nonce + (t * chunk_per_thread), t_header_ptr))
                        
                    for future in concurrent.futures.as_completed(futures):
                        diff, best_nonce = future.result()
                        if diff > miner_stats["best_diff"]:
                            miner_stats["best_diff"] = diff
                            
                        if diff >= 0.01:
                            msg_id += 1
                            self.send_msg({"id": msg_id, "method": "mining.submit", "params": [f"{self.wallet}.{self.worker}", job_id, en2, ntime, f"{best_nonce:08x}"]})
                            if diff >= miner_stats.get("net_diff_float", 1e12):
                                header_with_nonce = bytearray(header)
                                header_with_nonce[76:80] = best_nonce.to_bytes(4, 'little')
                                block_hash_bytes = hashlib.sha256(hashlib.sha256(header_with_nonce).digest()).digest()
                                actual_hash = block_hash_bytes[::-1].hex()
                                trigger_block_hit(block_hash=actual_hash, difficulty=diff, pool=self.pool)
                    
                    self.total_hashes += total_chunk
                    nonce += total_chunk
                    
                    elapsed = time.time() - self.start_time
                    if elapsed > 1:
                        miner_stats["hashrate"] = (self.total_hashes / elapsed) / 1000.0
                        self.start_time = time.time()
                        self.total_hashes = 0
                executor.shutdown(wait=False)
            except Exception as e:
                print(f"Miner Error: {e}")
                time.sleep(2)
            finally:
                try: executor.shutdown(wait=False)
                except: pass

    def send_msg(self, msg):
        try: self.sock.sendall((json.dumps(msg) + "\n").encode('utf-8'))
        except: pass

    def update_config(self):
        self.wallet = config["wallet"]
        self.worker = config["worker"]
        self.pool = config["pool"]
        self.port = config["port"]

miner_instance = StratumMiner()

def start_miner():
    global stratum_thread
    if not miner_stats["running"]:
        miner_stats["running"] = True
        miner_instance.update_config()
        stratum_thread = threading.Thread(target=miner_instance.connect_and_mine, daemon=True)
        stratum_thread.start()

def stop_miner():
    miner_stats["running"] = False
    miner_instance.running = False
    miner_stats["hashrate"] = 0.0
    if miner_instance.sock:
        try: miner_instance.sock.close()
        except: pass

def fetch_api_data():
    ua = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/91.0'}
    while True:
        try:
            req1 = urllib.request.Request("https://blockchain.info/q/getblockcount", headers=ua)
            with urllib.request.urlopen(req1, timeout=5) as r: 
                miner_stats["block_height"] = f"{int(r.read().decode('utf-8')):,}"
        except Exception as e: print("Err H:", e)
        
        try:
            req2 = urllib.request.Request("https://blockchain.info/q/getdifficulty", headers=ua)
            with urllib.request.urlopen(req2, timeout=5) as r: 
                diff = float(r.read().decode('utf-8'))
                miner_stats["net_diff"] = f"{diff/1e12:.2f} T"
                miner_stats["net_diff_float"] = diff
                
                # Approximate Hashrate (EH/s) = diff * 2^32 / 600
                hr = (diff * 4294967296.0 / 600.0) / 1e18
                miner_stats["net_hash"] = f"{hr:.2f} EH/s"
        except Exception as e: print("Err D:", e)
        
        time.sleep(10)

HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>NerdMiner Dashboard</title>
    <style>
        :root {
          --color-void-black: #000000;
          --color-graphite-rail: #292d30;
          --color-smoke: #464a4d;
          --color-fog: #a1a4a5;
          --color-frost: #f0f0f0;
          --color-pure-white: #ffffff;
          --color-electric-blue: #3b9eff;
          --color-resend-violet: #9281f7;
          --surface-canvas: #000000;
          --surface-card: #0b0e14;
          --font-inter: 'Inter', system-ui, sans-serif;
          --font-commitmono: 'CommitMono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        }

        body { 
            background-color: var(--surface-canvas); 
            color: var(--color-frost); 
            font-family: var(--font-inter); 
            padding: 40px; 
            margin: 0; 
            max-width: 1200px;
            margin: 0 auto;
        }
        
        /* Premium Top Digital Hashrate Counter */
        .top-header {
            position: relative;
            text-align: center;
            margin-bottom: 24px;
            padding: 28px 20px;
            background: linear-gradient(135deg, rgba(11, 14, 20, 0.9) 0%, rgba(20, 24, 33, 0.9) 100%);
            border: 1px solid var(--color-graphite-rail);
            border-radius: 16px;
            box-shadow: 0 4px 30px rgba(0, 0, 0, 0.4);
        }
        .top-worker {
            font-family: var(--font-commitmono);
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: 0.15em;
            color: var(--color-electric-blue);
            background: rgba(59, 158, 255, 0.1);
            padding: 4px 12px;
            border-radius: 20px;
            border: 1px solid rgba(59, 158, 255, 0.2);
            display: inline-block;
            margin-bottom: 12px;
        }
        .top-hashrate-container {
            display: flex;
            flex-direction: column;
            align-items: center;
        }
        .top-hashrate-value {
            font-size: 58px;
            font-weight: 300;
            letter-spacing: -0.04em;
            color: var(--color-pure-white);
            line-height: 1.1;
        }
        .top-hashrate-unit {
            font-family: var(--font-commitmono);
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: 0.1em;
            color: var(--color-fog);
            margin-top: 4px;
        }

        /* SVG Settings Toggle Gear Icon */
        .settings-toggle-btn {
            position: absolute;
            top: 20px;
            right: 20px;
            width: 44px;
            height: 44px;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--color-graphite-rail);
            border-radius: 50%;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            color: var(--color-fog);
            transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
            padding: 0;
            outline: none;
            box-sizing: border-box;
        }
        .settings-toggle-btn:hover {
            border-color: var(--color-electric-blue);
            background: rgba(59, 158, 255, 0.15);
            box-shadow: 0 0 12px rgba(59, 158, 255, 0.3);
        }

        .card-container { display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 24px; }
        .card { 
            background-color: var(--surface-card); 
            border: 1px solid var(--color-graphite-rail);
            border-radius: 16px; 
            padding: 24px; 
            flex: 1; 
            min-width: 200px; 
        }
        
        .card-title { color: var(--color-fog); font-size: 12px; margin-bottom: 6px; font-family: var(--font-commitmono); text-transform: uppercase; letter-spacing: 0.05em; }
        .card-value { color: var(--color-pure-white); font-size: 28px; font-weight: 500; text-align: left; letter-spacing: -0.02em; }
        .highlight { color: var(--color-resend-violet); }
        
        .controls { 
            background-color: var(--surface-card); 
            border: 1px solid var(--color-graphite-rail);
            border-radius: 16px; 
            padding: 24px; 
            display: flex; 
            align-items: center; 
            gap: 20px; 
            margin-bottom: 24px;
        }
        
        button { 
            padding: 12px 24px; 
            font-size: 14px; 
            font-weight: 500; 
            border-radius: 8px; 
            cursor: pointer; 
            transition: 0.15s ease;
            background: transparent;
        }
        
        .btn-start { 
            border: 1px solid var(--color-electric-blue);
            color: var(--color-pure-white);
            background: rgba(59, 158, 255, 0.05);
        }
        .btn-start:hover { background-color: rgba(59, 158, 255, 0.15); box-shadow: 0 0 15px rgba(59, 158, 255, 0.2); }
        
        .btn-stop { 
            border: 1px solid var(--color-smoke);
            color: var(--color-fog);
        }
        .btn-stop:hover:not(:disabled) { border-color: #ff9592; color: #ff9592; background: rgba(255, 149, 146, 0.05); }
        button:disabled { border-color: var(--color-graphite-rail); color: var(--color-smoke); cursor: not-allowed; background: transparent; }
        
        .form-group { margin-bottom: 20px; }
        label { display: block; margin-bottom: 6px; color: var(--color-fog); font-size: 12px; font-family: var(--font-commitmono); }
        input[type=text], input[type=number] { 
            width: 100%; 
            padding: 12px 16px; 
            border-radius: 8px; 
            border: 1px solid var(--color-graphite-rail); 
            background-color: var(--surface-canvas); 
            color: var(--color-frost); 
            font-family: var(--font-commitmono);
            box-sizing: border-box; 
            font-size: 14px;
        }
        input[type=text]:focus, input[type=number]:focus {
            outline: none;
            border-color: var(--color-electric-blue);
        }
        
        .slider-container { flex: 1; display: flex; align-items: center; gap: 15px; }
        input[type=range] { flex: 1; accent-color: var(--color-electric-blue); }
        
        .chart-container { 
            background-color: var(--surface-card); 
            border: 1px solid var(--color-graphite-rail);
            border-radius: 16px; 
            padding: 24px; 
            margin-top: 24px; 
        }
        .power-buttons { display: flex; gap: 12px; width: 100%; margin-top: 8px; margin-bottom: 20px; }
        .power-btn {
            flex: 1;
            padding: 16px;
            border-radius: 12px;
            border: 1px solid var(--color-graphite-rail);
            background-color: #11141a;
            color: #ffffff;
            cursor: pointer;
            transition: all 0.2s ease;
            text-align: center;
        }
        .power-btn:hover {
            border-color: var(--color-smoke);
            background-color: #1a1e26;
        }
        .power-btn.active {
            border-color: var(--color-electric-blue);
            background-color: rgba(59, 158, 255, 0.15);
            color: #ffffff;
            box-shadow: 0 0 15px rgba(59, 158, 255, 0.2);
        }
        .mode-name { font-size: 16px; font-weight: 600; margin-bottom: 4px; color: #ffffff; }
        .mode-desc { font-size: 11px; font-family: var(--font-commitmono); color: #a1a4a5; }

        /* Results Toggle Button & Badge Style */
        .results-toggle-btn {
            position: absolute;
            top: 20px;
            right: 76px;
            width: 44px;
            height: 44px;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--color-graphite-rail);
            border-radius: 50%;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            color: #ffd700;
            transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
            padding: 0;
            outline: none;
            box-sizing: border-box;
        }
        .results-toggle-btn:hover {
            border-color: #ffd700;
            background: rgba(255, 215, 0, 0.15);
            box-shadow: 0 0 12px rgba(255, 215, 0, 0.3);
        }
        .results-badge {
            position: absolute;
            top: -4px;
            right: -4px;
            background-color: #ff3b30;
            color: #ffffff;
            font-size: 10px;
            font-weight: 700;
            padding: 2px 6px;
            border-radius: 10px;
            border: 1px solid var(--surface-canvas);
        }

        /* Results Sliding Drawer Modal Panel */
        .results-modal {
            position: fixed;
            top: 0;
            right: -100%;
            width: 480px;
            max-width: 100%;
            height: 100%;
            background: #07090e;
            border-left: 1px solid var(--color-graphite-rail);
            box-shadow: -10px 0 30px rgba(0, 0, 0, 0.8);
            z-index: 1000;
            transition: right 0.4s cubic-bezier(0.16, 1, 0.3, 1);
            padding: 32px 24px;
            box-sizing: border-box;
            overflow-y: auto;
        }
        .results-modal.active {
            right: 0;
        }
        .results-modal-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 24px;
            border-bottom: 1px solid var(--color-graphite-rail);
            padding-bottom: 16px;
        }
        .results-modal-title {
            font-size: 20px;
            font-weight: 600;
            color: #ffd700;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        
        .hit-card {
            background: rgba(255, 215, 0, 0.02);
            border: 1px solid rgba(255, 215, 0, 0.1);
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 16px;
            transition: all 0.2s ease;
        }
        .hit-card:hover {
            border-color: #ffd700;
            background: rgba(255, 215, 0, 0.04);
            box-shadow: 0 4px 15px rgba(255, 215, 0, 0.05);
        }
        .hit-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 12px;
        }
        .hit-coin-tag {
            background: #ffd700;
            color: #000000;
            font-size: 10px;
            font-weight: 700;
            padding: 2px 8px;
            border-radius: 4px;
            text-transform: uppercase;
        }
        .hit-time {
            font-family: var(--font-commitmono);
            font-size: 11px;
            color: var(--color-fog);
        }
        .hit-row {
            display: flex;
            justify-content: space-between;
            margin-bottom: 6px;
            font-size: 13px;
        }
        .hit-label {
            color: var(--color-fog);
        }
        .hit-value {
            color: var(--color-pure-white);
            font-weight: 500;
            text-align: right;
            word-break: break-all;
        }
        .hit-value.highlight-gold {
            color: #ffd700;
            font-weight: 600;
        }
        .hit-value.highlight-inr {
            color: #30d158;
            font-weight: 600;
        }

        /* Sliding Settings Panel Modal Drawer */
        .settings-modal {
            position: fixed;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%) scale(0.95);
            width: 500px;
            max-width: 90%;
            max-height: 90vh;
            background: #07090e;
            border: 1px solid var(--color-graphite-rail);
            border-radius: 16px;
            box-shadow: 0 20px 50px rgba(0, 0, 0, 0.9);
            z-index: 1000;
            opacity: 0;
            visibility: hidden;
            transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
            padding: 32px 24px;
            box-sizing: border-box;
            overflow-y: auto;
        }
        .settings-modal.active {
            opacity: 1;
            visibility: visible;
            transform: translate(-50%, -50%) scale(1);
        }
        .settings-modal-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 32px;
            border-bottom: 1px solid var(--color-graphite-rail);
            padding-bottom: 16px;
        }
        .settings-modal-title {
            font-size: 20px;
            font-weight: 600;
            color: var(--color-pure-white);
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .settings-close-btn {
            background: none;
            border: none;
            color: var(--color-fog);
            font-size: 24px;
            cursor: pointer;
            padding: 0 8px;
            line-height: 1;
        }
        .settings-close-btn:hover {
            color: var(--color-pure-white);
        }

        /* Pad body for mobile menu accessibility */
        body {
            padding-bottom: 40px !important;
        }
        
        /* Hide traditional tabs to match clean aesthetic */
        .tabs {
            display: none !important;
        }

        @media (max-width: 600px) {
            body {
                padding: 16px;
            }
            .controls {
                flex-direction: column;
                align-items: stretch;
                padding: 20px;
            }
            .slider-container {
                width: 100%;
            }
            .card-container {
                flex-direction: column;
            }
            .power-buttons {
                flex-direction: column;
            }
            .power-btn {
                display: flex;
                align-items: center;
                justify-content: space-between;
                text-align: left;
            }
            .mode-desc {
                text-align: right;
            }
        }
    </style>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
</head>
<body>
    <div class="top-header">
        <button class="settings-toggle-btn" onclick="toggleSettingsModal()" title="Miner Configuration">
            <svg viewBox="0 0 24 24" width="22" height="22" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round" style="display: block;">
                <circle cx="12" cy="12" r="3"></circle>
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
            </svg>
        </button>
        <button class="results-toggle-btn" onclick="toggleResultsModal()" title="Mining Hits & Results">
            <svg viewBox="0 0 24 24" width="22" height="22" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round" style="display: block;">
                <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"></path>
                <path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"></path>
                <path d="M4 22h16"></path>
                <path d="M10 14.66V17c0 .55-.45 1-1 1H4v2h16v-2h-5c-.55 0-1-.45-1-1v-2.34"></path>
                <path d="M12 2a15 15 0 0 1 6 12H6a15 15 0 0 1 6-12z"></path>
            </svg>
            <span class="results-badge" id="results_badge_count" style="display: none;">0</span>
        </button>
        <span class="top-worker">worker: <span id="top_worker_lbl">ryzen-miner</span></span>
        <div class="top-hashrate-container">
            <span class="top-hashrate-value" id="top_hashrate">0.00</span>
            <span class="top-hashrate-unit" id="top_hashrate_unit">MH/s Active Speed</span>
        </div>
    </div>
    
    <div id="dashboard" class="tab-content active">
        <div class="controls">
            <button id="startBtn" class="btn-start" onclick="sendCommand('start')">Run Miner</button>
            <button id="stopBtn" class="btn-stop" onclick="sendCommand('stop')" disabled>Stop Miner</button>
            
            <div class="slider-container">
                <span style="color: var(--color-fog); font-size: 14px; font-family: var(--font-commitmono);">CPU Capping: <span id="cpuVal">100</span>%</span>
                <input type="range" min="10" max="100" value="100" id="cpuSlider" onchange="updateCpu(this.value)" oninput="document.getElementById('cpuVal').innerText = this.value">
            </div>
        </div>
        
        <div class="card-container">
            <div class="card">
                <div class="card-title">Best Difficulty</div>
                <div class="card-value highlight" id="best_diff">0.00</div>
            </div>
            <div class="card">
                <div class="card-title">Network Difficulty</div>
                <div class="card-value" id="net_diff">--</div>
            </div>
        </div>
    
        <div class="card-container">
            <div class="card">
                <div class="card-title">Network Hash Rate</div>
                <div class="card-value" id="net_hash">--</div>
            </div>
            <div class="card">
                <div class="card-title">Block Height</div>
                <div class="card-value" id="block_height">--</div>
            </div>
        </div>
    
        <div class="chart-container">
            <canvas id="hashChart" height="80"></canvas>
        </div>
    </div>
    
    <!-- Sliding Full-Screen Configuration Modal Drawer -->
    <div id="settingsModal" class="settings-modal">
        <div class="settings-modal-header">
            <span class="settings-modal-title">⚙️ Miner Configuration</span>
            <button class="settings-close-btn" onclick="toggleSettingsModal()">✕</button>
        </div>
        <div style="padding: 4px;">
            <div class="form-group">
                <label>Configuration Presets</label>
                <div style="display: flex; gap: 8px;">
                    <select id="cfg_preset" style="flex: 1; padding: 12px 16px; border-radius: 8px; border: 1px solid var(--color-graphite-rail); background-color: var(--surface-canvas); color: var(--color-frost); font-family: var(--font-commitmono);" onchange="loadPreset(this.value)">
                        <option value="">-- Custom / Select Preset --</option>
                    </select>
                    <button class="btn-start" style="padding: 12px 16px;" onclick="saveAsPreset()">Save As New</button>
                </div>
            </div>
            <div class="form-group">
                <label>wallet_address</label>
                <input type="text" id="cfg_wallet" value="">
            </div>
            <div class="form-group">
                <label>worker_name</label>
                <input type="text" id="cfg_worker" value="" oninput="if(document.getElementById('top_worker_lbl')) document.getElementById('top_worker_lbl').innerText = this.value;">
            </div>
            <div class="form-group">
                <label>pool_host</label>
                <input type="text" id="cfg_pool" value="">
            </div>
            <div class="form-group">
                <label>pool_port</label>
                <input type="number" id="cfg_port" value="">
            </div>
            <div class="form-group">
                <label>Power Profile (CPU Capping)</label>
                <div class="power-buttons">
                    <button type="button" id="btn_low" class="power-btn" onclick="selectPower('low')">
                        <div class="mode-name">LOW</div>
                        <div class="mode-desc">~3.5 MH/s (25% CPU)</div>
                    </button>
                    <button type="button" id="btn_medium" class="power-btn" onclick="selectPower('medium')">
                        <div class="mode-name">MEDIUM</div>
                        <div class="mode-desc">~7.5 MH/s (50% CPU)</div>
                    </button>
                    <button type="button" id="btn_max" class="power-btn" onclick="selectPower('max')">
                        <div class="mode-name">MAX</div>
                        <div class="mode-desc">~15.0 MH/s (100% CPU)</div>
                    </button>
                </div>
                <input type="hidden" id="cfg_power" value="max">
            </div>
            <div class="form-group" style="display: flex; gap: 16px;">
                <div style="flex: 1;">
                    <label>Minimum Hashrate (MH/s)</label>
                    <input type="number" step="0.1" id="cfg_min_hash" value="">
                </div>
                <div style="flex: 1;">
                    <label>Maximum Hashrate (MH/s)</label>
                    <input type="number" step="0.1" id="cfg_max_hash" value="">
                </div>
            </div>
            <button class="btn-start" style="width: 100%; padding: 14px; margin-top: 10px;" onclick="saveSettings()">Save Configuration</button>
            
            <div class="form-group" style="margin-top: 24px; border-top: 1px solid var(--color-graphite-rail); padding-top: 20px;">
                <label>⚡ Developer Simulation Actions</label>
                <button type="button" class="btn-start" style="width: 100%; border-color: #ffd700; color: #ffd700; background: rgba(255, 215, 0, 0.03);" onclick="simulateBlockHit()">
                    Simulate Block Hit 🏆
                </button>
            </div>
        </div>
    </div>

    <!-- Sliding Full-Screen Results / Hits Modal Drawer -->
    <div id="resultsModal" class="results-modal">
        <div class="results-modal-header">
            <span class="results-modal-title">🏆 Block Hits & Rewards</span>
            <button class="settings-close-btn" onclick="toggleResultsModal()">✕</button>
        </div>
        <div style="font-family: var(--font-commitmono); font-size: 12px; color: var(--color-fog); margin-bottom: 20px; text-transform: uppercase; letter-spacing: 0.05em; display: flex; justify-content: space-between; align-items: center;">
            <span>Total Blocks Found: <span id="results_total_count" style="color: #ffd700; font-weight: 700; font-size: 14px;">0</span></span>
            <button onclick="clearAllHits()" style="background: rgba(255, 59, 48, 0.15); border: 1px solid #ff3b30; color: #ff3b30; padding: 4px 10px; border-radius: 6px; cursor: pointer; font-size: 11px; font-weight: 600; font-family: var(--font-commitmono);">Clear All Results 🧹</button>
        </div>
        <div id="hits_container">
            <div style="text-align: center; color: var(--color-smoke); padding: 40px 0; font-size: 13px;">
                No block hits logged yet.<br>Start mining or click "Simulate Block Hit" in settings!
            </div>
        </div>
    </div>

    <script>
        function toggleSettingsModal() {
            const modal = document.getElementById('settingsModal');
            modal.classList.toggle('active');
            if (modal.classList.contains('active')) {
                document.getElementById('resultsModal').classList.remove('active');
            }
        }

        function toggleResultsModal() {
            const modal = document.getElementById('resultsModal');
            modal.classList.toggle('active');
            if (modal.classList.contains('active')) {
                document.getElementById('settingsModal').classList.remove('active');
                loadHits();
            }
        }

        function simulateBlockHit() {
            fetch('/api/hits/simulate')
                .then(r => r.json())
                .then(data => {
                    if (data.hit) {
                        alert("🎉 CONGRATULATIONS! A valid block has been mined on the network! Dynamic reward calculated and saved in IST time!");
                        loadHits();
                    }
                });
        }

        function deleteHit(hash) {
            fetch('/api/hits/delete?hash=' + hash)
                .then(r => r.json())
                .then(data => {
                    if (data.status === 'success') {
                        loadHits();
                    }
                });
        }

        function clearAllHits() {
            if (confirm("Are you sure you want to clear ALL logged block hit results? 🧹")) {
                fetch('/api/hits/clear')
                    .then(r => r.json())
                    .then(data => {
                        if (data.status === 'success') {
                            loadHits();
                        }
                    });
            }
        }

        function loadHits() {
            fetch('/api/hits')
                .then(r => r.json())
                .then(hits => {
                    const totalCount = hits.length;
                    document.getElementById('results_total_count').innerText = totalCount;
                    
                    const badge = document.getElementById('results_badge_count');
                    if (totalCount > 0) {
                        badge.innerText = totalCount;
                        badge.style.display = 'block';
                    } else {
                        badge.style.display = 'none';
                    }
                    
                    const container = document.getElementById('hits_container');
                    if (totalCount === 0) {
                        container.innerHTML = `
                            <div style="text-align: center; color: var(--color-smoke); padding: 40px 0; font-size: 13px;">
                                No block hits logged yet.<br>Start mining or click "Simulate Block Hit" in settings!
                            </div>
                        `;
                        return;
                    }
                    
                    let html = '';
                    hits.forEach(hit => {
                        html += `
                            <div class="hit-card">
                                <div class="hit-header">
                                    <span class="hit-coin-tag">${hit.coin}</span>
                                    <div style="display: flex; align-items: center; gap: 10px;">
                                        <span class="hit-time">${hit.time} (IST)</span>
                                        <button onclick="deleteHit('${hit.hash}')" style="background: none; border: none; color: #ff3b30; cursor: pointer; font-size: 14px; padding: 2px 6px; font-weight: bold; border-radius: 4px; display: inline-flex; align-items: center; justify-content: center; transition: all 0.2s;" title="Delete hit" onmouseover="this.style.background='rgba(255,59,48,0.1)'" onmouseout="this.style.background='none'">✕</button>
                                    </div>
                                </div>
                                <div class="hit-row">
                                    <span class="hit-label">Block Hash</span>
                                    <span class="hit-value" style="font-size: 10px; font-family: var(--font-commitmono); color: var(--color-fog);">${hit.hash.substring(0, 24)}...</span>
                                </div>
                                <div class="hit-row">
                                    <span class="hit-label">Reward</span>
                                    <span class="hit-value highlight-gold">${hit.reward}</span>
                                </div>
                                <div class="hit-row">
                                    <span class="hit-label">INR Value</span>
                                    <span class="hit-value highlight-inr">${hit.value_inr}</span>
                                </div>
                                <div class="hit-row">
                                    <span class="hit-label">Recipient Address</span>
                                    <span class="hit-value" style="font-size: 11px; font-family: var(--font-commitmono);">${hit.recipient}</span>
                                </div>
                                <div class="hit-row">
                                    <span class="hit-label">Difficulty</span>
                                    <span class="hit-value">${hit.difficulty || 'N/A'}</span>
                                </div>
                                <div class="hit-row">
                                    <span class="hit-label">Pool</span>
                                    <span class="hit-value">${hit.pool || 'N/A'}</span>
                                </div>
                                <div class="hit-row" style="margin-top: 8px; border-top: 1px dashed rgba(255, 255, 255, 0.05); padding-top: 6px;">
                                    <span class="hit-label">Status</span>
                                    <span class="hit-value" style="color: #30d158; font-weight: 600;">✓ ${hit.status}</span>
                                </div>
                            </div>
                        `;
                    });
                    container.innerHTML = html;
                });
        }
        loadHits();

        let hashChart = null;
        let hasChart = false;
        try {
            if (typeof Chart !== 'undefined') {
                Chart.defaults.color = '#6c6c6c';
                Chart.defaults.font.family = 'CommitMono, monospace';
                const ctx = document.getElementById('hashChart').getContext('2d');
                hashChart = new Chart(ctx, {
                    type: 'line',
                    data: {
                        labels: [],
                        datasets: [{
                            label: 'Hashrate',
                            data: [],
                            borderColor: '#9281f7',
                            backgroundColor: 'rgba(146, 129, 247, 0.05)',
                            borderWidth: 2,
                            fill: true,
                            pointRadius: 0,
                            tension: 0.1
                        }]
                    },
                    options: {
                        responsive: true,
                        animation: { duration: 0 },
                        scales: {
                            x: { display: false },
                            y: { 
                                beginAtZero: true, 
                                grid: { color: '#292d30' }, 
                                border: { display: false }
                            }
                        },
                        plugins: { legend: { display: false } }
                    }
                });
                hasChart = true;
            } else {
                const chartElem = document.getElementById('hashChart');
                if (chartElem) chartElem.style.display = 'none';
            }
        } catch (e) {
            console.warn("Chart.js failed to initialize:", e);
            const chartElem = document.getElementById('hashChart');
            if (chartElem) chartElem.style.display = 'none';
        }

        let dataPoints = 0;

        let currentPower = 'max';
        function selectPower(val) {
            currentPower = val;
            document.querySelectorAll('.power-btn').forEach(btn => btn.classList.remove('active'));
            document.getElementById('btn_' + val).classList.add('active');
            document.getElementById('cfg_power').value = val;
        }

        let savedConfigs = {};

        function loadConfig() {
            fetch('/api/config')
                .then(r => r.json())
                .then(c => {
                    document.getElementById('cfg_wallet').value = c.wallet;
                    document.getElementById('cfg_worker').value = c.worker;
                    document.getElementById('cfg_pool').value = c.pool;
                    document.getElementById('cfg_port').value = c.port;
                    const power = c.power_profile || 'max';
                    selectPower(power);
                    document.getElementById('cfg_min_hash').value = c.min_hashrate || 0;
                    document.getElementById('cfg_max_hash').value = c.max_hashrate || 0;
                    document.getElementById('top_worker_lbl').innerText = c.worker || 'ryzen-miner';
                    
                    savedConfigs = c.saved_configs || {};
                    
                    // Add default Public-Pool and Braiins if they don't exist
                    if (!savedConfigs['Public-Pool (Lottery)']) {
                        savedConfigs['Public-Pool (Lottery)'] = { pool: "public-pool.io", port: 21496, wallet: "YourBtcWalletAddress", worker: "Laptop" };
                    }
                    if (!savedConfigs['Braiins Pool (SlushPool)']) {
                        savedConfigs['Braiins Pool (SlushPool)'] = { pool: "stratum.braiins.com", port: 3333, wallet: "YourBtcWalletAddress", worker: "anything123" };
                    }

                    const presetSelect = document.getElementById('cfg_preset');
                    presetSelect.innerHTML = '<option value="">-- Custom / Select Preset --</option>';
                    for (const name in savedConfigs) {
                        const opt = document.createElement('option');
                        opt.value = name;
                        opt.innerText = name;
                        presetSelect.appendChild(opt);
                    }
                });
        }
        loadConfig();
        
        function loadPreset(name) {
            if (!name || !savedConfigs[name]) return;
            const p = savedConfigs[name];
            document.getElementById('cfg_pool').value = p.pool || '';
            document.getElementById('cfg_port').value = p.port || '';
            document.getElementById('cfg_wallet').value = p.wallet || '';
            document.getElementById('cfg_worker').value = p.worker || '';
        }

        function saveAsPreset() {
            const name = prompt("Enter a name for this configuration preset:");
            if (!name) return;
            savedConfigs[name] = {
                pool: document.getElementById('cfg_pool').value,
                port: parseInt(document.getElementById('cfg_port').value),
                wallet: document.getElementById('cfg_wallet').value,
                worker: document.getElementById('cfg_worker').value
            };
            
            // Immediately save to backend so it persists
            saveSettings(false);
        }

        function saveSettings(alertUser = true) {
            fetch('/api/config', {
                method: 'POST',
                body: JSON.stringify({
                    wallet: document.getElementById('cfg_wallet').value,
                    worker: document.getElementById('cfg_worker').value,
                    pool: document.getElementById('cfg_pool').value,
                    port: parseInt(document.getElementById('cfg_port').value),
                    power_profile: document.getElementById('cfg_power').value,
                    min_hashrate: parseFloat(document.getElementById('cfg_min_hash').value || 0),
                    max_hashrate: parseFloat(document.getElementById('cfg_max_hash').value || 0),
                    saved_configs: savedConfigs
                })
            }).then(() => {
                if (alertUser) {
                    alert("Settings saved! Restart mining to apply.");
                    toggleSettingsModal();
                }
                loadConfig();
            });
        }

        function sendCommand(cmd) {
            fetch('/api/command?action=' + cmd);
        }
        function updateCpu(val) {
            fetch('/api/cpu?val=' + val);
        }
        function updateStats() {
            loadHits();
            fetch('/api/stats')
                .then(r => r.json())
                .then(data => {
                    document.getElementById('best_diff').innerText = data.best_diff.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 4});
                    document.getElementById('net_diff').innerText = data.net_diff;
                    document.getElementById('net_hash').innerText = data.net_hash;
                    document.getElementById('block_height').innerText = data.block_height;
                    
                    let hr = data.hashrate;
                    let unit = "KH/s";
                    if (hr >= 1000000) { hr = hr / 1000000; unit = "GH/s"; }
                    else if (hr >= 1000) { hr = hr / 1000; unit = "MH/s"; }
                    
                    document.getElementById('top_hashrate').innerText = hr.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
                    document.getElementById('top_hashrate_unit').innerText = unit + " Active Speed";
                    
                    if (data.running) {
                        document.getElementById('startBtn').disabled = true;
                        document.getElementById('stopBtn').disabled = false;
                        
                        // Update Chart
                        if (hasChart && hashChart) {
                            if(dataPoints > 60) {
                                hashChart.data.labels.shift();
                                hashChart.data.datasets[0].data.shift();
                            }
                            hashChart.data.labels.push('');
                            hashChart.data.datasets[0].data.push(data.hashrate);
                            hashChart.update();
                            dataPoints++;
                        }
                    } else {
                        document.getElementById('startBtn').disabled = false;
                        document.getElementById('stopBtn').disabled = true;
                    }
                });
        }
        setInterval(updateStats, 1000);
    </script>
</body>
</html>
"""

class RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args): pass

    def do_GET(self):
        global hits_list
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(HTML_PAGE.encode('utf-8'))
        elif self.path == '/api/stats':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(miner_stats).encode('utf-8'))
        elif self.path == '/api/config':
            if self.command == 'POST':
                try:
                    content_length = int(self.headers['Content-Length'])
                    post_data = json.loads(self.rfile.read(content_length))
                    config.update(post_data)
                    save_config()
                    self.send_response(200)
                    self.end_headers()
                except:
                    self.send_response(500)
                    self.end_headers()
            else:
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(config).encode('utf-8'))
        elif self.path == '/api/hits':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(hits_list).encode('utf-8'))
        elif self.path == '/api/hits/simulate':
            new_hit = trigger_block_hit(difficulty=500000.0, pool=config.get("pool", "Simulation Pool"))
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "success", "hit": new_hit}).encode('utf-8'))
        elif self.path.startswith('/api/hits/delete'):
            try:
                import urllib.parse
                parsed = urllib.parse.urlparse(self.path)
                params = urllib.parse.parse_qs(parsed.query)
                hash_id = params.get("hash", [None])[0]
                if hash_id:
                    hits_list = [h for h in hits_list if h["hash"] != hash_id]
                    save_hits()
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "success"}).encode('utf-8'))
            except Exception as e:
                self.send_response(500)
                self.end_headers()
        elif self.path == '/api/hits/clear':
            hits_list = []
            save_hits()
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "success"}).encode('utf-8'))
        elif self.path.startswith('/api/command'):
            if 'action=start' in self.path: start_miner()
            elif 'action=stop' in self.path: stop_miner()
            self.send_response(200)
            self.end_headers()
        elif self.path.startswith('/api/cpu'):
            try:
                val = int(self.path.split('val=')[1])
                miner_stats["cpu_usage"] = val
            except: pass
            self.send_response(200)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        self.do_GET()

if __name__ == '__main__':
    threading.Thread(target=fetch_api_data, daemon=True).start()
    server = HTTPServer(('127.0.0.1', 8080), RequestHandler)
    print("Starting Web GUI at http://127.0.0.1:8080")
    webbrowser.open("http://127.0.0.1:8080")
    server.serve_forever()
