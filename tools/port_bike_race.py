"""Prepare the desktop Bike Race for the browser (pygbag). Run, then build and decorate:

    python tools/port_bike_race.py "<desktop bike-race folder>" <workdir>
    python -m pygbag --build --ume_block 1 --title "Bike Race" <workdir>
    copy <workdir>/build/web/<workdir name>.tar.gz and index.html into bike-race/ (delete the old .tar.gz)
    copy <workdir>_songs/*.ogg into bike-race/
    python tools/decorate_pygbag.py bike-race/index.html bike-race <workdir>_songs/phone.html

Needs: pygbag, and ffmpeg with libvorbis (pip install imageio-ffmpeg gives one; or pass --ffmpeg PATH).
What it changes (the desktop files are only read):
  - the game loop becomes async, and skips the crash-log / faulthandler bits (they don't exist in browsers)
  - saves and your own levels go to localStorage instead of files
  - audio: the mixer is opened once (reopening it crashes browsers); sound effects stay in the game's own audio,
    but the SONGS are played by the browser's own audio player (an <audio> element). Music played through the
    game's audio channel breaks up whenever a game frame runs long, because both share one thread.
    Songs are OGG with the desktop volume baked in, served as separate files next to the page.
"""
import argparse, ast, pathlib, re, shutil, subprocess, sys

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("work"); ap.add_argument("--ffmpeg")
args = ap.parse_args()
src, work = pathlib.Path(args.src), pathlib.Path(args.work)
work.mkdir(parents=True, exist_ok=True)
songs_out = work.parent / (work.name + "_songs")
songs_out.mkdir(parents=True, exist_ok=True)
for name in ("bike_race.py", "editor.py", "sound.py"):
    shutil.copy(src / name, work / name)

