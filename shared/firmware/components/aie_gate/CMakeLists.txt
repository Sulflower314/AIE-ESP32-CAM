idf_component_register(
    SRCS "door_controller.c"
    INCLUDE_DIRS "."
    REQUIRES aie_hardware aie_network
    PRIV_REQUIRES lwip esp_timer freertos
)
