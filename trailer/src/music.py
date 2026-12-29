"""The SkyTune signature music. Original: written for SkyTune and synthesised from
scratch in this file, with no samples, recordings or generation services.

  python music.py trailer out.wav   trailer mix, locked to the picture, with sound design
  python music.py theme   out.wav   the full theme, music only
  python music.py sting   out.wav   the short logo sting

THE MOTIF is what makes it SkyTune: C F A, dip to G, up to C. Lift, level, climb."""
import sys, wave
import numpy as np

SR, BEAT = 48000, 10 / 12       # 72 bpm
BAR = 4 * BEAT                  # 3.33 s; every trailer cut sits on this grid
MOTIF = [(0, 72, .5), (.5, 77, .5), (1, 81, 1), (2, 79, .5), (2.5, 84, 1.5)]        # beat, note, length (major)
MOTIF_MINOR = [(0, 69, .5), (.5, 74, .5), (1, 77, 1), (2, 76, .5), (2.5, 81, 1.5)]  # same shape, D minor
Dm, Bb, F, C = (38, [57, 62, 65, 69]), (34, [58, 62, 65, 70]), (41, [57, 60, 65, 72]), (36, [55, 60, 64, 67])
rng = np.random.default_rng(7)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)

def start(seconds):
    global T, N, dry, wet
    T, N = seconds, int(SR * seconds); dry, wet = np.zeros((N, 2)), np.zeros((N, 2))

def fft_filter(x, lo=0, hi=24000, soft=.25):
    f = np.fft.rfftfreq(len(x), 1 / SR) + 1e-9
    g = 1 / (1 + (f / hi) ** (2 / soft))
    if lo: g *= 1 / (1 + (lo / f) ** (2 / soft))
    return np.fft.irfft(np.fft.rfft(x) * g, len(x))

def add(x, at, gain=1., pan=0., send=.3):
    i = int(at * SR)
    if i >= N: return
    x = x[:N - i] * gain
    s = np.stack([x * np.cos((pan + 1) * np.pi / 4), x * np.sin((pan + 1) * np.pi / 4)], 1)
    dry[i:i + len(x)] += s; wet[i:i + len(x)] += s * send

def pad(m, at, d, gain, hi=1400, a=.7, r=1.2):
    """Soft strings: three detuned voices through a low-pass."""
    n = int((d + r) * SR); t = np.arange(n) / SR; f0 = hz(m)
    e = np.clip(t / a, 0, 1) ** 1.5 * np.clip((d + r - t) / r, 0, 1) ** 1.5
    for k, pan in ((-1, -.7), (0, 0), (1, .7)):
        f = f0 * 2 ** (k * 7 / 1200); x = np.zeros(n)
        vib = .15 * np.sin(2 * np.pi * (4.6 + .3 * k) * t + k)
        for h in range(1, int(min(20, 6000 / f)) + 1):
            x += np.sin(2 * np.pi * f * h * t + h * vib + rng.uniform(0, 6)) / h / (1 + (f * h / hi) ** 2)
        add(x * e, at, gain * .33, pan, .55)

def piano(m, at, gain, d=3.2, pan=0.):
    n = int(d * SR); t = np.arange(n) / SR; f = hz(m); x = np.zeros(n)
    for h in range(1, 12):
        fh = f * h * np.sqrt(1 + .0004 * h * h)
        if fh > 9000: break
        x += np.sin(2 * np.pi * fh * t) * np.exp(-t * (1.1 + .55 * h)) / h ** 1.5
    add(x * np.clip(t / .004, 0, 1) * np.clip((d - t) / .3, 0, 1), at, gain, pan, .6)

def horn(m, at, d, gain):
    """Warm lead for the big statements of the motif."""
    r = .45; n = int((d + r) * SR); t = np.arange(n) / SR; f = hz(m)
    e = np.clip(t / .07, 0, 1) * np.clip((d + r - t) / r, 0, 1) ** 1.5; bright = 1 + 1.4 * np.exp(-t * 3)
    vib = .12 * np.clip(t - .3, 0, 1) * np.sin(2 * np.pi * 5.1 * t)
    for dt, pan in ((-4, -.35), (4, .35)):
        x = sum(np.sin(2 * np.pi * f * 2 ** (dt / 1200) * h * t + h * vib) / h ** 1.35 * np.exp(-h / (4.5 * bright)) for h in range(1, 13))
        add(x * e, at, gain * .5, pan, .6)

def motif(at, notes=MOTIF, gain=.2, lead=0., shift=0, stretch=1, d=3.4):
    for b, m, l in notes:
        piano(m + shift, at + b * BEAT * stretch, gain, d, (m - 78) / 16)
        if lead: horn(m + shift - 12, at + b * BEAT * stretch, l * BEAT * stretch, lead)

def pulse(m, at, gain, pan):
    n = int(.34 * SR); t = np.arange(n) / SR; f = hz(m)
    x = sum(np.sin(2 * np.pi * f * h * t * (1 + dt)) / h * np.exp(-t * h * 1.6) for h in range(1, 14) for dt in (0, .002))
    add(x * np.clip(t / .008, 0, 1) * np.exp(-t * 9), at, gain, pan, .35)

