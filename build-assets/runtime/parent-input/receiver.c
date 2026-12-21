/* Actual native Wayland shm receiver. No GPU, input injection or protocol echo.
 * Build against public wayland-client/xdg-shell; run against stock libraries.
 */
#define _GNU_SOURCE
#include <wayland-client.h>
#include "xdg-shell-client-protocol.h"
#include "relative-pointer-client-protocol.h"
#include "pointer-constraints-client-protocol.h"
#include <sys/mman.h>
#include <unistd.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static struct wl_display *display;
static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct xdg_wm_base *shell;
static struct wl_surface *surface;
static struct wl_buffer *buffer;
static struct wl_surface *sibling_surface;
static struct xdg_surface *sibling_xdg;
static struct xdg_toplevel *sibling_top;
static struct wl_pointer *pointer;
static struct zwp_relative_pointer_manager_v1 *relative_manager;
static struct zwp_pointer_constraints_v1 *constraints;
static struct zwp_relative_pointer_v1 *relative_pointer;
static struct zwp_locked_pointer_v1 *locked_pointer;
static int relative;
static int focused, buttons, mods, held[256], pointer_x, pointer_y, running = 1;
static char events[65536];
static size_t used;

static void publish(void) {
    FILE *out = fopen("/shared/receiver.next", "w");
    if (!out) exit(10);
    fprintf(out, "{\"backend\":\"wayland\",\"uid\":%u,\"gid\":%u,\"focused\":%s,\"relative\":%s,\"buttons\":%d,\"pointer\":[%d,%d],\"held\":[", getuid(), getgid(), focused ? "true" : "false", relative ? "true" : "false", buttons, pointer_x, pointer_y);
    int count = 0;
    for (int i = 0; i < 256; i++) if (held[i]) fprintf(out, "%s%d", count++ ? "," : "", i);
    fprintf(out, "],\"events\":[%s]}", events);
    fclose(out);
    if (rename("/shared/receiver.next", "/shared/receiver.json")) exit(11);
}
static void event(const char *text) {
    size_t length = strlen(text);
    if (used + length + 2 >= sizeof(events)) exit(12);
    if (used) events[used++] = ',';
    memcpy(events + used, text, length + 1);
    used += length;
}
static void keymap(void *data, struct wl_keyboard *keyboard, uint32_t format, int fd, uint32_t size) { close(fd); }
static void enter(void *data, struct wl_keyboard *keyboard, uint32_t serial, struct wl_surface *target, struct wl_array *keys) {
    focused = target == surface;
    memset(held, 0, sizeof(held));
    uint32_t *code;
    wl_array_for_each(code, keys) if (*code < 256) held[*code] = 1;
}
static void leave(void *data, struct wl_keyboard *keyboard, uint32_t serial, struct wl_surface *target) { focused = 0; memset(held, 0, sizeof(held)); }
static void key(void *data, struct wl_keyboard *keyboard, uint32_t serial, uint32_t time, uint32_t code, uint32_t state) {
    char text[160];
    if (code < 256) held[code] = state;
    snprintf(text, sizeof(text), "{\"type\":%u,\"code\":%u,\"mod\":%d,\"repeat\":0,\"focused\":%s}", state ? 0x300 : 0x301, code, mods, focused ? "true" : "false");
    event(text);
}
static void modifiers(void *data, struct wl_keyboard *keyboard, uint32_t serial, uint32_t depressed, uint32_t latched, uint32_t locked, uint32_t group) { mods = depressed | latched | locked; }
static void repeat(void *data, struct wl_keyboard *keyboard, int32_t rate, int32_t delay) {}
static const struct wl_keyboard_listener keyboard_listener = {keymap, enter, leave, key, modifiers, repeat};
static void pointer_enter(void *data, struct wl_pointer *pointer, uint32_t serial, struct wl_surface *target, wl_fixed_t x, wl_fixed_t y) { pointer_x = wl_fixed_to_int(x); pointer_y = wl_fixed_to_int(y); }
static void pointer_leave(void *data, struct wl_pointer *pointer, uint32_t serial, struct wl_surface *target) { buttons = 0; }
static void motion(void *data, struct wl_pointer *pointer, uint32_t time, wl_fixed_t x, wl_fixed_t y) {
    pointer_x = wl_fixed_to_int(x); pointer_y = wl_fixed_to_int(y);
    char text[120];
    snprintf(text, sizeof(text), "{\"type\":1024,\"x\":%d,\"y\":%d}", pointer_x, pointer_y); event(text);
}
static void button(void *data, struct wl_pointer *pointer, uint32_t serial, uint32_t time, uint32_t code, uint32_t state) {
    char text[120];
    if (code == 272) buttons = state;
    snprintf(text, sizeof(text), "{\"type\":%u,\"button\":%u}", state ? 0x401 : 0x402, code); event(text);
}
static void axis(void *data, struct wl_pointer *pointer, uint32_t time, uint32_t axis, wl_fixed_t value) {
    char text[120];
    snprintf(text, sizeof(text), "{\"type\":1027,\"axis\":%u,\"value\":%f}", axis, wl_fixed_to_double(value)); event(text);
}
static const struct wl_pointer_listener pointer_listener = {.enter=pointer_enter, .leave=pointer_leave, .motion=motion, .button=button, .axis=axis};
static void relative_motion(void *data, struct zwp_relative_pointer_v1 *object, uint32_t time_hi, uint32_t time_lo, wl_fixed_t dx, wl_fixed_t dy, wl_fixed_t raw_dx, wl_fixed_t raw_dy) {
    char text[160];
    snprintf(text, sizeof(text), "{\"type\":1028,\"xrel\":%f,\"yrel\":%f}", wl_fixed_to_double(dx), wl_fixed_to_double(dy));
    event(text);
}
static const struct zwp_relative_pointer_v1_listener relative_listener = {relative_motion};
static void locked(void *data, struct zwp_locked_pointer_v1 *object) { relative = 1; }
static void unlocked(void *data, struct zwp_locked_pointer_v1 *object) { relative = 0; }
static const struct zwp_locked_pointer_v1_listener locked_listener = {locked, unlocked};
static void capabilities(void *data, struct wl_seat *seat, uint32_t capabilities) {
    if (capabilities & WL_SEAT_CAPABILITY_KEYBOARD) wl_keyboard_add_listener(wl_seat_get_keyboard(seat), &keyboard_listener, NULL);
    /* Bind v4 pointer, whose complete listener is the five entries above. */
    if (capabilities & WL_SEAT_CAPABILITY_POINTER) {
        pointer = wl_seat_get_pointer(seat);
        wl_pointer_add_listener(pointer, &pointer_listener, NULL);
    }
}
static void seat_name(void *data, struct wl_seat *seat, const char *name) {}
static const struct wl_seat_listener seat_listener = {capabilities, seat_name};
static void ping(void *data, struct xdg_wm_base *base, uint32_t serial) { xdg_wm_base_pong(base, serial); }
static const struct xdg_wm_base_listener shell_listener = {ping};
static void global(void *data, struct wl_registry *registry, uint32_t name, const char *interface, uint32_t version) {
    if (!strcmp(interface, "wl_compositor")) compositor = wl_registry_bind(registry, name, &wl_compositor_interface, 4);
    else if (!strcmp(interface, "wl_shm")) shm = wl_registry_bind(registry, name, &wl_shm_interface, 1);
    else if (!strcmp(interface, "xdg_wm_base")) { shell = wl_registry_bind(registry, name, &xdg_wm_base_interface, 1); xdg_wm_base_add_listener(shell, &shell_listener, NULL); }
    else if (!strcmp(interface, "wl_seat")) { struct wl_seat *seat = wl_registry_bind(registry, name, &wl_seat_interface, 4); wl_seat_add_listener(seat, &seat_listener, NULL); }
    else if (!strcmp(interface, "zwp_relative_pointer_manager_v1")) relative_manager = wl_registry_bind(registry, name, &zwp_relative_pointer_manager_v1_interface, 1);
    else if (!strcmp(interface, "zwp_pointer_constraints_v1")) constraints = wl_registry_bind(registry, name, &zwp_pointer_constraints_v1_interface, 1);
}
static void removed(void *data, struct wl_registry *registry, uint32_t name) {}
static const struct wl_registry_listener registry_listener = {global, removed};
static void configure(void *data, struct xdg_surface *xdg, uint32_t serial) {
    xdg_surface_ack_configure(xdg, serial);
    struct wl_surface *target = data ? data : surface;
    wl_surface_attach(target, buffer, 0, 0);
    wl_surface_damage(target, 0, 0, 640, 480);
    wl_surface_commit(target);
}
static const struct xdg_surface_listener surface_listener = {configure};
static void toplevel_configure(void *data, struct xdg_toplevel *top, int32_t width, int32_t height, struct wl_array *states) {}
static void close_window(void *data, struct xdg_toplevel *top) { running = 0; }
static const struct xdg_toplevel_listener toplevel_listener = {toplevel_configure, close_window};
int main(void) {
    display = wl_display_connect(NULL);
    if (!display) return 1;
    wl_registry_add_listener(wl_display_get_registry(display), &registry_listener, NULL);
    if (wl_display_roundtrip(display) < 0 || !compositor || !shm || !shell) return 2;
    surface = wl_compositor_create_surface(compositor);
    struct xdg_surface *xdg = xdg_wm_base_get_xdg_surface(shell, surface);
    xdg_surface_add_listener(xdg, &surface_listener, NULL);
    struct xdg_toplevel *top = xdg_surface_get_toplevel(xdg);
    xdg_toplevel_add_listener(top, &toplevel_listener, NULL);
    xdg_toplevel_set_title(top, "Owned parent input receiver");
    xdg_toplevel_set_fullscreen(top, NULL);
    int fd = memfd_create("parent-input-pixels", MFD_CLOEXEC);
    if (fd < 0 || ftruncate(fd, 640 * 480 * 4)) return 3;
    void *pixels = mmap(NULL, 640 * 480 * 4, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (pixels == MAP_FAILED) return 4;
    memset(pixels, 0x80, 640 * 480 * 4);
    struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, 640 * 480 * 4);
    buffer = wl_shm_pool_create_buffer(pool, 0, 640, 480, 640 * 4, WL_SHM_FORMAT_XRGB8888);
    wl_shm_pool_destroy(pool); close(fd);
    wl_surface_commit(surface);
    time_t deadline = time(NULL) + 60;
    while (running && time(NULL) < deadline && access("/shared/stop", F_OK) &&
           access("/shared/receiver-stop", F_OK)) {
        if (pointer && relative_manager && !relative_pointer) {
            relative_pointer = zwp_relative_pointer_manager_v1_get_relative_pointer(relative_manager, pointer);
            zwp_relative_pointer_v1_add_listener(relative_pointer, &relative_listener, NULL);
        }
        int want_relative = access("/shared/relative", F_OK) == 0;
        if (want_relative && !locked_pointer && pointer && constraints) {
            locked_pointer = zwp_pointer_constraints_v1_lock_pointer(constraints, surface, pointer, NULL, ZWP_POINTER_CONSTRAINTS_V1_LIFETIME_PERSISTENT);
            zwp_locked_pointer_v1_add_listener(locked_pointer, &locked_listener, NULL);
            wl_surface_commit(surface);
        } else if (!want_relative && locked_pointer) {
            zwp_locked_pointer_v1_destroy(locked_pointer);
            locked_pointer = NULL;
            relative = 0;
        }
        int unfocus = access("/shared/unfocus", F_OK) == 0;
        if (unfocus && !sibling_surface) {
            sibling_surface = wl_compositor_create_surface(compositor);
            sibling_xdg = xdg_wm_base_get_xdg_surface(shell, sibling_surface);
            xdg_surface_add_listener(sibling_xdg, &surface_listener, sibling_surface);
            sibling_top = xdg_surface_get_toplevel(sibling_xdg);
            xdg_toplevel_add_listener(sibling_top, &toplevel_listener, NULL);
            xdg_toplevel_set_title(sibling_top, "Owned focus sibling");
            wl_surface_commit(sibling_surface);
        } else if (!unfocus && sibling_surface) {
            xdg_toplevel_destroy(sibling_top);
            xdg_surface_destroy(sibling_xdg);
            wl_surface_destroy(sibling_surface);
            sibling_surface = NULL;
        }
        while (wl_display_prepare_read(display) != 0) if (wl_display_dispatch_pending(display) < 0) return 5;
        wl_display_flush(display);
        struct pollfd ready = {wl_display_get_fd(display), POLLIN, 0};
        int result = poll(&ready, 1, 10);
        if (result > 0) { if (wl_display_read_events(display) < 0) break; }
        else wl_display_cancel_read(display);
        if (wl_display_dispatch_pending(display) < 0) break;
        publish();
    }
    wl_display_disconnect(display);
    munmap(pixels, 640 * 480 * 4);
    return 0;
}
