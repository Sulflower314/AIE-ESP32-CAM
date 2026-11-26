#include <stdbool.h>

#include "driver/gpio.h"
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "oled.h"
#include "servo.h"

enum { BUTTON_POLL_MS = 10, BUTTON_DEBOUNCE_MS = 30 };

typedef enum { NEXT, OK, BACK, BUTTON_COUNT } button_id_t;
typedef enum { HOME, MENU, ENROLL, USER_LIST } screen_t;

typedef struct {
    gpio_num_t pin;
    bool sampled_down;
    bool stable_down;
    TickType_t changed_at;
} button_t;

static bool button_pressed(button_t *button, TickType_t now)
{
    bool down = gpio_get_level(button->pin) == 0;
    if (down != button->sampled_down) {
        button->sampled_down = down;
        button->changed_at = now;
    }
    if (down == button->stable_down ||
        now - button->changed_at < pdMS_TO_TICKS(BUTTON_DEBOUNCE_MS)) {
        return false;
    }
    button->stable_down = down;
    return down;
}

static void draw(screen_t screen, bool list_selected)
{
    const char *title = "";
    const char *first = "";
    const char *second = "";
    const char *hint = "R BACK";
    switch (screen) {
    case HOME:
        title = "LEVEL 4 MENU TEST";
        hint = "M OPEN MENU";
        break;
    case MENU:
        title = "USER MANAGEMENT";
        first = list_selected ? "  ENROLL" : "- ENROLL";
        second = list_selected ? "- USER LIST" : "  USER LIST";
        hint = "L NEXT  M OK  R BACK";
        break;
    case ENROLL:
        title = "ENROLL";
        first = "MENU TEST ONLY";
        break;
    case USER_LIST:
        title = "USER LIST";
        first = "NO USERS";
        break;
    }

    ESP_ERROR_CHECK(oled_set_line(0, title));
    ESP_ERROR_CHECK(oled_set_line(2, first));
    ESP_ERROR_CHECK(oled_set_line(4, second));
    ESP_ERROR_CHECK(oled_set_line(7, hint));
}

void app_main(void)
{
    servo_init();
    ESP_ERROR_CHECK(oled_init());

    // U0R (GPIO3) doubles as the right key. Disconnect USB-TTL TXD for use as a key.
    button_t buttons[BUTTON_COUNT] = {
        [NEXT] = {.pin = GPIO_NUM_2},
        [OK] = {.pin = GPIO_NUM_12},
        [BACK] = {.pin = GPIO_NUM_3},
    };
    gpio_config_t inputs = {
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    for (unsigned i = 0; i < BUTTON_COUNT; ++i) {
        inputs.pin_bit_mask |= 1ULL << buttons[i].pin;
    }
    ESP_ERROR_CHECK(gpio_config(&inputs));
    for (unsigned i = 0; i < BUTTON_COUNT; ++i) {
        // Ignore any key held at power-on until it is released and pressed again.
        buttons[i].sampled_down = buttons[i].stable_down = gpio_get_level(buttons[i].pin) == 0;
    }

    screen_t screen = HOME;
    bool list_selected = false;
    draw(screen, list_selected);
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(BUTTON_POLL_MS));
        TickType_t now = xTaskGetTickCount();
        bool next = button_pressed(&buttons[NEXT], now);
        bool ok = button_pressed(&buttons[OK], now);
        bool back = button_pressed(&buttons[BACK], now);

        if (back && screen != HOME) {
            screen = screen == MENU ? HOME : MENU;
        } else if (ok && screen == HOME) {
            screen = MENU;
            list_selected = false;
        } else if (ok && screen == MENU) {
            screen = list_selected ? USER_LIST : ENROLL;
        } else if (next && screen == MENU) {
            list_selected = !list_selected;
        } else {
            continue;
        }
        draw(screen, list_selected);
    }
}
