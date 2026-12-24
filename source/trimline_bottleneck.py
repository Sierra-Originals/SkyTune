"""Explain SkyTune Capture frame timings. These are heuristics, not hardware utilization.

Uses the PresentMon-compatible CSV schema (MsCPUBusy, MsCPUWait, MsGPUBusy). SkyTune Capture's
in-game hook records CPU frame preparation and present intervals (version 2 timings); ETW captures
that also include GPU busy time use version 1 timings. CPU busy is elapsed frame preparation time,
not a per-core utilization measurement. See docs/PERFORMANCE_BOTTLENECK_FINDER.md for assumptions.
"""
import math
import statistics


def number(value, maximum=60_000):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= maximum


def summarize_timings(frames, seconds, cpu_only=False):
    """frames: (present interval, CPU busy, GPU busy, CPU wait) for ONE swap chain."""
    valid = [row for row in frames if all(number(n) for n in row[1:]) and row[1] + row[3] > 0]
    if not valid:
        return None
    count = len(valid)
    if cpu_only:
        busy_frames = sum(1 for row in valid if row[1] >= .85 * (row[1] + row[3]))
        return {'version': 2, 'samples': count,
                'cpu_busy_ms': round(statistics.median(row[1] for row in valid), 3),
                'cpu_wait_ms': round(statistics.median(row[3] for row in valid), 3),
                'frame_ms': round(statistics.median(row[1] + row[3] for row in valid), 3),
                'cpu_busy_pct': round(100 * busy_frames / count, 2)}
    if not any(row[2] > 0 for row in valid):
        return None
    cpu_dominant = gpu_dominant = balanced = 0
    for _, cpu, gpu, wait in valid:
        period = cpu + wait
        cpu_dominant += cpu >= .85 * period and cpu >= 1.2 * gpu
        gpu_dominant += gpu >= .85 * period and gpu >= 1.2 * cpu
        balanced += min(cpu, gpu) >= .7 * period and max(cpu, gpu) <= 1.2 * min(cpu, gpu)
    return {'version': 1, 'samples': count,
            'cpu_busy_ms': round(statistics.median(row[1] for row in valid), 3),
            'gpu_busy_ms': round(statistics.median(row[2] for row in valid), 3),
            'cpu_wait_ms': round(statistics.median(row[3] for row in valid), 3),
            'frame_ms': round(statistics.median(row[1] + row[3] for row in valid), 3),
            'cpu_dominant_pct': round(100 * cpu_dominant / count, 2),
            'gpu_dominant_pct': round(100 * gpu_dominant / count, 2),
            'balanced_pct': round(100 * balanced / count, 2)}


def clean_timings(value, frames):
    if not isinstance(value, dict) or type(value.get('samples')) is not int:
        return None
    if not 1 <= value['samples'] <= frames:
        return None
    if value.get('version') == 2:
        times = ('cpu_busy_ms', 'cpu_wait_ms', 'frame_ms')
        if (not all(number(value.get(key)) for key in times) or value['frame_ms'] <= 0 or
                not number(value.get('cpu_busy_pct'), 100)):
            return None
        return {key: value[key] for key in ('version', 'samples', *times, 'cpu_busy_pct')}
    if value.get('version') != 1:
        return None
    times = ('cpu_busy_ms', 'gpu_busy_ms', 'cpu_wait_ms', 'frame_ms')
    shares = ('cpu_dominant_pct', 'gpu_dominant_pct', 'balanced_pct')
    if (not all(number(value.get(key)) for key in times) or value['frame_ms'] <= 0 or
            not all(number(value.get(key), 100) for key in shares) or
            sum(value[key] for key in shares) > 100.1):
        return None
    return {key: value[key] for key in ('version', 'samples', *times, *shares)}


