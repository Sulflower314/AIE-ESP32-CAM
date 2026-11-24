/* Face feature database stored in NVS.
 *
 * Each user occupies a namespace "u0" .. "u7" with:
 *   "feat"  blob  - 128 float32 (512 bytes)
 *   "perm"  u8    - 1 = authorized, 0 = registered but denied
 *   "name"  str   - display name
 *
 * Staying in NVS means features survive power cycles (level 4 requirement)
 * and are written at runtime, so no rebuild/reflash is needed to add users.
 */
#include "face_db.h"

#include <string.h>
#include <stdlib.h>
#include <math.h>

#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"

static const char *TAG = "face_db";
static const char *NS = "face_db";

void face_db_init(void)
{
    /* nvs_flash_init() is already called by init_wifi(); opening a namespace
     * here just confirms the partition is usable. */
    nvs_handle_t h;
    esp_err_t err = nvs_open(NS, NVS_READWRITE, &h);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "open %s failed: %s", NS, esp_err_to_name(err));
        return;
    }
    nvs_close(h);
    ESP_LOGI(TAG, "ready (max %d users)", FACE_MAX_USERS);
}

void face_db_clear(void)
{
    nvs_handle_t h;
    if (nvs_open(NS, NVS_READWRITE, &h) != ESP_OK) {
        return;
    }
    for (uint8_t i = 0; i < FACE_MAX_USERS; ++i) {
        char ns[8];
        snprintf(ns, sizeof(ns), "u%u", i);
        nvs_handle_t uh;
        if (nvs_open_from_partition("nvs", ns, NVS_READWRITE, &uh) == ESP_OK) {
            nvs_erase_all(uh);
            nvs_commit(uh);
            nvs_close(uh);
        }
    }
    nvs_close(h);
    ESP_LOGI(TAG, "all users cleared");
}

bool face_db_store(uint8_t id, uint8_t permission, const char *name,
                   const uint8_t *feat_bytes)
{
    if (id >= FACE_MAX_USERS) {
        return false;
    }

    char ns[8];
    snprintf(ns, sizeof(ns), "u%u", id);
    nvs_handle_t h;
    esp_err_t err = nvs_open_from_partition("nvs", ns, NVS_READWRITE, &h);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "open %s failed: %s", ns, esp_err_to_name(err));
        return false;
    }

    err = nvs_set_blob(h, "feat", feat_bytes, FACE_FEAT_BYTES);
    if (err == ESP_OK) {
        err = nvs_set_u8(h, "perm", permission);
    }
    if (err == ESP_OK) {
        err = nvs_set_str(h, "name", name ? name : "");
    }
    if (err == ESP_OK) {
        err = nvs_commit(h);
    }
    nvs_close(h);

    if (err != ESP_OK) {
        ESP_LOGE(TAG, "store user %u failed: %s", id, esp_err_to_name(err));
        return false;
    }
    ESP_LOGI(TAG, "stored user %u (%s, perm=%u)", id, name ? name : "?", permission);
    return true;
}

size_t face_db_count(void)
{
    size_t count = 0;
    for (uint8_t i = 0; i < FACE_MAX_USERS; ++i) {
        char ns[8];
        snprintf(ns, sizeof(ns), "u%u", i);
        nvs_handle_t h;
        if (nvs_open_from_partition("nvs", ns, NVS_READONLY, &h) == ESP_OK) {
            size_t len = FACE_FEAT_BYTES;
            void *buf = malloc(FACE_FEAT_BYTES);
            if (buf && nvs_get_blob(h, "feat", buf, &len) == ESP_OK &&
                len == FACE_FEAT_BYTES) {
                ++count;
            }
            free(buf);
            nvs_close(h);
        }
    }
    return count;
}

/* Cosine similarity between two 128-dim float vectors. */
static float cosine_sim(const float *a, const float *b)
{
    float dot = 0.0f;
    float na = 0.0f;
    float nb = 0.0f;
    for (int i = 0; i < FACE_FEAT_DIM; ++i) {
        dot += a[i] * b[i];
        na += a[i] * a[i];
        nb += b[i] * b[i];
    }
    if (na <= 1e-9f || nb <= 1e-9f) {
        return 0.0f;
    }
    return dot / (sqrtf(na) * sqrtf(nb));
}

face_result_t face_db_match(const float *feat, char *name_out, size_t name_len)
{
    float best = -1.0f;
    uint8_t best_perm = 0;
    char best_name[32] = {0};

    for (uint8_t i = 0; i < FACE_MAX_USERS; ++i) {
        char ns[8];
        snprintf(ns, sizeof(ns), "u%u", i);
        nvs_handle_t h;
        if (nvs_open_from_partition("nvs", ns, NVS_READONLY, &h) != ESP_OK) {
            continue;
        }

        float stored[FACE_FEAT_DIM];
        size_t len = sizeof(stored);
        esp_err_t err = nvs_get_blob(h, "feat", stored, &len);
        if (err == ESP_OK && len == sizeof(stored)) {
            uint8_t perm = 0;
            nvs_get_u8(h, "perm", &perm);
            char nm[32] = {0};
            size_t nmlen = sizeof(nm);
            nvs_get_str(h, "name", nm, &nmlen);

            float sim = cosine_sim(feat, stored);
            if (sim > best) {
                best = sim;
                best_perm = perm;
                snprintf(best_name, sizeof(best_name), "%s", nm);
            }
        }
        nvs_close(h);
    }

    ESP_LOGI(TAG, "best match %.3f (%s, perm=%u)", best, best_name, best_perm);
    if (name_out && name_len > 0) {
        snprintf(name_out, name_len, "%s", best_name);
    }

    if (best < FACE_MATCH_THRESH) {
        return FACE_UNKNOWN;
    }
    return best_perm ? FACE_AUTHORIZED : FACE_DENIED;
}
