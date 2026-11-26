idf_component_register(
    SRCS "board_wifi.c" "camera_http.c"
    INCLUDE_DIRS "."
    REQUIRES esp_http_server
    PRIV_REQUIRES esp32-camera esp_event esp_netif esp_timer esp_wifi freertos lwip nvs_flash
)
