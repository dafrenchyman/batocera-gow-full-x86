/* Drive the actual Wolf compositor's public GStreamer input boundary.
 * No evdev devices are announced or opened by this private producer.
 */
#include <gst/gst.h>
#include <stdio.h>
#include <string.h>
#include <dirent.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

static void admission(GstElement *source) {
    FILE *out = fopen("/shared/source-admission.next", "w");
    DIR *fds = opendir("/proc/self/fd");
    if (!out || !fds) exit(7);
    char *keyboard = NULL, *mouse = NULL;
    g_object_get(source, "keyboard", &keyboard, "mouse", &mouse, NULL);
    fprintf(out, "{\"schema\":1,\"configured_evdev\":%s,\"input_fds\":[",
        (keyboard && *keyboard) || (mouse && *mouse) ? "true" : "false");
    struct dirent *entry;
    int count = 0;
    while ((entry = readdir(fds))) {
        char *end;
        long fd = strtol(entry->d_name, &end, 10);
        struct stat info;
        if (*entry->d_name && !*end && fd >= 0 &&
            !fstat(fd, &info) && S_ISCHR(info.st_mode) && major(info.st_rdev) == 13)
            fprintf(out, "%s%ld", count++ ? "," : "", fd);
    }
    fprintf(out, "]}");
    closedir(fds);
    g_free(keyboard); g_free(mouse);
    if (fclose(out) || rename("/shared/source-admission.next", "/shared/source-admission.json")) exit(8);
}

int main(int argc, char **argv) {
    gst_init(&argc, &argv);
    GstElement *pipeline = gst_parse_launch(
        "waylanddisplaysrc name=parent render-node=software ! "
        "video/x-raw,width=640,height=480,framerate=30/1 ! fakesink sync=false", NULL);
    if (!pipeline) return 1;
    GstElement *source = gst_bin_get_by_name(GST_BIN(pipeline), "parent");
    const char *render = getenv("GOW_PARENT_PRODUCER_RENDER_NODE");
    if (render && *render) g_object_set(source, "render-node", render, NULL);
    GstBus *bus = gst_element_get_bus(pipeline);
    if (gst_element_set_state(pipeline, GST_STATE_PLAYING) == GST_STATE_CHANGE_FAILURE) return 2;
    GstMessage *message = gst_bus_timed_pop_filtered(bus, 15 * GST_SECOND,
        GST_MESSAGE_APPLICATION | GST_MESSAGE_ERROR);
    if (!message || GST_MESSAGE_TYPE(message) == GST_MESSAGE_ERROR) return 3;
    const GstStructure *environment = gst_message_get_structure(message);
    const char *display = gst_structure_get_string(environment, "WAYLAND_DISPLAY");
    if (!display) return 4;
    printf("DISPLAY %s\n", display);
    admission(source);
    fflush(stdout);
    gst_message_unref(message);
    char line[256], command[32];
    while (fgets(line, sizeof(line), stdin)) {
        GstStructure *event = NULL;
        unsigned key, pressed;
        double x, y;
        if (sscanf(line, "%31s", command) != 1) return 5;
        if (!strcmp(command, "quit")) break;
        if (!strcmp(command, "key") && sscanf(line, "%*s %u %u", &key, &pressed) == 2)
            event = gst_structure_new("KeyboardKey", "key", G_TYPE_UINT, key,
                "pressed", G_TYPE_BOOLEAN, (gboolean)pressed, NULL);
        else if (!strcmp(command, "button") && sscanf(line, "%*s %u %u", &key, &pressed) == 2)
            event = gst_structure_new("MouseButton", "button", G_TYPE_UINT, key,
                "pressed", G_TYPE_BOOLEAN, (gboolean)pressed, NULL);
        else if (sscanf(line, "%*s %lf %lf", &x, &y) == 2) {
            if (!strcmp(command, "absolute") || !strcmp(command, "relative"))
                event = gst_structure_new(!strcmp(command, "absolute") ? "MouseMoveAbsolute" : "MouseMoveRelative",
                    "pointer_x", G_TYPE_DOUBLE, x, "pointer_y", G_TYPE_DOUBLE, y, NULL);
            else if (!strcmp(command, "axis"))
                event = gst_structure_new("MouseAxis", "x", G_TYPE_DOUBLE, x, "y", G_TYPE_DOUBLE, y, NULL);
        }
        if (!event || !gst_element_send_event(source,
                gst_event_new_custom(GST_EVENT_CUSTOM_UPSTREAM, event))) return 6;
        printf("SENT %s", line);
        admission(source);
        fflush(stdout);
    }
    gst_element_set_state(pipeline, GST_STATE_NULL);
    gst_object_unref(bus);
    gst_object_unref(source);
    gst_object_unref(pipeline);
    return 0;
}
