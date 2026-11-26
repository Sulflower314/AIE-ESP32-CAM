idf_component_register(
    SRCS "board_camera.c" "oled.c" "servo.c"
    INCLUDE_DIRS "."
    REQUIRES esp32-camera esp_driver_i2c esp_driver_ledc
)
