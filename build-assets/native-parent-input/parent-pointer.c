/*
 * Copyright (C) 2026 batocera-gow-full-x86 contributors
 * SPDX-License-Identifier: LGPL-2.1-or-later
 *
 * This library is free software; you can redistribute it and/or modify it under
 * the terms of the GNU Lesser General Public License as published by the Free
 * Software Foundation; either version 2.1, or (at your option) any later version.
 * It is distributed without any warranty; without even the implied warranty of
 * merchantability or fitness for a particular purpose. See COPYING.LGPL-2.1.
 *
 * Public wlroots 0.20.2 API only. Wolf reports absolute position plus raw
 * relative delta for the same movement. Preserve raw relative notifications and
 * stock child constraints without moving the parent-backed cursor twice.
 */
#define _GNU_SOURCE
#define WLR_USE_UNSTABLE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <wlr/backend/wayland.h>
#include <wlr/types/wlr_cursor.h>
#include <wlr/types/wlr_pointer.h>
#include <wlr/types/wlr_relative_pointer_v1.h>

struct cursor_entry {
    struct wlr_cursor *cursor;
    struct cursor_entry *next;
};
struct motion_context {
    struct wlr_cursor *cursor;
    struct wlr_input_device *device;
    bool parent, relative;
};
static struct cursor_entry *cursors;
static _Thread_local struct motion_context *motion;
static struct wlr_cursor *(*real_create)(void);
static void (*real_destroy)(struct wlr_cursor *);
static void (*real_move)(struct wlr_cursor *, struct wlr_input_device *, double, double);
static void (*real_emit)(struct wl_signal *, void *);
static void (*real_relative)(struct wlr_relative_pointer_manager_v1 *, struct wlr_seat *, uint64_t, double, double, double, double);
static bool (*is_wayland)(struct wlr_input_device *);

static void *required(const char *name) {
    void *symbol = dlsym(RTLD_NEXT, name);
    if (!symbol) {
        fprintf(stderr, "gow parent pointer: required public symbol missing: %s\n", name);
        _exit(78);
    }
    return symbol;
}
__attribute__((constructor)) static void initialize(void) {
    const char *prepared = getenv("GOW_PARENT_POINTER_PREPARED");
    if (!prepared || strcmp(prepared, "labwc-0.20.2/wlroots-0.20.2")) {
        fputs("gow parent pointer: supported compositor preparation required\n", stderr);
        _exit(78);
    }
    real_create = required("wlr_cursor_create");
    real_destroy = required("wlr_cursor_destroy");
    real_move = required("wlr_cursor_move");
    real_emit = required("wl_signal_emit_mutable");
    is_wayland = required("wlr_input_device_is_wl");
    real_relative = required("wlr_relative_pointer_manager_v1_send_relative_motion");
    const char *original = getenv("GOW_PARENT_POINTER_ORIGINAL_PRELOAD");
    if (original) {
        if (setenv("LD_PRELOAD", original, 1)) _exit(78);
    } else if (unsetenv("LD_PRELOAD")) {
        _exit(78);
    }
    if (unsetenv("GOW_PARENT_POINTER_ORIGINAL_PRELOAD")) _exit(78);
    if (unsetenv("GOW_PARENT_POINTER_PREPARED")) _exit(78);
}
struct wlr_cursor *wlr_cursor_create(void) {
    struct wlr_cursor *cursor = real_create();
    if (!cursor) return NULL;
    struct cursor_entry *entry = malloc(sizeof(*entry));
    if (!entry) { real_destroy(cursor); return NULL; }
    *entry = (struct cursor_entry){cursor, cursors};
    cursors = entry;
    return cursor;
}
void wlr_cursor_destroy(struct wlr_cursor *cursor) {
    struct cursor_entry **entry = &cursors;
    while (*entry && (*entry)->cursor != cursor) entry = &(*entry)->next;
    if (*entry) {
        struct cursor_entry *removed = *entry;
        *entry = removed->next;
        free(removed);
    }
    real_destroy(cursor);
}
void wl_signal_emit_mutable(struct wl_signal *signal, void *data) {
    struct motion_context context;
    struct motion_context *previous = motion;
    /* A nested unrelated signal must not inherit an outer motion's policy. */
    motion = NULL;
    for (struct cursor_entry *entry = cursors; entry; entry = entry->next) {
        bool relative = signal == &entry->cursor->events.motion;
        if (!relative && signal != &entry->cursor->events.motion_absolute) continue;
        struct wlr_pointer *pointer = relative
            ? ((struct wlr_pointer_motion_event *)data)->pointer
            : ((struct wlr_pointer_motion_absolute_event *)data)->pointer;
        context = (struct motion_context){entry->cursor, &pointer->base,
            is_wayland(&pointer->base), relative};
        motion = &context;
        break;
    }
    real_emit(signal, data);
    motion = previous;
}
void wlr_cursor_move(struct wlr_cursor *cursor, struct wlr_input_device *device,
        double dx, double dy) {
    if (motion && motion->parent && motion->relative && motion->cursor == cursor && motion->device == device) return;
    real_move(cursor, device, dx, dy);
}
void wlr_relative_pointer_manager_v1_send_relative_motion(
        struct wlr_relative_pointer_manager_v1 *manager, struct wlr_seat *seat,
        uint64_t time, double dx, double dy, double raw_dx, double raw_dy) {
    if (motion && motion->parent && !motion->relative) return;
    real_relative(manager, seat, time, dx, dy, raw_dx, raw_dy);
}
