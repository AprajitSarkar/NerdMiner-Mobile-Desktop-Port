#include "displayDriver.h"

#if defined ES3C28P

#include <TFT_eSPI.h>
#include "media/images_320_170.h"
#include "media/images_bottom_320_70.h"
#include "media/myFonts.h"
#include "media/Free_Fonts.h"
#include "version.h"
#include "monitor.h"
#include <WiFi.h>
#include "OpenFontRender.h"
#include <SPI.h>
#include "rotation.h"
#include "drivers/storage/nvMemory.h"
#include "drivers/storage/storage.h"

#include <Wire.h>
unsigned long lastActivityTime = 0;
extern bool isDisplayOn;

extern TaskHandle_t minerTask1;
extern TaskHandle_t minerTask2;

bool checkTouch() {
    pinMode(17, INPUT_PULLUP);
    if (digitalRead(17) == LOW) {
        return true;
    }
    
    // Fallback: poll I2C register 0x02 on FT6336G (0x38) to see if touch is active
    Wire.beginTransmission(0x38);
    Wire.write(0x02);
    if (Wire.endTransmission() == 0) {
        Wire.requestFrom(0x38, 1);
        if (Wire.available()) {
            uint8_t touchPoints = Wire.read();
            if (touchPoints > 0 && touchPoints <= 2) {
                return true;
            }
        }
    }
    return false;
}

#define WIDTH 320
#define HEIGHT 170

extern nvMemory nvMem;

OpenFontRender render;
TFT_eSPI tft = TFT_eSPI();                  // Invoke library, pins defined in platformio.ini
TFT_eSprite background = TFT_eSprite(&tft); // Invoke library sprite

extern monitor_data mMonitor;
extern pool_data pData;
extern DisplayDriver *currentDisplayDriver;
extern bool invertColors; 
extern TSettings Settings;
bool hasChangedScreen = true;

void getChipInfo(void){
  Serial.print("Chip: ");
  Serial.println(ESP.getChipModel());
  Serial.print("ChipRevision: ");
  Serial.println(ESP.getChipRevision());
  Serial.print("Psram size: ");
  Serial.print(ESP.getPsramSize() / 1024);
  Serial.println("KB");
  Serial.print("Flash size: ");
  Serial.print(ESP.getFlashChipSize() / 1024);
  Serial.println("KB");
  Serial.print("CPU frequency: ");
  Serial.print(ESP.getCpuFreqMHz());
  Serial.println("MHz");  
}

void es3c28p_Init(void)
{ 
  delay(150); // Mandatory power-on delay

  // Init Touch RST
  pinMode(18, OUTPUT);
  digitalWrite(18, LOW);
  delay(10);
  digitalWrite(18, HIGH);
  delay(50);
  
  // Init Touch I2C
  Wire.begin(16, 15);
  lastActivityTime = millis();
  tft.init();
  if (nvMem.loadConfig(&Settings))
    {      
      invertColors = Settings.invertColors;           
    }  
  tft.invertDisplay(invertColors);
  tft.setRotation(1);    
  tft.setSwapBytes(true); // Swap the colour byte order when rendering
  if (invertColors) {
    tft.startWrite();
    tft.writecommand(ILI9341_GAMMASET);
    tft.writedata(2);
    delay(120);
    tft.writecommand(ILI9341_GAMMASET); //Gamma curve selected
    tft.writedata(1); 
    tft.endWrite();
  }

  // Extended ILI9341 power sequence to fix black screen issue
  tft.startWrite();
  tft.writecommand(0xCF);
  tft.writedata(0x00); tft.writedata(0x83); tft.writedata(0X30);
  tft.writecommand(0xED);
  tft.writedata(0x64); tft.writedata(0x03); tft.writedata(0X12); tft.writedata(0X81);
  tft.writecommand(0xCB);
  tft.writedata(0x39); tft.writedata(0x2C); tft.writedata(0x00); tft.writedata(0x34); tft.writedata(0x02);
  tft.writecommand(0xF7);
  tft.writedata(0x20);
  tft.writecommand(0xEA);
  tft.writedata(0x00); tft.writedata(0x00);
  tft.endWrite();

  // Configuring screen backlight brightness using ledcontrol channel 0.
  // Using 5000Hz in 8bit resolution, which gives 0-255 possible duty cycle setting.
  ledcSetup(0, 5000, 8);
  ledcAttachPin(TFT_BL, 0);
  ledcWrite(0, Settings.Brightness);
 
  //background.createSprite(WIDTH, HEIGHT); // Background Sprite
  //background.setSwapBytes(true);
  //render.setDrawer(background);  // Link drawing object to background instance (so font will be rendered on background)
  //render.setLineSpaceRatio(0.9); // Espaciado entre texto

  // Load the font and check it can be read OK
  // if (render.loadFont(NotoSans_Bold, sizeof(NotoSans_Bold)))
  if (render.loadFont(DigitalNumbers, sizeof(DigitalNumbers)))
  {
    Serial.println("Initialise error");
    return;
  }
  
  pData.bestDifficulty = "0";
  pData.workersHash = "0";
  pData.workersCount = 0;
  //Serial.println("=========== Fim Display ==============") ;
}

