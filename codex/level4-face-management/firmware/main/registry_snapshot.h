#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "esp_http_server.h"

void registry_snapshot_start(httpd_handle_t server, uint32_t revision, bool storage_ok);
void registry_snapshot_publish(uint32_t revision);
