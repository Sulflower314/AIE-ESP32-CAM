idf_component_register(
    SRCS "main.c" "oled.c" "face_db.c"
    PRIV_INCLUDE_DIRS "."
    PRIV_REQUIRES esp_driver_i2c esp_driver_ledc esp_psram esp_http_server esp_wifi esp_netif esp_event nvs_flash lwip
)
