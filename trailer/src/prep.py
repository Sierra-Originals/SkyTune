"""Cut and grade the user's own MSFS recordings into frame sequences.
Usage: python prep.py <videos folder> <work folder>"""
import subprocess, sys, os
from concurrent.futures import ThreadPoolExecutor
V, W = sys.argv[1:3]
F, D, C = '2026-11-08 17-46-23.mp4', '2026-11-15 12-16-06.mp4', '2026-12-09 17-07-24.mp4'
GRADE = 'eq=contrast=1.08:saturation={s}:gamma={g},colorbalance=rs=-.05:bs=.07:rm=-.03:bm=.03,vignette=PI/5.5'
# night and taxi are trimmed and patched to keep the recorded mouse pointer out of shot
SHOTS = {  # name: (file, start, seconds, saturation, gamma, extra filter)
    'clouds':  (D, 1065.4, 3.6, .92, 1.0, ''),
    'runway':  (F, 776.35, 3.6, .75, .92, ''),
    'title':   (D, 1831.4, 3.6, .72, .95, ''),
    'gear':    (F, 808.3, 1.9, .7, 1.0, ''),
    'night':   (C, 2312.65, 1.9, .85, 1.05, ''),
    'taxi':    (F, 102.47, 1.53, .5, .92, 'setpts=1.13*PTS,minterpolate=fps=60:mi_mode=mci,'),
    'takeoff': (F, 283.78, 2.95, .5, .95, 'setpts=1.17*PTS,minterpolate=fps=60:mi_mode=mci,'),
    'bgsky':   (D, 1128.6, 5.3, .8, .8, 'scale=480:270,gblur=sigma=9,scale=1920:1080,'),
    'bgcity':  (F, 598.0, 3.6, .8, .8, 'scale=480:270,gblur=sigma=9,scale=1920:1080,'),
    'bgnight': (C, 2296.0, 3.6, .8, 1.0, 'scale=480:270,gblur=sigma=9,scale=1920:1080,'),
    'bgend':   (D, 1071.0, 7.0, .8, .75, 'scale=480:270,gblur=sigma=12,scale=1920:1080,'),
}
def patch(o):
    """Cover the mouse pointer (frames 62-92) from the last clean frame, following the camera's small drift."""
    import numpy as np
    from PIL import Image, ImageFilter
    load = lambda i: np.asarray(Image.open(f'{o}/{i:04d}.jpg').convert('RGB')).astype(float)
    x0, y0, x1, y1 = 1034, 549, 1088, 605
    ref = load(61)
    m = Image.new('L', (x1 - x0, y1 - y0)); m.paste(255, (7, 7, x1 - x0 - 7, y1 - y0 - 7))
    m = np.asarray(m.filter(ImageFilter.GaussianBlur(3)))[..., None] / 255
    side = lambda im, dx, dy: im[552 + dy:612 + dy, 1090 + dx:1190 + dx]  # cockpit edge right beside the pointer
    for i in range(62, 93):
        im = load(i)
        dx, dy = min(((dx, dy) for dx in range(-8, 9) for dy in range(-8, 9)), key=lambda s: np.abs(side(ref, *s) - side(im, 0, 0)).mean())
        src = ref[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
        im[y0:y1, x0:x1] = im[y0:y1, x0:x1] * (1 - m) + src * m
        Image.fromarray(im.round().astype('uint8')).save(f'{o}/{i:04d}.jpg', quality=96)
def cut(n):
    f, a, d, s, g, x = SHOTS[n]; o = os.path.join(W, n); os.makedirs(o, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(a), '-t', str(d), '-i', os.path.join(V, f), '-an',
                    '-vf', x + 'fps=60,' + GRADE.format(s=s, g=g), '-q:v', '2', os.path.join(o, '%04d.jpg')], check=True)
    if n == 'night': patch(o)
    print(n, len(os.listdir(o)))
with ThreadPoolExecutor(4) as p: list(p.map(cut, sys.argv[3:] or SHOTS))
