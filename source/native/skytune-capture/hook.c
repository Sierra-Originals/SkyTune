// SkyTune Capture hook: measures frame timing inside the game without ETW or admin rights.
// Hooks IDXGISwapChain::Present / Present1 (DirectX 10/11/12) and IDirect3DDevice9::Present (DirectX 9).
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d11.h>
#include <dxgi.h>
#include <dxgi1_2.h>
#include <d3d9.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#define MAX_PATH_W 1024
#define MAX_SWAPCHAINS 8

typedef HRESULT (STDMETHODCALLTYPE *PresentFn)(IDXGISwapChain *, UINT, UINT);
typedef HRESULT (STDMETHODCALLTYPE *Present1Fn)(IDXGISwapChain1 *, UINT, UINT, const DXGI_PRESENT_PARAMETERS *);
typedef HRESULT (STDMETHODCALLTYPE *Present9Fn)(IDirect3DDevice9 *, const RECT *, const RECT *, HWND, const RGNDATA *);

typedef struct {
    void *swapchain;
    LARGE_INTEGER last_start;
    LARGE_INTEGER last_stop;
    int has_last;
} ChainState;

static HMODULE g_module;
static CRITICAL_SECTION g_lock;
static LARGE_INTEGER g_freq;
static LARGE_INTEGER g_inject_time;
static volatile LONG g_ready = 0;
static volatile LONG g_done = 0;
static FILE *g_csv = NULL;
static FILE *g_log = NULL;
static wchar_t g_module_path[MAX_PATH_W];
static wchar_t g_folder[MAX_PATH_W];
static wchar_t g_app[MAX_PATH_W];
static char g_app_utf8[MAX_PATH_W * 3];
static DWORD g_pid;
static int g_delay = 8;
static int g_seconds = 30;
static long g_rows = 0;
static long g_frame_counter = 0;
static ChainState g_chains[MAX_SWAPCHAINS];
static int g_chain_count = 0;
static PresentFn g_orig_dxgi_present = NULL;
static Present1Fn g_orig_dxgi_present1 = NULL;
static Present9Fn g_orig_d3d9_present = NULL;

#define WM_APP_TOGGLE (WM_APP + 1)
#define WM_APP_SHOW (WM_APP + 2)
#define IDT_OVERLAY 1

static volatile LONG g_phase = 0;
static LARGE_INTEGER g_record_start;
static volatile LONG g_manual_start = 0;
static volatile LONG g_cancel_requested = 0;
static volatile LONG g_overlay_visible = 0;
static volatile LONG g_overlay_user = 0;
static volatile LONG_PTR g_overlay_hwnd = 0;
static volatile LONG g_last_frame_us = 0;
static ULONGLONG g_overlay_shown_tick = 0;
static ULONGLONG g_done_tick = 0;
static int g_insert_down = 0;
static int g_combo_down = 0;
static int g_christmas = 0;
static HFONT g_overlay_title_font = NULL;
static HFONT g_overlay_text_font = NULL;
static HFONT g_overlay_small_font = NULL;
static int g_overlay_hover = -1;
static RECT g_overlay_buttons[3];
static int g_overlay_button_count = 0;

static void hook_log(const wchar_t *fmt, ...)
{
    if (!g_log) return;
    EnterCriticalSection(&g_lock);
    SYSTEMTIME st;
    GetLocalTime(&st);
    fwprintf(g_log, L"[%02d:%02d:%02d.%03d] ", st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    va_list args;
    va_start(args, fmt);
    vfwprintf(g_log, fmt, args);
    va_end(args);
    fwprintf(g_log, L"\n");
    fflush(g_log);
    LeaveCriticalSection(&g_lock);
}

static void read_config(void)
{
    wchar_t cfg[MAX_PATH_W];
    wcscpy(cfg, g_module_path);
    wchar_t *slash = wcsrchr(cfg, L'\\');
    if (slash) wcscpy(slash + 1, L"SkyTuneHook.cfg");
    else wcscpy(cfg, L"SkyTuneHook.cfg");
    GetPrivateProfileStringW(L"capture", L"folder", L"", g_folder, MAX_PATH_W, cfg);
    g_delay = GetPrivateProfileIntW(L"capture", L"delay", 8, cfg);
    g_seconds = GetPrivateProfileIntW(L"capture", L"seconds", 30, cfg);
    if (g_delay < 0) g_delay = 0;
    if (g_seconds < 1) g_seconds = 1;
    wchar_t theme[32];
    GetPrivateProfileStringW(L"capture", L"theme", L"auto", theme, 32, cfg);
    if (_wcsicmp(theme, L"off") == 0) {
        g_christmas = 0;
    } else if (_wcsicmp(theme, L"christmas") == 0) {
        g_christmas = 1;
    } else {
        SYSTEMTIME st;
        GetLocalTime(&st);
        g_christmas = st.wMonth == 12;
    }
}

static void open_outputs(void)
{
    wchar_t path[MAX_PATH_W];
    _snwprintf(path, MAX_PATH_W, L"%ls\\hook.log", g_folder);
    path[MAX_PATH_W - 1] = 0;
    g_log = _wfopen(path, L"ab");
    _snwprintf(path, MAX_PATH_W, L"%ls\\frames.csv", g_folder);
    path[MAX_PATH_W - 1] = 0;
    g_csv = _wfopen(path, L"wb");
    if (g_csv) {
        fputs("Application,ProcessID,SwapChainAddress,CaptureMethod,MsBetweenPresents,MsInPresentAPI,MsCPUBusy,MsCPUWait,MsGPUBusy,MsGPUWait\n", g_csv);
        fflush(g_csv);
    }
}

static void write_done_file(void)
{
    wchar_t path[MAX_PATH_W];
    _snwprintf(path, MAX_PATH_W, L"%ls\\done", g_folder);
    path[MAX_PATH_W - 1] = 0;
    HANDLE file = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file != INVALID_HANDLE_VALUE) CloseHandle(file);
}

