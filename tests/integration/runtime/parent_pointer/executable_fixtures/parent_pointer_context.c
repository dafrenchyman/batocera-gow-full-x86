/* Public wlroots API test doubles, never installed in the application image. */
#define _GNU_SOURCE
#define WLR_USE_UNSTABLE
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <wlr/backend/wayland.h>
#include <wlr/types/wlr_cursor.h>
#include <wlr/types/wlr_pointer.h>
#include <wlr/types/wlr_relative_pointer_v1.h>

extern int fixture_moves, fixture_notifications;
extern void (*fixture_callback)(struct wl_signal *, void *);
extern struct wlr_input_device *fixture_parent;

#ifndef DRIVER
int fixture_moves, fixture_notifications;
void (*fixture_callback)(struct wl_signal *, void *);
struct wlr_input_device *fixture_parent;
struct wlr_cursor *wlr_cursor_create(void) {
    struct wlr_cursor *cursor = calloc(1, sizeof(*cursor));
    return cursor;
}
void wlr_cursor_destroy(struct wlr_cursor *cursor) { free(cursor); }
void wlr_cursor_move(struct wlr_cursor *cursor, struct wlr_input_device *device,
        double dx, double dy) {
    (void)cursor; (void)device; (void)dx; (void)dy;
    fixture_moves++;
}
void wl_signal_emit_mutable(struct wl_signal *signal, void *data) {
    fixture_callback(signal, data);
}
bool wlr_input_device_is_wl(struct wlr_input_device *device) {
    return device == fixture_parent;
}
#ifndef OMIT_RELATIVE
void wlr_relative_pointer_manager_v1_send_relative_motion(
        struct wlr_relative_pointer_manager_v1 *manager, struct wlr_seat *seat,
        uint64_t time, double dx, double dy, double raw_dx, double raw_dy) {
    (void)manager; (void)seat; (void)time; (void)dx; (void)dy;
    (void)raw_dx; (void)raw_dy;
    fixture_notifications++;
}
#endif
#else
static struct wlr_cursor *cursor, *other;
static struct wlr_pointer parent, final;
static struct wl_signal unrelated;
static const char *scenario;
static int depth;
static void movement(struct wlr_cursor *target, struct wlr_input_device *device) {
    wlr_cursor_move(target, device, 15, 10);
    wlr_relative_pointer_manager_v1_send_relative_motion(NULL, NULL, 0, 15, 10, 15, 10);
}
static void dispatch(struct wl_signal *signal, void *data) {
    if (depth) {
        struct wlr_input_device *device = signal == &cursor->events.motion
            ? &((struct wlr_pointer_motion_event *)data)->pointer->base
            : fixture_parent;
        movement(cursor, device);
        return;
    }
    if (strncmp(scenario, "nested-unrelated", 16) == 0) {
        depth++;
        wl_signal_emit_mutable(&unrelated, NULL);
        depth--;
        movement(cursor, fixture_parent);
    } else if (strncmp(scenario, "nested-final", 12) == 0) {
        struct wlr_pointer_motion_event nested = {.pointer = &final};
        depth++;
        wl_signal_emit_mutable(&cursor->events.motion, &nested);
        depth--;
        movement(cursor, fixture_parent);
    } else if (strcmp(scenario, "other-cursor") == 0) {
        movement(other, fixture_parent);
    } else {
        bool relative = signal == &cursor->events.motion;
        struct wlr_pointer *pointer = relative
            ? ((struct wlr_pointer_motion_event *)data)->pointer
            : ((struct wlr_pointer_motion_absolute_event *)data)->pointer;
        movement(cursor, &pointer->base);
    }
}
int main(int argc, char **argv) {
    if (argc != 2) return 64;
    scenario = argv[1];
    if (strcmp(scenario, "environment") == 0) {
        printf("preload=%s\nprepared=%s\noriginal=%s\n",
            getenv("LD_PRELOAD") ? getenv("LD_PRELOAD") : "<absent>",
            getenv("GOW_PARENT_POINTER_PREPARED") ? "present" : "<absent>",
            getenv("GOW_PARENT_POINTER_ORIGINAL_PRELOAD") ? "present" : "<absent>");
        fflush(stdout);
        execl("/usr/bin/env", "env", NULL);
        return 70;
    }
    cursor = wlr_cursor_create();
    other = wlr_cursor_create();
    if (!cursor || !other) return 71;
    fixture_parent = &parent.base;
    fixture_callback = dispatch;
    bool relative = strstr(scenario, "absolute") == NULL;
    bool nonwayland = strncmp(scenario, "final-", 6) == 0;
    struct wlr_pointer *pointer = nonwayland ? &final : &parent;
    struct wlr_pointer_motion_event event = {.pointer = pointer};
    struct wlr_pointer_motion_absolute_event absolute = {.pointer = pointer};
    if (strcmp(scenario, "outside") == 0) movement(cursor, fixture_parent);
    else wl_signal_emit_mutable(relative ? &cursor->events.motion : &cursor->events.motion_absolute,
        relative ? (void *)&event : (void *)&absolute);
    /* A completed dispatch must leave no active event context. */
    movement(cursor, fixture_parent);
    printf("moves=%d notifications=%d\n", fixture_moves, fixture_notifications);
    wlr_cursor_destroy(other);
    wlr_cursor_destroy(cursor);
    return 0;
}
#endif
