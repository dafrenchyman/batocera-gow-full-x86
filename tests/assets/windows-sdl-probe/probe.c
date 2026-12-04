#include <SDL.h>
#include <SDL_config.h>
#include <windows.h>

#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#ifndef SDL_MAIN_HANDLED
#error "Build the console probe with SDL_MAIN_HANDLED"
#endif
#ifndef SDL_SOURCE_REVISION
#error "Build the probe with the pinned SDL_SOURCE_REVISION string"
#endif

#define MAX_DEVICES 16
#define MAX_RAW_BUTTONS 128
#define MAX_RAW_AXES 64
#define MAX_RAW_HATS 16
#define SAMPLE_INTERVAL_MS 10
#define DEFAULT_DURATION_MS 15000
#define MAX_DURATION_MS 120000
#define MAX_WINDOWS_MESSAGES_PER_SAMPLE 256
#define MAX_WINDOWS_PUMP_MS 2

struct Options {
    int duration_ms;
    SDL_bool self_test;
};

struct State {
    Uint8 raw_buttons[MAX_RAW_BUTTONS];
    Sint16 raw_axes[MAX_RAW_AXES];
    Uint8 raw_hats[MAX_RAW_HATS];
    Uint8 buttons[SDL_CONTROLLER_BUTTON_MAX];
    Sint16 axes[SDL_CONTROLLER_AXIS_MAX];
};

struct Device {
    SDL_bool active;
    SDL_bool recognized;
    SDL_bool has_state;
    SDL_JoystickID instance_id;
    SDL_Joystick *joystick;
    SDL_GameController *controller;
    int button_count;
    int axis_count;
    int hat_count;
    int state_records;
    struct State state;
};

struct Probe {
    struct Device devices[MAX_DEVICES];
    Uint64 devices_seen;
    Uint64 recognized_devices_seen;
    Uint64 raw_button_transitions;
    Uint64 mapped_button_transitions;
    Uint64 raw_axis_transitions;
    Uint64 mapped_axis_transitions;
    SDL_bool output_failed;
    Uint64 windows_messages;
    Uint64 rawinput_messages;
    SDL_bool owns_virtual;
    SDL_JoystickID virtual_instance_id;
};

/* Escape Unicode as well as JSON syntax, replacing malformed UTF-8 bytes. */
static void json_string(const char *value)
{
    const unsigned char *cursor = (const unsigned char *)value;

    if (value == NULL) {
        fputs("null", stdout);
        return;
    }
    putchar('"');
    while (*cursor != 0) {
        unsigned int codepoint = *cursor;
        int width = 1;
        int index;

        if (codepoint == '"' || codepoint == '\\') {
            putchar('\\');
            putchar((int)codepoint);
        } else if (codepoint < 0x20) {
            printf("\\u%04x", codepoint);
        } else if (codepoint < 0x80) {
            putchar((int)codepoint);
        } else {
            unsigned int minimum = 0;
            SDL_bool valid = SDL_TRUE;

            if (codepoint >= 0xc2 && codepoint <= 0xdf) {
                width = 2;
                minimum = 0x80;
                codepoint &= 0x1f;
            } else if (codepoint >= 0xe0 && codepoint <= 0xef) {
                width = 3;
                minimum = 0x800;
                codepoint &= 0x0f;
            } else if (codepoint >= 0xf0 && codepoint <= 0xf4) {
                width = 4;
                minimum = 0x10000;
                codepoint &= 0x07;
            } else {
                valid = SDL_FALSE;
            }
            for (index = 1; valid && index < width; ++index) {
                unsigned int next = cursor[index];
                if (next < 0x80 || next > 0xbf) {
                    valid = SDL_FALSE;
                } else {
                    codepoint = (codepoint << 6) | (next & 0x3f);
                }
            }
            if (!valid || codepoint < minimum || codepoint > 0x10ffff ||
                (codepoint >= 0xd800 && codepoint <= 0xdfff)) {
                codepoint = 0xfffd;
                width = 1;
            }
            if (codepoint <= 0xffff) {
                printf("\\u%04x", codepoint);
            } else {
                codepoint -= 0x10000;
                printf("\\u%04x\\u%04x", 0xd800 + (codepoint >> 10),
                       0xdc00 + (codepoint & 0x3ff));
            }
        }
        cursor += width;
    }
    putchar('"');
}

