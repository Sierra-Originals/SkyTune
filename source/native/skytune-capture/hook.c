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

static void stop_recording(const wchar_t *reason)
{
    if (g_done) return;
    g_done = 1;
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
}

static volatile LONG g_first_present_logged = 0;

static void record_frame(void *swapchain, LARGE_INTEGER start, LARGE_INTEGER stop)
{
    if (InterlockedExchange(&g_first_present_logged, 1) == 0) {
        hook_log(L"first present swapchain=%p ready=%ld", swapchain, g_ready);
    }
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
    int recording = elapsed >= (double)g_delay && elapsed <= (double)(g_delay + g_seconds);
    if (recording && chain->has_last) {
        double ms_between = (double)(start.QuadPart - chain->last_start.QuadPart) * 1000.0 / freq;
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
    chain->last_start = start;
    chain->last_stop = stop;
    chain->has_last = 1;
    if (elapsed > (double)(g_delay + g_seconds) + 0.5) {
        stop_recording(L"recording complete");
    } else {
        wchar_t cancel[MAX_PATH_W];
        _snwprintf(cancel, MAX_PATH_W, L"%ls\\cancel", g_folder);
        cancel[MAX_PATH_W - 1] = 0;
        if (GetFileAttributesW(cancel) != INVALID_FILE_ATTRIBUTES) {
            stop_recording(L"recording cancelled");
        }
    }
    LeaveCriticalSection(&g_lock);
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
