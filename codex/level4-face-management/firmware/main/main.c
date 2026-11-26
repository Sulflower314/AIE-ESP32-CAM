#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <netinet/in.h>

#include "board_camera.h"
#include "board_wifi.h"
#include "camera_http.h"
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "oled.h"
#include "registry_snapshot.h"
#include "servo.h"
#include "user_store.h"

enum {
    BUTTON_POLL_MS = 10,
    BUTTON_DEBOUNCE_MS = 30,
    CONTROL_PORT = 8889,
    PC_TIMEOUT_US = 1500000,
    FACE_TIMEOUT_US = 1500000,
    OPEN_TIME_US = 2000000,
    ENROLL_TIMEOUT_US = 30000000,
    DISPLAY_INTERVAL_US = 150000,
    HEADER_SIZE = 8,
    FEATURE_BYTES = FEATURE_SIZE * sizeof(float),
};

typedef enum { NEXT, OK, BACK, BUTTON_COUNT, NO_BUTTON = BUTTON_COUNT } button_id_t;
typedef enum { HOME, MENU, ENROLL_SETUP, ENROLL, USER_LIST, USER_CARD, ERASE, RESULT } screen_t;
typedef enum { IDLE, RECOGNIZE, CAPTURE } pc_mode_t;
typedef enum { NO_FACE, UNKNOWN, DENIED, AUTHORIZED } face_status_t;

typedef struct {
    gpio_num_t pin;
    bool sampled_down;
    bool stable_down;
    TickType_t changed_at;
} button_t;

typedef struct {
    screen_t screen;
    uint32_t epoch;
    uint32_t revision;
    bool alternate;
    unsigned selected_user;
    bool initial_permission;
    bool storage_ok;
    unsigned active_user;
    face_status_t face;
    int64_t pc_deadline;
    int64_t face_deadline;
    int64_t open_until;
    int64_t enroll_deadline;
    const char *message;
} gate_t;

static button_t buttons[BUTTON_COUNT] = {
    [NEXT] = {.pin = GPIO_NUM_2},
    [OK] = {.pin = GPIO_NUM_12},
    // GPIO3 is U0R. Disconnect the USB-TTL TXD before reconnecting the right key.
    [BACK] = {.pin = GPIO_NUM_3},
};

static void init_buttons(void)
{
    const gpio_config_t inputs = {
        .pin_bit_mask = (1ULL << GPIO_NUM_2) | (1ULL << GPIO_NUM_12) | (1ULL << GPIO_NUM_3),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&inputs));
    for (unsigned i = 0; i < BUTTON_COUNT; ++i) {
        buttons[i].sampled_down = buttons[i].stable_down = gpio_get_level(buttons[i].pin) == 0;
    }
}

static button_id_t read_button(void)
{
    TickType_t now = xTaskGetTickCount();
    button_id_t pressed = NO_BUTTON;
    for (unsigned i = 0; i < BUTTON_COUNT; ++i) {
        button_t *button = &buttons[i];
        bool down = gpio_get_level(button->pin) == 0;
        if (down != button->sampled_down) {
            button->sampled_down = down;
            button->changed_at = now;
        }
        if (down != button->stable_down &&
            now - button->changed_at >= pdMS_TO_TICKS(BUTTON_DEBOUNCE_MS)) {
            button->stable_down = down;
            if (down) {
                pressed = (button_id_t)i;
            }
        }
    }
    return pressed;
}

static void close_door(gate_t *gate)
{
    if (gate->open_until) {
        servo_set_open(false);
        gate->open_until = 0;
    }
}

static void forget_face(gate_t *gate)
{
    close_door(gate);
    gate->active_user = 0;
    gate->face = NO_FACE;
    gate->face_deadline = 0;
}

static void change_screen(gate_t *gate, screen_t screen)
{
    forget_face(gate);
    gate->screen = screen;
    ++gate->epoch;
    gate->alternate = false;
}

static void show_result(gate_t *gate, const char *message)
{
    change_screen(gate, RESULT);
    gate->message = message;
}

