#include "board_camera.h"

#include "esp_camera.h"
#include "esp_log.h"

static const char *TAG = "camera";

/* AI Thinker ESP32-CAM pinout, copied from the verified camera_oled project.
 * The sensor here is GC2145, which has no hardware JPEG encoder, so we
 * capture RGB565 and convert to JPEG in software when streaming. */
static const camera_config_t camera_config = {
    .pin_pwdn = 32,
    .pin_reset = -1,
    .pin_xclk = 0,
    .pin_sccb_sda = 26,
    .pin_sccb_scl = 27,
    .pin_d7 = 35,
    .pin_d6 = 34,
    .pin_d5 = 39,
    .pin_d4 = 36,
    .pin_d3 = 21,
    .pin_d2 = 19,
    .pin_d1 = 18,
    .pin_d0 = 5,
    .pin_vsync = 25,
    .pin_href = 23,
    .pin_pclk = 22,
    .xclk_freq_hz = 20000000,
    .ledc_timer = LEDC_TIMER_0,
    .ledc_channel = LEDC_CHANNEL_0,
    .pixel_format = PIXFORMAT_RGB565,
    .frame_size = FRAMESIZE_QQVGA,
    .fb_count = 2,
    .fb_location = CAMERA_FB_IN_PSRAM,
    .grab_mode = CAMERA_GRAB_LATEST,
};

/* Tune the GC2145 to reduce the heavy color noise seen with its default
 * registers. The stock config lets AGC push gain too high indoors. */
static void tune_gc2145(void)
{
    sensor_t *sensor = esp_camera_sensor_get();
    if (sensor == NULL) {
        return;
    }

    sensor->set_reg(sensor, 0xfe, 0xff, 0x00);   /* select page 0 */
    sensor->set_reg(sensor, 0x82, 0xff, 0xfe);   /* auto denoise/EE/AWB on */

    sensor->set_reg(sensor, 0xfe, 0xff, 0x01);   /* select page 1 */
    sensor->set_reg(sensor, 0x1f, 0xff, 0x18);   /* max pre gain : 0x30 -> 0x18 */
    sensor->set_reg(sensor, 0x20, 0xff, 0x20);   /* max post gain: 0x40 -> 0x20 */
    sensor->set_reg(sensor, 0x13, 0xff, 0x50);   /* AEC Y target : brighter */

    sensor->set_reg(sensor, 0xfe, 0xff, 0x00);   /* back to page 0 */

    ESP_LOGI(TAG, "GC2145 registers tuned for lower noise");
}

static esp_err_t init_camera(pixformat_t format)
{
    camera_config_t config = camera_config;
    config.pixel_format = format;
    esp_err_t error = esp_camera_init(&config);
    if (error == ESP_OK) {
        tune_gc2145();
    }
    return error;
}

esp_err_t board_camera_init(void)
{
    return init_camera(PIXFORMAT_RGB565);
}

esp_err_t board_camera_init_grayscale(void)
{
    return init_camera(PIXFORMAT_GRAYSCALE);
}