void es3c28p_AlternateScreenState(void)
{
  lastActivityTime = millis();
  isDisplayOn = !isDisplayOn;
  hasChangedScreen = true;
  if (isDisplayOn) {
    tft.startWrite();
    tft.writecommand(0x11); // Exit Sleep Mode (SLPOUT)
    tft.endWrite();
    delay(120);             // Mandatory delay after exiting sleep mode
    tft.startWrite();
    tft.writecommand(0x29); // Display ON (DISPON)
    tft.endWrite();
    ledcWrite(0, Settings.Brightness);
  } else {
    tft.startWrite();
    tft.writecommand(0x28); // Display OFF (DISPOFF)
    tft.writecommand(0x10); // Enter Sleep Mode (SLPIN)
    tft.endWrite();
    ledcWrite(0, 0);
  }
}

void es3c28p_AlternateRotation(void)
{
  tft.setRotation( flipRotation(tft.getRotation()) );
  hasChangedScreen = true;
}

bool bottomScreenBlue = true;

void printheap(){
  Serial.print("$$ Free Heap:");
  Serial.println(ESP.getFreeHeap()); 
  // Serial.printf("### stack WMark usage: %d\n", uxTaskGetStackHighWaterMark(NULL));
}

bool createBackgroundSprite(int16_t wdt, int16_t hgt){  // Set the background and link the render, used multiple times to fit in heap
  background.createSprite(wdt, hgt) ; //Background Sprite
  // printheap();
  if (background.created()) {
      background.setColorDepth(16);
      background.setSwapBytes(true);
      render.setDrawer(background); // Link drawing object to background instance (so font will be rendered on background)
      render.setLineSpaceRatio(0.9);      
  } else {
    Serial.println("#### Sprite Error ####");
    Serial.printf("Size w:%d h:%d \n", wdt, hgt);
    printheap();
  }
  return background.created();
}

extern unsigned long mPoolUpdate;

