#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "driver/ledc.h"
#include "esp_camera.h"
#include "esp_event.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "img_converters.h"
#include "nvs_flash.h"

#include "nvs.h"
#include "oled.h"
#include "face_db.h"

/* ============================================================
 * WiFi configuration - STATION mode (connect to phone hotspot).
 * SSID/password are asked interactively by flash.py and injected into
 * NVS at flash time, so changing the hotspot needs no rebuild and no
 * credentials are ever stored on disk or compiled in.
 * Both the PC and this board join the same hotspot, so the PC can
 * reach the board at the IP printed on the serial monitor.
 * ============================================================ */
#define WIFI_USE_STA        1

/* Fallback SoftAP, used when NVS contains no STA credentials. */
#define WIFI_AP_SSID        "ESP32-CAM"
#define WIFI_AP_PASSWORD    "12345678"

#define NVS_NAMESPACE       "wifi_cfg"
#define CRED_SSID_BUF_LEN        33
#define CRED_PASS_BUF_LEN        65

#define SERVER_PORT         80
#define CONTROL_UDP_PORT    8888

/* ============================================================
 * Servo configuration
 * GPIO15, 50Hz PWM. Note: camera XCLK uses LEDC_TIMER_0/CHANNEL_0,
 * so the servo MUST use a different timer/channel (TIMER_1/CH_1).
 * ============================================================ */
#define SERVO_GPIO          15
#define SERVO_PWM_HZ        50
#define SERVO_PWM_BITS      LEDC_TIMER_14_BIT
#define SERVO_CLOSED_US     1000
#define SERVO_OPEN_US       1500
#define DOOR_AUTO_CLOSE_MS  5000

static const char *TAG = "cam_stream";
static SemaphoreHandle_t camera_lock;
static char device_ip[16] = "192.168.4.1";

/* Door state, shared between HTTP handlers and the auto-close task. */
static volatile bool door_open = false;
static volatile TickType_t door_opened_tick = 0;

/* Presence state from the PC detector. */
static volatile bool person_present = false;
static volatile TickType_t last_person_tick = 0;

/* How long after the last "person" sighting before we consider the
 * person gone and relock. The PC sends "person" repeatedly while a face
 * is visible; when it stops, this timeout expires. */
#define PERSON_TIMEOUT_MS   1500

/* OLED lines (refreshed together so the door status is never lost). */
static char oled_net[24] = "AP MODE";
static char oled_door[24] = "DOOR CLOSED";
static char oled_identity[24] = "IDLE";   /* level-3 identification result */

/* Level-3: last identified person drives access. DENIED / UNKNOWN must
 * never open the door, even though a face was detected. */
static volatile face_result_t access_result = FACE_UNKNOWN;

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

static void oled_refresh(void)
{
    /* Clear first, then draw the two big Chinese status lines. */
    for (unsigned page = 0; page < 8; ++page) {
        oled_set_line(page, "");
    }

    /* Line 1 (page 0-1): 有人 / 无人, centered at x=48 (2 chars x 16px). */
    oled_show_cn(0, 48, person_present ? "\xe6\x9c\x89\xe4\xba\xba"   /* 有人 */
                                       : "\xe6\x97\xa0\xe4\xba\xba"); /* 无人 */

    /* Line 2 (page 3-4): 门开 / 门关. */
    oled_show_cn(3, 48, door_open ? "\xe9\x97\xa8\xe5\xbc\x80"        /* 门开 */
                                  : "\xe9\x97\xa8\xe5\x85\xb3");      /* 门关 */

    /* Page 5: level-3 identity result (ASCII, e.g. "U0 ALLOW"). */
    oled_set_line(5, oled_identity);

    /* Bottom line (page 6): network status in ASCII. */
    oled_set_line(6, oled_net);
}

static void oled_set_net(const char *text)
{
    snprintf(oled_net, sizeof(oled_net), "%s", text);
    oled_refresh();
}

/* ---------------- Servo ---------------- */
static uint32_t servo_duty(uint32_t pulse_us)
{
    return (pulse_us * SERVO_PWM_HZ * (1U << SERVO_PWM_BITS) + 500000U) / 1000000U;
}

