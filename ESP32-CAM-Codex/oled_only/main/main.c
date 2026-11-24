#include <stdint.h>
#include <string.h>

#include "driver/i2c_master.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

enum {
    OLED_SDA = 13,
    OLED_SCL = 14,
    OLED_WIDTH = 128,
    OLED_PAGES = 8,
};

static const char *TAG = "oled_only";
static i2c_master_dev_handle_t oled;

static const uint8_t font[][5] = {
    ['D' - 'A'] = {0x7f, 0x41, 0x41, 0x22, 0x1c},
    ['E' - 'A'] = {0x7f, 0x49, 0x49, 0x49, 0x41},
    ['K' - 'A'] = {0x7f, 0x08, 0x14, 0x22, 0x41},
    ['L' - 'A'] = {0x7f, 0x40, 0x40, 0x40, 0x40},
    ['O' - 'A'] = {0x3e, 0x41, 0x41, 0x41, 0x3e},
};

static esp_err_t send(const uint8_t *bytes, size_t count)
{
    return i2c_master_transmit(oled, bytes, count, 100);
}

static esp_err_t set_page(unsigned page, unsigned column)
{
    uint8_t command[] = {
        0x00, 0xb0 | page, column & 0x0f, 0x10 | (column >> 4)
    };
    return send(command, sizeof(command));
}

static esp_err_t write_page(unsigned page, const char *text)
{
    uint8_t data[1 + OLED_WIDTH] = {0x40};
    size_t length = strlen(text);
    if (length > OLED_WIDTH / 6) {
        return ESP_ERR_INVALID_ARG;
    }

    size_t start = (OLED_WIDTH - 6 * length) / 2;
    for (size_t i = 0; i < length; ++i) {
        unsigned glyph = (unsigned)(text[i] - 'A');
        if (glyph < sizeof(font) / sizeof(font[0])) {
            memcpy(data + 1 + start + i * 6, font[glyph], sizeof(font[0]));
        }
    }

    esp_err_t error = set_page(page, 0);
    return error == ESP_OK ? send(data, sizeof(data)) : error;
}

static esp_err_t init_oled(void)
{
    const i2c_master_bus_config_t bus_config = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = OLED_SDA,
        .scl_io_num = OLED_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };

    i2c_master_bus_handle_t bus;
    esp_err_t error = i2c_new_master_bus(&bus_config, &bus);
    if (error != ESP_OK) {
        return error;
    }

    uint16_t address = 0x3c;
    error = i2c_master_probe(bus, address, 100);
    if (error != ESP_OK) {
        address = 0x3d;
        error = i2c_master_probe(bus, address, 100);
    }
    if (error != ESP_OK) {
        ESP_LOGE(TAG, "No OLED response at 0x3C or 0x3D");
        return error;
    }
    ESP_LOGI(TAG, "OLED responded at 0x%02X", (unsigned)address);

    const i2c_device_config_t device_config = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = address,
        .scl_speed_hz = 100000,
    };
    error = i2c_master_bus_add_device(bus, &device_config, &oled);
    if (error != ESP_OK) {
        return error;
    }

    static const uint8_t init[] = {
        0x00, 0xae, 0xd5, 0x80, 0xa8, 0x3f, 0xd3, 0x00, 0x40,
        0x8d, 0x14, 0x20, 0x02, 0xa1, 0xc8, 0xda, 0x12, 0x81,
        0x24, 0xd9, 0xf1, 0xdb, 0x40, 0xa4, 0xa6, 0x2e
    };
    error = send(init, sizeof(init));
    if (error != ESP_OK) {
        return error;
    }

    for (unsigned page = 0; page < OLED_PAGES; ++page) {
        error = write_page(page, page == 1 ? "OLED OK" : "");
        if (error != ESP_OK) {
            return error;
        }
    }

    static const uint8_t display_on[] = {0x00, 0xaf};
    return send(display_on, sizeof(display_on));
}

void app_main(void)
{
    vTaskDelay(pdMS_TO_TICKS(100));
    esp_err_t status = init_oled();
    if (status == ESP_OK) {
        ESP_LOGI(TAG, "Text sent once: OLED OK");
    } else {
        ESP_LOGE(TAG, "OLED initialization: %s", esp_err_to_name(status));
    }

    for (;;) {
        ESP_LOGI(TAG, "Uptime: %lu s", (unsigned long)(xTaskGetTickCount() / configTICK_RATE_HZ));
        vTaskDelay(pdMS_TO_TICKS(2000));
    }
}
