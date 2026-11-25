#include "door_controller.h"

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <unistd.h>

#include "board_camera.h"
#include "board_wifi.h"
#include "camera_http.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "oled.h"
#include "servo.h"

enum {
    CONTROL_PORT = 8888,
    PRESENCE_TIMEOUT_US = 1500000,
    IP_UPDATE_US = 1000000,
};

typedef struct {
    int socket;
    door_mode_t mode;
    bool open;
    int64_t presence_deadline_us;
    int64_t next_ip_update_us;
} door_controller_t;

static void set_door(door_controller_t *door, bool open)
{
    if (door->open != open) {
        servo_set_open(open);
        door->open = open;
    }
    oled_set_status_line(2, open ? OLED_TEXT_DOOR_OPEN : OLED_TEXT_DOOR_CLOSED);
}

static void nobody(door_controller_t *door)
{
    door->presence_deadline_us = 0;
    set_door(door, false);
    oled_set_status_line(0, OLED_TEXT_NOBODY);
}

static void refresh_ip(door_controller_t *door, int64_t now)
{
    if (now >= door->next_ip_update_us) {
        char address[16];
        char label[20];
        board_wifi_get_ip(address, sizeof(address));
        snprintf(label, sizeof(label), "IP: %s", address);
        oled_set_line(7, label);
        door->next_ip_update_us = now + IP_UPDATE_US;
    }
}

static void start_control_socket(door_controller_t *door, door_mode_t mode)
{
    *door = (door_controller_t){.socket = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP), .mode = mode};
    ESP_ERROR_CHECK(door->socket >= 0 ? ESP_OK : ESP_FAIL);
    const struct timeval timeout = {.tv_usec = 80000};
    int result = setsockopt(door->socket, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
    ESP_ERROR_CHECK(result == 0 ? ESP_OK : ESP_FAIL);
    const struct sockaddr_in address = {
        .sin_family = AF_INET,
        .sin_port = htons(CONTROL_PORT),
        .sin_addr.s_addr = htonl(INADDR_ANY),
    };
    result = bind(door->socket, (const struct sockaddr *)&address, sizeof(address));
    ESP_ERROR_CHECK(result == 0 ? ESP_OK : ESP_FAIL);
    nobody(door);
    refresh_ip(door, esp_timer_get_time());
}

static void apply_packet(door_controller_t *door, const uint8_t *packet, int size, int64_t now)
{
    if (size == 1 && packet[0] == 'N') {
        nobody(door);
        return;
    }
    if (door->mode == DOOR_FACE_PRESENCE) {
        if (size == 1 && packet[0] == 'P') {
            door->presence_deadline_us = now + PRESENCE_TIMEOUT_US;
            set_door(door, true);
            oled_set_status_line(0, OLED_TEXT_PERSON);
        }
        return;
    }

    if (size == 1 && packet[0] == 'K' && door->presence_deadline_us != 0) {
        door->presence_deadline_us = now + PRESENCE_TIMEOUT_US;
    } else if (size == 1 && packet[0] == 'U') {
        door->presence_deadline_us = now + PRESENCE_TIMEOUT_US;
        set_door(door, false);
        oled_set_status_line(0, OLED_TEXT_STRANGER);
    } else if ((packet[0] == 'A' || packet[0] == 'D') &&
               (size == 1 || size == 1 + OLED_NAME_BYTES)) {
        door->presence_deadline_us = now + PRESENCE_TIMEOUT_US;
        bool authorized = packet[0] == 'A';
        set_door(door, authorized);
        const uint8_t *name_bitmap = size == 1 + OLED_NAME_BYTES ? packet + 1 : NULL;
        oled_set_identity(OLED_TEXT_REGISTERED, authorized, name_bitmap);
    }
}

static void poll_control_socket(door_controller_t *door)
{
    // Reserve an extra byte so an oversized packet cannot look valid.
    uint8_t packet[1 + OLED_NAME_BYTES + 1];
    int size = recv(door->socket, packet, sizeof(packet), 0);
    int64_t now = esp_timer_get_time();
    if (door->presence_deadline_us && now >= door->presence_deadline_us) {
        nobody(door);
    }
    if (size > 0) {
        apply_packet(door, packet, size, now);
    }
    refresh_ip(door, now);
}

void run_face_gate(door_mode_t mode)
{
    vTaskDelay(pdMS_TO_TICKS(100));
    servo_init();
    ESP_ERROR_CHECK_WITHOUT_ABORT(oled_init());
    esp_err_t camera_error = board_camera_init();
    if (camera_error != ESP_OK) {
        ESP_LOGE("door", "Camera init: %s", esp_err_to_name(camera_error));
        oled_set_line(0, "CAMERA FAILED");
        return;
    }
    board_wifi_start();
    camera_http_start();
    door_controller_t door;
    start_control_socket(&door, mode);

    // Only this task writes to the servo and the OLED.
    for (;;) {
        poll_control_socket(&door);
    }
}