static void end_record(struct Probe *probe)
{
    putchar('\n');
    if (fflush(stdout) == EOF || ferror(stdout)) {
        probe->output_failed = SDL_TRUE;
    }
}

static void emit_error(struct Probe *probe, const char *operation,
                       const char *message, SDL_JoystickID instance_id)
{
    fputs("{\"schema\":1,\"event\":\"error\",\"operation\":", stdout);
    json_string(operation);
    fputs(",\"message\":", stdout);
    json_string(message);
    if (instance_id >= 0) {
        printf(",\"instance_id\":%" PRId32, (int32_t)instance_id);
    }
    putchar('}');
    end_record(probe);
}

static void emit_runtime(struct Probe *probe, const struct Options *options)
{
    static const struct {
        const char *name;
        SDL_bool enabled;
    } backends[] = {
#if defined(SDL_JOYSTICK_DINPUT) && SDL_JOYSTICK_DINPUT
        {"DINPUT", SDL_TRUE},
#else
        {"DINPUT", SDL_FALSE},
#endif
#if defined(SDL_JOYSTICK_XINPUT) && SDL_JOYSTICK_XINPUT
        {"XINPUT", SDL_TRUE},
#else
        {"XINPUT", SDL_FALSE},
#endif
#if defined(SDL_JOYSTICK_RAWINPUT) && SDL_JOYSTICK_RAWINPUT
        {"RAWINPUT", SDL_TRUE},
#else
        {"RAWINPUT", SDL_FALSE},
#endif
#if defined(SDL_JOYSTICK_HIDAPI) && SDL_JOYSTICK_HIDAPI
        {"HIDAPI", SDL_TRUE},
#else
        {"HIDAPI", SDL_FALSE},
#endif
#if defined(SDL_JOYSTICK_WGI) && SDL_JOYSTICK_WGI
        {"WGI", SDL_TRUE},
#else
        {"WGI", SDL_FALSE},
#endif
#if defined(SDL_JOYSTICK_VIRTUAL) && SDL_JOYSTICK_VIRTUAL
        {"VIRTUAL", SDL_TRUE},
#else
        {"VIRTUAL", SDL_FALSE},
#endif
    };
    static const char *const hints[] = {
        SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS,
        "SDL_XINPUT_ENABLED",
        "SDL_JOYSTICK_HIDAPI",
        "SDL_JOYSTICK_RAWINPUT",
        "SDL_JOYSTICK_WGI",
        SDL_HINT_DIRECTINPUT_ENABLED,
        SDL_HINT_JOYSTICK_THREAD,
    };
    SDL_version version;
    size_t index;

    SDL_GetVersion(&version);
    fputs("{\"schema\":1,\"event\":\"runtime\",\"mode\":", stdout);
    json_string(options->self_test ? "self_test" : "observe");
    fputs(",\"platform\":", stdout);
    json_string(SDL_GetPlatform());
    printf(",\"sdl_version\":{\"major\":%u,\"minor\":%u,\"patch\":%u}",
           (unsigned int)version.major, (unsigned int)version.minor,
           (unsigned int)version.patch);
    fputs(",\"source_revision\":", stdout);
    json_string(SDL_SOURCE_REVISION);
    printf(",\"duration_ms\":%d,\"sample_interval_ms\":%d,"
           "\"windows_message_pump\":\"PeekMessage-DispatchMessage\","
           "\"compiled_backends\":{",
           options->duration_ms, SAMPLE_INTERVAL_MS);
    for (index = 0; index < SDL_arraysize(backends); ++index) {
        if (index != 0) {
            putchar(',');
        }
        json_string(backends[index].name);
        fputs(backends[index].enabled ? ":true" : ":false", stdout);
    }
    fputs("},\"backend_hints\":{", stdout);
    for (index = 0; index < SDL_arraysize(hints); ++index) {
        if (index != 0) {
            putchar(',');
        }
        json_string(hints[index]);
        putchar(':');
        json_string(SDL_GetHint(hints[index]));
    }
    fputs("}}", stdout);
    end_record(probe);
}