void printPoolData(){
  if ((hasChangedScreen) || (mPoolUpdate == 0) || (millis() - mPoolUpdate > UPDATE_POOL_min * 60 * 1000)){     
      if (Settings.PoolAddress != "tn.vkbit.com") { 
          pData = getPoolData();             
          background.createSprite(320,50); //Background Sprite
          if (!background.created()) {    
            Serial.println("###### POOL SPRITE ERROR ######");
          // Serial.printf("Pool data W:%d H:%s D:%s\n", pData.workersCount, pData.workersHash, pData.bestDifficulty);
            printheap();        
          }       
          background.setSwapBytes(true);
          if (bottomScreenBlue) {
            background.pushImage(0, -20, 320, 70, bottonPoolScreen);
            tft.pushImage(0,170,320,20,bottonPoolScreen);      
          } else {
            background.pushImage(0, -20, 320, 70, bottonPoolScreen_g);
            tft.pushImage(0,170,320,20,bottonPoolScreen_g);
          }
                
          render.setDrawer(background); // Link drawing object to background instance (so font will be rendered on background)
          render.setLineSpaceRatio(1);
          
          render.setFontSize(24);
          render.cdrawString(String(pData.workersCount).c_str(), 157, 16, TFT_BLACK);
          render.setFontSize(18);
          render.setAlignment(Align::BottomRight);
          render.cdrawString(pData.workersHash.c_str(), 265, 14, TFT_BLACK);
          render.setAlignment(Align::BottomLeft);
          render.cdrawString(pData.bestDifficulty.c_str(), 54, 14, TFT_BLACK);
          background.pushSprite(0,190);      
          background.deleteSprite();
      } else {
        pData.bestDifficulty = "TESTNET";
        pData.workersHash = "TESTNET";
        pData.workersCount = 1;
        tft.fillRect(0,170,320,70, TFT_DARKGREEN);        
        background.createSprite(320,40); //Background Sprite
        background.fillSprite(TFT_DARKGREEN);
          if (!background.created()) {    
            Serial.println("###### POOL SPRITE ERROR ######");
          // Serial.printf("Pool data W:%d H:%s D:%s\n", pData.workersCount, pData.workersHash, pData.bestDifficulty);
            printheap();        
          }
        background.setFreeFont(FF24);
        background.setTextDatum(TL_DATUM);
        background.setTextSize(1);
        background.setTextColor(TFT_WHITE, TFT_DARKGREEN);        
        background.drawString("TESTNET", 50, 0, GFXFF);
        background.pushSprite(0,185);  
        mPoolUpdate = millis();
        Serial.println("Testnet");
        background.deleteSprite();
      }
  }
}



void es3c28p_MinerScreen(unsigned long mElapsed)
{
  
  if (!isDisplayOn) {
      delay(30); // Prevent tight loop from starving mining core
      return; // Skip rendering to save CPU for mining
  }

  mining_data data = getMiningData(mElapsed);

  printPoolData();

  if (hasChangedScreen) tft.pushImage(0, 0, initWidth, initHeight, MinerScreen);
    
  hasChangedScreen = false; 
 
  int wdtOffset = 189;
  // Recreate sprite to the right side of the screen
  createBackgroundSprite(WIDTH-5, HEIGHT-7);
  //Print background screen    
  background.pushImage(-190, 0, MinerWidth, MinerHeight, MinerScreen);
  
  // Total hashes
  render.setFontSize(18);
  render.rdrawString(data.totalMHashes.c_str(), 268-wdtOffset, 138, TFT_BLACK);

  // Block templates
  render.setFontSize(18);
  render.setAlignment(Align::TopLeft);
  render.drawString(data.templates.c_str(), 190-wdtOffset, 20, 0xDEDB);
  // Best diff
  render.drawString(data.bestDiff.c_str(), 190-wdtOffset, 48, 0xDEDB);
  // 32Bit shares
  render.setFontSize(18);
  render.drawString(data.completedShares.c_str(), 190-wdtOffset, 76, 0xDEDB);
  // Hores
  render.setFontSize(14);
  render.rdrawString(data.timeMining.c_str(), 315-wdtOffset, 104, 0xDEDB);

  // Valid Blocks
  render.setFontSize(24);
  render.setAlignment(Align::TopCenter);
  render.drawString(data.valids.c_str(), 290-wdtOffset, 56, 0xDEDB);

  // Print Temp
  render.setFontSize(10);
  render.rdrawString(data.temp.c_str(), 239-wdtOffset, 1, TFT_BLACK);

  render.setFontSize(4);
  render.rdrawString(String(0).c_str(), 244-wdtOffset, 3, TFT_BLACK);

  // Print Hour
  render.setFontSize(10);
  render.rdrawString(data.currentTime.c_str(), 286-wdtOffset, 1, TFT_BLACK);

  // Push prepared background to screen
  background.pushSprite(190, 0);

  // Delete sprite to free the memory heap
  background.deleteSprite();   
  // printheap();

   //Serial.println("=========== Mining Display ==============") ;
  // Create background sprite to print data at once
  createBackgroundSprite(WIDTH-7, HEIGHT-100); // initHeight); //Background Sprite
  //Print background screen    
  background.pushImage(0, -90, MinerWidth, MinerHeight, MinerScreen);

  // Hashrate 
  render.setFontSize(35);
  render.setCursor(19, 118);
  render.setFontColor(TFT_BLACK);
  render.rdrawString(data.currentHashRate.c_str(), 118, 114-90, TFT_BLACK);
  
  // Push prepared background to screen
  background.pushSprite(0, 90);
  
  // Delete sprite to free the memory heap
  background.deleteSprite();  

  Serial.printf(">>> Completed %s share(s), %s Khashes, avg. hashrate %s KH/s\n",
                data.completedShares.c_str(), data.totalKHashes.c_str(), data.currentHashRate.c_str()); 
   
  #ifdef DEBUG_MEMORY
    // Print heap
    printheap();
  #endif
}

