// SkyTune Capture controller: injects SkyTuneHook.dll into the selected game and waits for the capture.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <tlhelp32.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#define MAX_PATH_W 1024

typedef struct {
    DWORD pid;
    int visible;
} EnumContext;

static BOOL CALLBACK enum_windows_proc(HWND hwnd, LPARAM lparam)
{
    EnumContext *ctx = (EnumContext *)lparam;
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (pid == ctx->pid && IsWindowVisible(hwnd)) {
        ctx->visible = 1;
        return FALSE;
    }
    return TRUE;
}

static int has_visible_window(DWORD pid)
{
    EnumContext ctx;
    ctx.pid = pid;
    ctx.visible = 0;
    EnumWindows(enum_windows_proc, (LPARAM)&ctx);
    return ctx.visible;
}

static int find_process(const wchar_t *name, DWORD *out_pid)
{
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return 0;
    PROCESSENTRY32W pe;
    pe.dwSize = sizeof(pe);
    DWORD first = 0;
    if (Process32FirstW(snap, &pe)) {
        do {
            if (_wcsicmp(pe.szExeFile, name) == 0) {
                if (!first) first = pe.th32ProcessID;
                if (has_visible_window(pe.th32ProcessID)) {
                    *out_pid = pe.th32ProcessID;
                    CloseHandle(snap);
                    return 1;
                }
            }
        } while (Process32NextW(snap, &pe));
    }
    CloseHandle(snap);
    if (first) {
        *out_pid = first;
        return 1;
    }
    return 0;
}

static int write_config(const wchar_t *path, const wchar_t *folder, int delay, int seconds, DWORD pid)
{
    wchar_t text[4096];
    int len = _snwprintf(text, 4096, L"[capture]\r\nfolder=%ls\r\ndelay=%d\r\nseconds=%d\r\npid=%lu\r\n",
                         folder, delay, seconds, (unsigned long)pid);
    if (len <= 0 || len >= 4096) return 0;
    HANDLE file = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return 0;
    DWORD written = 0;
    unsigned char bom[2] = { 0xFF, 0xFE };
    WriteFile(file, bom, 2, &written, NULL);
    WriteFile(file, text, (DWORD)(len * sizeof(wchar_t)), &written, NULL);
    CloseHandle(file);
    return 1;
}

static int inject(DWORD pid, const wchar_t *dll_path)
{
    HANDLE proc = OpenProcess(PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, FALSE, pid);
    if (!proc) {
        DWORD err = GetLastError();
        fwprintf(stderr, L"error: could not open the game process (error %lu)%ls\n", (unsigned long)err,
                 err == ERROR_ACCESS_DENIED ? L": access is denied" : L"");
        return err == ERROR_ACCESS_DENIED ? 5 : 12;
    }
    SIZE_T size = (wcslen(dll_path) + 1) * sizeof(wchar_t);
    LPVOID remote = VirtualAllocEx(proc, NULL, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remote) {
        fwprintf(stderr, L"error: could not allocate memory in the game process (error %lu)\n", (unsigned long)GetLastError());
        CloseHandle(proc);
        return 12;
    }
    if (!WriteProcessMemory(proc, remote, dll_path, size, NULL)) {
        fwprintf(stderr, L"error: could not write the capture hook path (error %lu)\n", (unsigned long)GetLastError());
        VirtualFreeEx(proc, remote, 0, MEM_RELEASE);
        CloseHandle(proc);
        return 12;
    }
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    FARPROC load_library = GetProcAddress(k32, "LoadLibraryW");
    if (!load_library) {
        fwprintf(stderr, L"error: could not find LoadLibraryW\n");
        VirtualFreeEx(proc, remote, 0, MEM_RELEASE);
        CloseHandle(proc);
        return 12;
    }
    HANDLE thread = CreateRemoteThread(proc, NULL, 0, (LPTHREAD_START_ROUTINE)load_library, remote, 0, NULL);
    if (!thread) {
        fwprintf(stderr, L"error: could not start the capture hook in the game (error %lu)\n", (unsigned long)GetLastError());
        VirtualFreeEx(proc, remote, 0, MEM_RELEASE);
        CloseHandle(proc);
        return 12;
    }
    DWORD wait = WaitForSingleObject(thread, 15000);
    DWORD module = 0;
    if (wait == WAIT_OBJECT_0) GetExitCodeThread(thread, &module);
    CloseHandle(thread);
    VirtualFreeEx(proc, remote, 0, MEM_RELEASE);
    CloseHandle(proc);
    if (wait != WAIT_OBJECT_0 || module == 0) {
        fwprintf(stderr, L"error: the capture hook could not be loaded into the game (error %lu)\n", (unsigned long)GetLastError());
        return 12;
    }
    return 0;
}

static int wait_capture(DWORD pid, const wchar_t *folder, int delay, int seconds)
{
    HANDLE proc = OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    int total_ms = (delay + seconds + 2) * 1000;
    int elapsed = 0;
    wchar_t cancel[MAX_PATH_W];
    _snwprintf(cancel, MAX_PATH_W, L"%ls\\cancel", folder);
    cancel[MAX_PATH_W - 1] = 0;
    wchar_t done[MAX_PATH_W];
    _snwprintf(done, MAX_PATH_W, L"%ls\\done", folder);
    done[MAX_PATH_W - 1] = 0;
    while (elapsed < total_ms) {
        Sleep(250);
        elapsed += 250;
        if (GetFileAttributesW(cancel) != INVALID_FILE_ATTRIBUTES) {
            Sleep(400);
            fwprintf(stderr, L"cancelled\n");
            if (proc) CloseHandle(proc);
            return 2;
        }
        if (GetFileAttributesW(done) != INVALID_FILE_ATTRIBUTES) {
            if (proc) CloseHandle(proc);
            return 0;
        }
        if (proc) {
            DWORD code = 0;
            if (GetExitCodeProcess(proc, &code) && code != STILL_ACTIVE) {
                fwprintf(stderr, L"error: the game closed before the recording finished\n");
                CloseHandle(proc);
                return 6;
            }
        }
    }
    if (proc) CloseHandle(proc);
    return 0;
}

