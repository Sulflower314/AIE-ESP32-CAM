#pragma once

#include <stdbool.h>

#include "esp_err.h"

enum { USER_LIMIT = 8, FEATURE_SIZE = 128 };

esp_err_t user_store_init(void);
bool user_exists(unsigned id);
bool user_allowed(unsigned id);
unsigned user_free_slot(void);
bool normalize_feature(float feature[FEATURE_SIZE]);
const float *user_feature(unsigned id);
esp_err_t user_enroll(unsigned id, const float feature[FEATURE_SIZE], bool allowed);
esp_err_t user_set_permission(unsigned id, bool allowed);
esp_err_t user_delete(unsigned id);