static void stop_recording(const wchar_t *reason)
{
    if (g_done) return;
    g_done = 1;
    g_phase = 2;
    g_done_tick = GetTickCount64();
    if (g_csv) {
        fflush(g_csv);
        fclose(g_csv);
        g_csv = NULL;
    }
    hook_log(L"%ls rows=%ld", reason, g_rows);
    if (g_log) {
        fclose(g_log);
        g_log = NULL;
    }
    write_done_file();
}

static volatile LONG g_first_present_logged = 0;

static void record_frame(void *swapchain, LARGE_INTEGER start, LARGE_INTEGER stop)
{
    if (InterlockedExchange(&g_first_present_logged, 1) == 0) {
        hook_log(L"first present swapchain=%p ready=%ld", swapchain, g_ready);
    }
    int insert_down = (GetAsyncKeyState(VK_INSERT) & 0x8000) != 0;
    int combo_down = (GetAsyncKeyState(VK_CONTROL) & 0x8000) != 0 &&
                     (GetAsyncKeyState(VK_SHIFT) & 0x8000) != 0 &&
                     (GetAsyncKeyState('O') & 0x8000) != 0;
    if ((insert_down && !g_insert_down) || (combo_down && !g_combo_down)) {
        HWND overlay = (HWND)g_overlay_hwnd;
        if (overlay) PostMessageW(overlay, WM_APP_TOGGLE, 0, 0);
    }
    g_insert_down = insert_down;
    g_combo_down = combo_down;
    if (!g_ready || g_done) return;
    EnterCriticalSection(&g_lock);
    if (g_done || !g_csv) {
        LeaveCriticalSection(&g_lock);
        return;
    }
    ChainState *chain = NULL;
    for (int i = 0; i < g_chain_count; i++) {
        if (g_chains[i].swapchain == swapchain) {
            chain = &g_chains[i];
            break;
        }
    }
    if (!chain && g_chain_count < MAX_SWAPCHAINS) {
        chain = &g_chains[g_chain_count++];
        chain->swapchain = swapchain;
        chain->has_last = 0;
    }
    if (!chain) {
        LeaveCriticalSection(&g_lock);
        return;
    }
    double freq = (double)g_freq.QuadPart;
    double elapsed = (double)(start.QuadPart - g_inject_time.QuadPart) / freq;
    double ms_between = 0;
    if (chain->has_last) {
        ms_between = (double)(start.QuadPart - chain->last_start.QuadPart) * 1000.0 / freq;
        if (ms_between > 0 && ms_between < 60000) {
            InterlockedExchange(&g_last_frame_us, (LONG)(ms_between * 1000.0));
        }
    }
    wchar_t cancel[MAX_PATH_W];
    _snwprintf(cancel, MAX_PATH_W, L"%ls\\cancel", g_folder);
    cancel[MAX_PATH_W - 1] = 0;
    int cancel_file = GetFileAttributesW(cancel) != INVALID_FILE_ATTRIBUTES;
    int cancel_requested = InterlockedExchange(&g_cancel_requested, 0) != 0;
    if (cancel_file || cancel_requested) {
        stop_recording(L"recording cancelled");
        chain->last_start = start;
        chain->last_stop = stop;
        chain->has_last = 1;
        LeaveCriticalSection(&g_lock);
        return;
    }
    if (g_phase == 0 && (elapsed >= (double)g_delay || InterlockedExchange(&g_manual_start, 0))) {
        g_record_start = start;
        g_phase = 1;
        hook_log(L"recording started elapsed=%.2f", elapsed);
    }
    if (g_phase == 1) {
        double recorded = (double)(start.QuadPart - g_record_start.QuadPart) / freq;
        int stop_now = recorded > (double)g_seconds + 0.5;
        if (!stop_now && chain->has_last) {
            double ms_in_present = (double)(stop.QuadPart - start.QuadPart) * 1000.0 / freq;
            double ms_cpu_busy = (double)(start.QuadPart - chain->last_stop.QuadPart) * 1000.0 / freq;
            if (ms_between > 0 && ms_between < 60000 && ms_cpu_busy >= 0) {
                fprintf(g_csv, "%s,%lu,0x%llx,SkyTuneHook,%.4f,%.4f,%.4f,%.4f,0,0\n",
                        g_app_utf8, (unsigned long)g_pid, (unsigned long long)(uintptr_t)swapchain,
                        ms_between, ms_in_present, ms_cpu_busy, ms_in_present);
                g_rows++;
                if ((g_rows % 30) == 0) fflush(g_csv);
            }
        }
        if (stop_now) {
            stop_recording(L"recording complete");
        }
    }
    chain->last_start = start;
    chain->last_stop = stop;
    chain->has_last = 1;
    LeaveCriticalSection(&g_lock);
}