static void finish_write(gate_t *gate, esp_err_t result, const char *saved, const char *failed)
{
    if (result == ESP_OK) {
        registry_snapshot_publish(++gate->revision);
    }
    show_result(gate, result == ESP_OK ? saved : failed);
}

static unsigned next_user(unsigned current)
{
    for (unsigned offset = 0; offset < USER_LIMIT; ++offset) {
        unsigned id = (current + offset) % USER_LIMIT + 1;
        if (user_exists(id)) {
            return id;
        }
    }
    return 0;
}

static void handle_button(gate_t *gate, button_id_t button, int64_t now)
{
    if (button == NO_BUTTON) {
        return;
    }
    if (button == BACK) {
        static const screen_t parent[] = {
            [HOME] = HOME, [MENU] = HOME, [ENROLL_SETUP] = MENU, [ENROLL] = MENU,
            [USER_LIST] = MENU, [USER_CARD] = USER_LIST, [ERASE] = USER_CARD, [RESULT] = MENU,
        };
        if (gate->screen != HOME) {
            change_screen(gate, parent[gate->screen]);
        }
        return;
    }

    switch (gate->screen) {
    case HOME:
        if (button == OK && gate->storage_ok) {
            change_screen(gate, MENU);
        }
        break;
    case MENU:
        if (button == NEXT) {
            gate->alternate = !gate->alternate;
        } else if (gate->alternate) {
            gate->selected_user = next_user(0);
            change_screen(gate, USER_LIST);
        } else {
            gate->selected_user = user_free_slot();
            gate->initial_permission = false;
            if (gate->selected_user) {
                change_screen(gate, ENROLL_SETUP);
            } else {
                show_result(gate, "USER LIST FULL");
            }
        }
        break;
    case ENROLL_SETUP:
        if (button == NEXT) {
            gate->initial_permission = !gate->initial_permission;
        } else {
            gate->enroll_deadline = now + ENROLL_TIMEOUT_US;
            change_screen(gate, ENROLL);
        }
        break;
    case USER_LIST:
        if (gate->selected_user) {
            if (button == NEXT) {
                gate->selected_user = next_user(gate->selected_user);
            } else {
                change_screen(gate, USER_CARD);
            }
        }
        break;
    case USER_CARD:
        if (button == NEXT) {
            gate->alternate = !gate->alternate;
        } else if (gate->alternate) {
            change_screen(gate, ERASE);
        } else {
            bool allowed = !user_allowed(gate->selected_user);
            esp_err_t result = user_set_permission(gate->selected_user, allowed);
            finish_write(gate, result, allowed ? "SAVED ALLOWED" : "SAVED DENIED", "SAVE FAILED");
        }
        break;
    case ERASE:
        if (button == OK) {
            finish_write(gate, user_delete(gate->selected_user), "USER DELETED", "DELETE FAILED");
        }
        break;
    case RESULT:
        if (button == OK) {
            change_screen(gate, MENU);
        }
        break;
    case ENROLL:
        break;
    }
}

