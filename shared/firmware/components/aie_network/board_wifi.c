#include "board_wifi.h"

#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "nvs.h"
#include "nvs_flash.h"

static const char *TAG = "board_wifi";
static esp_netif_t *network;

/* Read optional credentials provisioned by tools/flash.py. */
static bool load_station_config(wifi_config_t *config)
{
    nvs_handle_t nvs;
    if (nvs_open("wifi_cfg", NVS_READONLY, &nvs) != ESP_OK) {
        return false;
    }
    char ssid[33];
    char password[65];
    size_t ssid_size = sizeof(ssid);
    size_t password_size = sizeof(password);
    esp_err_t ssid_result = nvs_get_str(nvs, "ssid", ssid, &ssid_size);
    esp_err_t password_result = nvs_get_str(nvs, "password", password, &password_size);
    nvs_close(nvs);
    if (ssid_result != ESP_OK || password_result != ESP_OK || !ssid[0]) {
        return false;
    }
    memcpy(config->sta.ssid, ssid, ssid_size - 1);
    memcpy(config->sta.password, password, password_size - 1);
    config->sta.threshold.authmode = password[0] ? WIFI_AUTH_WPA2_PSK : WIFI_AUTH_OPEN;
    return true;
}

static void wifi_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && (id == WIFI_EVENT_STA_START || id == WIFI_EVENT_STA_DISCONNECTED)) {
        esp_err_t result = esp_wifi_connect();
        if (result != ESP_OK) {
            ESP_LOGW(TAG, "Station connect: %s", esp_err_to_name(result));
        }
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *event = data;
        ESP_LOGI(TAG, "Board IP: " IPSTR, IP2STR(&event->ip_info.ip));
    }
}

void board_wifi_start(void)
{
    esp_err_t nvs = nvs_flash_init();
    if (nvs == ESP_ERR_NVS_NO_FREE_PAGES || nvs == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "NVS needs repair, using AP mode until it is provisioned");
    }
    wifi_config_t wifi = {0};
    bool station = nvs == ESP_OK && load_station_config(&wifi);
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    network = station ? esp_netif_create_default_wifi_sta() : esp_netif_create_default_wifi_ap();
    ESP_ERROR_CHECK(network ? ESP_OK : ESP_ERR_NO_MEM);

    wifi_init_config_t config = WIFI_INIT_CONFIG_DEFAULT();
    // Optional credentials are in wifi_cfg. The driver only needs a RAM copy.
    config.nvs_enable = false;
    ESP_ERROR_CHECK(esp_wifi_init(&config));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, wifi_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, wifi_event, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(station ? WIFI_MODE_STA : WIFI_MODE_AP));
    if (!station) {
        wifi_config_t access_point = {
            .ap = {
                .ssid = "AIE-ESP32-CAM",
                .password = "12345678",
                .channel = 1,
                .max_connection = 2,
                .authmode = WIFI_AUTH_WPA2_PSK,
            },
        };
        wifi = access_point;
    }
    ESP_ERROR_CHECK(esp_wifi_set_config(station ? WIFI_IF_STA : WIFI_IF_AP, &wifi));
    ESP_ERROR_CHECK(esp_wifi_start());
    if (!station) {
        ESP_LOGI(TAG, "Access point AIE-ESP32-CAM, board IP 192.168.4.1");
    }
}

void board_wifi_get_ip(char *address, size_t size)
{
    esp_netif_ip_info_t info;
    if (esp_netif_get_ip_info(network, &info) == ESP_OK && info.ip.addr != 0) {
        snprintf(address, size, IPSTR, IP2STR(&info.ip));
    } else {
        snprintf(address, size, "-");
    }
}