void es3c28p_ClockScreen(unsigned long mElapsed)
{

  if (hasChangedScreen) tft.pushImage(0, 0, minerClockWidth, minerClockHeight, minerClockScreen);
  
  printPoolData();

  hasChangedScreen = false;

  
  if (!isDisplayOn) return; // Skip rendering to save CPU for mining

  clock_data data = getClockData(mElapsed);

 // Create background sprite to print data at once
  createBackgroundSprite(270,36);

  // Print background screen
  background.pushImage(0, -130, minerClockWidth, minerClockHeight, minerClockScreen);
  // Hashrate
  render.setFontSize(25);
  render.setFontColor(TFT_BLACK);
  render.rdrawString(data.currentHashRate.c_str(), 95, 0, TFT_BLACK);

  // Print BlockHeight
  render.setFontSize(18);
  render.rdrawString(data.blockHeight.c_str(), 254, 9, TFT_BLACK);

  // Push prepared background to screen
  background.pushSprite(0, 130);
  // Delete sprite to free the memory heap
  background.deleteSprite(); 

  createBackgroundSprite(169,105);
  // Print background screen
  background.pushImage(-130, -3, minerClockWidth, minerClockHeight, minerClockScreen);
  
  // Print BTC Price
  background.setFreeFont(FSSB9);
  background.setTextSize(1);
  background.setTextDatum(TL_DATUM);
  background.setTextColor(TFT_BLACK);
  background.drawString(data.btcPrice.c_str(), 202-130, 0, GFXFF);
 
  // Print Hour
  background.setFreeFont(FF23);
  background.setTextSize(2);
  background.setTextColor(0xDEDB, TFT_BLACK);
  background.drawString(data.currentTime.c_str(), 0, 50, GFXFF);
 
  // Push prepared background to screen
  background.pushSprite(130, 3);

  // Delete sprite to free the memory heap
  background.deleteSprite();   

  Serial.printf(">>> Completed %s share(s), %s Khashes, avg. hashrate %s KH/s\n",
                data.completedShares.c_str(), data.totalKHashes.c_str(), data.currentHashRate.c_str());

  #ifdef DEBUG_MEMORY
  // Print heap
  printheap();
  #endif
}