static void draw(const gate_t *gate, int64_t now)
{
    char user[21], ip[16], address[21];
    const char *title = "", *first = "", *second = "", *hint = "R BACK";
    switch (gate->screen) {
    case HOME:
        title = "LEVEL 4 FACE ACCESS";
        hint = gate->storage_ok ? "M OPEN MENU" : "";
        if (!gate->storage_ok) {
            first = "USER STORAGE ERROR";
        } else if (now >= gate->pc_deadline) {
            first = "START PC RECOGNITION";
        } else if (gate->face == NO_FACE) {
            first = "NO FACE";
        } else if (gate->face == UNKNOWN) {
            first = "UNKNOWN FACE";
        } else {
            snprintf(user, sizeof(user), "U%02u %s", gate->active_user,
                     gate->face == AUTHORIZED ? "AUTHORIZED" : "DENIED");
            first = user;
        }
        second = gate->open_until ? "DOOR OPEN" : "DOOR CLOSED";
        break;
    case MENU:
        title = "USER MANAGEMENT";
        first = gate->alternate ? "  ENROLL" : "- ENROLL";
        second = gate->alternate ? "- USER LIST" : "  USER LIST";
        hint = "L NEXT M OK R BACK";
        break;
    case ENROLL_SETUP:
        snprintf(user, sizeof(user), "ENROLL U%02u", gate->selected_user);
        title = user;
        first = gate->initial_permission ? "ACCESS ALLOWED" : "ACCESS DENIED";
        hint = "L CHANGE M START";
        break;
    case ENROLL:
        title = "ENROLLING";
        first = now < gate->pc_deadline ? "FACE CAMERA" : "START PC RECOGNITION";
        second = "CHECK PC PREVIEW";
        hint = "R CANCEL";
        break;
    case USER_LIST:
        title = "USER LIST";
        if (gate->selected_user) {
            snprintf(user, sizeof(user), "U%02u %s", gate->selected_user,
                     user_allowed(gate->selected_user) ? "ALLOWED" : "DENIED");
            first = user;
            hint = "L NEXT M EDIT R BACK";
        } else {
            first = "NO USERS";
        }
        break;
    case USER_CARD:
        snprintf(user, sizeof(user), "EDIT U%02u", gate->selected_user);
        title = user;
        if (user_allowed(gate->selected_user)) {
            first = gate->alternate ? "  DENY ACCESS" : "- DENY ACCESS";
        } else {
            first = gate->alternate ? "  ALLOW ACCESS" : "- ALLOW ACCESS";
        }
        second = gate->alternate ? "- DELETE USER" : "  DELETE USER";
        hint = "L NEXT M OK R BACK";
        break;
    case ERASE:
        snprintf(user, sizeof(user), "DELETE U%02u", gate->selected_user);
        title = user;
        hint = "M DELETE R CANCEL";
        break;
    case RESULT:
        title = gate->message;
        hint = "M OK R BACK";
        break;
    }
    board_wifi_get_ip(ip, sizeof(ip));
    snprintf(address, sizeof(address), "IP: %s", ip);
    oled_set_line(0, title);
    oled_set_line(2, first);
    oled_set_line(4, second);
    oled_set_line(6, hint);
    oled_set_line(7, address);
}

static int start_socket(void)
{
    int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    ESP_ERROR_CHECK(fd >= 0 ? ESP_OK : ESP_FAIL);
    const struct sockaddr_in address = {
        .sin_family = AF_INET,
        .sin_port = htons(CONTROL_PORT),
        .sin_addr.s_addr = htonl(INADDR_ANY),
    };
    ESP_ERROR_CHECK(bind(fd, (const struct sockaddr *)&address, sizeof(address)) == 0 ? ESP_OK : ESP_FAIL);
    return fd;
}

static void recognize(gate_t *gate, unsigned id, int64_t now)
{
    if (!user_exists(id)) {
        id = 0;
    }
    bool authorized = user_allowed(id);
    if (!authorized || id != gate->active_user) {
        close_door(gate);
        if (authorized) {
            servo_set_open(true);
            gate->open_until = now + OPEN_TIME_US;
        }
    }
    gate->active_user = id;
    gate->face = authorized ? AUTHORIZED : id ? DENIED : UNKNOWN;
    gate->face_deadline = now + FACE_TIMEOUT_US;
}

static pc_mode_t pc_mode(const gate_t *gate)
{
    if (!gate->storage_ok) {
        return IDLE;
    }
    if (gate->screen == HOME) {
        return RECOGNIZE;
    }
    return gate->screen == ENROLL ? CAPTURE : IDLE;
}

