#include <stdint.h>

#include "driver/ledc.h"
#include "esp_log.h"
#include "servo.h"

enum {
    SERVO_GPIO = 15,
    SERVO_HZ = 50,
    SERVO_RESOLUTION = LEDC_TIMER_14_BIT,
    SERVO_CLOSED_US = 1000,
    SERVO_OPEN_US = 1500,
};

static uint32_t duty_for_pulse(uint32_t pulse_us)
{
    return (pulse_us * SERVO_HZ * (1U << SERVO_RESOLUTION) + 500000U) / 1000000U;
}

void servo_init(void)
{
    // The camera uses timer 0 and channel 0 for XCLK.
    const ledc_timer_config_t timer = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = SERVO_RESOLUTION,
        .timer_num = LEDC_TIMER_1,
        .freq_hz = SERVO_HZ,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    const ledc_channel_config_t channel = {
        .gpio_num = SERVO_GPIO,
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = LEDC_CHANNEL_1,
        .timer_sel = LEDC_TIMER_1,
        .duty = duty_for_pulse(SERVO_CLOSED_US),
    };
    ESP_ERROR_CHECK(ledc_channel_config(&channel));
}

void servo_set_open(bool open)
{
    uint32_t pulse_us = open ? SERVO_OPEN_US : SERVO_CLOSED_US;
    // These calls do not require the LEDC fade service.
    ESP_ERROR_CHECK(ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_1, duty_for_pulse(pulse_us)));
    ESP_ERROR_CHECK(ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_1));
    ESP_LOGI("servo", "Door %s (%lu us)", open ? "OPEN" : "CLOSED", (unsigned long)pulse_us);
}