static int emit_device(struct Probe *probe, const struct Device *device,
                       int device_index, const char *action,
                       const char *open_error)
{
    char guid[33];
    char mapping_error[1024];
    SDL_bool mapping_failed = SDL_FALSE;
    char *mapping = NULL;
    const char *name;
    SDL_JoystickGUID joystick_guid;

    if (device->joystick != NULL) {
        name = SDL_JoystickName(device->joystick);
        joystick_guid = SDL_JoystickGetGUID(device->joystick);
    } else {
        name = SDL_JoystickNameForIndex(device_index);
        joystick_guid = SDL_JoystickGetDeviceGUID(device_index);
    }
    SDL_JoystickGetGUIDString(joystick_guid, guid, sizeof(guid));
    if (device->controller != NULL) {
        mapping = SDL_GameControllerMapping(device->controller);
        if (mapping == NULL) {
            SDL_strlcpy(mapping_error, SDL_GetError(), sizeof(mapping_error));
            mapping_failed = SDL_TRUE;
            if (open_error == NULL) {
                open_error = mapping_error;
            }
        }
    }
    fputs("{\"schema\":1,\"event\":\"device\",\"action\":", stdout);
    json_string(action);
    printf(",\"instance_id\":%" PRId32 ",\"name\":", (int32_t)device->instance_id);
    json_string(name);
    fputs(",\"guid\":", stdout);
    json_string(guid);
    fputs(device->recognized ? ",\"recognized\":true" : ",\"recognized\":false", stdout);
    fputs(",\"mapping\":", stdout);
    json_string(mapping);
    fputs(",\"open_error\":", stdout);
    json_string(open_error);
    printf(",\"raw_button_count\":%d,\"raw_axis_count\":%d,\"raw_hat_count\":%d}",
           device->button_count, device->axis_count, device->hat_count);
    SDL_free(mapping);
    end_record(probe);
    if (mapping_failed) {
        emit_error(probe, "controller_mapping", mapping_error, device->instance_id);
        return -1;
    }
    return probe->output_failed ? -1 : 0;
}

static void close_device(struct Device *device)
{
    if (device->controller != NULL) {
        SDL_GameControllerClose(device->controller);
    } else if (device->joystick != NULL) {
        SDL_JoystickClose(device->joystick);
    }
    memset(device, 0, sizeof(*device));
}

