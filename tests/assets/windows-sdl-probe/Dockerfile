# This builder is separate from both Batocera and its image builder.
FROM debian:trixie AS toolchain
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates cmake gcc-mingw-w64-x86-64 ninja-build \
    && rm -rf /var/lib/apt/lists/*
COPY CMakeLists.txt xenia-first-use.c /src/probe/

# Canary packaging needs no SDL build or controller-observer installation.
FROM toolchain AS first-use-build
RUN cmake -S /src/probe -B /build -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_NAME=Windows \
    -DCMAKE_C_COMPILER=x86_64-w64-mingw32-gcc \
    -DBUILD_WINDOWS_SDL_OBSERVER=OFF \
    && cmake --build /build --target xenia-first-use --parallel 4 \
    && mkdir /out && cp /build/xenia-first-use.exe /out/ \
    && cp /src/probe/xenia-first-use.c /src/probe/CMakeLists.txt /out/ \
    && printf 'Artifact: xenia-first-use.exe\nCMake target: xenia-first-use\nSDL observer: disabled\n' > /out/BUILD-INFO.txt \
    && x86_64-w64-mingw32-gcc --version >> /out/BUILD-INFO.txt \
    && dpkg-query -W >> /out/BUILD-INFO.txt
FROM scratch AS first-use-artifacts
COPY --from=first-use-build /out/ /probe/
LABEL org.opencontainers.image.title="Batocera GoW Canary first-use helper"
CMD ["/probe/xenia-first-use.exe"]

FROM toolchain AS build
ARG SDL_REVISION=e11183ea6caa3ae4895f4bc54cad2bbb0e365417
ADD --checksum=sha256:72088c22cd7f73c403b3806fb21a18bed354e1defd0237413793b7b6c21c5cca \
    https://codeload.github.com/libsdl-org/SDL/tar.gz/${SDL_REVISION} /tmp/sdl.tar.gz
RUN mkdir -p /src/SDL && tar -xzf /tmp/sdl.tar.gz -C /src/SDL --strip-components=1
COPY probe.c /src/probe/
RUN cmake -S /src/probe -B /build -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_NAME=Windows \
    -DCMAKE_C_COMPILER=x86_64-w64-mingw32-gcc \
    -DSDL_SOURCE_DIR=/src/SDL -DSDL_SOURCE_REVISION=${SDL_REVISION} \
    && cmake --build /build --parallel 4 \
    && mkdir /out && cp /build/windows-sdl-probe.exe /build/xenia-first-use.exe /out/ \
    && cp /src/SDL/LICENSE.txt /out/SDL-LICENSE.txt \
    && cp /tmp/sdl.tar.gz /out/SDL-source.tar.gz \
    && cp /src/probe/probe.c /src/probe/xenia-first-use.c /src/probe/CMakeLists.txt /out/ \
    && printf 'SDL source: %s\nSDL archive SHA256: %s\nSDL linkage: static\nSDL version: 2.32.2\n' \
    # pragma: allowlist nextline secret -- Public SDL archive checksum verified above.
        "${SDL_REVISION}" '72088c22cd7f73c403b3806fb21a18bed354e1defd0237413793b7b6c21c5cca' > /out/BUILD-INFO.txt \
    && x86_64-w64-mingw32-gcc --version >> /out/BUILD-INFO.txt \
    && dpkg-query -W >> /out/BUILD-INFO.txt
FROM scratch
COPY --from=build /out/ /probe/
LABEL org.opencontainers.image.title="Batocera GoW Windows SDL diagnostic artifacts"
CMD ["/probe/windows-sdl-probe.exe"]