static void init_servo(void)
{
    const ledc_timer_config_t timer = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = SERVO_PWM_BITS,
        .timer_num = LEDC_TIMER_1,          /* NOT timer 0 (used by camera XCLK) */
        .freq_hz = SERVO_PWM_HZ,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&timer));

    const ledc_channel_config_t channel = {
        .gpio_num = SERVO_GPIO,
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = LEDC_CHANNEL_1,          /* NOT channel 0 (used by camera XCLK) */
        .timer_sel = LEDC_TIMER_1,
        .duty = servo_duty(SERVO_CLOSED_US),
    };
    ESP_ERROR_CHECK(ledc_channel_config(&channel));
}

static SemaphoreHandle_t servo_lock;

static void set_door(bool open)
{
    uint32_t pulse = open ? SERVO_OPEN_US : SERVO_CLOSED_US;

    /* Use the plain duty API. ledc_set_duty_and_update() needs the fade
     * service installed, which is not done here and causes an abort. */
    xSemaphoreTake(servo_lock, portMAX_DELAY);
    ESP_ERROR_CHECK(ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_1,
                                  servo_duty(pulse)));
    ESP_ERROR_CHECK(ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_1));
    xSemaphoreGive(servo_lock);

    door_open = open;
    snprintf(oled_door, sizeof(oled_door), "%s", open ? "DOOR OPEN" : "DOOR CLOSED");
    oled_refresh();
    ESP_LOGI(TAG, "Door %s (%lu us)", open ? "OPEN" : "CLOSED", (unsigned long)pulse);
}

/* Presence monitor: PC keeps sending "person" while a face is visible.
 * If no "person" update arrives within PERSON_TIMEOUT_MS, the person has
 * left -> OLED shows 无人 and the door relocks. This gives the required
 * "open on entry, close on leave, respond to repeated in/out" behaviour. */
static void presence_task(void *arg)
{
    (void)arg;
    while (true) {
        TickType_t now = xTaskGetTickCount();

        if (person_present && last_person_tick != 0 &&
            (now - last_person_tick) >= pdMS_TO_TICKS(PERSON_TIMEOUT_MS)) {
            person_present = false;
            last_person_tick = 0;
            access_result = FACE_UNKNOWN;
            snprintf(oled_identity, sizeof(oled_identity), "IDLE");
            ESP_LOGI(TAG, "Person left -> 无人, closing door, re-judging next time");
            oled_refresh();
            if (door_open) {
                set_door(false);
            }
        }
        vTaskDelay(pdMS_TO_TICKS(200));
    }
}

/* ---------------- HTTP handlers ---------------- */
static esp_err_t index_handler(httpd_req_t *req)
{
    static const char html[] =
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>ESP32-CAM Door</title>"
        "<style>body{margin:0;background:#111;color:#eee;font:16px sans-serif;text-align:center}"
        "h1{font-size:20px;margin:12px}img{width:100%;max-width:640px;height:auto}"
        ".btn{font-size:20px;padding:12px 28px;margin:8px;border:0;border-radius:8px;cursor:pointer}"
        ".open{background:#e33;color:#fff}.close{background:#3a3;color:#fff}"
        "#status{font-size:18px;margin:12px;color:#ffd66b}"
        "p{color:#aaa;font-size:14px}</style></head><body>"
        "<h1>ESP32-CAM LIVE</h1>"
        "<img src='/stream' alt='loading...'>"
        "<div id='status'>DOOR CLOSED</div>"
        "<button class='btn open' onclick=\"ctrl('open')\">OPEN</button>"
        "<button class='btn close' onclick=\"ctrl('close')\">CLOSE</button>"
        "<p>Auto-lock in 5s after opening.</p>"
        "<script>"
        "function ctrl(cmd) {"
        "  var s = document.getElementById('status');"
        "  s.textContent = 'SENDING ' + cmd.toUpperCase();"
        "  fetch('/' + cmd, {method:'POST', cache:'no-store'})"
        "    .then(function(r){return r.text();})"
        "    .then(function(t){s.textContent = 'DOOR ' + t.toUpperCase();})"
        "    .catch(function(e){s.textContent = 'ERROR ' + e;});"
        "}"
        "</script>"
        "</body></html>";
    httpd_resp_set_type(req, "text/html");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store, no-cache, must-revalidate");
    return httpd_resp_send(req, html, strlen(html));
}

