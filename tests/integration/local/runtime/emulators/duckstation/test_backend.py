"""Require ordered consumer records before reporting an active DuckStation backend."""

import pytest

from batocera_gow.runtime.emulators.duckstation.backend import active_backend


@pytest.mark.parametrize("mode", ["OpenGL", "OpenGLES", "Vulkan"])
@pytest.mark.parametrize(
    "defect",
    [
        "none",
        "resize",
        "preference-only",
        "framebuffer-first",
        "context-first",
        "fallback",
        "recreated",
        "partial",
        "unrelated-tail",
        "device-tail",
        "context-tail",
        "fallback-tail",
        "header-tail",
    ],
)
def test_active_backend_requires_ordered_real_consumer_records(
    mode: str, defect: str
) -> None:
    """Classify only complete active-device evidence, never a preference or fallback."""
    api = "OpenGL" if mode == "OpenGLES" else mode
    attempt = "[    0.0100] I/Host: Trying to create a " + api + " GPU device...\n"
    context = ""
    if mode != "Vulkan":
        context = (
            "[    0.0200] I/OpenGLContext: Created an OpenGL"
            + (" ES" if mode == "OpenGLES" else "")
            + " context\n"
        )
    framebuffer = "[    0.0300] I/GPU_HW: Created HW framebuffer of 1024x512\n"
    complete = attempt + context + framebuffer
    records = {
        "none": complete,
        "preference-only": attempt,
        "framebuffer-first": framebuffer + attempt + context,
        "context-first": (
            (context or "[    0.0050] I/OpenGLContext: Created an OpenGL context\n")
            + attempt
            + framebuffer
        ),
        "resize": (
            complete + "[    0.0400] I/GPU_HW: Created HW framebuffer of 2048x1024\n"
        ),
        "fallback": (
            complete
            + "[    0.0400] E(CreateGPU): Failed to initialize OpenGL renderer, "
            "falling back to software renderer\n"
        ),
        "recreated": complete + attempt,
        "partial": complete.rstrip("\n"),
        "unrelated-tail": (
            complete + "[    0.0400] I/System: incomplete unrelated diagnostic"
        ),
        "device-tail": complete + attempt.rstrip("\n"),
        "context-tail": (complete + "[    0.0400] I/OpenGLContext: Created an OpenGL"),
        "fallback-tail": complete + "[    0.0400] E(CreateGPU): Failed to initialize",
        "header-tail": complete + "[    0.",
    }
    data = records[defect]
    assert active_backend(data.encode("utf-8")) == (
        mode if defect in ("none", "resize", "unrelated-tail") else None
    )
