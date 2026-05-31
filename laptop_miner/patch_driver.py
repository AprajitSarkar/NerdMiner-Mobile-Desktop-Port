import re

with open("src/drivers/displays/es3c28pDisplayDriver.cpp", "r") as f:
    content = f.read()

# Add Wire and Touch state
headers = """#include <Wire.h>
unsigned long lastActivityTime = 0;
bool isDisplayOn = true;

bool checkTouch() {
    Wire.beginTransmission(0x38);
    Wire.write(0x02);
    if (Wire.endTransmission() != 0) return false;
    
    Wire.requestFrom(0x38, 1);
    if (Wire.available()) {
        uint8_t touches = Wire.read();
        return (touches > 0 && touches <= 2);
    }
    return false;
}
"""

content = content.replace("#define WIDTH 320", headers + "\n#define WIDTH 320")

# Init touch
init_code = """
  // Init Touch
  Wire.begin(18, 17);
  lastActivityTime = millis();
"""
content = content.replace("delay(150); // Mandatory power-on delay", "delay(150); // Mandatory power-on delay\n" + init_code)

# Add skip rendering logic
skip_logic = """
  if (!isDisplayOn) return; // Skip rendering to save CPU for mining
"""

content = content.replace("mining_data data = getMiningData(mElapsed);", skip_logic + "\n  mining_data data = getMiningData(mElapsed);")
content = content.replace("clock_data data = getClockData(mElapsed);", skip_logic + "\n  clock_data data = getClockData(mElapsed);")
content = content.replace("coin_data data = getCoinData(mElapsed);", skip_logic + "\n  coin_data data = getCoinData(mElapsed);")

# Wait, BTCPrice uses getClockData too. We can replace in es3c28p_BTCprice specifically if needed, but it's easier to just use regex:
content = re.sub(r'void es3c28p_BTCprice\(unsigned long mElapsed\)\n{', r'void es3c28p_BTCprice(unsigned long mElapsed)\n{\n' + skip_logic, content)

# Led stuff logic for auto-sleep and touch wake
sleep_logic = """
  if (checkTouch()) {
      if (!isDisplayOn) {
          isDisplayOn = true;
          ledcWrite(0, Settings.Brightness);
          hasChangedScreen = true; // Force redraw
      }
      lastActivityTime = currentMillis;
  }
  
  if (isDisplayOn && (currentMillis - lastActivityTime > 15000)) {
      isDisplayOn = false;
      ledcWrite(0, 0); // Turn off backlight
  }
"""

content = content.replace("unsigned long currentMillis = millis();", "unsigned long currentMillis = millis();\n" + sleep_logic)

# Alternate screen state (if button is pressed)
alt_state = """
  lastActivityTime = millis();
  isDisplayOn = !isDisplayOn;
  if (isDisplayOn) {
    ledcWrite(0, Settings.Brightness);
    hasChangedScreen = true;
  } else {
    ledcWrite(0, 0);
  }
"""
content = re.sub(r'void es3c28p_AlternateScreenState\(void\)\n{.*?}', 'void es3c28p_AlternateScreenState(void)\n{\n' + alt_state + '\n}', content, flags=re.DOTALL)

with open("src/drivers/displays/es3c28pDisplayDriver.cpp", "w") as f:
    f.write(content)