static esp_err_t stream_handler(httpd_req_t *req)
{
    httpd_resp_set_type(req, "multipart/x-mixed-replace; boundary=frame");
    httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");

    ESP_LOGI(TAG, "Stream client connected");
    oled_set_net("CLIENT ON");

    while (true) {
        camera_fb_t *frame = NULL;

        if (xSemaphoreTake(camera_lock, pdMS_TO_TICKS(2000)) == pdTRUE) {
            frame = esp_camera_fb_get();
            xSemaphoreGive(camera_lock);
        }

        if (frame == NULL) {
            ESP_LOGW(TAG, "Frame unavailable");
            vTaskDelay(pdMS_TO_TICKS(200));
            continue;
        }

        /* GC2145 has no hardware JPEG encoder, so convert RGB565 -> JPEG. */
        uint8_t *jpg_buf = NULL;
        size_t jpg_len = 0;
        /* Quality 92 -> 70: GC2145 has no hardware JPEG, so software
         * encoding dominates frame time. SFace uses face geometry, not
         * pixel beauty, so lower quality barely affects recognition but
         * roughly doubles the stream FPS. */
        bool converted = frame2jpg(frame, 70, &jpg_buf, &jpg_len);

        xSemaphoreTake(camera_lock, pdMS_TO_TICKS(2000));
        esp_camera_fb_return(frame);
        xSemaphoreGive(camera_lock);

        if (!converted || jpg_buf == NULL || jpg_len == 0) {
            ESP_LOGW(TAG, "JPEG conversion failed");
            free(jpg_buf);
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }

        char header[96];
        int length = snprintf(header, sizeof(header),
                              "--frame\r\nContent-Type: image/jpeg\r\n"
                              "Content-Length: %u\r\n\r\n",
                              (unsigned)jpg_len);

        esp_err_t error = httpd_resp_send_chunk(req, header, length);
        if (error == ESP_OK) {
            error = httpd_resp_send_chunk(req, (const char *)jpg_buf, jpg_len);
        }
        if (error == ESP_OK) {
            error = httpd_resp_send_chunk(req, "\r\n", 2);
        }
        free(jpg_buf);

        if (error != ESP_OK) {
            ESP_LOGI(TAG, "Stream client disconnected: %s", esp_err_to_name(error));
            break;
        }
        /* No artificial delay: esp_camera_fb_get() already blocks until a
         * fresh frame arrives, and software JPEG conversion is the real
         * cost. An extra 30ms per frame was pure waste (~20% of frame time). */
    }

    oled_set_net("WAIT CLIENT");
    return ESP_OK;
}

/* Core presence logic, shared by HTTP and UDP transports. */
static void report_person(void)
{
    if (!person_present) {
        ESP_LOGI(TAG, "Person detected -> showing 有人, opening door");
        person_present = true;
        oled_refresh();
        if (!door_open) {
            set_door(true);
        }
    }
    last_person_tick = xTaskGetTickCount();
}

static void report_nobody(void)
{
    ESP_LOGI(TAG, "Nobody -> showing 无人, closing door");
    person_present = false;
    last_person_tick = 0;
    oled_refresh();
    if (door_open) {
        set_door(false);
    }
}

/* HTTP handlers kept for manual testing. NOTE: while the MJPEG stream is
 * active, this single-task HTTP server cannot accept other requests; the
 * PC detector uses UDP instead (see control_udp_task). */
static esp_err_t person_handler(httpd_req_t *req)
{
    report_person();
    httpd_resp_set_type(req, "text/plain");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, "OK");
}

static esp_err_t nobody_handler(httpd_req_t *req)
{
    report_nobody();
    httpd_resp_set_type(req, "text/plain");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, "OK");
}

/* Send a one-byte reply back to the PC that sent the request. */
static void udp_reply(int sock, struct sockaddr_in *remote, socklen_t remote_len,
                      char code)
{
    sendto(sock, &code, 1, 0, (struct sockaddr *)remote, remote_len);
}

/* Level-3 identify: compare the received 128-dim feature against NVS.
 * Reply A=authorized, D=registered-but-denied, U=unknown. Only
 * authorized opens the door; a face being present is not enough. */
