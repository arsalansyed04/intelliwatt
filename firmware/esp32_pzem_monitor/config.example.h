#pragma once
// Copy to config.h and edit locally. Never commit config.h or real credentials.
#define WIFI_SSID "replace-with-your-wifi-ssid"
#define WIFI_PASSWORD "replace-with-your-wifi-password"
// Laptop LAN IPv4 address, reachable from the ESP32 on the same network.
// Do NOT use localhost or 127.0.0.1 here.
#define BACKEND_BASE_URL "http://192.168.1.10:8080"
// Must match a DEVICE row's external_id and its raw key must hash to key_hash in DB.
#define DEVICE_ID "esp32-pzem-01"
#define DEVICE_KEY "replace-with-provisioned-device-key"
#define LOCAL_API_TOKEN "replace-with-a-long-random-local-token"
#define BUTTON_PIN 27
#define MAX_CURRENT_DEFAULT 5.0
#define MAX_POWER_DEFAULT 1000.0
#define MIN_VOLTAGE_DEFAULT 180.0
#define MAX_VOLTAGE_DEFAULT 260.0
#define RING_CAPACITY 150
