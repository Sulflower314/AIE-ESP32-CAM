#pragma once

typedef enum {
    DOOR_FACE_PRESENCE,
    DOOR_FACE_IDENTITY,
} door_mode_t;

void run_face_gate(door_mode_t mode);