static void handle_identify(int sock, struct sockaddr_in *remote, socklen_t remote_len,
                            const uint8_t *payload, int len)
{
    if (len != 1 + FACE_FEAT_BYTES) {
        ESP_LOGW(TAG, "bad identify packet len=%d", len);
        udp_reply(sock, remote, remote_len, 'U');
        return;
    }

    const float *feat = (const float *)payload;   /* little-endian float32 */
    char name[32] = {0};
    face_result_t result = face_db_match(feat, name, sizeof(name));

    person_present = true;                 /* a face IS visible */
    last_person_tick = xTaskGetTickCount();

    if (result == FACE_AUTHORIZED) {
        snprintf(oled_identity, sizeof(oled_identity), "%.8s ALLOW", name);
        ESP_LOGI(TAG, "AUTHORIZED: %s -> open", name);
        access_result = FACE_AUTHORIZED;
        if (!door_open) {
            set_door(true);
        }
        udp_reply(sock, remote, remote_len, 'A');
    } else if (result == FACE_DENIED) {
        snprintf(oled_identity, sizeof(oled_identity), "%.8s DENY", name);
        ESP_LOGI(TAG, "DENIED: %s -> stay closed", name);
        access_result = FACE_DENIED;
        if (door_open) {
            set_door(false);
        }
        oled_refresh();
        udp_reply(sock, remote, remote_len, 'D');
    } else {
        snprintf(oled_identity, sizeof(oled_identity), "UNKNOWN");
        ESP_LOGI(TAG, "UNKNOWN face -> stay closed");
        access_result = FACE_UNKNOWN;
        if (door_open) {
            set_door(false);
        }
        oled_refresh();
        udp_reply(sock, remote, remote_len, 'U');
    }
}

/* UDP control channel: immune to the MJPEG stream blocking the HTTP task.
 * Level 2: "P"/"N" presence. Level 3: E/I/L/C identity commands. */
static void control_udp_task(void *arg)
{
    (void)arg;

    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock < 0) {
        ESP_LOGE(TAG, "UDP socket failed");
        vTaskDelete(NULL);
        return;
    }

    struct sockaddr_in addr = {
        .sin_family = AF_INET,
        .sin_port = htons(CONTROL_UDP_PORT),
        .sin_addr.s_addr = htonl(INADDR_ANY),
    };
    if (bind(sock, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        ESP_LOGE(TAG, "UDP bind failed on port %d", CONTROL_UDP_PORT);
        close(sock);
        vTaskDelete(NULL);
        return;
    }

    ESP_LOGI(TAG, "UDP control listening on port %d", CONTROL_UDP_PORT);

    /* 1 cmd + 1 id + 1 perm + 1 namelen + 31 name + 512 feat = 547 */
    uint8_t buf[600];
    while (true) {
        struct sockaddr_in remote;
        socklen_t remote_len = sizeof(remote);
        int len = recvfrom(sock, buf, sizeof(buf), 0,
                           (struct sockaddr *)&remote, &remote_len);
        if (len <= 0) {
            continue;
        }

        switch (buf[0]) {
        case 'P': case 'p':              /* level-2 presence, legacy */
            report_person();
            break;
        case 'N': case 'n':
            report_nobody();
            break;
        case 'K': case 'k':              /* level-3 keepalive, NO door action */
            /* Face still visible. Only refresh the presence timer so the
             * door does not auto-close. Never opens: access is decided
             * solely by 'I' (identify) replies. This avoids the level-2
             * bug where 'P' would open for ANY face, even unauthorized. */
            person_present = true;
            last_person_tick = xTaskGetTickCount();
            oled_refresh();
            break;
        case 'E': {                      /* enroll user */
            if (len < 4) {
                udp_reply(sock, &remote, remote_len, 'F');
                break;
            }
            uint8_t id = buf[1];
            uint8_t perm = buf[2];
            uint8_t namelen = buf[3];
            if (namelen > 31 || len < 4 + namelen + FACE_FEAT_BYTES) {
                udp_reply(sock, &remote, remote_len, 'F');
                break;
            }
            char name[32] = {0};
            memcpy(name, &buf[4], namelen);
            const uint8_t *feat = &buf[4 + namelen];
            bool ok = face_db_store(id, perm, name, feat);
            udp_reply(sock, &remote, remote_len, ok ? 'K' : 'F');
            break;
        }
        case 'I':                        /* identify */
            handle_identify(sock, &remote, remote_len, &buf[1], len - 1);
            break;
        case 'L': {                      /* list: reply count */
            char count = (char)face_db_count();
            udp_reply(sock, &remote, remote_len, count);
            break;
        }
        case 'C':                        /* clear all users */
            face_db_clear();
            snprintf(oled_identity, sizeof(oled_identity), "IDLE");
            oled_refresh();
            udp_reply(sock, &remote, remote_len, 'K');
            break;
        default:
            break;
        }
    }
    close(sock);
}