def boom(at, gain, f0=95, f1=36, d=2.2):
    n = int(d * SR); t = np.arange(n) / SR
    ph = 2 * np.pi * np.cumsum(f1 + (f0 - f1) * np.exp(-t * 14)) / SR
    x = np.sin(ph) * np.exp(-t * 2.4) + .35 * np.sin(2 * ph) * np.exp(-t * 6)
    x += 1.2 * fft_filter(rng.normal(size=n), 60, 900) * np.exp(-t * 16)
    add(np.tanh(x * 1.6) * np.clip((d - t) / .2, 0, 1), at, gain, 0, .3)

def drum(at, gain, f=78, pan=0.):
    n = int(.8 * SR); t = np.arange(n) / SR
    x = np.sin(2 * np.pi * np.cumsum(f * (1 + .8 * np.exp(-t * 30))) / SR) * np.exp(-t * 7)
    x += fft_filter(rng.normal(size=n), 200, 2600) * np.exp(-t * 38) * 1.2
    add(x, at, gain, pan, .4)

def noise(at, d, gain, lo, hi, shape, pan=(0, 0)):
    n = int(d * SR); u = np.linspace(0, 1, n)
    s = np.stack([fft_filter(rng.normal(size=n), lo, hi) for _ in 'LR'], 1) * shape(u)[:, None] * gain
    p = np.linspace(*pan, n); s[:, 0] *= np.clip(1 - p, 0, 1); s[:, 1] *= np.clip(1 + p, 0, 1)
    i = int(at * SR); s = s[:max(0, N - i)]; dry[i:i + len(s)] += s; wet[i:i + len(s)] += s * .25

riser = lambda at, d, g: noise(at, d, g, 900, 7000, lambda u: u ** 3 * np.clip((1 - u) * 60, 0, 1))
whoosh = lambda at, g, p: noise(at - .35, .9, g, 250, 2600, lambda u: np.exp(-((u - .4) / .16) ** 2), p)
jet = lambda at, d, g, p=(0, 0): noise(at, d, g, 45, 520, lambda u: np.clip(u * 6, 0, 1) * np.clip((1 - u) * 5, 0, 1), p)

def chord(b, ch, lift, d=BAR):
    bass, notes = ch
    for m in notes: pad(m, b * BAR, d, .05 * lift, 1100 + 500 * lift)
    pad(bass, b * BAR, d, .11 * lift, 420); pad(bass + 12, b * BAR, d, .05 * lift, 700)

def drive(b, ch, level, drums=True, top=False):
    """One bar of ostinato and drums. level runs 0 to 5."""
    r, s = ch[1], BAR / 8
    for i, m in enumerate([r[0], r[2], r[1], r[2], r[0] + 12, r[2], r[1], r[2]]):
        pulse(m, b * BAR + i * s, (.075 + .013 * level) * (1.25 if i % 4 == 0 else 1), .5 if i % 2 else -.5)
        if top: pulse(m + 12, b * BAR + i * s + s / 2, .03, -.3)
    if drums:
        for i, g in ((0, 1), (3, .55), (4, .8), (6, .5), (7, .45)): drum(b * BAR + i * s, .1 * g * (1 + .2 * level), pan=(i % 3 - 1) * .3)

def finish(path, fade, freeze=()):
    global dry
    n = int(2.8 * SR); t = np.arange(n) / SR; L = N + n
    for c in range(2):  # reverb: convolution with a decaying noise tail
        ir = fft_filter(rng.normal(size=n), 180, 5200) * np.exp(-t * 2.3) * np.clip(t / .015, 0, 1); ir /= np.sqrt((ir ** 2).sum())
        dry[:, c] += np.fft.irfft(np.fft.rfft(wet[:, c], L) * np.fft.rfft(ir, L), L)[:N] * .75
    # gentle levelling so quieter sections hold their own between the big hits
    p = np.concatenate([[0], np.cumsum((dry ** 2).mean(1))]); k = SR // 4; i = np.arange(N)
    e = np.sqrt((p[np.minimum(N, i + k)] - p[np.maximum(0, i - k)]) / (2 * k)) + 1e-6
    mix = dry * np.clip((np.median(e) / e) ** .5, .4, 1.9)[:, None]
    for a, b in freeze:  # the simulated stutter: audio freezes with the picture
        i, j, k = int(a * SR), int(b * SR), int(.045 * SR); g = mix[i - k:i].copy()
        w = np.minimum(1, np.minimum(np.arange(k), np.arange(k)[::-1]) / 90)[:, None]
        mix[i:j] = np.tile(g * w, (int(np.ceil((j - i) / k)), 1))[:j - i]
    if freeze:  # then silence before the title
        i, j = int(freeze[-1][1] * SR), int(3 * BAR * SR); mix[i:j] *= np.exp(-np.arange(j - i) / SR * 60)[:, None]
    mix -= mix.mean(0); s = np.arange(N) / SR
    mix *= (np.clip(s / .02, 0, 1) * np.clip((T - s) / fade, 0, 1) ** 1.3)[:, None]
    mix = np.tanh(mix / (np.percentile(np.abs(mix), 99.7) * 1.19)) * .84
    w = wave.open(path, 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype('<i2').tobytes()); w.close()

