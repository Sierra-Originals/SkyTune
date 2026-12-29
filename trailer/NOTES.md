# SkyTune trailer

`skytune-trailer.mp4` runs 40 seconds at 1920 × 1080 and 60 fps, with stereo sound.

## Style reference

The style comes from AviationLads, Maurice Mockert's YouTube channel of cinematic flight sim trailers. On 29 December 2026 I sampled frames from two of them, the Living City Chicago teaser and the AeroTone V3 trailer. AeroTone is the closer match because it sells software. I also read his Creator Highlight interview on the Microsoft Flight Simulator site.

I copied the pacing and layout. That means cinema bars, white titles on black, slow fades and low, wide aircraft shots. App panels float over blurred flight footage, captions are short capitals, and the music builds with no voiceover. The end card is navy and fills the frame.

I used none of their footage, audio, logo, name or wording. They did not make or endorse this trailer, so don't credit them for it.

## Script

| Time | Picture | Words |
| --- | --- | --- |
| 0:00 | Black | Sierra Originals presents |
| 0:03 | Clouds and sunlit water from the flight deck | Clear skies. Easy cruise. |
| 0:06 | Landing on a misty runway. The picture freezes and the graph spikes | Then, on approach / It stutters. |
| 0:10 | Aircraft against the sun | SkyTune / Graphics tuning for Microsoft Flight Simulator |
| 0:13 | AI Advisor, typed question then answer | Say what's wrong / See what to try first |
| 0:18 | Nose gear on the runway | |
| 0:20 | Optimiser, hardware then goals | Settings for your PC |
| 0:23 | Night take-off from the flight deck | |
| 0:25 | Performance, next step | Measure. Change one thing. Measure again. |
| 0:28 | Nose gear, taxiing | Your settings, backed up first |
| 0:30 | Head-on take-off | No FPS promises / Just your own results, measured |
| 0:33 | End card | Free for Windows, website, unsigned installer and independence notes |

## Where everything came from

The flight footage is yours, from three MSFS recordings in `Videos`. I did not use their sound.

- `2026-11-08 17-46-23.mp4`
- `2026-11-15 12-16-06.mp4`
- `2026-12-09 17-07-24.mp4`

The app screens show the real packaged 4.1.2 app with sample data. No measured FPS results appear. I simulated the stutter, and a label on screen says so.

`src/music.py` generates all the music and sound effects from scratch. It uses no samples, recordings, music library or AI music service.

### Check before posting

I skipped shots with a readable airline name, but three details still identify real aircraft.

- The main aircraft wears easyJet's colours.
- A parked plane with a tartan tail is visible at about 0:29.
- The registration G-UZLF is on the flight deck at about 0:24.

I also removed your mouse pointer from the night take-off and the taxi shot.

## Signature music

The SkyTune tune is five notes, C F A G C. It rises, dips once, then ends an octave above where it started. Put it in every SkyTune video. People only learn a tune by hearing it again.

- `music/skytune-theme` is the full theme, 1:23, for longer videos and streams.
- `music/skytune-sting` is a 5.5 second logo sting for intros and outros.

Edit with the WAV files. The MP3s are for sharing.

## YouTube

The trailer is on the Sierra Originals channel at https://youtu.be/nOKMHJpud8Q. The upload is a 9 MB AV1 copy of the master.

`skytune-thumbnail.jpg` is the custom thumbnail. To change it, edit `src/thumbnail.html` and screenshot it in Chrome at 1920 × 1080.

## Rebuild

Install Python with numpy and Pillow, FFmpeg, Node and Chrome. Then run these from `trailer/src`.

    python prep.py <Videos folder> <work folder>
    python music.py trailer <work folder>/score.wav
    node render.mjs <work folder> <frames folder> 60 5
    ffmpeg -framerate 60 -i <frames folder>/%05d.jpg -i <work folder>/score.wav -af loudnorm=I=-14:TP=-1.5 -vf scale=out_color_matrix=bt709:out_range=tv,format=yuv420p -c:v libx264 -preset slow -crf 17 -colorspace bt709 -color_primaries bt709 -color_trc bt709 -c:a aac -b:a 320k -ar 48000 -movflags +faststart ../skytune-trailer.mp4