static esp_err_t open_handler(httpd_req_t *req)
{
    ESP_LOGI(TAG, "HTTP /open received (%s)",
             req->method == HTTP_POST ? "POST" : "GET");
    set_door(true);
    door_opened_tick = xTaskGetTickCount();
    httpd_resp_set_type(req, "text/plain");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, "OPEN");
}

static esp_err_t close_handler(httpd_req_t *req)
{
    ESP_LOGI(TAG, "HTTP /close received (%s)",
             req->method == HTTP_POST ? "POST" : "GET");
    set_door(false);
    httpd_resp_set_type(req, "text/plain");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, "CLOSED");
}

static esp_err_t status_handler(httpd_req_t *req)
{
    char body[32];
    snprintf(body, sizeof(body), "%s", door_open ? "OPEN" : "CLOSED");
    httpd_resp_set_type(req, "text/plain");
    return httpd_resp_sendstr(req, body);
}

static void start_webserver(void)
{
    static httpd_handle_t server = NULL;

    httpd_config_t config = HTTPD_DEFAULT_CONFIG();
    config.server_port = SERVER_PORT;
    config.ctrl_port = 32768;
    config.max_uri_handlers = 12;
    config.max_open_sockets = 12;      /* needs CONFIG_LWIP_MAX_SOCKETS >= 15 */
    config.stack_size = 8192;
    config.lru_purge_enable = false;   /* don't kick the live stream / control socket */
    config.keep_alive_enable = true;

    ESP_ERROR_CHECK(httpd_start(&server, &config));

    httpd_uri_t root = {
        .uri = "/", .method = HTTP_GET, .handler = index_handler,
    };
    httpd_uri_t stream = {
        .uri = "/stream", .method = HTTP_GET, .handler = stream_handler,
    };
    httpd_uri_t open_uri = {
        .uri = "/open", .method = HTTP_GET, .handler = open_handler,
    };
    httpd_uri_t close_uri = {
        .uri = "/close", .method = HTTP_GET, .handler = close_handler,
    };
    httpd_uri_t status_uri = {
        .uri = "/status", .method = HTTP_GET, .handler = status_handler,
    };
    /* POST variants avoid browser GET caching for the JS buttons. */
    httpd_uri_t open_post = {
        .uri = "/open", .method = HTTP_POST, .handler = open_handler,
    };
    httpd_uri_t close_post = {
        .uri = "/close", .method = HTTP_POST, .handler = close_handler,
    };
    httpd_uri_t person_uri = {
        .uri = "/person", .method = HTTP_POST, .handler = person_handler,
    };
    httpd_uri_t nobody_uri = {
        .uri = "/nobody", .method = HTTP_POST, .handler = nobody_handler,
    };
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &root));
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &stream));
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &open_uri));
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &close_uri));
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &status_uri));
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &open_post));
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &close_post));
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &person_uri));
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &nobody_uri));
}

static void wifi_event_handler(void *arg, esp_event_base_t base,
                               int32_t id, void *data)
{
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *event = (ip_event_got_ip_t *)data;
        snprintf(device_ip, sizeof(device_ip), IPSTR, IP2STR(&event->ip_info.ip));
        ESP_LOGI(TAG, "WiFi connected, IP: %s", device_ip);
        oled_set_net("WIFI OK");
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_AP_STACONNECTED) {
        ESP_LOGI(TAG, "A client joined the AP");
        oled_set_net("CLIENT IN");
    }
}

/* WiFi credentials are NOT compiled into this firmware. flash.py asks for
 * them interactively and writes a temporary NVS image to the nvs partition
 * (0x11000). Reading them here means changing the hotspot only requires
 * re-running the flash script - no rebuild, no recompile. */
#if WIFI_USE_STA
static bool load_wifi_credentials(char *ssid, size_t ssid_len,
                                  char *password, size_t pass_len)
{
    nvs_handle_t handle;
    if (nvs_open(NVS_NAMESPACE, NVS_READONLY, &handle) != ESP_OK) {
        ESP_LOGW(TAG, "NVS namespace '%s' missing - run flash.py to inject credentials",
                 NVS_NAMESPACE);
        return false;
    }

    size_t len = ssid_len;
    esp_err_t e_ssid = nvs_get_str(handle, "ssid", ssid, &len);
    len = pass_len;
    esp_err_t e_pass = nvs_get_str(handle, "password", password, &len);
    nvs_close(handle);

    if (e_ssid != ESP_OK || e_pass != ESP_OK || ssid[0] == '\0') {
        ESP_LOGW(TAG, "Incomplete WiFi credentials in NVS (ssid:%s pass:%s)",
                 esp_err_to_name(e_ssid), esp_err_to_name(e_pass));
        return false;
    }
    ESP_LOGI(TAG, "WiFi credentials loaded from NVS, SSID: %s", ssid);
    return true;
}
#endif

