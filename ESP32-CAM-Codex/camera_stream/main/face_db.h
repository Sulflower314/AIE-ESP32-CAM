#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FACE_FEAT_DIM      128
#define FACE_FEAT_BYTES    (FACE_FEAT_DIM * 4)
#define FACE_MAX_USERS     8
#define FACE_MATCH_THRESH  0.30f   /* SFace cosine similarity */

/* Result of an identification attempt. */
typedef enum {
    FACE_UNKNOWN = 0,   /* no registered face matched */
    FACE_DENIED,        /* matched, but permission = denied */
    FACE_AUTHORIZED     /* matched and allowed */
} face_result_t;

void face_db_init(void);
void face_db_clear(void);
bool face_db_store(uint8_t id, uint8_t permission, const char *name,
                   const uint8_t *feat_bytes);
size_t face_db_count(void);
face_result_t face_db_match(const float *feat, char *name_out, size_t name_len);