static int open_device(struct Probe *probe, struct Device *device, int device_index)
{
    char error[1024];

    memset(device, 0, sizeof(*device));
    device->active = SDL_TRUE;
    device->instance_id = SDL_JoystickGetDeviceInstanceID(device_index);
    if (device->instance_id < 0) {
        emit_error(probe, "device_instance_id", SDL_GetError(), -1);
        close_device(device);
        return -1;
    }
    ++probe->devices_seen;
    device->recognized = SDL_IsGameController(device_index);
    if (device->recognized) {
        ++probe->recognized_devices_seen;
        device->controller = SDL_GameControllerOpen(device_index);
        if (device->controller != NULL) {
            device->joystick = SDL_GameControllerGetJoystick(device->controller);
        }
    } else {
        device->joystick = SDL_JoystickOpen(device_index);
    }
    if (device->joystick == NULL) {
        SDL_strlcpy(error, SDL_GetError(), sizeof(error));
        emit_device(probe, device, device_index, "added", error);
        emit_error(probe, "device_open", error, device->instance_id);
        return -1;
    }
    if (SDL_JoystickInstanceID(device->joystick) != device->instance_id) {
        emit_device(probe, device, device_index, "added", "Device changed while opening");
        emit_error(probe, "device_open", "Device changed while opening", device->instance_id);
        return -1;
    }
    device->button_count = SDL_JoystickNumButtons(device->joystick);
    device->axis_count = SDL_JoystickNumAxes(device->joystick);
    device->hat_count = SDL_JoystickNumHats(device->joystick);
    if (device->button_count < 0 || device->axis_count < 0 || device->hat_count < 0) {
        SDL_strlcpy(error, SDL_GetError(), sizeof(error));
        emit_device(probe, device, device_index, "added", error);
        emit_error(probe, "device_bounds", error, device->instance_id);
        return -1;
    }
    if (device->button_count > MAX_RAW_BUTTONS || device->axis_count > MAX_RAW_AXES ||
        device->hat_count > MAX_RAW_HATS) {
        SDL_snprintf(error, sizeof(error),
                     "Unsupported device bounds: buttons=%d/%d axes=%d/%d hats=%d/%d",
                     device->button_count, MAX_RAW_BUTTONS, device->axis_count,
                     MAX_RAW_AXES, device->hat_count, MAX_RAW_HATS);
        emit_device(probe, device, device_index, "added", error);
        emit_error(probe, "device_bounds", error, device->instance_id);
        return -1;
    }
    return emit_device(probe, device, device_index, "added", NULL);
}

static void print_buttons(const Uint8 *values, int count)
{
    int index;
    putchar('[');
    for (index = 0; index < count; ++index) {
        printf(index == 0 ? "%u" : ",%u", (unsigned int)values[index]);
    }
    putchar(']');
}

static void print_axes(const Sint16 *values, int count)
{
    int index;
    putchar('[');
    for (index = 0; index < count; ++index) {
        printf(index == 0 ? "%d" : ",%d", (int)values[index]);
    }
    putchar(']');
}

/* Both transition counters and self-test assertions use these SDL reads. */
static void sample_device(struct Probe *probe, struct Device *device)
{
    SDL_bool changed = !device->has_state;
    int index;

    for (index = 0; index < device->button_count; ++index) {
        Uint8 value = SDL_JoystickGetButton(device->joystick, index);
        if (device->state.raw_buttons[index] != value) {
            changed = SDL_TRUE;
            if (device->has_state) {
                ++probe->raw_button_transitions;
            }
            device->state.raw_buttons[index] = value;
        }
    }
    for (index = 0; index < device->axis_count; ++index) {
        Sint16 value = SDL_JoystickGetAxis(device->joystick, index);
        if (device->state.raw_axes[index] != value) {
            changed = SDL_TRUE;
            if (device->has_state) {
                ++probe->raw_axis_transitions;
            }
            device->state.raw_axes[index] = value;
        }
    }
    for (index = 0; index < device->hat_count; ++index) {
        Uint8 value = SDL_JoystickGetHat(device->joystick, index);
        if (device->state.raw_hats[index] != value) {
            changed = SDL_TRUE;
            device->state.raw_hats[index] = value;
        }
    }
    if (device->controller != NULL) {
        for (index = 0; index < SDL_CONTROLLER_BUTTON_MAX; ++index) {
            Uint8 value = SDL_GameControllerGetButton(device->controller,
                                                       (SDL_GameControllerButton)index);
            if (device->state.buttons[index] != value) {
                changed = SDL_TRUE;
                if (device->has_state) {
                    ++probe->mapped_button_transitions;
                }
                device->state.buttons[index] = value;
            }
        }
        for (index = 0; index < SDL_CONTROLLER_AXIS_MAX; ++index) {
            Sint16 value = SDL_GameControllerGetAxis(device->controller,
                                                     (SDL_GameControllerAxis)index);
            if (device->state.axes[index] != value) {
                changed = SDL_TRUE;
                if (device->has_state) {
                    ++probe->mapped_axis_transitions;
                }
                device->state.axes[index] = value;
            }
        }
    }
    device->has_state = SDL_TRUE;
    if (!changed) {
        return;
    }
    ++device->state_records;
    printf("{\"schema\":1,\"event\":\"state\",\"instance_id\":%" PRId32
           ",\"ticks_ms\":%" PRIu64 ",\"raw_buttons\":",
           (int32_t)device->instance_id, (uint64_t)SDL_GetTicks64());
    print_buttons(device->state.raw_buttons, device->button_count);
    fputs(",\"raw_axes\":", stdout);
    print_axes(device->state.raw_axes, device->axis_count);
    fputs(",\"raw_hats\":", stdout);
    print_buttons(device->state.raw_hats, device->hat_count);
    fputs(",\"buttons\":", stdout);
    print_buttons(device->state.buttons,
                  device->controller != NULL ? SDL_CONTROLLER_BUTTON_MAX : 0);
    fputs(",\"axes\":", stdout);
    print_axes(device->state.axes, device->controller != NULL ? SDL_CONTROLLER_AXIS_MAX : 0);
    putchar('}');
    end_record(probe);
}

