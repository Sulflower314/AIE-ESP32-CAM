#pragma once

#include <esp_err.h>

esp_err_t oled_init(void);
esp_err_t oled_set_line(unsigned page, const char *text);
esp_err_t oled_show_cn(unsigned page, unsigned x, const char *text);
