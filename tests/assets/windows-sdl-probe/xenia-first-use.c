/* SPDX-License-Identifier: LGPL-3.0-only
 * Owned native-fixture setup only. Never controller or guest-response evidence.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

struct Search {
    HWND dialog;
    unsigned matches;
    unsigned children;
    BOOL disclaimer;
};

static BOOL CALLBACK inspect_child(HWND window, LPARAM parameter)
{
    struct Search *search = (struct Search *)parameter;
    wchar_t text[1024];
    wchar_t class_name[64];
    int length;
    if (++search->children > 64) {
        return FALSE;
    }
    if (!GetClassNameW(window, class_name, 64) || wcscmp(class_name, L"Static") != 0) {
        return TRUE;
    }
    length = GetWindowTextW(window, text, 1024);
    if (length > 0 && length < 1023 &&
        wcsstr(text, L"DISCLAIMER: Xenia is not for enabling illegal activity,") == text &&
        wcsstr(text, L"Would you like to open it?") != NULL) {
        search->disclaimer = TRUE;
    }
    return TRUE;
}

static BOOL CALLBACK inspect_window(HWND window, LPARAM parameter)
{
    struct Search *search = (struct Search *)parameter;
    struct Search child = {0};
    wchar_t title[64];
    wchar_t class_name[64];
    wchar_t executable[1024];
    wchar_t button_title[64];
    DWORD size = 1024;
    DWORD pid = 0;
    HANDLE process;
    HWND button;
    if (!IsWindowVisible(window) ||
        !GetWindowTextW(window, title, 64) || wcscmp(title, L"Xenia") != 0 ||
        !GetClassNameW(window, class_name, 64) || wcscmp(class_name, L"#32770") != 0) {
        return TRUE;
    }
    GetWindowThreadProcessId(window, &pid);
    process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (process == NULL) {
        return TRUE;
    }
    if (!QueryFullProcessImageNameW(process, 0, executable, &size) || size >= 1024 ||
        _wcsicmp(executable, L"Z:\\userdata\\system\\wine-bottles\\xbox360\\xenia-canary\\xenia_canary.exe") != 0) {
        CloseHandle(process);
        return TRUE;
    }
    CloseHandle(process);
    EnumChildWindows(window, inspect_child, (LPARAM)&child);
    button = GetDlgItem(window, IDNO);
    if (!child.disclaimer || child.children > 64 || button == NULL ||
        !GetWindowTextW(button, button_title, 64) ||
        (wcscmp(button_title, L"&No") != 0 && wcscmp(button_title, L"No") != 0)) {
        return TRUE;
    }
    ++search->matches;
    search->dialog = window;
    return TRUE;
}

int main(void)
{
    ULONGLONG deadline = GetTickCount64() + 6000;
    struct Search search;
    HWND button;
    do {
        search = (struct Search){0};
        if (!EnumWindows(inspect_window, (LPARAM)&search) || search.matches > 1) {
            puts("{\"schema\":1,\"event\":\"first_use\",\"status\":\"refused\",\"reason\":\"ambiguous-dialog\"}");
            return 2;
        }
        if (search.matches == 1) {
            break;
        }
        Sleep(100);
    } while (GetTickCount64() < deadline);
    if (search.matches != 1) {
        puts("{\"schema\":1,\"event\":\"first_use\",\"status\":\"refused\",\"reason\":\"exact-disclaimer-absent\"}");
        return 3;
    }
    button = GetDlgItem(search.dialog, IDNO);
    if (button == NULL || !PostMessageW(search.dialog, WM_COMMAND, MAKEWPARAM(IDNO, BN_CLICKED), (LPARAM)button)) {
        puts("{\"schema\":1,\"event\":\"first_use\",\"status\":\"refused\",\"reason\":\"decline-failed\"}");
        return 4;
    }
    deadline = GetTickCount64() + 2000;
    while (IsWindow(search.dialog) && GetTickCount64() < deadline) {
        Sleep(10);
    }
    if (IsWindow(search.dialog)) {
        puts("{\"schema\":1,\"event\":\"first_use\",\"status\":\"refused\",\"reason\":\"dialog-remains\"}");
        return 5;
    }
    puts("{\"schema\":1,\"event\":\"first_use\",\"status\":\"passed\",\"action\":\"decline-quickstart-browser\",\"guest_input\":false}");
    return 0;
}