static void pump_joysticks(struct Probe *probe)
{
    MSG message;
    Uint64 started = SDL_GetTicks64();
    int count;

    /* SDL's Win32 pump belongs to VIDEO, which this windowless observer omits.
       RawInput still uses SDL's message-only HWND on this thread by default. */
    for (count = 0; count < MAX_WINDOWS_MESSAGES_PER_SAMPLE &&
                    SDL_GetTicks64() - started < MAX_WINDOWS_PUMP_MS &&
                    PeekMessage(&message, NULL, 0, 0, PM_REMOVE); ++count) {
        ++probe->windows_messages;
        if (message.message == WM_INPUT) {
            ++probe->rawinput_messages;
        }
        TranslateMessage(&message);
        DispatchMessage(&message);
    }
    SDL_PumpEvents();
    SDL_JoystickUpdate();
    /* State is sampled directly; hotplug is reconciled by instance ID. */
    SDL_FlushEvents(SDL_FIRSTEVENT, SDL_LASTEVENT);
}

static int discover_devices(struct Probe *probe)
{
    int count = SDL_NumJoysticks();
    int slot;
    int index;

    if (count < 0) {
        emit_error(probe, "device_enumeration", SDL_GetError(), -1);
        return -1;
    }
    if (count > MAX_DEVICES) {
        char error[128];
        SDL_snprintf(error, sizeof(error),
                     "Unsupported simultaneous device count: %d exceeds %d", count, MAX_DEVICES);
        emit_error(probe, "device_bounds", error, -1);
        return -1;
    }
    for (slot = 0; slot < MAX_DEVICES; ++slot) {
        struct Device *device = &probe->devices[slot];
        if (device->active && !SDL_JoystickGetAttached(device->joystick)) {
            int result = emit_device(probe, device, -1, "removed", NULL);
            close_device(device);
            if (result < 0) {
                return -1;
            }
        }
    }
    for (index = 0; index < count; ++index) {
        SDL_JoystickID instance_id = SDL_JoystickGetDeviceInstanceID(index);
        int available = -1;
        SDL_bool found = SDL_FALSE;
        if (instance_id < 0) {
            emit_error(probe, "device_instance_id", SDL_GetError(), -1);
            return -1;
        }
        for (slot = 0; slot < MAX_DEVICES; ++slot) {
            if (probe->devices[slot].active) {
                if (probe->devices[slot].instance_id == instance_id) {
                    found = SDL_TRUE;
                    break;
                }
            } else if (available < 0) {
                available = slot;
            }
        }
        if (!found) {
            if (available < 0) {
                emit_error(probe, "device_bounds", "No free device slot", instance_id);
                return -1;
            }
            if (open_device(probe, &probe->devices[available], index) < 0) {
                return -1;
            }
        }
    }
    return probe->output_failed ? -1 : 0;
}

