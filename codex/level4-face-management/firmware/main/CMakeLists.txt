idf_component_register(
    SRCS "main.c" "registry_snapshot.c" "user_store.c"
    REQUIRES aie_hardware aie_network esp_driver_gpio esp_timer lwip nvs_flash
)
