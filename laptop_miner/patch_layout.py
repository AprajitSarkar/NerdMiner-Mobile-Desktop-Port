import re

with open("laptop_gui.py", "r") as f:
    html = f.read()

# Replace body CSS
html = html.replace("""        body { 
            background-color: var(--surface-canvas); 
            color: var(--color-frost); 
            font-family: var(--font-inter); 
            padding: 40px; 
            margin: 0; 
            max-width: 1200px;
            margin: 0 auto;
        }""", """        body { 
            background-color: var(--surface-canvas); 
            color: var(--color-frost); 
            font-family: var(--font-inter); 
            padding: 40px; 
            margin: 0; 
        }
        .app-wrapper {
            display: grid;
            grid-template-columns: 1fr;
            gap: 24px;
            max-width: 1400px;
            margin: 0 auto;
        }
        @media (min-width: 900px) {
            .app-wrapper {
                grid-template-columns: 400px 1fr;
            }
        }
        .settings-panel {
            background-color: var(--surface-card);
            border: 1px solid var(--color-graphite-rail);
            border-radius: 16px;
            padding: 32px 24px;
            height: fit-content;
        }
        .main-container {
            display: flex;
            flex-direction: column;
            gap: 24px;
        }""")

# Remove the settings-modal CSS entirely
html = re.sub(r'/\* Settings Modal Panel \*/.*?/\* Premium Top Digital Hashrate Counter \*/', '/* Premium Top Digital Hashrate Counter */', html, flags=re.DOTALL)

# Hide the settings toggle button
html = html.replace('class="settings-toggle-btn"', 'class="settings-toggle-btn" style="display: none;"')

# Change the HTML structure
# We need to find <body> and insert <div class="app-wrapper">
html = html.replace('<body>\n    <div class="top-header">', '<body>\n<div class="app-wrapper">\n    <div id="settingsModal" class="settings-panel">\n        <div class="settings-modal-header">\n            <span class="settings-modal-title">⚙️ Configuration</span>\n        </div>\n        <div class="card" style="border: none; background: transparent; padding: 0;">\n            <div class="form-group">\n                <label>wallet_address</label>\n                <input type="text" id="cfg_wallet" value="">\n            </div>\n            <div class="form-group">\n                <label>worker_name</label>\n                <input type="text" id="cfg_worker" value="" oninput="if(document.getElementById(\'top_worker_lbl\')) document.getElementById(\'top_worker_lbl\').innerText = this.value;">\n            </div>\n            <div class="form-group">\n                <label>pool_host</label>\n                <input type="text" id="cfg_pool" value="">\n            </div>\n            <div class="form-group">\n                <label>pool_port</label>\n                <input type="number" id="cfg_port" value="">\n            </div>\n            <div class="form-group">\n                <label>Power Profile (CPU Capping)</label>\n                <div class="power-buttons">\n                    <button type="button" id="btn_low" class="power-btn" onclick="selectPower(\'low\')">\n                        <div class="mode-name">LOW</div>\n                        <div class="mode-desc">~1.6 MH/s (25% CPU)</div>\n                    </button>\n                    <button type="button" id="btn_medium" class="power-btn" onclick="selectPower(\'medium\')">\n                        <div class="mode-name">MEDIUM</div>\n                        <div class="mode-desc">~3.2 MH/s (50% CPU)</div>\n                    </button>\n                    <button type="button" id="btn_max" class="power-btn" onclick="selectPower(\'max\')">\n                        <div class="mode-name">MAX</div>\n                        <div class="mode-desc">~6.5 MH/s (100% CPU)</div>\n                    </button>\n                </div>\n                <input type="hidden" id="cfg_power" value="max">\n            </div>\n            <div class="form-group" style="display: flex; gap: 16px;">\n                <div style="flex: 1;">\n                    <label>Minimum Hashrate Target (MH/s)</label>\n                    <input type="number" step="0.1" id="cfg_min_hash" value="">\n                </div>\n                <div style="flex: 1;">\n                    <label>Maximum Hashrate Limit (MH/s)</label>\n                    <input type="number" step="0.1" id="cfg_max_hash" value="">\n                </div>\n            </div>\n            <div class="form-group" style="margin-top: 24px; padding: 16px; border: 1px solid var(--color-graphite-rail); border-radius: 12px; background: rgba(146, 129, 247, 0.03);">\n                <div style="display: flex; justify-content: space-between; align-items: center;">\n                    <div>\n                        <label style="font-size: 16px; color: var(--color-pure-white); margin-bottom: 4px;">🚀 Root Performance Boost</label>\n                        <span style="font-size: 11px; color: var(--color-fog); font-family: var(--font-commitmono);">Status: <span id="root_status_lbl" style="color: var(--color-electric-blue); font-weight: bold;">Checking...</span></span>\n                    </div>\n                    <label class="switch">\n                        <input type="checkbox" id="root_boost_toggle" onchange="toggleRootBoost(this.checked)">\n                        <span class="toggle-slider"></span>\n                    </label>\n                </div>\n                <p style="font-size: 11px; color: var(--color-fog); margin-top: 12px; line-height: 1.4;">Only works if the device is rooted (e.g. Waydroid). Locks the CPU governor to maximum performance.</p>\n            </div>\n            <button class="btn-start" style="width: 100%; margin-top: 24px; padding: 16px; font-size: 16px;" onclick="saveSettings()">Save & Apply Settings</button>\n        </div>\n    </div>\n    <div class="main-container">\n    <div class="top-header">')

# Now we must remove the old modal from the bottom
html = re.sub(r'    <!-- Sliding Full-Screen Configuration Modal -->.*?</div>\n    </div>\n    </div>\n', '', html, flags=re.DOTALL)

# Add closing div for app-wrapper before closing body
html = html.replace('</body>', '</div></body>')

with open("laptop_gui.py", "w") as f:
    f.write(html)
