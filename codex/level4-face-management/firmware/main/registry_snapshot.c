#include "registry_snapshot.h"

#include <netinet/in.h>
#include <stdlib.h>
#include <string.h>

#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "user_store.h"

enum {
    HEADER_BYTES = 9,
    FEATURE_BYTES = FEATURE_SIZE * sizeof(float),
    SNAPSHOT_BYTES = HEADER_BYTES + USER_LIMIT * (2 + FEATURE_BYTES),
};

static SemaphoreHandle_t snapshot_lock;
static uint8_t snapshot[SNAPSHOT_BYTES];
static size_t snapshot_size;

void registry_snapshot_publish(uint32_t revision)
{
    // User records are only edited by the app task. The HTTP task reads a copy.
    xSemaphoreTake(snapshot_lock, portMAX_DELAY);
    memcpy(snapshot, "L4B2", 4);
    uint32_t wire_revision = htonl(revision);
    memcpy(snapshot + 4, &wire_revision, sizeof(wire_revision));
    uint8_t count = 0;
    uint8_t *out = snapshot + HEADER_BYTES;
    for (unsigned id = 1; id <= USER_LIMIT; ++id) {
        const float *feature = user_feature(id);
        if (feature != NULL) {
            *out++ = (uint8_t)id;
            *out++ = user_allowed(id);
            memcpy(out, feature, FEATURE_BYTES);
            out += FEATURE_BYTES;
            ++count;
        }
    }
    snapshot[8] = count;
    snapshot_size = out - snapshot;
    xSemaphoreGive(snapshot_lock);
}

static esp_err_t send_snapshot(httpd_req_t *request)
{
    uint8_t *copy = malloc(SNAPSHOT_BYTES);
    if (copy == NULL) {
        return httpd_resp_send_err(request, HTTPD_500_INTERNAL_SERVER_ERROR, "No memory for user list");
    }
    xSemaphoreTake(snapshot_lock, portMAX_DELAY);
    size_t size = snapshot_size;
    memcpy(copy, snapshot, size);
    xSemaphoreGive(snapshot_lock);
    esp_err_t result;
    if (size == 0) {
        httpd_resp_set_status(request, "503 Service Unavailable");
        result = httpd_resp_sendstr(request, "User storage unavailable");
    } else {
        httpd_resp_set_type(request, "application/octet-stream");
        httpd_resp_set_hdr(request, "Cache-Control", "no-store");
        result = httpd_resp_send(request, (const char *)copy, size);
    }
    free(copy);
    return result;
}

void registry_snapshot_start(httpd_handle_t server, uint32_t revision, bool storage_ok)
{
    snapshot_lock = xSemaphoreCreateMutex();
    ESP_ERROR_CHECK(snapshot_lock != NULL ? ESP_OK : ESP_ERR_NO_MEM);
    if (storage_ok) {
        registry_snapshot_publish(revision);
    }
    const httpd_uri_t uri = {
        .uri = "/level4/users",
        .method = HTTP_GET,
        .handler = send_snapshot,
    };
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &uri));
}