def trailer(path):
    start(40)
    for b, (ch, lift) in enumerate([(Dm, .35), (Dm, .7), (Bb, .8), (F, 1.25), (Dm, .7), (Bb, .8), (F, .9), (C, 1), (Dm, 1.1), (Bb, 1.4), (F, 1.3)]): chord(b, ch, lift)
    chord(11, F, .8, 6)
    motif(BAR, MOTIF_MINOR, .17); motif(2 * BAR, MOTIF_MINOR[:3], .15)          # a question, cut off by the stutter
    motif(3 * BAR, gain=.21, lead=.13)                                          # the answer, on the title
    for b in range(4, 10): drive(b, [Dm, Bb, F, C, Dm, Bb][b - 4], b - 4, b > 4, b > 6)
    motif(8 * BAR, MOTIF_MINOR, .1, .07); motif(9 * BAR, [(b, m, l) for b, m, l in MOTIF[:3]] + [(2, 82, .5), (2.5, 86, 1.5)], .14, .13)
    motif(10 * BAR, gain=.21, lead=.12); motif(11 * BAR + BEAT, MOTIF[2:], .13)
    for at, g in ((3, .6), (4, .22), (6, .3), (7.5, .3), (9, .5), (10, .52)): boom(at * BAR, g)
    # sound design on the picture cuts
    noise(0, 10.2, .012, 200, 1500, lambda u: np.clip(u * 5, 0, 1) * np.clip((1 - u) * 8, 0, 1))
    for j in ((3.2, 3.8, .035), (6.6, 3.1, .1, (-.2, .3)), (9.9, 3.5, .03), (18.2, 2, .07), (23.2, 2, .05), (28.2, 1.9, .05), (29.9, 3.6, .11, (.1, -.1))): jet(*j)
    riser(27.4, 2.6, .035); riser(31.6, 1.73, .04)
    for i, at in enumerate((4, 4.785, 5.5, 6, 7, 7.5, 8.5)): whoosh(at * BAR, .05, (-.6, .6) if i % 2 else (.6, -.6))
    for i in range(29):  # keyboard ticks under the typed question
        n = int(.03 * SR); add(fft_filter(rng.normal(size=n), 1500, 6000) * np.exp(-np.arange(n) / SR * 190), 13.75 + i * .062 + rng.uniform(-.008, .008), .05 * rng.uniform(.6, 1), .35, .1)
    finish(path, 2.2, ((7.9, 8.12), (8.4, 8.55), (8.75, 9.1), (9.25, 9.6)))  # same windows as trailer.html

def theme(path):
    """Taxi (4 bars), climb (8), cruise (8), landing (4)."""
    start(24 * BAR + 3)
    for b in range(24):
        ch = [Dm, Bb, F, C][b % 4] if b < 20 else [Bb, C, F, F][b - 20]
        chord(b, ch, .55 if b < 4 else .75 + .04 * (b - 4) if b < 12 else 1.3 if b < 20 else .85, BAR + (3 if b == 23 else 0))
        if 4 <= b < 20: drive(b, ch, min(5, (b - 4) * .5), b >= 6, b >= 10)
    motif(0, MOTIF_MINOR, .19); motif(2 * BAR, MOTIF, .19)
    motif(4 * BAR, MOTIF_MINOR, .14); motif(6 * BAR, MOTIF, .14); motif(8 * BAR, MOTIF_MINOR, .14, .07); motif(10 * BAR, MOTIF, .14, .09)
    for b in (12, 16): motif(b * BAR, MOTIF_MINOR, .15, .12); motif((b + 2) * BAR, MOTIF, .17, .14)
    for b in (13, 17): motif(b * BAR, [(0, 77, 1), (1, 74, 1), (2, 77, .5), (2.5, 82, 1.5)], .12, .09)
    for b in (15, 19): motif(b * BAR, [(0, 79, 1), (1, 76, 1), (2, 79, 2)], .12, .09)
    motif(20 * BAR, [(0, 77, 1), (1, 74, 1), (2, 77, 2)], .15); motif(22 * BAR, MOTIF, .21, .09)
    for b, g in ((4, .22), (8, .3), (12, .55), (16, .5), (20, .3), (22, .4)): boom(b * BAR, g)
    riser(12 * BAR - 3.3, 3.3, .035); finish(path, 3.5)

def sting(path):
    start(5.5)
    bass, notes = F
    for m in notes + [bass, bass + 12]: pad(m, 0, 2.6, .06, 1500, .12, 2.4)
    motif(0, gain=.24, lead=.15, stretch=.55, d=3.6); boom(2.5 * BEAT * .55, .4)
    finish(path, 2.4)

if __name__ == '__main__': {'trailer': trailer, 'theme': theme, 'sting': sting}[sys.argv[1]](sys.argv[2])
