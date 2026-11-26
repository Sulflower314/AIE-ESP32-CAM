#include "user_store.h"

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "nvs.h"
#include "nvs_flash.h"

enum { RECORD_VERSION = 1 };
typedef struct {
    uint32_t version;
    uint32_t allowed;
    float feature[FEATURE_SIZE];
} face_user_t;

static const char *const partition = "face_nvs";
static nvs_handle_t storage;
static face_user_t users[USER_LIMIT + 1];  // IDs start at 1. Zero means no match.

bool normalize_feature(float feature[FEATURE_SIZE])
{
    float squared = 0.0f;
    for (unsigned i = 0; i < FEATURE_SIZE; ++i) {
        squared += feature[i] * feature[i];
    }
    if (!isfinite(squared) || squared < 0.000001f) {
        return false;
    }
    float scale = 1.0f / sqrtf(squared);
    for (unsigned i = 0; i < FEATURE_SIZE; ++i) {
        feature[i] *= scale;
    }
    return true;
}

esp_err_t user_store_init(void)
{
    esp_err_t error = nvs_flash_init_partition(partition);
    if (error != ESP_OK) {
        return error;
    }
    error = nvs_open_from_partition(partition, "users", NVS_READWRITE, &storage);
    if (error != ESP_OK) {
        return error;
    }
    for (unsigned id = 1; id <= USER_LIMIT; ++id) {
        char key[8];
        snprintf(key, sizeof(key), "u%u", id);
        size_t length = sizeof(users[id]);
        error = nvs_get_blob(storage, key, &users[id], &length);
        if (error == ESP_ERR_NVS_NOT_FOUND) {
            continue;
        }
        if (error != ESP_OK || length != sizeof(users[id]) ||
            users[id].version != RECORD_VERSION || users[id].allowed > 1 ||
            !normalize_feature(users[id].feature)) {
            nvs_close(storage);
            return error != ESP_OK ? error : ESP_ERR_INVALID_STATE;
        }
    }
    return ESP_OK;
}

bool user_exists(unsigned id)
{
    return id > 0 && id <= USER_LIMIT && users[id].version == RECORD_VERSION;
}

bool user_allowed(unsigned id)
{
    return user_exists(id) && users[id].allowed;
}

unsigned user_free_slot(void)
{
    for (unsigned id = 1; id <= USER_LIMIT; ++id) {
        if (!user_exists(id)) {
            return id;
        }
    }
    return 0;
}

const float *user_feature(unsigned id)
{
    return user_exists(id) ? users[id].feature : NULL;
}

static esp_err_t save(unsigned id, const face_user_t *record)
{
    char key[8];
    snprintf(key, sizeof(key), "u%u", id);
    esp_err_t error = record ? nvs_set_blob(storage, key, record, sizeof(*record))
                             : nvs_erase_key(storage, key);
    if (error == ESP_OK) {
        error = nvs_commit(storage);
    }
    if (error == ESP_OK) {
        users[id] = record ? *record : (face_user_t){0};
    }
    return error;
}

esp_err_t user_enroll(unsigned id, const float feature[FEATURE_SIZE], bool allowed)
{
    if (id == 0 || id > USER_LIMIT || user_exists(id)) {
        return ESP_ERR_INVALID_ARG;
    }
    face_user_t record = {.version = RECORD_VERSION, .allowed = allowed};
    memcpy(record.feature, feature, sizeof(record.feature));
    return save(id, &record);
}

esp_err_t user_set_permission(unsigned id, bool allowed)
{
    if (!user_exists(id)) {
        return ESP_ERR_NOT_FOUND;
    }
    face_user_t record = users[id];
    record.allowed = allowed;
    return save(id, &record);
}

esp_err_t user_delete(unsigned id)
{
    return user_exists(id) ? save(id, NULL) : ESP_ERR_NOT_FOUND;
}