static int observe(struct Probe *probe, int duration_ms)
{
    Uint64 started = SDL_GetTicks64();

    for (;;) {
        Uint64 elapsed;
        Uint64 next_sample;
        int slot;

        pump_joysticks(probe);
        if (discover_devices(probe) < 0) {
            return 1;
        }
        for (slot = 0; slot < MAX_DEVICES; ++slot) {
            if (probe->devices[slot].active) {
                sample_device(probe, &probe->devices[slot]);
            }
        }
        if (probe->output_failed) {
            return 1;
        }
        elapsed = SDL_GetTicks64() - started;
        if (elapsed >= (Uint64)duration_ms) {
            break;
        }
        next_sample = ((elapsed / SAMPLE_INTERVAL_MS) + 1) * SAMPLE_INTERVAL_MS;
        if (next_sample > (Uint64)duration_ms) {
            next_sample = (Uint64)duration_ms;
        }
        SDL_Delay((Uint32)(next_sample - elapsed));
    }
    return probe->recognized_devices_seen != 0 ? 0 : 2;
}

static int verify_self_test_state(struct Probe *probe, const struct Device *device,
                                  int phase)
{
    const int pressed = phase == 1;
    int index;
    SDL_bool valid = SDL_TRUE;

    for (index = 0; index < device->button_count; ++index) {
        if (device->state.raw_buttons[index] != (Uint8)(pressed && index == 0)) {
            valid = SDL_FALSE;
        }
    }
    for (index = 0; index < device->axis_count; ++index) {
        if (device->state.raw_axes[index] != (pressed && index == 0 ? 16384 : 0)) {
            valid = SDL_FALSE;
        }
    }
    for (index = 0; index < SDL_CONTROLLER_BUTTON_MAX; ++index) {
        if (device->state.buttons[index] !=
            (Uint8)(pressed && index == SDL_CONTROLLER_BUTTON_A)) {
            valid = SDL_FALSE;
        }
    }
    for (index = 0; index < SDL_CONTROLLER_AXIS_MAX; ++index) {
        if (device->state.axes[index] !=
            (pressed && index == SDL_CONTROLLER_AXIS_LEFTX ? 16384 : 0)) {
            valid = SDL_FALSE;
        }
    }
    if (!SDL_JoystickGetAttached(device->joystick) ||
        !SDL_GameControllerGetAttached(device->controller)) {
        valid = SDL_FALSE;
    }
    if (!valid) {
        static const char *const errors[] = {
            "Virtual neutral raw/mapped state did not match",
            "Virtual A press and left-X raw/mapped state did not match",
            "Virtual release raw/mapped state did not return to neutral",
        };
        emit_error(probe, "self_test_state", errors[phase], device->instance_id);
        return -1;
    }
    return 0;
}