static void overlay_status_text(wchar_t *buffer, int size)
{
    double freq = (double)g_freq.QuadPart;
    EnterCriticalSection(&g_lock);
    LONG phase = g_phase;
    double elapsed = 0;
    if (phase == 0 || phase == 1) {
        LARGE_INTEGER now;
        QueryPerformanceCounter(&now);
        elapsed = (double)(now.QuadPart - (phase == 0 ? g_inject_time.QuadPart : g_record_start.QuadPart)) / freq;
    }
    int seconds = g_seconds;
    int rows = (int)g_rows;
    LeaveCriticalSection(&g_lock);
    if (phase == 0) {
        int remaining = (int)((double)g_delay - elapsed + 0.999);
        if (remaining < 0) remaining = 0;
        _snwprintf(buffer, size, L"Warming up · starts in %ds", remaining);
    } else if (phase == 1) {
        int current = (int)elapsed;
        if (current < 0) current = 0;
        if (current > seconds) current = seconds;
        _snwprintf(buffer, size, L"Recording · %ds / %ds · %d frames", current, seconds, rows);
    } else {
        _snwprintf(buffer, size, L"Capture complete · %d frames", rows);
    }
    buffer[size - 1] = 0;
}

static void overlay_fps_text(wchar_t *buffer, int size)
{
    LONG us = InterlockedCompareExchange(&g_last_frame_us, 0, 0);
    if (us > 0) {
        double fps = 1000000.0 / (double)us;
        _snwprintf(buffer, size, L"FPS %.0f", fps);
    } else {
        _snwprintf(buffer, size, L"FPS —");
    }
    buffer[size - 1] = 0;
}

static void overlay_fill_round_rect(HDC dc, int left, int top, int right, int bottom, int radius, COLORREF color)
{
    HBRUSH brush = CreateSolidBrush(color);
    HGDIOBJ old_brush = SelectObject(dc, brush);
    HGDIOBJ old_pen = SelectObject(dc, GetStockObject(NULL_PEN));
    RoundRect(dc, left, top, right, bottom, radius, radius);
    SelectObject(dc, old_pen);
    SelectObject(dc, old_brush);
    DeleteObject(brush);
}