def analyze(metrics, target_fps=60, limiter='unknown'):
    if type(target_fps) is not int or not 20 <= target_fps <= 360:
        raise ValueError('Choose a target between 20 and 360 FPS.')
    if limiter not in ('unknown', 'off', 'on'):
        raise ValueError('Choose whether a frame cap or V-Sync was active during this recording.')
    fps = metrics.get('present_fps')
    if not number(fps) or not fps or type(metrics.get('frames')) is not int or metrics['frames'] < 100:
        raise ValueError('Record a complete performance test before finding its bottleneck.')
    timing = clean_timings(metrics.get('timing'), metrics['frames'])
    coverage = round(100 * timing['samples'] / metrics['frames'], 1) if timing else 0
    cpu_only = timing is not None and timing['version'] == 2
    usable = timing is not None and timing['samples'] >= 100 and coverage >= 80 and (cpu_only or timing['gpu_busy_ms'] > 0)
    status, title = 'insufficient', 'CPU / GPU timings unavailable'
    explanation = 'This recording has frame intervals but too few usable CPU and GPU timings to identify a hardware limit. Record a new test with this version of SkyTune.'
    steps = ['Warm up the scene, then record 30–90 seconds of gameplay. Keep the same camera, route and conditions for the next test.']
    if usable and cpu_only:
        cpu, period = timing['cpu_busy_ms'], timing['frame_ms']
        busy_share = round(100 * cpu / period, 1) if period else 0
        if limiter == 'on':
            status, title = 'limited', 'Check the frame cap / V-Sync'
            explanation = 'You reported a frame cap or V-Sync during this test. Intentional waiting can hide the hardware limit, so a CPU / GPU verdict is withheld.'
            steps = ['For a hardware comparison, temporarily disable the in-game and driver frame caps and V-Sync. Restore your preferred cap after testing.']
        elif timing['cpu_busy_pct'] >= 70 and cpu >= .85 * period:
            if limiter == 'unknown':
                status, title = 'check_cap', 'CPU-side delay · check your cap'
                explanation = 'CPU-side frame preparation dominates, but a frame limiter or engine wait can resemble a CPU bottleneck. Confirm the cap and V-Sync settings used for this recording.'
                steps = ['Check both the game and the driver for a frame cap or V-Sync. If both were off, select “Off during this recording” above. Otherwise record an uncapped comparison.']
            else:
                status, title = 'cpu', 'Likely CPU / game-thread limit'
                explanation = 'CPU busy time occupied at least 85% of the CPU frame period in at least 70% of measured frames. You reported caps and V-Sync off.'
                steps = ['Compare one CPU-heavy setting: traffic or object / terrain distance in a simulator, or crowd density and view distance in other games.',
                         'Repeat the same scene with a lower render scale. Little FPS improvement supports a CPU-side limit; a large improvement calls for another GPU comparison.']
        elif cpu <= .6 * period:
            if limiter == 'unknown':
                status, title = 'check_cap', 'CPU has headroom · check GPU or cap'
                explanation = f'CPU frame preparation used about {busy_share}% of the frame period. The rest was spent waiting, which usually means the GPU or a frame cap / V-Sync. SkyTune Capture measures CPU frame time and present intervals, not GPU busy time.'
                steps = ['Check both the game and the driver for a frame cap or V-Sync. If both were off, select “Off during this recording” above.',
                         'Lower the render scale by one step and record the same scene again. A clear FPS improvement points to the GPU.']
            else:
                status, title = 'gpu', 'Likely GPU limit'
                explanation = f'CPU frame preparation used about {busy_share}% of the frame period and you reported caps and V-Sync off, so the GPU is the likely limit. SkyTune Capture measures CPU frame time and present intervals, not GPU busy time.'
                steps = ['Lower in-game render scale by one step (for example 100% to 75%), keep other settings fixed, and record the same scene again.',
                         'If FPS and 1% lows improve repeatedly, try reducing GPU-heavy effects such as clouds, reflections or ray tracing before lowering textures.']
        else:
            status, title = 'uncertain', 'No consistent CPU / GPU limit'
            explanation = 'CPU frame preparation varies across the sample and does not point to one clear hardware limit.'
            steps = ['Check frame caps and V-Sync, finish shader compilation, and repeat a warmed-up scene without menus or loading screens.']
    elif usable:
        cpu, gpu, period = timing['cpu_busy_ms'], timing['gpu_busy_ms'], timing['frame_ms']
        if limiter == 'on':
            status, title = 'limited', 'Check the frame cap / V-Sync'
            explanation = 'You reported a frame cap or V-Sync during this test. Intentional waiting can hide the hardware limit, so a CPU / GPU verdict is withheld.'
            steps = ['For a hardware comparison, temporarily disable the in-game and driver frame caps and V-Sync. Restore your preferred cap after testing.']
        elif gpu > period * 1.25:
            status, title = 'uncertain', 'Timing needs another test'
            explanation = 'GPU busy time exceeds the measured CPU frame period by an unusual margin. Scheduling and overlapping work can distort this comparison.'
            steps = ['Repeat the same warmed-up scene. Compare a lower render scale before drawing a hardware conclusion.']
        elif timing['gpu_dominant_pct'] >= 70 and gpu >= cpu * 1.2:
            status, title = 'gpu', 'Likely GPU limit'
            explanation = 'GPU work occupied at least 85% of the CPU frame period and exceeded CPU busy time by 20% in at least 70% of measured frames.'
            steps = ['Lower in-game render scale by one step (for example 100% to 75%), keep other settings fixed, and record the same scene again.',
                     'If FPS and 1% lows improve repeatedly, try reducing GPU-heavy effects such as clouds, reflections or ray tracing before lowering textures.']
        elif timing['cpu_dominant_pct'] >= 70 and cpu >= gpu * 1.2:
            if limiter == 'unknown':
                status, title = 'check_cap', 'CPU-side delay · check your cap'
                explanation = 'CPU-side frame preparation dominates, but a frame limiter or engine wait can resemble a CPU bottleneck. Confirm the cap and V-Sync settings used for this recording.'
                steps = ['Check both the game and the driver for a frame cap or V-Sync. If both were off, select “Off during this recording” above. Otherwise record an uncapped comparison.']
            else:
                status, title = 'cpu', 'Likely CPU / game-thread limit'
                explanation = 'CPU busy time occupied at least 85% of the CPU frame period and exceeded GPU busy time by 20% in at least 70% of measured frames. You reported caps and V-Sync off.'
                steps = ['Compare one CPU-heavy setting: traffic or object / terrain distance in a simulator, or crowd density and view distance in other games.',
                         'Repeat the same scene with a lower render scale. Little FPS improvement supports a CPU-side limit; a large improvement calls for another GPU comparison.']
        elif timing['balanced_pct'] >= 70:
            status, title = 'mixed', 'CPU and GPU are closely matched'
            explanation = 'Both stages were busy for most of the frame period, with no consistent 20% lead. A single hardware bottleneck is not clear.'
            steps = ['Compare a lower render scale first, then restore it and compare one CPU-heavy setting. Save each test separately.']
        else:
            status, title = 'uncertain', 'No consistent CPU / GPU limit'
            explanation = 'The sample alternates between workloads or includes waiting. It does not support one clear hardware bottleneck.'
            steps = ['Check frame caps and V-Sync, finish shader compilation, and repeat a warmed-up scene without menus or loading screens.']
    average_ms = 1000 / fps
    pacing = number(metrics.get('p99_ms')) and metrics['p99_ms'] >= max(50, average_ms * 2)
    notes = ['This is a likely limit for the recorded scene, not a hardware fault or an upgrade recommendation.']
    if cpu_only:
        notes.append('SkyTune Capture’s in-game hook measures CPU frame preparation and present intervals. GPU busy time is not measured by the hook, so the CPU share is used to estimate the likely limit.')
    else:
        notes.append('CPU busy is elapsed frame preparation time, not CPU utilization. GPU scheduling (including HAGS), API support and engine waits can affect timings.')
    notes.append('Presented FPS excludes final displayed / generated FPS. RAM, VRAM, temperatures and storage are not measured by this test.')
    if pacing:
        steps.append('Investigate frame-time spikes separately: replay after shader compilation and asset loading have settled. These timings do not identify the cause of a stutter.')
    budget = round(1000 / target_fps, 2)
    return {'status': status, 'title': title, 'explanation': explanation, 'coverage': coverage,
            'timing': timing if usable else None, 'target_fps': target_fps, 'budget_ms': budget,
            'average_ms': round(average_ms, 2), 'target_met': fps >= target_fps,
            'pacing': 'Frame-time spikes detected' if pacing else 'No large p99 spike detected',
            'limiter': limiter, 'steps': steps, 'notes': notes}


def report(run, analysis):
    timing = analysis['timing']
    lines = ['SkyTune · Performance Bottleneck Finder', run['game'], 'Test: ' + run['name'],
             'Recorded: ' + run['created'], 'Scene: ' + (run['scene'] or 'Not recorded'),
             'Settings: ' + (run['settings'] or 'Not recorded'), '', analysis['title'], analysis['explanation'],
             f"Frame cap / V-Sync reported: {analysis['limiter']}",
             f"Target: {analysis['target_fps']} FPS / {analysis['budget_ms']} ms per frame",
             f"Presented FPS: {run['metrics']['present_fps']} / 1% low: {run['metrics']['low_1_fps']}",
             f"CPU / GPU timing coverage: {analysis['coverage']}%", analysis['pacing']]
    if timing:
        lines.append(f"Median CPU busy: {timing['cpu_busy_ms']} ms")
        if timing.get('version') == 1:
            lines.append(f"Median GPU busy: {timing['gpu_busy_ms']} ms")
        lines += [f"Median CPU wait: {timing['cpu_wait_ms']} ms", f"Median CPU frame period: {timing['frame_ms']} ms"]
    return '\n'.join([*lines, '', 'Next tests', *analysis['steps'], '', 'Measurement limits', *analysis['notes']])