# ---- songs: MP3 -> OGG, desktop volume (SONG_VOLUME) baked in; they go next to the page, not in the game package ----
ffmpeg = args.ffmpeg
if not ffmpeg:
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
snd = (work / "sound.py").read_text(encoding="utf-8")
volume = float(re.search(r"^SONG_VOLUME = ([0-9.]+)", snd, re.M).group(1))
seconds = {}
for stem in ("music", "audra", "denali", "noflight"):
    mp3 = src / f"{stem}.mp3"
    if not mp3.exists():
        continue
    out = songs_out / f"{stem}.ogg"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(mp3), "-vn", "-ac", "2", "-ar", "44100",
                    "-c:a", "libvorbis", "-q:a", "4", "-af", f"volume={volume}", str(out)], check=True)
    info = subprocess.run([ffmpeg, "-hide_banner", "-i", str(out)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info).groups()
    seconds[out.name] = round(int(h) * 3600 + int(m) * 60 + float(s), 1)

# ---- editor.py: browsers forget files on refresh, so your own levels go to localStorage ----
f = work / "editor.py"
s = f.read_text(encoding="utf-8")
for old, new in (
        ("        data = json.loads(path_for(slot).read_text())\n",
         "        import platform\n"
         "        data = json.loads(platform.window.localStorage.getItem(f\"bike_race_level{slot}\") or \"null\")\n"),
        ("    FOLDER.mkdir(exist_ok=True)\n    path_for(slot).write_text(json.dumps(data))\n",
         "    import platform\n"
         "    platform.window.localStorage.setItem(f\"bike_race_level{slot}\", json.dumps(data))\n")):
    assert s.count(old) == 1, f"desktop editor.py changed, update this script: {old!r}"
    s = s.replace(old, new)
f.write_text(s, encoding="utf-8")

# ---- bike_race.py: async loop, no faulthandler, localStorage saves ----
f = work / "bike_race.py"
s = f.read_text(encoding="utf-8")
a = s.index("    def loop(self):\n        log = open(")
b = s.index("        pygame.quit()", a) + len("        pygame.quit()")
body = s[a:b]
for line in ['        log = open(Path(__file__).with_name("freeze_log.txt"), "a")\n',
             '        faulthandler.enable(file=log)           # hard crashes get written down too\n',
             '        log.write(f"--- opened {time.ctime()}\\n")\n',
             '        log.flush()\n',
             '            faulthandler.dump_traceback_later(8, file=log)\n',
             '        faulthandler.cancel_dump_traceback_later()\n']:
    assert body.count(line) == 1, f"desktop loop changed, update this script: {line!r}"
    body = body.replace(line, "")
body = body.replace("    def loop(self):", "    async def loop(self):", 1)
assert body.count("pygame.display.flip()") == 3, "desktop loop changed (flip count)"
body = body.replace("pygame.display.flip()", "pygame.display.flip(); await _web_frame(self)")
s = s[:a] + body + s[b:]

# browser speed: the game only counts 0.035 s per frame, so under ~29 fps (2 player in a browser) it runs in slow
# motion. Let it keep real time down to 10 fps.
assert s.count("self.acc += min(dt, 0.035)") == 2, "desktop frame-time limit changed, update this script"
s = s.replace("self.acc += min(dt, 0.035)", "self.acc += min(dt, 0.1)")
# split screen asks for two sky sizes every frame, which made the one-slot cache re-stretch the sky twice a frame
old_sky = """    elif _sky_scaled[0] == (index, size):
        target.blit(_sky_scaled[1], (0, 0))
    else:
        pygame.transform.scale(base, size, target)
        _sky_scaled[0], _sky_scaled[1] = (index, size), target.copy()
"""
assert s.count(old_sky) == 1, "desktop paint_sky changed, update this script"
s = s.replace(old_sky, """    else:       # keep a few stretched copies, in steps of 64 px so a slowly changing zoom reuses them
        key = (index, (size[0] + 63) // 64 * 64, (size[1] + 63) // 64 * 64)
        img = _sky_copies.get(key)
        if img is None:
            if len(_sky_copies) >= 6:
                _sky_copies.pop(next(iter(_sky_copies)))
            img = _sky_copies[key] = pygame.transform.scale(base, key[1:])
        target.blit(img, (0, 0))
""")
s = s.replace("def paint_sky(", "_sky_copies = {}\n\n\ndef paint_sky(", 1)
# bike, wheel, cloud and text-box pictures are mostly empty pixels, which browsers blend very slowly (one rotated
# bike: 3.7 ms). RLEACCEL skips the empty pixels (0.04 ms) and looks the same.
for old, new in (
        ("out = _rotated[(key, step)] = pygame.transform.rotozoom(base, -step * 2, 1)",
         "out = _rotated[(key, step)] = pygame.transform.rotozoom(base, -step * 2, 1).convert_alpha()\n"
         "        out.set_alpha(255, pygame.RLEACCEL)"),
        ("        img = _panels[key] = img.convert_alpha()\n",
         "        img = _panels[key] = img.convert_alpha()\n        img.set_alpha(255, pygame.RLEACCEL)\n"),
        ("img.set_alpha(rng.randint(55, 105))",
         "img = img.convert_alpha()\n            img.set_alpha(rng.randint(55, 105), pygame.RLEACCEL)")):
    assert s.count(old) == 1, f"desktop drawing code changed, update this script: {old!r}"
    s = s.replace(old, new)
hook = '''
# ---- browser build ----
import asyncio
_web_n = [0, 0]
async def _web_frame(game):
    import platform
    now = pygame.time.get_ticks()
    _web_n[0] += 1
    if now - _web_n[1] >= 3000:
        platform.window.console.log(f"BIKE fps {_web_n[0] * 1000 / (now - _web_n[1]):.0f} racing={bool(game.race or game.run)}")
        _web_n[:] = [0, now]
    await asyncio.sleep(0)

def load_save():
    import platform
    raw = platform.window.localStorage.getItem("bike_race_save")
    try:
        return json.loads(raw) if raw else {}
    except Exception:
        return {}
def write_save(data):
    import platform
    platform.window.localStorage.setItem("bike_race_save", json.dumps(data))
'''
s = s[:s.rindex('if __name__ == "__main__":')] + hook
f.write_text(s, encoding="utf-8")

(work / "main.py").write_text('''# /// script
# dependencies = ["pygame-ce", "cffi", "pymunk"]
# ///
import asyncio
import pygame
import pymunk
pygame.mixer.pre_init(44100, -16, 2, 2048, allowedchanges=0)   # open the mixer once; reopening it crashes in browsers
import bike_race

async def main():
    await bike_race.Game().loop()

asyncio.run(main())
''', encoding="utf-8")

# ---- sound.py: songs through the browser's audio player, one mixer open ----
WEB_MUSIC = r'''

_BGM_JS = """
window.bgmPlayer = window.bgmPlayer || (() => {
  let a = null, name = null, start = 0, fade = null;
  const stopFade = () => { if (fade) { clearInterval(fade); fade = null; } };
  const ramp = (from, to, ms, done) => {
    stopFade(); const t0 = performance.now();
    fade = setInterval(() => {
      const k = Math.min(1, (performance.now() - t0) / ms);
      if (a) a.volume = from + (to - from) * k;
      if (k >= 1) { stopFade(); if (done) done(); }
    }, 30);
  };
  return {
    load(n) { if (n !== name) { this.stop(); a = new Audio(n); a.preload = 'auto'; name = n; } },
    play(s, ms) {
      if (!a) return; stopFade(); start = s || 0;
      try { a.currentTime = start; } catch (e) {}
      a.volume = ms ? 0 : 1;
      const p = a.play(); if (p && p.catch) p.catch(() => {});
      if (ms) ramp(0, 1, ms);
    },
    stop() { stopFade(); if (a) a.pause(); },
    fadeout(ms) { if (!a) return; ramp(a.volume, 0, ms, () => { a.pause(); a.volume = 1; }); },
    busy() { return !!a && !a.paused && !a.ended; },
    pos() { return a ? Math.max(0, (a.currentTime - start) * 1000) : -1; },
  };
})();
"""


class _WebMusic:
    """Stands in for pygame.mixer.music in a browser. Music sent through the game's own audio channel breaks up
    whenever a game frame runs long (both share one thread), so the browser's audio player plays the songs."""

    def __init__(self):
        import platform
        platform.window.eval(_BGM_JS)
        self.b = platform.window.bgmPlayer

    def load(self, path):
        self.b.load(str(path).replace("\\", "/").rsplit("/", 1)[-1])

    def set_volume(self, v):
        pass                                        # the level is baked into the files

    def play(self, loops=0, start=0.0, fade_ms=0):
        self.b.play(float(start), int(fade_ms))

    def stop(self):
        self.b.stop()

    def fadeout(self, ms):
        self.b.fadeout(int(ms))

    def get_busy(self):
        return bool(self.b.busy())

    def get_pos(self):
        return int(float(self.b.pos()))


_MUSIC = _WebMusic() if WEB else pygame.mixer.music


def _length(path):
    # web: the length is known from the encode step; no need to load the file
    return SONG_SECONDS.get(path.name, 150.0) if WEB else pygame.mixer.Sound(str(path)).get_length()


def _have(path):
    return path.name in SONG_SECONDS if WEB else path.exists()
'''

p = work / "sound.py"
s = p.read_text(encoding="utf-8")
def sub(old, new, n=1):
    global s
    assert s.count(old) == n, f"desktop sound.py changed, update this script: {old!r} x{s.count(old)}"
    s = s.replace(old, new)
sub("pygame.mixer.music", "_MUSIC", s.count("pygame.mixer.music"))
sub("import pygame\n", 'import time\n\nimport pygame\nimport sys\n\nWEB = sys.platform == "emscripten"\n_EXT = ".ogg" if WEB else ".mp3"      # browsers get OGG\n')
sub('SONG = Path(__file__).with_name("music.mp3")', 'SONG = Path(__file__).with_name("music" + _EXT)')
# every song the website plays is named here, so a new desktop song stops the script until someone decides about it
sub('SONGS = [SONG, Path(__file__).with_name("audra.mp3"),\n'
    '         Path(__file__).with_name("denali.mp3"), Path(__file__).with_name("noflight.mp3")]',
    'SONGS = [SONG, Path(__file__).with_name("audra" + _EXT),\n'
    '         Path(__file__).with_name("denali" + _EXT), Path(__file__).with_name("noflight" + _EXT)]')
sub("SONG_VOLUME = 0.45\n", f"SONG_VOLUME = {volume}\nSONG_SECONDS = {seconds!r}\n" + WEB_MUSIC)
sub("pygame.mixer.Sound(str(SONG)).get_length()", "_length(SONG)")
sub("pygame.mixer.Sound(str(SONGS[i])).get_length()", "_length(SONGS[i])")
sub("SONG.exists()", "_have(SONG)")
sub("SONGS[i].exists()", "_have(SONGS[i])", 2)
sub("""            if pygame.mixer.get_init():
                pygame.mixer.quit()
            pygame.mixer.init(frequency=RATE, size=-16, channels=2, buffer=512, allowedchanges=0)
""", """            # in a browser, closing and reopening the mixer leaves the old audio callback running and it crashes
            if pygame.mixer.get_init() and not WEB:
                pygame.mixer.quit()
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=RATE, size=-16, channels=2, buffer=512, allowedchanges=0)
            if WEB and pygame.mixer.get_init() != (RATE, -16, 2):
                return
""")
p.write_text(s, encoding="utf-8")

# ---- menu Esc quits the desktop game; on a web page that just freezes it ----
f = work / "bike_race.py"
s = f.read_text(encoding="utf-8")
sub("elif k == pygame.K_ESCAPE:\n                self.running = False\n",
    "elif k == pygame.K_ESCAPE:\n                pass        # a web page has nothing to quit to\n")
f.write_text(s, encoding="utf-8")

# ---- phones: the desktop folder's web/main.py has its own touch and tilt loop. Laptops keep the loop above. ----
if (src / "web" / "main.py").exists():
    s = (src / "web" / "main.py").read_text(encoding="utf-8")
    sub("import pymunk  # noqa: F401  (the web loader needs to see this import here)\n",
        "import pymunk  # noqa: F401  (the web loader needs to see this import here)\n"
        "pygame.mixer.pre_init(44100, -16, 2, 2048, allowedchanges=0)   # open the mixer once\n")
    sub("\nasyncio.run(guarded())\n", """
if detect_phone():
    asyncio.run(guarded())
else:                                   # laptops: the game's own loop
    import sound
    import bike_race
    asyncio.run(bike_race.Game().loop())
""")
    (work / "main.py").write_text(s, encoding="utf-8")
    shutil.copy(src / "web" / "phone.html", songs_out / "phone.html")     # for decorate_pygbag.py

for q in work.glob("*.py"):
    ast.parse(q.read_text(encoding="utf-8"), q.name, feature_version=(3, 12))
print("ready:", work, "| songs in", songs_out, seconds)