void es3c28p_GlobalHashScreen(unsigned long mElapsed)
{
  if (hasChangedScreen) tft.pushImage(0, 0, globalHashWidth, globalHashHeight, globalHashScreen);
  
  printPoolData();
  
  hasChangedScreen = false;
  
  
  if (!isDisplayOn) return; // Skip rendering to save CPU for mining

  coin_data data = getCoinData(mElapsed);

  // Create background sprite to print data at once
  createBackgroundSprite(169,105);
  // Print background screen
  background.pushImage(-160, -3, minerClockWidth, minerClockHeight, globalHashScreen);
  
  // Print BTC Price
  background.setFreeFont(FSSB9);
  background.setTextSize(1);
  background.setTextDatum(TL_DATUM);
  background.setTextColor(TFT_BLACK);
  background.drawString(data.btcPrice.c_str(), 198-160, 0, GFXFF);
  // Print Hour
  background.setFreeFont(FSSB9);
  background.setTextSize(1);
  background.setTextDatum(TL_DATUM);
  background.setTextColor(TFT_BLACK);
  background.drawString(data.currentTime.c_str(), 268-160, 0, GFXFF);

  // Print Last Pool Block
  background.setFreeFont(FSS9);
  background.setTextDatum(TR_DATUM);
  background.setTextColor(0x9C92);
  background.drawString(data.halfHourFee.c_str(), 302-160, 49, GFXFF);

  // Print Difficulty
  background.setFreeFont(FSS9);
  background.setTextDatum(TR_DATUM);
  background.setTextColor(0x9C92);
  background.drawString(data.netwrokDifficulty.c_str(), 302-160, 85, GFXFF);
  // Push prepared background to screen
  background.pushSprite(160, 3);
  // Delete sprite to free the memory heap
  background.deleteSprite();   

 // Create background sprite to print data at once
  createBackgroundSprite(280,30);
  // Print background screen
  background.pushImage(0, -139, minerClockWidth, minerClockHeight, globalHashScreen);
  //background.fillSprite(TFT_CYAN);
  // Print Global Hashrate
  render.setFontSize(17);
  render.rdrawString(data.globalHashRate.c_str(), 274, 145-139, TFT_BLACK);

  // Draw percentage rectangle
  int x2 = 2 + (138 * data.progressPercent / 100);
  background.fillRect(2, 149-139, x2, 168, 0xDEDB);

  // Print Remaining BLocks
  background.setTextFont(FONT2);
  background.setTextSize(1); 
  background.setTextDatum(MC_DATUM);
  background.setTextColor(TFT_BLACK);
  background.drawString(data.remainingBlocks.c_str(), 72, 159-139, FONT2);

  // Push prepared background to screen
  background.pushSprite(0, 139);
  // Delete sprite to free the memory heap
  background.deleteSprite();   

 // Create background sprite to print data at once
  createBackgroundSprite(140,40);
  // Print background screen
  background.pushImage(-5, -100, minerClockWidth, minerClockHeight, globalHashScreen);
  //background.fillSprite(TFT_CYAN);
  // Print BlockHeight
  render.setFontSize(28);
  render.rdrawString(data.blockHeight.c_str(), 140-5, 104-100, 0xDEDB);

  // Push prepared background to screen
  background.pushSprite(5, 100);
  // Delete sprite to free the memory heap
  background.deleteSprite();   

  Serial.printf(">>> Completed %s share(s), %s Khashes, avg. hashrate %s KH/s\n",
                data.completedShares.c_str(), data.totalKHashes.c_str(), data.currentHashRate.c_str());

  #ifdef DEBUG_MEMORY
  // Print heap
  printheap();
  #endif
}
void es3c28p_BTCprice(unsigned long mElapsed)
{
  if (!isDisplayOn) {
      delay(30);
      return; 
  }

  
  if (hasChangedScreen) tft.pushImage(0, 0, priceScreenWidth, priceScreenHeight, priceScreen);
  printPoolData();
  hasChangedScreen = false;

  
  if (!isDisplayOn) return; // Skip rendering to save CPU for mining

  clock_data data = getClockData(mElapsed);

 // Create background sprite to print data at once
  createBackgroundSprite(270,36);

  // Print background screen
  background.pushImage(0, -130, priceScreenWidth, priceScreenHeight, priceScreen);
  // Hashrate
  render.setFontSize(25);
  render.setFontColor(TFT_BLACK);
  render.rdrawString(data.currentHashRate.c_str(), 95, 0, TFT_BLACK);

  // Print BlockHeight
  render.setFontSize(18);
  render.rdrawString(data.blockHeight.c_str(), 254, 9, TFT_WHITE);

  // Push prepared background to screen
  background.pushSprite(0, 130);
  // Delete sprite to free the memory heap
  background.deleteSprite(); 

  createBackgroundSprite(180,105);
  // Print background screen
  background.pushImage(-130, -3, priceScreenWidth, priceScreenHeight, priceScreen);
  
  // Print Hour
  background.setFreeFont(FSSB9);
  background.setTextSize(1);
  background.setTextDatum(TL_DATUM);
  background.setTextColor(TFT_BLACK);
  background.drawString(data.currentTime.c_str(), 202-130, 0, GFXFF);
 
  // Print BTC Price
  background.setFreeFont(FF24);
  background.setTextDatum(TL_DATUM);
  background.setTextSize(1);
  background.setTextColor(0xDEDB, TFT_BLACK);
  background.drawString(data.btcPrice.c_str(), 0, 50, GFXFF);
 
  // Push prepared background to screen
  background.pushSprite(130, 3);

  // Delete sprite to free the memory heap
  background.deleteSprite();   

  Serial.printf(">>> Completed %s share(s), %s Khashes, avg. hashrate %s KH/s\n",
                data.completedShares.c_str(), data.totalKHashes.c_str(), data.currentHashRate.c_str());

  #ifdef DEBUG_MEMORY
  // Print heap
  printheap();
  #endif
}