static int self_test(struct Probe *probe)
{
    SDL_VirtualJoystickDesc description;
    struct Device *device = &probe->devices[0];
    char guid[33];
    char mapping[256];
    int device_index;
    int index;
    int phase;
    int result = 0;

    memset(&description, 0, sizeof(description));
    description.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
    description.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
    description.naxes = SDL_CONTROLLER_AXIS_MAX;
    description.nbuttons = SDL_CONTROLLER_BUTTON_MAX;
    description.vendor_id = 0x1209;
    description.product_id = 0xf085;
    description.button_mask = 1u << SDL_CONTROLLER_BUTTON_A;
    description.axis_mask = 1u << SDL_CONTROLLER_AXIS_LEFTX;
    description.name = "GoW Windows SDL self-test";
    device_index = SDL_JoystickAttachVirtualEx(&description);
    if (device_index < 0) {
        emit_error(probe, "virtual_attach", SDL_GetError(), -1);
        return 1;
    }
    probe->owns_virtual = SDL_TRUE;
    probe->virtual_instance_id = SDL_JoystickGetDeviceInstanceID(device_index);
    if (probe->virtual_instance_id < 0) {
        emit_error(probe, "virtual_instance_id", SDL_GetError(), -1);
        return 1;
    }
    SDL_JoystickGetGUIDString(SDL_JoystickGetDeviceGUID(device_index), guid, sizeof(guid));
    /* Unbound triggers stay zero instead of remapping a centered full axis. */
    SDL_snprintf(mapping, sizeof(mapping), "%s,GoW Windows SDL self-test,a:b0,leftx:a0,", guid);
    if (SDL_GameControllerAddMapping(mapping) < 0) {
        emit_error(probe, "virtual_mapping", SDL_GetError(), probe->virtual_instance_id);
        return 1;
    }
    if (open_device(probe, device, device_index) < 0) {
        return 1;
    }
    if (!device->recognized || device->controller == NULL ||
        device->instance_id != probe->virtual_instance_id ||
        !SDL_JoystickIsVirtual(device_index) ||
        device->button_count != SDL_CONTROLLER_BUTTON_MAX ||
        device->axis_count != SDL_CONTROLLER_AXIS_MAX || device->hat_count != 0) {
        emit_error(probe, "virtual_open", "Owned virtual controller identity or bounds did not match",
                   probe->virtual_instance_id);
        return 1;
    }
    for (index = 0; index < device->button_count; ++index) {
        if (SDL_JoystickSetVirtualButton(device->joystick, index, 0) < 0) {
            emit_error(probe, "virtual_button", SDL_GetError(), device->instance_id);
            return 1;
        }
    }
    for (index = 0; index < device->axis_count; ++index) {
        if (SDL_JoystickSetVirtualAxis(device->joystick, index, 0) < 0) {
            emit_error(probe, "virtual_axis", SDL_GetError(), device->instance_id);
            return 1;
        }
    }
    for (phase = 0; phase < 3; ++phase) {
        if (phase != 0) {
            if (SDL_JoystickSetVirtualButton(device->joystick, 0, phase == 1 ? 1 : 0) < 0) {
                emit_error(probe, "virtual_button", SDL_GetError(), device->instance_id);
                return 1;
            }
            if (SDL_JoystickSetVirtualAxis(device->joystick, 0, phase == 1 ? 16384 : 0) < 0) {
                emit_error(probe, "virtual_axis", SDL_GetError(), device->instance_id);
                return 1;
            }
        }
        SDL_Delay(SAMPLE_INTERVAL_MS);
        pump_joysticks(probe);
        sample_device(probe, device);
        if (verify_self_test_state(probe, device, phase) < 0) {
            result = 1;
        }
        if (probe->output_failed) {
            return 1;
        }
    }
    if (device->state_records != 3 || probe->raw_button_transitions != 2 ||
        probe->mapped_button_transitions != 2 || probe->raw_axis_transitions != 2 ||
        probe->mapped_axis_transitions != 2) {
        emit_error(probe, "self_test_transitions", "Expected three states and two transitions per input",
                   device->instance_id);
        result = 1;
    }
    return result;
}

static int cleanup(struct Probe *probe)
{
    int slot;
    int result = 0;

    for (slot = 0; slot < MAX_DEVICES; ++slot) {
        if (probe->devices[slot].active) {
            close_device(&probe->devices[slot]);
        }
    }
    if (probe->owns_virtual) {
        int count = SDL_NumJoysticks();
        int index;
        SDL_bool found = SDL_FALSE;
        for (index = 0; index < count; ++index) {
            if (SDL_JoystickGetDeviceInstanceID(index) == probe->virtual_instance_id) {
                found = SDL_TRUE;
                if (SDL_JoystickDetachVirtual(index) < 0) {
                    emit_error(probe, "virtual_detach", SDL_GetError(), probe->virtual_instance_id);
                    result = 1;
                }
                break;
            }
        }
        if (!found) {
            emit_error(probe, "virtual_detach", "Owned virtual controller was not found",
                       probe->virtual_instance_id);
            result = 1;
        }
    }
    SDL_Quit();
    return result;
}