static void poll_pc(int fd, gate_t *gate, int64_t now)
{
    uint8_t packet[HEADER_SIZE + FEATURE_BYTES + 1];
    struct sockaddr_in peer;
    socklen_t peer_len = sizeof(peer);
    int size = recvfrom(fd, packet, sizeof(packet), MSG_DONTWAIT, (struct sockaddr *)&peer, &peer_len);
    if (size == 4 && memcmp(packet, "L4Q2", 4) == 0) {
        gate->pc_deadline = now + PC_TIMEOUT_US;
        uint8_t reply[] = {'L', '4', 'S', '2', 0, 0, 0, 0, 0, 0, 0, 0,
                           pc_mode(gate), gate->face, gate->active_user};
        uint32_t epoch = htonl(gate->epoch);
        uint32_t revision = htonl(gate->revision);
        memcpy(reply + 4, &epoch, sizeof(epoch));
        memcpy(reply + 8, &revision, sizeof(revision));
        sendto(fd, reply, sizeof(reply), 0, (const struct sockaddr *)&peer, peer_len);
        return;
    }
    if (size < HEADER_SIZE) {
        return;
    }
    uint32_t epoch;
    memcpy(&epoch, packet + 4, sizeof(epoch));
    if (ntohl(epoch) != gate->epoch || now >= gate->pc_deadline) {
        return;
    }

    pc_mode_t mode = pc_mode(gate);
    if (mode == RECOGNIZE) {
        if (size == HEADER_SIZE + 1 && memcmp(packet, "L4R2", 4) == 0) {
            recognize(gate, packet[HEADER_SIZE], now);
        } else if (size == HEADER_SIZE && memcmp(packet, "L4N2", 4) == 0) {
            forget_face(gate);
        } else if (size == HEADER_SIZE && gate->face_deadline && memcmp(packet, "L4K2", 4) == 0) {
            gate->face_deadline = now + FACE_TIMEOUT_US;
        }
        return;
    }
    if (mode != CAPTURE) {
        return;
    }
    if (size == HEADER_SIZE && memcmp(packet, "L4D2", 4) == 0) {
        show_result(gate, "ALREADY ENROLLED");
        return;
    }
    if (size != HEADER_SIZE + FEATURE_BYTES || memcmp(packet, "L4E2", 4) != 0) {
        return;
    }
    // The PC sends little-endian IEEE 754 float32 values, as used by the ESP32.
    float feature[FEATURE_SIZE];
    memcpy(feature, packet + HEADER_SIZE, sizeof(feature));
    if (!normalize_feature(feature)) {
        return;
    }
    esp_err_t error = user_enroll(gate->selected_user, feature, gate->initial_permission);
    finish_write(gate, error, "USER SAVED", "SAVE FAILED");
}

void app_main(void)
{
    servo_init();
    ESP_ERROR_CHECK(oled_init());
    init_buttons();
    oled_set_line(0, "LEVEL 4 STARTING");
    if (board_camera_init_grayscale() != ESP_OK) {
        oled_set_line(0, "CAMERA FAILED");
        return;
    }
    board_wifi_start();
    esp_err_t storage_error = user_store_init();
    if (storage_error != ESP_OK) {
        ESP_LOGE("level4", "User storage: %s", esp_err_to_name(storage_error));
    }
    gate_t gate = {
        .epoch = esp_random(),
        .revision = esp_random(),
        .storage_ok = storage_error == ESP_OK,
    };
    registry_snapshot_start(camera_http_start(), gate.revision, gate.storage_ok);
    int fd = start_socket();
    int64_t draw_at = 0;
    for (;;) {
        int64_t now = esp_timer_get_time();
        if (gate.face_deadline && now >= gate.face_deadline) {
            forget_face(&gate);
        }
        if (gate.open_until && now >= gate.open_until) {
            close_door(&gate);
        }
        if (gate.screen == ENROLL && now >= gate.enroll_deadline) {
            show_result(&gate, "ENROLL TIMEOUT");
        }
        handle_button(&gate, read_button(), now);
        poll_pc(fd, &gate, now);
        if (now >= draw_at) {
            draw(&gate, now);
            draw_at = now + DISPLAY_INTERVAL_US;
        }
        vTaskDelay(pdMS_TO_TICKS(BUTTON_POLL_MS));
    }
}
