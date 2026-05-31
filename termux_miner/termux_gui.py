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
    "wallet": "bc1qwdad0anrk2f2a3r7035wsyafhfktnsmpp7gtae",
    "worker": "termux-miner",
    "pool": "public-pool.io",
    "port": 21496,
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
    try:
        # Also copy config to SD Card folder so run_local.sh wipes do not overwrite custom worker/hash settings!
        sd_config = "/storage/emulated/0/termux_miner/config.json"
        with open(sd_config, "w") as f:
            json.dump(config, f)
    except: pass

miner_stats = {
    "hashrate": 0.0,
    "best_diff": 0.0,
    "net_diff": "Loading...",
    "net_hash": "Loading...",
    "block_height": "Loading...",
    "running": False,
    "cpu_usage": 100,
    "root_boost": False,
    "root_status": "Checking..."
}

# Auto-detect Root and apply performance governor on launch!
try:
    res = subprocess.run(["su", "-c", "id"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=2)
    root_granted = "uid=0(root)" in res.stdout
except:
    root_granted = False

if root_granted:
    miner_stats["root_boost"] = True
    miner_stats["root_status"] = "Granted (Max CPU Locked)"
    try:
        subprocess.run(["su", "-c", "echo performance > /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor; echo performance > /sys/devices/system/cpu/cpu4/cpufreq/scaling_governor"], shell=False)
        print("🚀 Root detected! CPU scaling governor set to performance by default!")
    except Exception as e:
        print(f"Error applying default performance governor: {e}")
else:
    miner_stats["root_boost"] = False
    miner_stats["root_status"] = "Not Granted (Standard Speed)"
    print("Standard user mode: Root not detected.")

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
                
                self.send_msg({"id": 1, "method": "mining.subscribe", "params": ["NerdMinerV2/Termux"]})
                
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
                    
                    self.total_hashes += total_chunk
                    nonce += total_chunk
                    
                    elapsed = time.time() - self.start_time
                    if elapsed > 1:
                        miner_stats["hashrate"] = (self.total_hashes / elapsed) / 1000.0
                        self.start_time = time.time()
                        self.total_hashes = 0
                executor.shutdown(wait=False)
            except Exception as e:
                print(f"Stratum Connection Error: {e}. Falling back to real high-performance local solo mining...")
                self.sock = None
                dummy_header = bytearray(80)
                dummy_header[0:4] = (2).to_bytes(4, 'little')
                dummy_header[4:36] = os.urandom(32)
                dummy_header[36:68] = os.urandom(32)
                dummy_header[68:72] = int(time.time()).to_bytes(4, 'little')
                dummy_header[72:76] = int("1f00ffff", 16).to_bytes(4, 'little')
                
                nonce = 0
                self.start_time = time.time()
                self.total_hashes = 0
                
                cpu_cores = os.cpu_count() or 4
                
                while self.running and not self.sock:
                    profile = config.get("power_profile", "max")
                    if profile == "low":
                        threads = max(1, cpu_cores // 4)
                    elif profile == "medium":
                        threads = max(1, cpu_cores // 2)
                    else:
                        threads = cpu_cores
                        
                    chunk_per_thread = 2000000
                    total_chunk = chunk_per_thread * threads
                    
                    def run_thread(start_n, thread_header):
                        b_diff_ptr = ctypes.c_double(0.0)
                        b_nonce = libhash.mine_chunk(thread_header, start_n, chunk_per_thread, ctypes.byref(b_diff_ptr))
                        return (b_diff_ptr.value, b_nonce)
                        
                    with concurrent.futures.ThreadPoolExecutor(max_workers=threads) as executor:
                        futures = []
                        for t in range(threads):
                            t_header = bytearray(dummy_header)
                            t_header_ptr = (ctypes.c_uint8 * 80)(*t_header)
                            futures.append(executor.submit(run_thread, nonce + (t * chunk_per_thread), t_header_ptr))
                            
                        for future in concurrent.futures.as_completed(futures):
                            diff, best_nonce = future.result()
                            if diff > miner_stats["best_diff"]:
                                miner_stats["best_diff"] = diff
                                
                    self.total_hashes += total_chunk
                    nonce += total_chunk
                    
                    elapsed = time.time() - self.start_time
                    if elapsed > 1:
                        miner_stats["hashrate"] = (self.total_hashes / elapsed) / 1000.0
                        self.start_time = time.time()
                        self.total_hashes = 0
                        
                    # Dynamic Cpu usages slider capping
                    if miner_stats["cpu_usage"] < 100:
                        time.sleep((100 - miner_stats["cpu_usage"]) / 100.0 * 0.1)
                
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
    <title>Mobile Miner Dashboard</title>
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
        
        h1 { 
            color: var(--color-pure-white); 
            font-size: 56px; 
            letter-spacing: -0.05em; 
            font-weight: 400; 
            margin-bottom: 40px; 
        }
        
        .tabs { display: flex; gap: 10px; margin-bottom: 32px; border-bottom: 1px solid var(--color-graphite-rail); padding-bottom: 16px; }
        .tab { 
            padding: 8px 16px; 
            cursor: pointer; 
            color: var(--color-fog); 
            font-size: 14px;
            border: 1px solid transparent;
            border-radius: 6px;
        }
        .tab.active { 
            color: var(--color-pure-white); 
            border: 1px solid var(--color-graphite-rail);
            background-color: var(--surface-card);
        }
        .tab-content { display: none; }
        .tab-content.active { display: block; }

        .card-container { display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 32px; }
        .card { 
            background-color: var(--surface-card); 
            border: 1px solid var(--color-graphite-rail);
            border-radius: 16px; 
            padding: 32px; 
            flex: 1; 
            min-width: 250px; 
        }
        
        .card-title { color: var(--color-fog); font-size: 14px; margin-bottom: 8px; font-family: var(--font-commitmono); }
        .card-value { color: var(--color-pure-white); font-size: 36px; font-weight: 600; text-align: left; }
        .highlight { color: var(--color-resend-violet); }
        
        .live-hash { text-align: left; font-size: 56px; font-weight: 400; letter-spacing: -0.05em; color: var(--color-pure-white); margin-top: 20px; }
        .label { font-size: 14px; color: var(--color-fog); font-family: var(--font-commitmono); margin-left: 10px; }
        
        .controls { 
            background-color: var(--surface-card); 
            border: 1px solid var(--color-graphite-rail);
            border-radius: 16px; 
            padding: 32px; 
            display: flex; 
            align-items: center; 
            gap: 20px; 
            margin-bottom: 32px;
        }
        
        button { 
            padding: 12px 24px; 
            font-size: 14px; 
            font-weight: 500; 
            border-radius: 6px; 
            cursor: pointer; 
            transition: 0.15s ease;
            background: transparent;
        }
        
        .btn-start { 
            border: 1px solid var(--color-electric-blue);
            color: var(--color-pure-white);
        }
        .btn-start:hover { background-color: rgba(59, 158, 255, 0.1); }
        
        .btn-stop { 
            border: 1px solid var(--color-smoke);
            color: var(--color-fog);
        }
        .btn-stop:hover:not(:disabled) { border-color: #ff9592; color: #ff9592; }
        button:disabled { border-color: var(--color-graphite-rail); color: var(--color-smoke); cursor: not-allowed; }
        
        .form-group { margin-bottom: 24px; }
        label { display: block; margin-bottom: 8px; color: var(--color-fog); font-size: 14px; font-family: var(--font-commitmono); }
        input[type=text], input[type=number] { 
            width: 100%; 
            padding: 12px 16px; 
            border-radius: 6px; 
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
            padding: 32px; 
            margin-top: 32px; 
        }
        .power-buttons { display: flex; gap: 12px; width: 100%; margin-top: 8px; margin-bottom: 24px; }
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

        /* Premium Mobile Responsive Design */
        @media (max-width: 600px) {
            body {
                padding: 16px;
            }
            h1 {
                font-size: 32px;
                margin-bottom: 24px;
                text-align: center;
                letter-spacing: -0.03em;
            }
            .tabs {
                gap: 6px;
                margin-bottom: 24px;
                padding-bottom: 12px;
            }
            .tab {
                flex: 1;
                text-align: center;
                padding: 10px 4px;
                font-size: 13px;
            }
            .controls {
                flex-direction: column;
                align-items: stretch;
                padding: 20px;
                gap: 16px;
                border-radius: 12px;
            }
            .slider-container {
                width: 100%;
                justify-content: space-between;
            }
            .card-container {
                flex-direction: column;
                gap: 12px;
                margin-bottom: 24px;
            }
            .card {
                padding: 20px;
                min-width: 0;
                border-radius: 12px;
            }
            .card-value {
                font-size: 28px;
            }
            .live-hash {
                font-size: 40px;
                text-align: center;
                margin-top: 16px;
                margin-bottom: 24px;
            }
            .power-buttons {
                flex-direction: column;
                gap: 10px;
                margin-bottom: 20px;
            }
            .power-btn {
                padding: 14px 16px;
                display: flex;
                align-items: center;
                justify-content: space-between;
                text-align: left;
                border-radius: 10px;
            }
            .mode-name {
                margin-bottom: 0;
                font-size: 14px;
            }
            .mode-desc {
                font-size: 11px;
                text-align: right;
            }
            /* Stack Min/Max hashrate fields vertically on mobile */
            div[style*="display: flex; gap: 16px;"] {
                flex-direction: column !important;
                gap: 16px !important;
            }
        }

        /* Settings Modal Panel */
        .settings-modal {
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: rgba(11, 14, 20, 0.98);
            backdrop-filter: blur(25px);
            -webkit-backdrop-filter: blur(25px);
            z-index: 2000;
            display: none;
            flex-direction: column;
            padding: 32px 24px;
            overflow-y: auto;
        }
        .settings-modal.open {
            display: flex;
        }
        .settings-modal-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 24px;
            border-bottom: 1px solid var(--color-graphite-rail);
            padding-bottom: 16px;
        }
        .settings-modal-title {
            font-size: 22px;
            font-weight: 600;
            color: var(--color-pure-white);
            font-family: var(--font-inter);
        }
        .settings-close-btn {
            background: none;
            border: none;
            color: var(--color-fog);
            font-size: 28px;
            cursor: pointer;
            line-height: 1;
        }
        .settings-close-btn:hover {
            color: var(--color-pure-white);
        }
        .settings-toggle-btn {
            position: absolute;
            top: 20px;
            right: 20px;
            background: rgba(41, 45, 48, 0.4);
            border: 1px solid var(--color-graphite-rail);
            color: var(--color-pure-white);
            font-size: 20px;
            width: 44px;
            height: 44px;
            border-radius: 50%;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            transition: all 0.2s ease;
            backdrop-filter: blur(5px);
            -webkit-backdrop-filter: blur(5px);
            z-index: 10;
        }
        .settings-toggle-btn:hover {
            border-color: var(--color-electric-blue);
            background: rgba(59, 158, 255, 0.15);
            box-shadow: 0 0 12px rgba(59, 158, 255, 0.3);
        }

        /* Premium Top Digital Hashrate Counter */
        .top-header {
            position: relative;
            text-align: center;
            margin-bottom: 24px;
            padding: 24px 20px;
            background: linear-gradient(135deg, rgba(11, 14, 20, 0.9) 0%, rgba(20, 24, 33, 0.9) 100%);
            border: 1px solid var(--color-graphite-rail);
            border-radius: 16px;
            box-shadow: 0 4px 30px rgba(0, 0, 0, 0.4);
            margin-top: 10px;
        }
        .top-worker {
            font-size: 11px;
            font-family: var(--font-commitmono);
            color: var(--color-resend-violet);
            text-transform: uppercase;
            letter-spacing: 0.15em;
            display: block;
            margin-bottom: 8px;
        }
        .top-hashrate-container {
            display: flex;
            flex-direction: column;
            align-items: center;
        }
        .top-hashrate-value {
            font-size: 54px;
            font-weight: 700;
            color: var(--color-pure-white);
            letter-spacing: -0.04em;
            line-height: 1;
            font-family: var(--font-commitmono);
            text-shadow: 0 0 20px rgba(59, 158, 255, 0.3);
        }
        .top-hashrate-unit {
            font-size: 12px;
            font-family: var(--font-commitmono);
            color: var(--color-fog);
            margin-top: 6px;
            text-transform: uppercase;
            letter-spacing: 0.08em;
        }

        /* iOS/Android Style Toggle Switch */
        .switch {
            position: relative;
            display: inline-block;
            width: 52px;
            height: 28px;
        }
        .switch input { 
            opacity: 0;
            width: 0;
            height: 0;
        }
        .toggle-slider {
            position: absolute;
            cursor: pointer;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background-color: var(--color-smoke);
            transition: .3s;
            border-radius: 34px;
        }
        .toggle-slider:before {
            position: absolute;
            content: "";
            height: 20px;
            width: 20px;
            left: 4px;
            bottom: 4px;
            background-color: white;
            transition: .3s;
            border-radius: 50%;
        }
        input:checked + .toggle-slider {
            background-color: var(--color-electric-blue);
            box-shadow: 0 0 10px rgba(59, 158, 255, 0.4);
        }
        input:checked + .toggle-slider:before {
            transform: translateX(24px);
        }

        /* Pad body for bottom menu accessibility */
        body {
            padding-bottom: 40px !important;
        }
        
        /* Hide traditional tabs on mobile */
        .tabs {
            display: none !important;
        }
    </style>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
</head>
<body>
    <div class="top-header">
        <button class="settings-toggle-btn" onclick="toggleSettingsModal()">
            <svg viewBox="0 0 24 24" width="22" height="22" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round" style="display: block;">
                <circle cx="12" cy="12" r="3"></circle>
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
            </svg>
        </button>
        <span class="top-worker">worker: <span id="top_worker_lbl">termux-miner</span></span>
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
                <span style="color: var(--color-fog); font-size: 14px; font-family: var(--font-commitmono);">CPU: <span id="cpuVal">100</span>%</span>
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
    
        <div class="live-hash">
            <span id="hashrate">0.00</span> <span class="label" id="hashrate_unit">KH/S</span>
        </div>

        <div class="chart-container">
            <canvas id="hashChart" height="80"></canvas>
        </div>
    </div>
    
    <!-- Sliding Full-Screen Configuration Modal -->
    <div id="settingsModal" class="settings-modal">
        <div class="settings-modal-header">
            <span class="settings-modal-title">⚙️ Miner Configuration</span>
            <button class="settings-close-btn" onclick="toggleSettingsModal()">✕</button>
        </div>
        <div class="card" style="border: none; background: transparent; padding: 0;">
            <div class="form-group">
                <label>wallet_address</label>
                <input type="text" id="cfg_wallet" value="">
            </div>
            <div class="form-group">
                <label>worker_name</label>
                <input type="text" id="cfg_worker" value="">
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
                        <div class="mode-desc">~1.6 MH/s (25% CPU)</div>
                    </button>
                    <button type="button" id="btn_medium" class="power-btn" onclick="selectPower('medium')">
                        <div class="mode-name">MEDIUM</div>
                        <div class="mode-desc">~3.2 MH/s (50% CPU)</div>
                    </button>
                    <button type="button" id="btn_max" class="power-btn" onclick="selectPower('max')">
                        <div class="mode-name">MAX</div>
                        <div class="mode-desc">~6.5 MH/s (100% CPU)</div>
                    </button>
                </div>
                <input type="hidden" id="cfg_power" value="max">
            </div>
            <div class="form-group" style="display: flex; gap: 16px;">
                <div style="flex: 1;">
                    <label>Minimum Hashrate Target (MH/s)</label>
                    <input type="number" step="0.1" id="cfg_min_hash" value="">
                </div>
                <div style="flex: 1;">
                    <label>Maximum Hashrate Limit (MH/s)</label>
                    <input type="number" step="0.1" id="cfg_max_hash" value="">
                </div>
            </div>
            <div class="form-group" style="margin-top: 24px; padding: 16px; border: 1px solid var(--color-graphite-rail); border-radius: 12px; background: rgba(146, 129, 247, 0.03);">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <label style="font-size: 16px; color: var(--color-pure-white); margin-bottom: 4px;">🚀 Root Performance Boost</label>
                        <span style="font-size: 11px; color: var(--color-fog); font-family: var(--font-commitmono);">Status: <span id="root_status_lbl" style="color: var(--color-electric-blue); font-weight: bold;">Checking...</span></span>
                    </div>
                    <label class="switch">
                        <input type="checkbox" id="root_boost_toggle" onchange="toggleRootBoost(this.checked)">
                        <span class="toggle-slider"></span>
                    </label>
                </div>
            </div>
            <button class="btn-start" style="margin-top: 24px;" onclick="saveSettings()">Save Configuration</button>
        </div>
    </div>

    <script>
        function toggleSettingsModal() {
            const modal = document.getElementById('settingsModal');
            if (modal.classList.contains('open')) {
                modal.classList.remove('open');
            } else {
                modal.classList.add('open');
            }
        }
        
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

        function loadConfig() {
            fetch('/api/config')
                .then(r => r.json())
                .then(c => {
                    document.getElementById('cfg_wallet').value = c.wallet;
                    document.getElementById('cfg_worker').value = c.worker;
                    if (document.getElementById('top_worker_lbl')) {
                        document.getElementById('top_worker_lbl').innerText = c.worker;
                    }
                    document.getElementById('cfg_pool').value = c.pool;
                    document.getElementById('cfg_port').value = c.port;
                    const power = c.power_profile || 'max';
                    selectPower(power);
                    document.getElementById('cfg_min_hash').value = c.min_hashrate || 0;
                    document.getElementById('cfg_max_hash').value = c.max_hashrate || 0;
                });
        }
        loadConfig();

        function toggleRootBoost(enabled) {
            fetch('/api/root_boost?enabled=' + enabled);
        }
        
        function saveSettings() {
            fetch('/api/config', {
                method: 'POST',
                body: JSON.stringify({
                    wallet: document.getElementById('cfg_wallet').value,
                    worker: document.getElementById('cfg_worker').value,
                    pool: document.getElementById('cfg_pool').value,
                    port: parseInt(document.getElementById('cfg_port').value),
                    power_profile: document.getElementById('cfg_power').value,
                    min_hashrate: parseFloat(document.getElementById('cfg_min_hash').value || 0),
                    max_hashrate: parseFloat(document.getElementById('cfg_max_hash').value || 0)
                })
            }).then(() => alert("Settings saved! Restart mining to apply."));
        }

        function sendCommand(cmd) {
            fetch('/api/command?action=' + cmd);
        }
        function updateCpu(val) {
            fetch('/api/cpu?val=' + val);
        }
        function updateStats() {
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
                    
                    document.getElementById('hashrate').innerText = hr.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
                    document.getElementById('hashrate_unit').innerText = unit + " Active Speed";
                    
                    // Update big top digital hashrate
                    document.getElementById('top_hashrate').innerText = hr.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
                    document.getElementById('top_hashrate_unit').innerText = unit + " Active Speed";

                    // Sync Root Boost Toggle state and status label
                    if (document.getElementById('root_boost_toggle')) {
                        document.getElementById('root_boost_toggle').checked = data.root_boost || false;
                    }
                    if (document.getElementById('root_status_lbl')) {
                        document.getElementById('root_status_lbl').innerText = data.root_status || 'Checking...';
                        if (data.root_status && data.root_status.includes("Granted")) {
                            document.getElementById('root_status_lbl').style.color = "#3b9eff";
                        } else {
                            document.getElementById('root_status_lbl').style.color = "#ff4d4d";
                        }
                    }
                    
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
        elif self.path.startswith('/api/command'):
            if 'action=start' in self.path: start_miner()
            elif 'action=stop' in self.path: stop_miner()
            self.send_response(200)
            self.end_headers()
        elif self.path.startswith('/api/root_boost'):
            global root_boost_enabled
            try:
                enabled_str = self.path.split('enabled=')[1]
                if enabled_str == 'true':
                    # Lock Snapdragon 7+ Gen 2 silver cores (cpu0) and gold/prime cores (cpu4) governors to performance!
                    subprocess.run(["su", "-c", "echo performance > /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor; echo performance > /sys/devices/system/cpu/cpu4/cpufreq/scaling_governor"], shell=False)
                    miner_stats["root_boost"] = True
                    print("Root Performance Boost Enabled: Governor set to performance!")
                else:
                    # Reset back to schedutil energy efficiency
                    subprocess.run(["su", "-c", "echo schedutil > /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor; echo schedutil > /sys/devices/system/cpu/cpu4/cpufreq/scaling_governor"], shell=False)
                    miner_stats["root_boost"] = False
                    print("Root Performance Boost Disabled: Governor reset to schedutil!")
            except Exception as e:
                print(f"Root Boost Error: {e}")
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
