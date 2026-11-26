#include "camera_http.h"

#include <stdlib.h>
#include <sys/socket.h>

#include "esp_camera.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "img_converters.h"

static const char *TAG = "camera_http";
static SemaphoreHandle_t stream_slot;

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

        /* GC2145 has no hardware JPEG encoder, so convert RGB565 -> JPEG. */
        uint8_t *jpg_buf = NULL;
        size_t jpg_len = 0;
        bool converted = frame2jpg(frame, 70, &jpg_buf, &jpg_len);
        esp_camera_fb_return(frame);
        int64_t encoded = esp_timer_get_time();

        if (!converted || jpg_buf == NULL || jpg_len == 0) {
            ESP_LOGW(TAG, "JPEG conversion failed");
            free(jpg_buf);
            break;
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
