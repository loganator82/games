"""Prepare the desktop Bike Race for the browser (pygbag). Run, then build and decorate:

    python tools/port_bike_race.py "<desktop bike-race folder>" <workdir>
    python -m pygbag --build --ume_block 1 --title "Bike Race" <workdir>
    copy <workdir>/build/web/<workdir name>.tar.gz and index.html into bike-race/ (delete the old .tar.gz)
    python tools/decorate_pygbag.py bike-race/index.html bike-race

Needs: pygbag, and ffmpeg with libvorbis (pip install imageio-ffmpeg gives one; or pass --ffmpeg PATH).
What it changes (the desktop files are only read):
  - the game loop becomes async, and skips the crash-log / faulthandler bits (they don't exist in browsers)
  - saves go to localStorage instead of a json file
  - audio: the mixer is opened once (reopening it crashes browsers), songs are OGG with the desktop volume
    baked in, and a small player stands in for pygame.mixer.music (streamed music is silent in browsers)
"""
import argparse, ast, pathlib, re, shutil, subprocess, sys

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("work"); ap.add_argument("--ffmpeg")
args = ap.parse_args()
src, work = pathlib.Path(args.src), pathlib.Path(args.work)
work.mkdir(parents=True, exist_ok=True)
for name in ("bike_race.py", "editor.py", "sound.py"):
    shutil.copy(src / name, work / name)

# ---- songs: MP3 -> OGG, desktop volume (SONG_VOLUME) baked in ----
ffmpeg = args.ffmpeg
if not ffmpeg:
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
snd = (work / "sound.py").read_text(encoding="utf-8")
volume = float(re.search(r"^SONG_VOLUME = ([0-9.]+)", snd, re.M).group(1))
seconds = {}
for stem in ("music", "audra", "denali"):
    mp3 = src / f"{stem}.mp3"
    if not mp3.exists():
        continue
    out = work / f"{stem}.ogg"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(mp3), "-vn", "-ac", "2", "-ar", "44100",
                    "-c:a", "libvorbis", "-q:a", "4", "-af", f"volume={volume}", str(out)], check=True)
    info = subprocess.run([ffmpeg, "-hide_banner", "-i", str(out)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info).groups()
    seconds[out.name] = round(int(h) * 3600 + int(m) * 60 + float(s), 1)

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
pygame.mixer.pre_init(44100, -16, 2, 4096, allowedchanges=0)   # open the mixer once (reopening crashes browsers); big buffer: sound shares the game's thread
import bike_race

async def main():
    await bike_race.Game().loop()

asyncio.run(main())
''', encoding="utf-8")

# ---- sound.py: OGG songs, one mixer open, a music player that works in browsers ----
p = work / "sound.py"
s = p.read_text(encoding="utf-8")
def sub(old, new, n=1):
    global s
    assert s.count(old) == n, f"desktop sound.py changed, update this script: {old!r}"
    s = s.replace(old, new)
sub("pygame.mixer.music", "_MUSIC", s.count("pygame.mixer.music"))
sub("import pygame\n", 'import time\n\nimport pygame\nimport sys\n\nWEB = sys.platform == "emscripten"\n_EXT = ".ogg" if WEB else ".mp3"      # browsers get OGG\n')
sub('SONG = Path(__file__).with_name("music.mp3")', 'SONG = Path(__file__).with_name("music" + _EXT)')
sub('SONGS = [SONG, Path(__file__).with_name("audra.mp3"),', 'SONGS = [SONG, Path(__file__).with_name("audra" + _EXT),')
sub('         Path(__file__).with_name("denali.mp3")]', '         Path(__file__).with_name("denali" + _EXT)]')
sub("SONG_VOLUME = 0.45\n", f'''SONG_VOLUME = 1.0 if WEB else {volume}        # on the web the level is baked into the .ogg files (browsers ignore volume)
SONG_SECONDS = {seconds!r}


class _WebMusic:
    """Stands in for pygame.mixer.music in a browser, where streamed music comes out silent.
    Songs are decoded once (up front, behind the loading screen) and played as Sounds on the reserved music channel."""

    def __init__(self):
        self.cache = {{}}
        self.path = self.snd = self.ch = None
        self.t0 = 0.0

    def preload(self, paths):
        for p in paths:
            if p not in self.cache:
                self.cache[p] = pygame.mixer.Sound(p)

    def load(self, path):
        if path != self.path:
            self.stop()
            if path not in self.cache:
                self.cache[path] = pygame.mixer.Sound(path)
            self.path = path

    def set_volume(self, v):
        pass                                        # browsers ignore volume; the level is baked into the files

    def play(self, loops=0, start=0.0, fade_ms=0):
        full = self.cache[self.path]
        freq, fmt, channels = pygame.mixer.get_init()
        offset = max(0, int(start * freq)) * (abs(fmt) // 8 * channels)
        self.snd = full if offset == 0 else pygame.mixer.Sound(buffer=full.get_raw()[offset:])
        self.ch = pygame.mixer.Channel(MUSIC_CHANNEL)
        self.ch.play(self.snd, fade_ms=fade_ms)
        self.t0 = time.time()

    def stop(self):
        if self.ch:
            self.ch.stop()
        self.t0 = 0.0

    def fadeout(self, ms):
        if self.ch:
            self.ch.fadeout(ms)

    def get_busy(self):
        return bool(self.ch and self.ch.get_busy())

    def get_pos(self):
        return int((time.time() - self.t0) * 1000) if self.t0 else -1


_MUSIC = _WebMusic() if WEB else pygame.mixer.music


def _length(path):
    # web: don't decode a whole song into memory just to learn how long it is
    return SONG_SECONDS.get(path.name, 150.0) if WEB else pygame.mixer.Sound(str(path)).get_length()
''')
sub("        self.music = None if self.song else self._get_track(self.track)\n",
    "        if self.song and WEB:       # decode every song now, behind the loading screen, so switching songs later doesn't freeze the game\n"
    "            _MUSIC.preload([str(q) for q in SONGS if q.exists()])\n"
    "        self.music = None if self.song else self._get_track(self.track)\n")
sub("pygame.mixer.Sound(str(SONG)).get_length()", "_length(SONG)")
sub("pygame.mixer.Sound(str(SONGS[i])).get_length()", "_length(SONGS[i])")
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

for q in work.glob("*.py"):
    ast.parse(q.read_text(encoding="utf-8"), q.name, feature_version=(3, 12))
print("ready:", work, "| songs:", seconds)
