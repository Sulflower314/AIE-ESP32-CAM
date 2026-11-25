#pragma once

#include <stdbool.h>
#include <stdint.h>
#include <esp_err.h>

enum {
    OLED_NAME_WIDTH = 68,
    OLED_NAME_BYTES = OLED_NAME_WIDTH * 2,
};

typedef enum {
    OLED_TEXT_NOBODY,
    OLED_TEXT_PERSON,
    OLED_TEXT_STRANGER,
    OLED_TEXT_REGISTERED,
    OLED_TEXT_AUTHORIZED,
    OLED_TEXT_UNAUTHORIZED,
    OLED_TEXT_DOOR_OPEN,
    OLED_TEXT_DOOR_CLOSED,
    OLED_TEXT_WIFI_CONNECTING,
    OLED_TEXT_WIFI_CONNECTED,
    OLED_TEXT_WIFI_DISCONNECTED,
    OLED_TEXT_WIFI_AP,
    OLED_TEXT_COUNT,
} oled_text_t;

esp_err_t oled_init(void);
esp_err_t oled_set_line(unsigned page, const char *text);
esp_err_t oled_set_status_line(unsigned page, oled_text_t text);
esp_err_t oled_set_identity(oled_text_t fallback, bool authorized, const uint8_t *name);