static void emit_summary(struct Probe *probe)
{
    printf("{\"schema\":1,\"event\":\"summary\",\"devices_seen\":%" PRIu64
           ",\"recognized_devices_seen\":%" PRIu64
           ",\"raw_button_transitions\":%" PRIu64
           ",\"mapped_button_transitions\":%" PRIu64
           ",\"raw_axis_transitions\":%" PRIu64
           ",\"mapped_axis_transitions\":%" PRIu64
           ",\"windows_messages\":%" PRIu64
           ",\"rawinput_messages\":%" PRIu64 "}",
           (uint64_t)probe->devices_seen, (uint64_t)probe->recognized_devices_seen,
           (uint64_t)probe->raw_button_transitions, (uint64_t)probe->mapped_button_transitions,
           (uint64_t)probe->raw_axis_transitions, (uint64_t)probe->mapped_axis_transitions,
           (uint64_t)probe->windows_messages, (uint64_t)probe->rawinput_messages);
    end_record(probe);
}

static int parse_options(int argc, char **argv, struct Options *options)
{
    SDL_bool has_duration = SDL_FALSE;
    int argument;

    options->duration_ms = DEFAULT_DURATION_MS;
    options->self_test = SDL_FALSE;
    for (argument = 1; argument < argc; ++argument) {
        if (strcmp(argv[argument], "--self-test") == 0 && !options->self_test) {
            options->self_test = SDL_TRUE;
        } else if (strcmp(argv[argument], "--duration-ms") == 0 && !has_duration) {
            const unsigned char *cursor;
            int duration = 0;
            if (++argument == argc || argv[argument][0] == '\0') {
                return -1;
            }
            cursor = (const unsigned char *)argv[argument];
            while (*cursor != 0) {
                if (*cursor < '0' || *cursor > '9') {
                    return -1;
                }
                duration = duration * 10 + (*cursor++ - '0');
                if (duration > MAX_DURATION_MS) {
                    return -1;
                }
            }
            if (duration < 1) {
                return -1;
            }
            options->duration_ms = duration;
            has_duration = SDL_TRUE;
        } else {
            return -1;
        }
    }
    return 0;
}

int main(int argc, char **argv)
{
    struct Options options;
    struct Probe probe = {0};
    int result;

    probe.virtual_instance_id = -1;
    if (parse_options(argc, argv, &options) < 0) {
        emit_error(&probe, "arguments",
                   "Usage: probe.exe [--duration-ms N] [--self-test]; N must be 1..120000", -1);
        return 64;
    }
    SDL_SetMainReady();
    emit_runtime(&probe, &options);
    if (SDL_Init(SDL_INIT_JOYSTICK | SDL_INIT_GAMECONTROLLER | SDL_INIT_EVENTS) < 0) {
        emit_error(&probe, "sdl_init", SDL_GetError(), -1);
        result = 1;
    } else if (probe.output_failed) {
        result = 1;
    } else {
        result = options.self_test ? self_test(&probe) : observe(&probe, options.duration_ms);
    }
    if (cleanup(&probe) != 0) {
        result = 1;
    }
    emit_summary(&probe);
    if (options.self_test) {
        printf("{\"schema\":1,\"event\":\"self_test\",\"passed\":%s,"
               "\"instance_id\":%" PRId32 ",\"scope\":\"executable_sdl_sampling_only\"}",
               result == 0 && !probe.output_failed ? "true" : "false",
               (int32_t)probe.virtual_instance_id);
        end_record(&probe);
    }
    return probe.output_failed ? 1 : result;
}