static void usage(void)
{
    fwprintf(stderr, L"SkyTune Capture\n"
                     L"  --process <name>      Game executable name (for example FlightSimulator2024.exe)\n"
                     L"  --process-id <pid>    Capture a specific process id\n"
                     L"  --folder <path>       SkyTune capture folder\n"
                     L"  --delay <seconds>     Warm-up before recording (default 8)\n"
                     L"  --seconds <seconds>   Recording length (default 30)\n"
                     L"  --dll <path>          SkyTuneHook.dll (default next to this program)\n");
}

int wmain(int argc, wchar_t **argv)
{
    const wchar_t *process = NULL;
    const wchar_t *folder = NULL;
    const wchar_t *dll = NULL;
    DWORD pid = 0;
    int delay = 8;
    int seconds = 30;
    for (int i = 1; i < argc; i++) {
        const wchar_t *arg = argv[i];
        if (!wcscmp(arg, L"--help") || !wcscmp(arg, L"-h")) {
            usage();
            return 0;
        } else if (!wcscmp(arg, L"--process") && i + 1 < argc) {
            process = argv[++i];
        } else if ((!wcscmp(arg, L"--process-id") || !wcscmp(arg, L"--process_id")) && i + 1 < argc) {
            pid = (DWORD)_wtoi(argv[++i]);
        } else if (!wcscmp(arg, L"--folder") && i + 1 < argc) {
            folder = argv[++i];
        } else if (!wcscmp(arg, L"--delay") && i + 1 < argc) {
            delay = _wtoi(argv[++i]);
        } else if (!wcscmp(arg, L"--seconds") && i + 1 < argc) {
            seconds = _wtoi(argv[++i]);
        } else if (!wcscmp(arg, L"--dll") && i + 1 < argc) {
            dll = argv[++i];
        } else {
            fwprintf(stderr, L"error: unknown argument %ls\n", arg);
            usage();
            return 10;
        }
    }
    if (!folder || !folder[0] || (!process && !pid) || delay < 0 || delay > 120 || seconds < 1 || seconds > 300) {
        usage();
        return 10;
    }
    DWORD attrs = GetFileAttributesW(folder);
    if (attrs == INVALID_FILE_ATTRIBUTES || !(attrs & FILE_ATTRIBUTE_DIRECTORY)) {
        fwprintf(stderr, L"error: the capture folder does not exist\n");
        return 10;
    }
    wchar_t exe_dir[MAX_PATH_W];
    GetModuleFileNameW(NULL, exe_dir, MAX_PATH_W);
    wchar_t *slash = wcsrchr(exe_dir, L'\\');
    if (slash) *slash = 0;
    wchar_t dll_path[MAX_PATH_W];
    if (dll) {
        wcscpy(dll_path, dll);
    } else {
        _snwprintf(dll_path, MAX_PATH_W, L"%ls\\SkyTuneHook.dll", exe_dir);
        dll_path[MAX_PATH_W - 1] = 0;
    }
    if (GetFileAttributesW(dll_path) == INVALID_FILE_ATTRIBUTES) {
        fwprintf(stderr, L"error: SkyTuneHook.dll is missing. Run SkyTune Setup to repair it.\n");
        return 10;
    }
    if (!pid) {
        if (!find_process(process, &pid)) {
            fwprintf(stderr, L"error: %ls is not running. Start the game and keep it in gameplay.\n", process);
            return 6;
        }
    }
    wchar_t cfg[MAX_PATH_W];
    wcscpy(cfg, dll_path);
    wchar_t *cfg_slash = wcsrchr(cfg, L'\\');
    if (cfg_slash) wcscpy(cfg_slash + 1, L"SkyTuneHook.cfg");
    else wcscpy(cfg, L"SkyTuneHook.cfg");
    if (!write_config(cfg, folder, delay, seconds, pid)) {
        fwprintf(stderr, L"error: could not write the capture configuration\n");
        return 10;
    }
    fwprintf(stderr, L"capturing pid=%lu delay=%d seconds=%d\n", (unsigned long)pid, delay, seconds);
    int result = inject(pid, dll_path);
    if (result == 0) result = wait_capture(pid, folder, delay, seconds);
    DeleteFileW(cfg);
    if (result != 0) return result;
    wchar_t csv[MAX_PATH_W];
    _snwprintf(csv, MAX_PATH_W, L"%ls\\frames.csv", folder);
    csv[MAX_PATH_W - 1] = 0;
    WIN32_FILE_ATTRIBUTE_DATA data;
    if (!GetFileAttributesExW(csv, GetFileExInfoStandard, &data) || data.nFileSizeLow < 200) {
        fwprintf(stderr, L"error: the capture hook did not return frame data. Keep the game in gameplay and use DirectX 9, 11 or 12.\n");
        return 6;
    }
    fwprintf(stderr, L"capture complete\n");
    return 0;
}
