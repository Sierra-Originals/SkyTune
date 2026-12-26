# Performance Bottleneck Finder

SkyTune analyses a saved Game Library recording locally. No network request, settings change or driver write is needed for analysis. Choose the target presented FPS and report whether a frame cap or V-Sync was active **during that recording**. Export creates a text report through the normal Save dialog.

## Measurement contract

SkyTune Capture is SkyTune's own recorder. It injects a small hook DLL (`SkyTuneHook.dll`) into the selected game process and measures the game's own `Present` calls on DirectX 9, 11 and 12 swap chains. It needs no administrator rights and does not change game files. The bundled `SkyTunePresentMon.exe` controller and `SkyTuneHook.dll` are SHA-256 verified before every recording; the bounded Windows permission helper (`SkyTuneCapture.exe`) verifies and runs the same two files when a game requires elevation. During a recording session, pressing Insert or Ctrl+Shift+O shows an in-game menu with the warm-up countdown, recording progress, live FPS and Start now, Cancel and Hide controls; in December the menu uses the Christmas theme. The hook writes a `done` marker when recording ends, and cancelling from the menu returns the app to idle.

The hook writes a PresentMon-compatible CSV with `Application`, `ProcessID`, `SwapChainAddress`, `CaptureMethod`, `MsBetweenPresents`, `MsInPresentAPI`, `MsCPUBusy`, `MsCPUWait`, `MsGPUBusy` and `MsGPUWait`. `MsBetweenPresents` supplies the existing FPS, 1% low, p99 and timeline calculations. `MsCPUBusy` is the time between the previous `Present` returning and the next `Present` starting; `MsCPUWait` is the time spent inside `Present`. The hook does not measure GPU busy time, so `MsGPUBusy` and `MsGPUWait` are written as `0` and the capture is marked `CaptureMethod=SkyTuneHook`.

Older recordings made with Intel PresentMon 2.6 (schema version 1 timings with `MsCPUBusy`, `MsGPUBusy` and `MsCPUWait`) remain readable and keep their GPU-aware analysis. Non-finite, missing, negative or out-of-range timings are excluded without removing otherwise valid present intervals. All-zero GPU timings in an old capture yield no hardware verdict.

CPU busy is elapsed time preparing a frame, not processor utilization or the load on the busiest core. CPU frame period is busy plus wait. GPU busy, when present in an older capture, measures time when at least one GPU engine works for the target process, not whole-system GPU utilization. CPU and GPU work overlap and must not be added together. These measurements do not expose memory pressure, disk stalls, temperatures or the cause of shader-compilation stutter.

## Conservative decision rules

### Schema version 1 (ETW captures with GPU busy time)

- Require at least 100 paired frames, at least 80% timing coverage, and a positive median GPU busy time.
- Report a possible intentional limit when the user reports cap / V-Sync enabled. Do not assign CPU or GPU responsibility in that case.
- Withhold a verdict if median GPU busy exceeds the median CPU frame period by more than 25%; scheduling and overlapping work need further investigation.
- For each paired frame, a CPU or GPU lead requires its busy time to occupy at least 85% of the CPU frame period and exceed the other stage by at least 20%. A likely verdict requires this lead in at least 70% of paired frames and the same 20% lead between medians.
- A likely CPU result additionally requires the user to report cap / V-Sync off. Otherwise ask them to check intentional waiting first. The game engine can still contain waits outside Present, so this remains a hypothesis, not proof of CPU saturation.
- Mixed load requires both stages to occupy at least 70% of the period, within 20% of one another, in at least 70% of paired frames. Other results are inconclusive.

### Schema version 2 (SkyTune Capture in-game hook, CPU timings only)

- Require at least 100 paired frames and at least 80% timing coverage.
- Report a possible intentional limit when the user reports cap / V-Sync enabled. Do not assign CPU or GPU responsibility in that case.
- If CPU busy occupies at least 85% of the CPU frame period in at least 70% of frames, report a CPU-side delay and ask the user to check their cap first. With cap / V-Sync reported off, report a likely CPU / game-thread limit.
- If CPU busy uses at most 60% of the CPU frame period, the CPU has headroom. With cap / V-Sync reported off, report a likely GPU limit; otherwise ask the user to check their cap or lower the render scale to compare.
- Other samples are inconclusive. The report states that GPU busy time is not measured by the hook and that the CPU share is used to estimate the likely limit.

### Both schemas

- Independently flag p99 intervals of at least 50 ms and twice the average present interval. This flags large tail latency; its absence does not prove stutter-free output.

These thresholds are explainable heuristics, not a trained model or calibrated confidence percentages. Timing coverage describes available data, not diagnostic confidence. Hardware-accelerated GPU scheduling and API instrumentation can affect the estimates. Confirm a hypothesis with repeated tests of the same warmed-up scene, changing one setting at a time. Restore preferred frame caps after diagnostic comparisons.

The FPS goal only sets a frame-time budget (1000 / FPS) and evaluates the recorded average; it does not change the workload classification. Presented FPS does not include final displayed / generated FPS. No hardware upgrade or performance gain is promised.

## Validation

`tests/test_bottleneck.py` covers CPU, GPU, mixed, capped and inconclusive samples; exact coverage / dominance thresholds; NaN, infinity, missing and zero data; process and swap-chain isolation; old recordings; SkyTune Capture CPU-only recordings; persistence; MSFS recording compatibility; report privacy; read-only analysis; and capture-tool / helper binary parity. Synthetic timings test decision logic and are not evidence of a performance gain on real hardware. Desktop integration checks exercise the secured IPC bridge and actual UI using disposable AppData fixtures. A live gaming run on each supported driver / API remains necessary to assess hardware-specific accuracy.