static void overlay_draw_santa_hat(HDC dc, int x, int y)
{
    int saved = SaveDC(dc);
    SetGraphicsMode(dc, GM_ADVANCED);
    const double c = 0.9396926208;
    const double s = 0.3420201433;
    double px = x + 13.0;
    double py = y + 20.0;
    XFORM xf;
    xf.eM11 = (FLOAT)c;
    xf.eM12 = (FLOAT)s;
    xf.eM21 = (FLOAT)-s;
    xf.eM22 = (FLOAT)c;
    xf.eDx = (FLOAT)(px - c * px + s * py);
    xf.eDy = (FLOAT)(py - s * px - c * py);
    SetWorldTransform(dc, &xf);
    POINT hat[5] = { {x, y + 18}, {x + 4, y + 8}, {x + 14, y + 2}, {x + 24, y + 10}, {x + 26, y + 18} };
    HBRUSH red = CreateSolidBrush(RGB(230, 57, 70));
    HGDIOBJ old_brush = SelectObject(dc, red);
    HGDIOBJ old_pen = SelectObject(dc, GetStockObject(NULL_PEN));
    Polygon(dc, hat, 5);
    SelectObject(dc, old_pen);
    SelectObject(dc, old_brush);
    DeleteObject(red);
    overlay_fill_round_rect(dc, x - 2, y + 16, x + 28, y + 23, 6, RGB(255, 255, 255));
    HBRUSH white = CreateSolidBrush(RGB(255, 255, 255));
    old_brush = SelectObject(dc, white);
    old_pen = SelectObject(dc, GetStockObject(NULL_PEN));
    Ellipse(dc, x + 22, y, x + 31, y + 9);
    SelectObject(dc, old_pen);
    SelectObject(dc, old_brush);
    DeleteObject(white);
    RestoreDC(dc, saved);
}

static void overlay_draw_tree(HDC dc, int x, int y)
{
    SelectObject(dc, g_overlay_small_font);
    SetTextColor(dc, RGB(255, 209, 102));
    TextOutW(dc, x + 8, y, L"★", 1);
    POINT t1[3] = { {x + 12, y + 6}, {x + 4, y + 18}, {x + 20, y + 18} };
    POINT t2[3] = { {x + 12, y + 13}, {x + 1, y + 27}, {x + 23, y + 27} };
    POINT t3[3] = { {x + 12, y + 21}, {x - 2, y + 36}, {x + 26, y + 36} };
    HBRUSH green = CreateSolidBrush(RGB(47, 158, 99));
    HGDIOBJ old_brush = SelectObject(dc, green);
    HGDIOBJ old_pen = SelectObject(dc, GetStockObject(NULL_PEN));
    Polygon(dc, t1, 3);
    Polygon(dc, t2, 3);
    Polygon(dc, t3, 3);
    SelectObject(dc, old_pen);
    SelectObject(dc, old_brush);
    DeleteObject(green);
    HBRUSH trunk = CreateSolidBrush(RGB(139, 90, 43));
    old_brush = SelectObject(dc, trunk);
    Rectangle(dc, x + 10, y + 36, x + 15, y + 41);
    SelectObject(dc, old_brush);
    DeleteObject(trunk);
}

static void overlay_draw_snow(HDC dc)
{
    static const int xs[] = { 12, 48, 92, 140, 188, 236, 284, 320, 70, 260 };
    static const int ys[] = { 8, 28, 12, 34, 6, 30, 14, 26, 44, 46 };
    ULONGLONG tick = GetTickCount64() / 450;
    for (int i = 0; i < 10; i++) {
        int bright = ((tick + i) % 3) != 0;
        HBRUSH brush = CreateSolidBrush(bright ? RGB(255, 255, 255) : RGB(120, 150, 170));
        HGDIOBJ old_brush = SelectObject(dc, brush);
        HGDIOBJ old_pen = SelectObject(dc, GetStockObject(NULL_PEN));
        Ellipse(dc, xs[i], ys[i], xs[i] + 3, ys[i] + 3);
        SelectObject(dc, old_pen);
        SelectObject(dc, old_brush);
        DeleteObject(brush);
    }
}

static void overlay_draw_stripe(HDC dc, int width)
{
    COLORREF colors[5] = { RGB(255, 92, 92), RGB(255, 209, 102), RGB(61, 220, 132), RGB(96, 165, 250), RGB(255, 138, 92) };
    int segment = width / 5;
    for (int i = 0; i < 5; i++) {
        RECT stripe = { i * segment, 0, (i + 1) * segment, 4 };
        HBRUSH brush = CreateSolidBrush(colors[i]);
        FillRect(dc, &stripe, brush);
        DeleteObject(brush);
    }
}