void es3c28p_LoadingScreen(void)
{
  tft.fillScreen(TFT_BLACK);
  tft.pushImage(0, 33, initWidth, initHeight, initScreen);
  tft.setTextColor(TFT_BLACK);
  tft.drawString(CURRENT_VERSION, 24, 147, FONT2);
  // delay(2000);
  // tft.fillScreen(TFT_BLACK);
  // tft.pushImage(0, 0, initWidth, initHeight, MinerScreen);
}

void es3c28p_SetupScreen(void)
{
  tft.fillScreen(TFT_BLACK);
  tft.pushImage(0, 33, setupModeWidth, setupModeHeight, setupModeScreen);
}

void es3c28p_AnimateCurrentScreen(unsigned long frame)
{
}

// Variables para controlar el parpadeo con millis()
unsigned long previousMillis = 0;
unsigned long previousTouchMillis = 0;
char currentScreen = 0;

void es3c28p_DoLedStuff(unsigned long frame)
{
  unsigned long currentMillis = millis();
  static bool wasTouched = false;

  bool currentlyTouched = checkTouch();

  if (currentlyTouched) {
      lastActivityTime = currentMillis; // Reset inactivity timer on touch
      if (!wasTouched) {
          // Edge transition: newly tapped/touched!
          isDisplayOn = !isDisplayOn;
          hasChangedScreen = true; // Force redraw

          if (isDisplayOn) {
              Serial.println("Screen Wake Up!");
              if (minerTask1 != NULL) vTaskPrioritySet(minerTask1, 3);
              if (minerTask2 != NULL) vTaskPrioritySet(minerTask2, 1);
              
              tft.startWrite();
              tft.writecommand(0x11); // Exit Sleep Mode (SLPOUT)
              tft.endWrite();
              delay(120);             // Mandatory delay after exiting sleep mode
              tft.startWrite();
              tft.writecommand(0x29); // Display ON (DISPON)
              tft.endWrite();
              ledcWrite(0, Settings.Brightness); // Restore backlight brightness
          } else {
              Serial.println("Screen Sleep Mode!");
              if (minerTask1 != NULL) vTaskPrioritySet(minerTask1, 5); // Boost priority when display is off!
              if (minerTask2 != NULL) vTaskPrioritySet(minerTask2, 3); // Boost priority when display is off!
              
              tft.startWrite();
              tft.writecommand(0x28); // Display OFF (DISPOFF)
              tft.writecommand(0x10); // Enter Sleep Mode (SLPIN)
              tft.endWrite();
              ledcWrite(0, 0);        // Turn off backlight
          }
          wasTouched = true;
      }
  } else {
      wasTouched = false;
  }

  // Auto-sleep after 30 seconds (30000ms) of inactivity
  if (isDisplayOn && (currentMillis - lastActivityTime >= 30000)) {
      Serial.println("Auto-sleep triggered after 30s inactivity!");
      isDisplayOn = false;
      hasChangedScreen = true;
      if (minerTask1 != NULL) vTaskPrioritySet(minerTask1, 5); // Boost priority when display is off!
      if (minerTask2 != NULL) vTaskPrioritySet(minerTask2, 3); // Boost priority when display is off!
      
      tft.startWrite();
      tft.writecommand(0x28); // Display OFF (DISPOFF)
      tft.writecommand(0x10); // Enter Sleep Mode (SLPIN)
      tft.endWrite();
      ledcWrite(0, 0);        // Turn off backlight
  }

  if (currentScreen != currentDisplayDriver->current_cyclic_screen) hasChangedScreen ^= true;
  currentScreen = currentDisplayDriver->current_cyclic_screen;

  switch (mMonitor.NerdStatus)
  {
  case NM_waitingConfig:
#ifdef RGB_LED_PIN
    // Use FastLED if RGB
#else
    digitalWrite(LED_PIN, LOW); // LED encendido de forma continua
#endif
    break;

  case NM_Connecting:
    if (currentMillis - previousMillis >= 500)
    { // 0.5sec blink
      previousMillis = currentMillis;
#ifdef RGB_LED_PIN
      // toggle
#else
      digitalWrite(LED_PIN, HIGH);
      digitalWrite(LED_PIN_B, !digitalRead(LED_PIN)); // Cambia el estado del LED
#endif
    }
    break;

  case NM_hashing:
    if (currentMillis - previousMillis >= 500)
    { // 0.1sec blink
      previousMillis = currentMillis;
#ifdef RGB_LED_PIN
      // toggle
#else
      digitalWrite(LED_PIN_B, HIGH);
      digitalWrite(LED_PIN, !digitalRead(LED_PIN)); // Cambia el estado del LED      
#endif
    }
    break;
  }
}