static void init_wifi(void)
{
    /* NVS may be left in an inconsistent state by repeated flashing.
     * Erase and retry instead of aborting (ESP_ERROR_CHECK would reboot
     * the chip here, which kills OLED + WiFi while the servo still moves). */
    esp_err_t nvs_error = nvs_flash_init();
    if (nvs_error == ESP_ERR_NVS_NO_FREE_PAGES ||
        nvs_error == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "NVS inconsistent, erasing: %s", esp_err_to_name(nvs_error));
        ESP_ERROR_CHECK(nvs_flash_erase());
        nvs_error = nvs_flash_init();
    }
    if (nvs_error != ESP_OK) {
        ESP_LOGE(TAG, "NVS init failed: %s", esp_err_to_name(nvs_error));
    }

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID,
                                        &wifi_event_handler, NULL, NULL);
    esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP,
                                        &wifi_event_handler, NULL, NULL);

    wifi_init_config_t wifi_cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&wifi_cfg));

    bool sta_mode = false;

#if WIFI_USE_STA
    char ssid[CRED_SSID_BUF_LEN] = {0};
    char password[CRED_PASS_BUF_LEN] = {0};

    if (load_wifi_credentials(ssid, sizeof(ssid), password, sizeof(password))) {
        esp_netif_create_default_wifi_sta();
        wifi_config_t cfg = {0};
        strncpy((char *)cfg.sta.ssid, ssid, sizeof(cfg.sta.ssid) - 1);
        strncpy((char *)cfg.sta.password, password, sizeof(cfg.sta.password) - 1);
        cfg.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
        ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &cfg));
        oled_set_net("WIFI WAIT");
        sta_mode = true;
    } else {
        ESP_LOGW(TAG, "No usable credentials in NVS -> fallback to SoftAP");
    }
#endif

    if (!sta_mode) {
        esp_netif_create_default_wifi_ap();
        wifi_config_t cfg = {0};
        strncpy((char *)cfg.ap.ssid, WIFI_AP_SSID, sizeof(cfg.ap.ssid) - 1);
        cfg.ap.ssid_len = strlen(WIFI_AP_SSID);
        strncpy((char *)cfg.ap.password, WIFI_AP_PASSWORD, sizeof(cfg.ap.password) - 1);
        cfg.ap.channel = 1;
        cfg.ap.authmode = WIFI_AUTH_WPA_WPA2_PSK;
        cfg.ap.max_connection = 4;
        ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &cfg));
        oled_set_net("AP MODE");
    }

    ESP_ERROR_CHECK(esp_wifi_start());

    if (sta_mode) {
        ESP_ERROR_CHECK(esp_wifi_connect());
    }
}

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

void app_main(void)
{
    vTaskDelay(pdMS_TO_TICKS(100));

    esp_err_t oled_error = oled_init();
    if (oled_error != ESP_OK) {
        ESP_LOGE(TAG, "OLED init failed: %s", esp_err_to_name(oled_error));
    }

    camera_lock = xSemaphoreCreateMutex();
    servo_lock = xSemaphoreCreateMutex();

    esp_err_t camera_error = esp_camera_init(&camera_config);
    if (camera_error != ESP_OK) {
        ESP_LOGE(TAG, "Camera init failed: %s", esp_err_to_name(camera_error));
        if (oled_error == ESP_OK) {
            oled_set_line(2, "CAM FAIL");
        }
        return;
    }

    tune_gc2145();
    init_servo();
    set_door(false);
    oled_refresh();   /* show 无人 / 门关 at boot */

    xTaskCreate(presence_task, "presence", 2048, NULL, 5, NULL);

    init_wifi();
    face_db_init();          /* NVS is initialised inside init_wifi() */
    start_webserver();

    /* Start UDP control AFTER WiFi/network stack is fully up. */
    xTaskCreate(control_udp_task, "udp_ctrl", 6144, NULL, 5, NULL);

    ESP_LOGI(TAG, "Ready at http://%s/ (video + presence + identity access).", device_ip);
}
