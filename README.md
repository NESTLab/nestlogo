# nestlogo
The NEST Lab logo.

The correct font for the logo is [Arial Rounded MT Bold](https://freefonts.co/search?q=Arial+Rounded+MT+Bold). Please make sure to have it installed in your system before using the logo or converting it to PDF.

## Logo animation

The script `animation/render_intro.py` turns the logo into an animation for videos. Nine white squares come together into the grid, the top-right square turns orange and flips, the blue background extends to the right, and the lab name and subtitle appear.

The script renders three variants:

| Variant | Length | Use |
|---------|--------|-----|
| `sting` | 3 s | Start of a video |
| `full`  | 9 s | Complete animation |
| `outro` | 14 s | End of a video, with the web address under the logo and a long hold for end screens |
| `flip`  | 3 s | Starts on the full logo with an all-white grid; the top-right square turns orange and flips |
| `grid`  | 3 s | Same as `flip`, but only the grid on its blue square, without the text |

Each variant comes in landscape (1920×1080) and portrait (1080×1920), as an H.264 MP4 on black and as a ProRes 4444 MOV with a transparent background (`_alpha`).

### Requirements

- Python 3
- [pycairo](https://pycairo.readthedocs.io/)
- [NumPy](https://numpy.org/), used for the transparent versions
- [FFmpeg](https://ffmpeg.org/), available on the command line
- The Arial Rounded MT Bold font (see above)

On macOS with Homebrew:

```bash
brew install python cairo ffmpeg
pip3 install pycairo numpy
```

### Procedure

1. Run the script from the repository root:

   ```bash
   python3 animation/render_intro.py
   ```

   This renders all variants and formats into `animation/out/`. The folder is ignored by git.

2. To render only some of the files, use these options:

   | Option | Effect |
   |--------|--------|
   | `--variant sting` | Render only one variant (`sting`, `full`, `outro`, `flip` or `grid`). Repeat it for more than one. |
   | `--only portrait` | Render only one format (`landscape` or `portrait`). |
   | `--no-alpha` | Skip the transparent ProRes versions. |
   | `--caption "www.nestlab.com"` | Text shown under the logo in the outro. |
   | `--bg 111111` | Background colour of the MP4s, as a hex value. |
   | `--fps 30` | Frame rate (default 60). |
   | `--scale 2` | Resolution multiplier (2 gives 4K). |

   For example, a 30 fps portrait sting without the transparent version:

   ```bash
   python3 animation/render_intro.py --variant sting --only portrait --fps 30 --no-alpha
   ```

3. To check a single frame before rendering the videos, use `--still` with a time in seconds. It writes one PNG per format:

   ```bash
   python3 animation/render_intro.py --variant outro --still 13
   ```

The timings of each variant are in the `TIMELINES` table at the top of the script.