static void overlay_paint(HWND hwnd, HDC dc)
{
    RECT client;
    GetClientRect(hwnd, &client);
    HBRUSH background = CreateSolidBrush(g_christmas ? RGB(12, 28, 24) : RGB(11, 21, 37));
    FillRect(dc, &client, background);
    DeleteObject(background);
    HPEN border = CreatePen(PS_SOLID, 1, g_christmas ? RGB(255, 209, 102) : RGB(56, 189, 248));
    HGDIOBJ old_pen = SelectObject(dc, border);
    HGDIOBJ old_brush = SelectObject(dc, GetStockObject(NULL_BRUSH));
    Rectangle(dc, 0, 0, client.right, client.bottom);
    SelectObject(dc, old_brush);
    SelectObject(dc, old_pen);
    DeleteObject(border);
    SetBkMode(dc, TRANSPARENT);
    if (g_christmas) {
        overlay_draw_stripe(dc, client.right);
        overlay_draw_snow(dc);
        overlay_draw_santa_hat(dc, 16, 8);
        overlay_draw_tree(dc, 300, 10);
    }
    SelectObject(dc, g_overlay_title_font);
    SetTextColor(dc, g_christmas ? RGB(255, 224, 138) : RGB(255, 255, 255));
    RECT title = { g_christmas ? 54 : 16, 12, client.right - 16, 36 };
    DrawTextW(dc, L"SkyTune Capture", -1, &title, DT_LEFT | DT_SINGLELINE | DT_VCENTER);
    wchar_t status[128];
    overlay_status_text(status, 128);
    SelectObject(dc, g_overlay_text_font);
    SetTextColor(dc, g_christmas ? RGB(237, 243, 250) : RGB(203, 213, 225));
    RECT status_rect = {16, 40, client.right - 16, 64};
    DrawTextW(dc, status, -1, &status_rect, DT_LEFT | DT_SINGLELINE | DT_VCENTER);
    wchar_t fps[64];
    overlay_fps_text(fps, 64);
    SetTextColor(dc, g_christmas ? RGB(255, 209, 102) : RGB(125, 211, 252));
    RECT fps_rect = {16, 64, client.right - 16, 86};
    DrawTextW(dc, fps, -1, &fps_rect, DT_LEFT | DT_SINGLELINE | DT_VCENTER);
    LONG phase = g_phase;
    const wchar_t *labels[3] = { L"Start now", L"Cancel", L"Hide" };
    int enabled[3] = { phase == 0, phase == 0 || phase == 1, 1 };
    int width = 96, height = 32, gap = 8, x = 16, y = 96;
    g_overlay_button_count = 3;
    for (int i = 0; i < 3; i++) {
        RECT button = { x, y, x + width, y + height };
        g_overlay_buttons[i] = button;
        COLORREF fill;
        if (!enabled[i]) {
            fill = RGB(30, 41, 59);
        } else if (g_christmas) {
            if (i == 0) fill = g_overlay_hover == i ? RGB(61, 220, 132) : RGB(47, 158, 99);
            else if (i == 1) fill = g_overlay_hover == i ? RGB(255, 92, 92) : RGB(185, 28, 44);
            else fill = g_overlay_hover == i ? RGB(51, 65, 85) : RGB(30, 41, 59);
        } else {
            fill = g_overlay_hover == i ? RGB(56, 189, 248) : RGB(30, 58, 95);
        }
        HBRUSH brush = CreateSolidBrush(fill);
        FillRect(dc, &button, brush);
        DeleteObject(brush);
        SetTextColor(dc, enabled[i] ? RGB(255, 255, 255) : RGB(100, 116, 139));
        SelectObject(dc, g_overlay_text_font);
        DrawTextW(dc, labels[i], -1, &button, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
        x += width + gap;
    }
    SelectObject(dc, g_overlay_small_font);
    SetTextColor(dc, g_christmas ? RGB(255, 209, 102) : RGB(148, 163, 184));
    RECT hint = {16, 136, client.right - 16, 156};
    DrawTextW(dc, g_christmas ? L"Merry Christmas · Insert or Ctrl+Shift+O" : L"Press Insert or Ctrl+Shift+O to show or hide this menu",
              -1, &hint, DT_LEFT | DT_SINGLELINE | DT_VCENTER);
}

typedef struct {
    DWORD pid;
    HWND hwnd;
} GameWindowSearch;

static BOOL CALLBACK find_game_window_proc(HWND hwnd, LPARAM lparam)
{
    GameWindowSearch *ctx = (GameWindowSearch *)lparam;
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (pid != ctx->pid || hwnd == (HWND)g_overlay_hwnd || !IsWindowVisible(hwnd)) return TRUE;
    RECT bounds;
    GetWindowRect(hwnd, &bounds);
    if (bounds.right - bounds.left < 200 || bounds.bottom - bounds.top < 200) return TRUE;
    ctx->hwnd = hwnd;
    return FALSE;
}

static void overlay_position(HWND hwnd)
{
    GameWindowSearch ctx;
    ctx.pid = GetCurrentProcessId();
    ctx.hwnd = NULL;
    EnumWindows(find_game_window_proc, (LPARAM)&ctx);
    int x = 24, y = 24;
    if (ctx.hwnd) {
        RECT bounds;
        GetWindowRect(ctx.hwnd, &bounds);
        x = bounds.left + 24;
        y = bounds.top + 24;
    }
    SetWindowPos(hwnd, HWND_TOPMOST, x, y, 336, 160, SWP_NOACTIVATE | SWP_SHOWWINDOW);
}

static LRESULT CALLBACK overlay_proc(HWND hwnd, UINT msg, WPARAM wparam, LPARAM lparam)
{
    switch (msg) {
    case WM_MOUSEACTIVATE:
        return MA_NOACTIVATE;
    case WM_ERASEBKGND:
        return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(hwnd, &ps);
        overlay_paint(hwnd, dc);
        EndPaint(hwnd, &ps);
        return 0;
    }
    case WM_MOUSEMOVE: {
        POINT point;
        point.x = (short)LOWORD(lparam);
        point.y = (short)HIWORD(lparam);
        int hover = -1;
        for (int i = 0; i < g_overlay_button_count; i++) {
            if (PtInRect(&g_overlay_buttons[i], point)) {
                hover = i;
                break;
            }
        }
        if (hover != g_overlay_hover) {
            g_overlay_hover = hover;
            InvalidateRect(hwnd, NULL, FALSE);
        }
        return 0;
    }
    case WM_LBUTTONDOWN: {
        POINT point;
        point.x = (short)LOWORD(lparam);
        point.y = (short)HIWORD(lparam);
        for (int i = 0; i < g_overlay_button_count; i++) {
            if (!PtInRect(&g_overlay_buttons[i], point)) continue;
            LONG phase = g_phase;
            if (i == 0 && phase == 0) {
                InterlockedExchange(&g_manual_start, 1);
            } else if (i == 1 && phase < 2) {
                InterlockedExchange(&g_cancel_requested, 1);
                wchar_t cancel[MAX_PATH_W];
                _snwprintf(cancel, MAX_PATH_W, L"%ls\\cancel", g_folder);
                cancel[MAX_PATH_W - 1] = 0;
                HANDLE file = CreateFileW(cancel, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
                if (file != INVALID_HANDLE_VALUE) CloseHandle(file);
            } else if (i == 2) {
                ShowWindow(hwnd, SW_HIDE);
                InterlockedExchange(&g_overlay_visible, 0);
            }
            InvalidateRect(hwnd, NULL, FALSE);
            break;
        }
        return 0;
    }
    case WM_TIMER: {
        LONG phase = g_phase;
        ULONGLONG now = GetTickCount64();
        if (phase == 2 && g_done_tick && now - g_done_tick > 3000) {
            if (g_overlay_visible) {
                ShowWindow(hwnd, SW_HIDE);
                InterlockedExchange(&g_overlay_visible, 0);
            }
        }
        if (phase == 1 && g_overlay_visible && !g_overlay_user) {
            ShowWindow(hwnd, SW_HIDE);
            InterlockedExchange(&g_overlay_visible, 0);
        }
        if (phase == 0 && g_overlay_visible && !g_overlay_user && g_overlay_shown_tick && now - g_overlay_shown_tick > 4000) {
            ShowWindow(hwnd, SW_HIDE);
            InterlockedExchange(&g_overlay_visible, 0);
        }
        if (g_overlay_visible) InvalidateRect(hwnd, NULL, FALSE);
        return 0;
    }
    case WM_APP_TOGGLE: {
        if (g_overlay_visible) {
            ShowWindow(hwnd, SW_HIDE);
            InterlockedExchange(&g_overlay_visible, 0);
        } else {
            overlay_position(hwnd);
            ShowWindow(hwnd, SW_SHOWNOACTIVATE);
            InterlockedExchange(&g_overlay_visible, 1);
            InterlockedExchange(&g_overlay_user, 1);
        }
        InvalidateRect(hwnd, NULL, FALSE);
        return 0;
    }
    case WM_APP_SHOW: {
        overlay_position(hwnd);
        ShowWindow(hwnd, SW_SHOWNOACTIVATE);
        InterlockedExchange(&g_overlay_visible, 1);
        InterlockedExchange(&g_overlay_user, 0);
        g_overlay_shown_tick = GetTickCount64();
        InvalidateRect(hwnd, NULL, FALSE);
        return 0;
    }
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wparam, lparam);
}

static DWORD WINAPI overlay_thread(LPVOID param)
{
    (void)param;
    WNDCLASSEXW wc;
    ZeroMemory(&wc, sizeof(wc));
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = overlay_proc;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.hCursor = LoadCursorW(NULL, MAKEINTRESOURCEW(32512));
    wc.lpszClassName = L"SkyTuneCaptureOverlay";
    RegisterClassExW(&wc);
    HWND hwnd = CreateWindowExW(WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, wc.lpszClassName, L"SkyTune Capture",
                                WS_POPUP, 24, 24, 336, 160, NULL, NULL, wc.hInstance, NULL);
    if (!hwnd) return 0;
    g_overlay_hwnd = (LONG_PTR)hwnd;
    g_overlay_title_font = CreateFontW(-18, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                                       CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    g_overlay_text_font = CreateFontW(-14, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                                      CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    g_overlay_small_font = CreateFontW(-12, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                                       CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    SetTimer(hwnd, IDT_OVERLAY, 200, NULL);
    PostMessageW(hwnd, WM_APP_SHOW, 0, 0);
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    if (g_overlay_title_font) DeleteObject(g_overlay_title_font);
    if (g_overlay_text_font) DeleteObject(g_overlay_text_font);
    if (g_overlay_small_font) DeleteObject(g_overlay_small_font);
    return 0;
}

static HRESULT STDMETHODCALLTYPE hook_dxgi_present(IDXGISwapChain *self, UINT sync, UINT flags)
{
    LARGE_INTEGER start, stop;
    QueryPerformanceCounter(&start);
    HRESULT hr = g_orig_dxgi_present(self, sync, flags);
    QueryPerformanceCounter(&stop);
    record_frame(self, start, stop);
    return hr;
}

static HRESULT STDMETHODCALLTYPE hook_dxgi_present1(IDXGISwapChain1 *self, UINT sync, UINT flags, const DXGI_PRESENT_PARAMETERS *params)
{
    LARGE_INTEGER start, stop;
    QueryPerformanceCounter(&start);
    HRESULT hr = g_orig_dxgi_present1(self, sync, flags, params);
    QueryPerformanceCounter(&stop);
    record_frame(self, start, stop);
    return hr;
}

static HRESULT STDMETHODCALLTYPE hook_d3d9_present(IDirect3DDevice9 *self, const RECT *src, const RECT *dst, HWND hwnd, const RGNDATA *dirty)
{
    LARGE_INTEGER start, stop;
    QueryPerformanceCounter(&start);
    HRESULT hr = g_orig_d3d9_present(self, src, dst, hwnd, dirty);
    QueryPerformanceCounter(&stop);
    record_frame(self, start, stop);
    return hr;
}

static int patch_vtable(void **vtbl, int index, void *replacement, void **original)
{
    DWORD old = 0;
    if (!VirtualProtect(&vtbl[index], sizeof(void *), PAGE_READWRITE, &old)) return 0;
    *original = vtbl[index];
    vtbl[index] = replacement;
    DWORD ignored = 0;
    VirtualProtect(&vtbl[index], sizeof(void *), old, &ignored);
    return 1;
}

static void install_dxgi(void)
{
    WNDCLASSEXW wc;
    ZeroMemory(&wc, sizeof(wc));
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = DefWindowProcW;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.lpszClassName = L"SkyTuneHookDummy";
    RegisterClassExW(&wc);
    HWND hwnd = CreateWindowExW(0, wc.lpszClassName, L"", WS_OVERLAPPEDWINDOW, 0, 0, 8, 8, NULL, NULL, wc.hInstance, NULL);
    if (!hwnd) {
        hook_log(L"dxgi: dummy window failed %lu", (unsigned long)GetLastError());
        return;
    }
    DXGI_SWAP_CHAIN_DESC sd;
    ZeroMemory(&sd, sizeof(sd));
    sd.BufferCount = 1;
    sd.BufferDesc.Width = 8;
    sd.BufferDesc.Height = 8;
    sd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sd.OutputWindow = hwnd;
    sd.SampleDesc.Count = 1;
    sd.Windowed = TRUE;
    sd.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;
    ID3D11Device *dev = NULL;
    ID3D11DeviceContext *ctx = NULL;
    IDXGISwapChain *sc = NULL;
    D3D_FEATURE_LEVEL fl;
    HRESULT hr = D3D11CreateDeviceAndSwapChain(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, NULL, 0, D3D11_SDK_VERSION, &sd, &sc, &dev, &fl, &ctx);
    if (FAILED(hr) || !sc) {
        hr = D3D11CreateDeviceAndSwapChain(NULL, D3D_DRIVER_TYPE_WARP, NULL, 0, NULL, 0, D3D11_SDK_VERSION, &sd, &sc, &dev, &fl, &ctx);
    }
    if (FAILED(hr) || !sc) {
        hook_log(L"dxgi: dummy swapchain failed 0x%08lx", (unsigned long)hr);
        DestroyWindow(hwnd);
        return;
    }
    void **vtbl = *(void ***)sc;
    int ok1 = patch_vtable(vtbl, 8, (void *)hook_dxgi_present, (void **)&g_orig_dxgi_present);
    int ok2 = patch_vtable(vtbl, 22, (void *)hook_dxgi_present1, (void **)&g_orig_dxgi_present1);
    hook_log(L"dxgi: present=%d present1=%d", ok1, ok2);
    sc->lpVtbl->Release(sc);
    ctx->lpVtbl->Release(ctx);
    dev->lpVtbl->Release(dev);
    DestroyWindow(hwnd);
}

static void install_d3d9(void)
{
    IDirect3D9 *d3d = Direct3DCreate9(D3D_SDK_VERSION);
    if (!d3d) {
        hook_log(L"d3d9: Direct3DCreate9 failed");
        return;
    }
    WNDCLASSEXW wc;
    ZeroMemory(&wc, sizeof(wc));
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = DefWindowProcW;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.lpszClassName = L"SkyTuneHookDummy9";
    RegisterClassExW(&wc);
    HWND hwnd = CreateWindowExW(0, wc.lpszClassName, L"", WS_OVERLAPPEDWINDOW, 0, 0, 8, 8, NULL, NULL, wc.hInstance, NULL);
    if (!hwnd) {
        d3d->lpVtbl->Release(d3d);
        return;
    }
    D3DPRESENT_PARAMETERS pp;
    ZeroMemory(&pp, sizeof(pp));
    pp.Windowed = TRUE;
    pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
    pp.BackBufferFormat = D3DFMT_UNKNOWN;
    pp.hDeviceWindow = hwnd;
    pp.BackBufferWidth = 8;
    pp.BackBufferHeight = 8;
    IDirect3DDevice9 *dev = NULL;
    HRESULT hr = d3d->lpVtbl->CreateDevice(d3d, D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, hwnd, D3DCREATE_SOFTWARE_VERTEXPROCESSING, &pp, &dev);
    if (FAILED(hr) || !dev) {
        hook_log(L"d3d9: CreateDevice failed 0x%08lx", (unsigned long)hr);
        DestroyWindow(hwnd);
        d3d->lpVtbl->Release(d3d);
        return;
    }
    void **vtbl = *(void ***)dev;
    int ok = patch_vtable(vtbl, 17, (void *)hook_d3d9_present, (void **)&g_orig_d3d9_present);
    hook_log(L"d3d9: present=%d", ok);
    dev->lpVtbl->Release(dev);
    DestroyWindow(hwnd);
    d3d->lpVtbl->Release(d3d);
}

static DWORD WINAPI init_thread(LPVOID param)
{
    (void)param;
    read_config();
    if (!g_folder[0]) {
        OutputDebugStringW(L"SkyTuneHook: no capture folder configured\n");
        return 0;
    }
    open_outputs();
    hook_log(L"hook loaded pid=%lu app=%hs delay=%d seconds=%d", (unsigned long)g_pid, g_app_utf8, g_delay, g_seconds);
    install_dxgi();
    install_d3d9();
    HANDLE overlay = CreateThread(NULL, 0, overlay_thread, NULL, 0, NULL);
    if (overlay) CloseHandle(overlay);
    InterlockedExchange(&g_ready, 1);
    hook_log(L"hook ready");
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE hinst, DWORD reason, LPVOID reserved)
{
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        g_module = hinst;
        DisableThreadLibraryCalls(hinst);
        InitializeCriticalSection(&g_lock);
        QueryPerformanceFrequency(&g_freq);
        QueryPerformanceCounter(&g_inject_time);
        GetModuleFileNameW(g_module, g_module_path, MAX_PATH_W);
        GetModuleFileNameW(NULL, g_app, MAX_PATH_W);
        wchar_t *slash = wcsrchr(g_app, L'\\');
        if (slash) memmove(g_app, slash + 1, (wcslen(slash + 1) + 1) * sizeof(wchar_t));
        WideCharToMultiByte(CP_UTF8, 0, g_app, -1, g_app_utf8, sizeof(g_app_utf8), NULL, NULL);
        g_pid = GetCurrentProcessId();
        HANDLE thread = CreateThread(NULL, 0, init_thread, NULL, 0, NULL);
        if (thread) CloseHandle(thread);
    } else if (reason == DLL_PROCESS_DETACH) {
        if (g_csv) {
            fflush(g_csv);
            fclose(g_csv);
            g_csv = NULL;
        }
        if (g_log) {
            fclose(g_log);
            g_log = NULL;
        }
    }
    return TRUE;
}
