#include "camera_http.h"

#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>

#include "esp_camera.h"
#include "esp_heap_caps.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "img_converters.h"

static const char *TAG = "camera_http";
static SemaphoreHandle_t stream_slot;

enum { FRAME_HEADER_BYTES = 96, MAX_JPEG_BYTES = 128 * 1024 };

typedef struct {
    uint8_t *data;
    size_t length;
    bool overflow;
} jpeg_buffer_t;

static size_t collect_jpeg(void *arg, size_t index, const void *data, size_t length)
{
    jpeg_buffer_t *jpeg = arg;
    if (jpeg->overflow || index > MAX_JPEG_BYTES || length > MAX_JPEG_BYTES - index) {
        jpeg->overflow = true;
        return 0;
    }
    if (length == 0) {
        return 0;
    }
    memcpy(jpeg->data + index, data, length);
    jpeg->length = index + length;
    return length;
}

static esp_err_t index_handler(httpd_req_t *request)
{
    httpd_resp_set_type(request, "text/html");
    return httpd_resp_sendstr(request,
        "<!doctype html><meta name='viewport' content='width=device-width'>"
        "<title>ESP32-CAM Live</title><h1>ESP32-CAM Live</h1>"
        "<img style='width:100%;max-width:640px' src='/stream' alt='Live camera'>");
}

static void stream_video(httpd_req_t *req)
{
    httpd_resp_set_type(req, "multipart/x-mixed-replace; boundary=frame");
    httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");

    // Reserve space around the JPEG to send one complete multipart segment per frame.
    const size_t capacity = FRAME_HEADER_BYTES + MAX_JPEG_BYTES + 2;
    uint8_t *segment = heap_caps_malloc(capacity, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (segment == NULL) {
        httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "No memory for video");
        return;
    }

    ESP_LOGI(TAG, "Stream client connected");
    int64_t report_at = esp_timer_get_time() + 5000000;
    int64_t capture_max = 0, encode_max = 0, send_max = 0;
    unsigned frames = 0;

    while (true) {
        int64_t start = esp_timer_get_time();
        camera_fb_t *frame = esp_camera_fb_get();
        int64_t captured = esp_timer_get_time();
        if (frame == NULL) {
            ESP_LOGW(TAG, "Video capture timed out after %lld ms",
                     (long long)((captured - start) / 1000));
            break;
        }

        // The GC2145 has no on-sensor JPEG encoder. Gray frames encode only luminance.
        jpeg_buffer_t jpeg = {.data = segment + FRAME_HEADER_BYTES};
        uint8_t quality = frame->format == PIXFORMAT_GRAYSCALE ? 65 : 70;
        bool converted = frame2jpg_cb(frame, quality, collect_jpeg, &jpeg);
        esp_camera_fb_return(frame);
        int64_t encoded = esp_timer_get_time();

        if (!converted || jpeg.overflow || jpeg.length == 0) {
            ESP_LOGW(TAG, "JPEG conversion failed");
            break;
        }

        char header[FRAME_HEADER_BYTES];
        int length = snprintf(header, sizeof(header),
                              "--frame\r\nContent-Type: image/jpeg\r\n"
                              "Content-Length: %u\r\n\r\n",
                              (unsigned)jpeg.length);
        if (length <= 0 || length >= sizeof(header)) {
            break;
        }
        uint8_t *part = jpeg.data - length;
        memcpy(part, header, length);
        memcpy(jpeg.data + jpeg.length, "\r\n", 2);
        esp_err_t error = httpd_resp_send_chunk(req, (const char *)part, length + jpeg.length + 2);
        int64_t sent = esp_timer_get_time();

        if (error != ESP_OK) {
            ESP_LOGI(TAG, "Stream send ended after %lld ms: %s",
                     (long long)((sent - encoded) / 1000), esp_err_to_name(error));
            break;
        }
        ++frames;
        if (captured - start > capture_max) {
            capture_max = captured - start;
        }
        if (encoded - captured > encode_max) {
            encode_max = encoded - captured;
        }
        if (sent - encoded > send_max) {
            send_max = sent - encoded;
        }
        if (sent >= report_at) {
            ESP_LOGI(TAG, "Video %u frames, max ms: capture=%lld jpeg=%lld send=%lld", frames,
                     (long long)(capture_max / 1000), (long long)(encode_max / 1000),
                     (long long)(send_max / 1000));
            report_at = sent + 5000000;
            capture_max = encode_max = send_max = 0;
            frames = 0;
        }
    }
    free(segment);
}

static void stream_task(void *arg)
{
    httpd_req_t *req = arg;
    int sock = httpd_req_to_sockfd(req);
    if (sock >= 0) {
        stream_video(req);
        shutdown(sock, SHUT_RDWR);
    }
    httpd_req_async_handler_complete(req);
    xSemaphoreGive(stream_slot);
    vTaskDelete(NULL);
}

static esp_err_t stream_handler(httpd_req_t *req)
{
    /* Only the video task owns the camera. Another request can retry later. */
    if (xSemaphoreTake(stream_slot, 0) != pdTRUE) {
        httpd_resp_set_status(req, "503 Service Unavailable");
        httpd_resp_set_hdr(req, "Cache-Control", "no-store");
        return httpd_resp_sendstr(req, "Video already in use");
    }
    httpd_req_t *async = NULL;
    esp_err_t error = httpd_req_async_handler_begin(req, &async);
    if (error != ESP_OK) {
        xSemaphoreGive(stream_slot);
        return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "Video request failed");
    }
    if (xTaskCreate(stream_task, "mjpeg_send", 8192, async,
                    tskIDLE_PRIORITY + 4, NULL) != pdPASS) {
        httpd_req_async_handler_complete(async);
        xSemaphoreGive(stream_slot);
        return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "Video task unavailable");
    }
    return ESP_OK;
}

httpd_handle_t camera_http_start(void)
{
    stream_slot = xSemaphoreCreateBinary();
    ESP_ERROR_CHECK(stream_slot ? ESP_OK : ESP_ERR_NO_MEM);
    xSemaphoreGive(stream_slot);

    httpd_config_t config = HTTPD_DEFAULT_CONFIG();
    config.max_open_sockets = 8;
    httpd_handle_t server = NULL;
    ESP_ERROR_CHECK(httpd_start(&server, &config));

    const httpd_uri_t index = {.uri = "/", .method = HTTP_GET, .handler = index_handler};
    const httpd_uri_t stream = {.uri = "/stream", .method = HTTP_GET, .handler = stream_handler};
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &index));
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &stream));
    return server;
}
