#include <Arduino.h>
#include <WiFi.h>
#include <nvs_flash.h>

void setup() {
    Serial.begin(115200);
    delay(2000);
    Serial.println("Wiping NVS...");
    nvs_flash_erase();
    nvs_flash_init();
    
    Serial.println("Setting WiFi credentials...");
    WiFi.mode(WIFI_STA);
    WiFi.begin("Drax", "Oneplus3t");
    
    while (WiFi.status() != WL_CONNECTED) {
        delay(500);
        Serial.print(".");
    }
    Serial.println("\nWiFi Connected!");
    Serial.println(WiFi.localIP());
}

void loop() {
    delay(1000);
}
