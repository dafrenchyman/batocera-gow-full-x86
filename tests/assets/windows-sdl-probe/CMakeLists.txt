cmake_minimum_required(VERSION 3.20)
project(WindowsSDLProbe C)

if(NOT WIN32)
    message(FATAL_ERROR "Use the Windows cross-builder")
endif()

option(BUILD_WINDOWS_SDL_OBSERVER "Build the separate SDL controller observer" ON)
if(BUILD_WINDOWS_SDL_OBSERVER)
    if(NOT DEFINED SDL_SOURCE_DIR OR NOT DEFINED SDL_SOURCE_REVISION)
        message(FATAL_ERROR "The SDL observer requires pinned SDL source")
    endif()
    set(SDL_SHARED OFF CACHE BOOL "" FORCE)
    set(SDL_STATIC ON CACHE BOOL "" FORCE)
    set(SDL_TEST OFF CACHE BOOL "" FORCE)
    set(SDL_TESTS OFF CACHE BOOL "" FORCE)
    add_subdirectory("${SDL_SOURCE_DIR}" SDL)

    add_executable(windows-sdl-probe probe.c)
    target_compile_features(windows-sdl-probe PRIVATE c_std_11)
    target_compile_definitions(windows-sdl-probe PRIVATE
        SDL_MAIN_HANDLED SDL_SOURCE_REVISION="${SDL_SOURCE_REVISION}")
    target_compile_options(windows-sdl-probe PRIVATE -Wall -Wextra -Wpedantic -Werror)
    target_link_options(windows-sdl-probe PRIVATE -static -static-libgcc)
    target_link_libraries(windows-sdl-probe PRIVATE SDL2::SDL2-static)
endif()

# This fixed first-use interaction is separate from SDL sampling and guest proof.
add_executable(xenia-first-use xenia-first-use.c)
target_compile_features(xenia-first-use PRIVATE c_std_11)
target_compile_definitions(xenia-first-use PRIVATE _WIN32_WINNT=0x0600)
target_compile_options(xenia-first-use PRIVATE -Wall -Wextra -Wpedantic -Werror)
target_link_options(xenia-first-use PRIVATE -static -static-libgcc)
target_link_libraries(xenia-first-use PRIVATE user32)