volatile bool showShareFoundAnim = false;
volatile unsigned long shareAnimStartTime = 0;
String shareAnimAmount = "+0.00000001 BTC";

void drawShareFoundScreen(const String &amount)
{
  tft.fillScreen(TFT_BLACK);
  
  // Golden yellow color (0xFBE0)
  uint16_t goldColor = 0xFBE0;
  
  // Outer glowing circle
  tft.drawCircle(160, 48, 28, goldColor);
  tft.drawCircle(160, 48, 27, goldColor);
  tft.fillCircle(160, 48, 26, TFT_BLACK);
  
  // Draw the bold 'B' inside
  tft.setFreeFont(FF23); // Bold 18pt
  tft.setTextColor(goldColor);
  tft.setTextDatum(MC_DATUM);
  tft.drawString("B", 160, 48);
  
  // Draw small horizontal lines on top and bottom of B to make it look like ฿ or ₿
  tft.fillRect(156, 17, 8, 3, goldColor);
  tft.fillRect(156, 76, 8, 3, goldColor);
  
  // Draw "+0.00000001 BTC" in the center with FF24 (FreeSansBold24pt7b)
  tft.setFreeFont(FF24); // Bold 24pt
  tft.setTextColor(TFT_WHITE);
  tft.setTextDatum(MC_DATUM);
  tft.drawString(amount, 160, 105);
  
  // Subtitle
  tft.setFreeFont(FF21); // Bold 9pt
  tft.setTextColor(0x07E0); // Bright Green
  tft.drawString("VALID SHARE / COIN ACCEPTED!", 160, 142);
}

CyclicScreenFunction es3c28pCyclicScreens[] = {es3c28p_MinerScreen, es3c28p_ClockScreen, es3c28p_GlobalHashScreen, es3c28p_BTCprice};

DisplayDriver es3c28pDriver = {
    es3c28p_Init,
    es3c28p_AlternateScreenState,
    es3c28p_AlternateRotation,
    es3c28p_LoadingScreen,
    es3c28p_SetupScreen,
    es3c28pCyclicScreens,
    es3c28p_AnimateCurrentScreen,
    es3c28p_DoLedStuff,
    SCREENS_ARRAY_SIZE(es3c28pCyclicScreens),
    0,
    WIDTH,
    HEIGHT};
#endif
