"""AI texture upscaling for games with no available texture-replacement pack.

Uses the Real-ESRGAN ncnn-vulkan program (github.com/xinntao/Real-ESRGAN) to
batch-upscale whatever PCSX2 has already dumped for a game via its own
"Dump Textures" graphics option into a texture-replacement pack it can load
directly. This is not live/real-time upscaling of gameplay -- it only has
something to work with once you've played the game at least once with
dumping enabled. The program has no Python/CUDA dependency; it's a portable
.exe that runs via Vulkan on any GPU.

Besides Real-ESRGAN's own models it can run community ESRGAN models
converted for ncnn (UltraSharp, Remacri, LSDIR Compact), which keep texture
detail instead of smoothing it into an oil-painting look. Those are fetched
from the Upscayl project's repositories at a fixed commit and checked against
known SHA-256 hashes.

Folder layout (confirmed against PCSX2's own GSTextureReplacements.cpp):
  <textures_dir>/<serial>/dumps/         -- PCSX2 writes original textures here
  <textures_dir>/<serial>/replacements/  -- PCSX2 loads replacement textures from here
"""
import hashlib
import os
import shutil
import subprocess
import tempfile
import time
import zipfile
from typing import Callable, Dict, List, Optional, Tuple

try:
    import net
except Exception:
    net = None

TEXTURE_DUMP_SUBDIR = "dumps"
TEXTURE_REPLACEMENT_SUBDIR = "replacements"
BIN_DIR_NAME = "realesrgan-ncnn-vulkan"

# Pinned: the full Windows build with its models. (The separate ncnn repo's
# "latest" release ships the program alone, in a subfolder, with no models.)
REALESRGAN_ZIP = ("https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/"
                  "realesrgan-ncnn-vulkan-20220424-windows.zip")
REALESRGAN_SHA256 = "abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d"

_UPSCAYL = "https://raw.githubusercontent.com/upscayl/upscayl/a00d55fee90e0f9435d5eaa86e76700df8199af8/resources/models/"
_CUSTOM = "https://raw.githubusercontent.com/upscayl/custom-models/4b6d2cfa59c7442af115dfc6e50fd8d7d40b96ef/models/"


class Model:
    def __init__(self, key, name, label, detail, files=None, credit="", download_mb=0):
        self.key, self.name, self.label, self.detail = key, name, label, detail
        self.files: Dict[str, Tuple[str, str]] = files or {}   # file name -> (url, sha256); empty = comes with the program
        self.credit = credit
        self.download_mb = download_mb


MODELS: List[Model] = [
    Model("sharp", "ultrasharp-4x", "Sharp (4x-UltraSharp)",
          "Crisp edges and text, keeps the grain of surfaces. The best all-rounder for game textures.",
          {"ultrasharp-4x.param": (_UPSCAYL + "ultrasharp-4x.param",
                                   "0136ca83686809a8f17f7111f11b951e8db93610e24b7f4137c9ffe4dbc4a806"),
           "ultrasharp-4x.bin": (_UPSCAYL + "ultrasharp-4x.bin",
                                 "fb3e279d40d4cddb44db4e684d59e68d0aa39852c8cc14dc3f23ccc7e6eee9c1")},
          "4x-UltraSharp by Kim2091", 33),
    Model("natural", "remacri-4x", "Natural detail (Remacri)",
          "Softer than Sharp but adds believable fine detail. Good for skin, stone and fabric.",
          {"remacri-4x.param": (_UPSCAYL + "remacri-4x.param",
                                "859ecba5b3592ecf3e76c93bed65e9f627b5236dd696aae5a84ecf8c93ab65ce"),
           "remacri-4x.bin": (_UPSCAYL + "remacri-4x.bin",
                              "a43be595c0d743314c30b50fe7ef188be0c61cc55c46ce81adb79ba4b3c3fb7a")},
          "Remacri by Foolhardy", 33),
    Model("fast", "4xLSDIRCompactC3", "Fast (LSDIR Compact)",
          "About five times faster, still sharp. Good for games with tens of thousands of textures.",
          {"4xLSDIRCompactC3.param": (_CUSTOM + "4xLSDIRCompactC3.param",
                                      "6e3795fb5b6c68b2c39822e78bf83b575c918f96e9db6c36934a79e7d491d5e1"),
           "4xLSDIRCompactC3.bin": (_CUSTOM + "4xLSDIRCompactC3.bin",
                                    "692aa5e70c86522ce2d72b94f372751339a2fee65f515d06da5d496d8cf93667")},
          "4xLSDIRCompactC3 by Phhofm", 1),
    Model("cartoon", "realesr-animevideov3-x4", "Cartoon and cel-shaded",
          "Flat colours and clean outlines. For cel-shaded or anime-style games.", credit="Real-ESRGAN by Xintao Wang"),
    Model("smooth", "realesrgan-x4plus", "Smooth (original Real-ESRGAN)",
          "Very smooth, can look painted. Only for blurry, noisy textures.", credit="Real-ESRGAN by Xintao Wang"),
]
DEFAULT_MODEL = "sharp"


def model(key: str) -> Model:
    return next((m for m in MODELS if m.key == key), MODELS[0])


def dumped_textures_dir(textures_dir: str, serial: str) -> str:
    return os.path.join(textures_dir, serial, TEXTURE_DUMP_SUBDIR)


def replacement_textures_dir(textures_dir: str, serial: str) -> str:
    return os.path.join(textures_dir, serial, TEXTURE_REPLACEMENT_SUBDIR)


def _dumped_files(d: str) -> List[str]:
    """Relative paths of the PNGs PCSX2 dumped (it only dumps PNG)."""
    out = []
    for root, _dirs, files in os.walk(d):
        for f in files:
            if f.lower().endswith(".png"):
                out.append(os.path.relpath(os.path.join(root, f), d))
    return out


def has_dumped_textures(textures_dir: str, serial: str) -> bool:
    d = dumped_textures_dir(textures_dir, serial)
    if not os.path.isdir(d):
        return False
    for _root, _dirs, files in os.walk(d):
        if any(f.lower().endswith(".png") for f in files):
            return True
    return False


def _binary_path(install_dir: str) -> str:
    return os.path.join(install_dir, BIN_DIR_NAME, "realesrgan-ncnn-vulkan.exe")


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, dest: str, sha256: str, progress_cb, label: str) -> None:
    """Download to dest through a temp file, and only keep it if the hash matches."""
    tmp = dest + ".part"
    with net.get(url, timeout=60, stream=True) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length") or 0)
        done, last = 0, 0.0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 16):
                f.write(chunk)
                done += len(chunk)
                if total and time.time() - last > 0.5:
                    last = time.time()
                    progress_cb(f"Downloading {label}… {done * 100 // total}%")
    if _sha256(tmp) != sha256:
        os.remove(tmp)
        raise ValueError(f"{label} didn't match its expected checksum, so it wasn't used")
    os.replace(tmp, dest)


def ensure_realesrgan_binary(install_dir: str, progress_cb: Optional[Callable[[str], None]] = None) -> Optional[str]:
    """Download and unpack the Real-ESRGAN program on first use (cached in
    install_dir). Returns the exe path, or None if it couldn't be obtained."""
    exe_path = _binary_path(install_dir)
    if os.path.isfile(exe_path):
        return exe_path
    if net is None:
        return None
    progress_cb = progress_cb or (lambda _msg: None)
    os.makedirs(install_dir, exist_ok=True)
    zip_path = os.path.join(install_dir, "_realesrgan_dl.zip")
    target = os.path.join(install_dir, BIN_DIR_NAME)
    try:
        _download(REALESRGAN_ZIP, zip_path, REALESRGAN_SHA256, progress_cb, "Real-ESRGAN")
        progress_cb("Unpacking Real-ESRGAN…")
        with zipfile.ZipFile(zip_path) as z:
            names = [n for n in z.namelist() if n.lower().endswith((".exe", ".dll", ".param", ".bin"))]
            # works whether or not the zip keeps everything in a top folder
            exe = next(n for n in names if n.lower().endswith("realesrgan-ncnn-vulkan.exe"))
            root = exe[: -len("realesrgan-ncnn-vulkan.exe")]
            os.makedirs(target, exist_ok=True)
            for n in names:
                if not n.startswith(root) or n.endswith("/"):
                    continue
                rel = n[len(root):]
                if ".." in rel.replace("\\", "/").split("/"):
                    continue
                dest = os.path.join(target, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with z.open(n) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)
        return exe_path if os.path.isfile(exe_path) else None
    except Exception as e:
        progress_cb(f"Couldn't get Real-ESRGAN: {e}")
        return None
    finally:
        try:
            os.remove(zip_path)
        except OSError:
            pass


def ensure_model(exe_path: str, key: str, progress_cb: Optional[Callable[[str], None]] = None) -> Optional[str]:
    """Make sure a model's files sit next to the program. Returns its name."""
    m = model(key)
    progress_cb = progress_cb or (lambda _msg: None)
    models_dir = os.path.join(os.path.dirname(exe_path), "models")
    os.makedirs(models_dir, exist_ok=True)
    try:
        for fname, (url, sha) in m.files.items():
            dest = os.path.join(models_dir, fname)
            if not os.path.isfile(dest):
                _download(url, dest, sha, progress_cb, f"the {m.label} model")
    except Exception as e:
        progress_cb(f"Couldn't get the {m.label} model: {e}")
        return None
    return m.name if os.path.isfile(os.path.join(models_dir, m.name + ".param")) else None


def _alpha_max(img) -> int:
    from PySide6.QtGui import QImage
    if not img.hasAlphaChannel():
        return 255
    img = img.convertToFormat(QImage.Format_ARGB32)
    return max(bytes(img.constBits())[3::4] or b"\xff")


def _finish(src: str, out: str, half: bool) -> None:
    """Fix one upscaled texture: PS2 textures use 0-128 for alpha (128 is
    opaque), and the model can overshoot past the original's top value, which
    makes edges blend too bright in PCSX2. Clamp to what the original had, and
    halve the size when 2x output was chosen."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    img = QImage(out)
    if img.isNull():
        return
    changed = False
    if half:
        img = img.scaled(max(1, img.width() // 2), max(1, img.height() // 2), Qt.IgnoreAspectRatio,
                         Qt.SmoothTransformation)
        changed = True
    if img.hasAlphaChannel():
        cap = _alpha_max(QImage(src))
        if cap < 255:
            img = img.convertToFormat(QImage.Format_ARGB32)
            buf = bytearray(bytes(img.constBits()))
            alpha = bytes(buf[3::4])
            if max(alpha) > cap:
                table = bytes(min(v, cap) for v in range(256))
                buf[3::4] = alpha.translate(table)
                img = QImage(bytes(buf), img.width(), img.height(), img.bytesPerLine(), QImage.Format_ARGB32).copy()
                changed = True
    if changed:
        img.save(out, "PNG")


def _n(count: int, word: str) -> str:
    return f"{count:,} {word}" + ("" if count == 1 else "s")


def plan_upscale(src_dir: str, dst_dir: str, min_size: int = 0) -> Tuple[List[str], int, int]:
    """(textures still to upscale, how many are already done, how many are too small to bother)."""
    from PySide6.QtGui import QImageReader
    todo, done, small = [], 0, 0
    for rel in _dumped_files(src_dir):
        if os.path.isfile(os.path.join(dst_dir, rel)):
            done += 1
            continue
        if min_size:
            size = QImageReader(os.path.join(src_dir, rel)).size()
            if size.isValid() and size.width() <= min_size and size.height() <= min_size:
                small += 1
                continue
        todo.append(rel)
    return todo, done, small


def upscale_textures(exe_path: str, src_dir: str, dst_dir: str, model_key: str = DEFAULT_MODEL,
                     output_scale: int = 4, tta: bool = False, min_size: int = 16,
                     progress_cb: Optional[Callable[[str], None]] = None,
                     model_name: Optional[str] = None) -> Tuple[bool, str]:
    """Upscale every dumped texture that isn't upscaled yet into dst_dir.
    Textures already in dst_dir are kept, so after playing more you only pay
    for the new ones. Returns (success, message)."""
    progress_cb = progress_cb or (lambda _msg: None)
    if not os.path.isfile(exe_path):
        return False, "Real-ESRGAN wasn't found."
    if not os.path.isdir(src_dir):
        return False, "No dumped textures found for this game."
    name = model_name or model(model_key).name
    todo, done_before, small = plan_upscale(src_dir, dst_dir, min_size)
    if not todo:
        return True, f"All {_n(done_before, 'dumped texture')} {'was' if done_before == 1 else 'were'} already upscaled."
    os.makedirs(dst_dir, exist_ok=True)
    stage = tempfile.mkdtemp(prefix="pctx-upscale-")
    try:
        # The program upscales one flat folder. Stage the new textures there
        # under unique names, then put each result back under its own path.
        names = {}
        src_in, src_out = os.path.join(stage, "in"), os.path.join(stage, "out")
        os.makedirs(src_in)
        os.makedirs(src_out)
        for i, rel in enumerate(todo):
            flat = f"{i:07d}.png"
            names[flat] = rel
            a = os.path.join(src_dir, rel)
            try:
                os.link(a, os.path.join(src_in, flat))
            except OSError:
                shutil.copyfile(a, os.path.join(src_in, flat))
        cmd = [exe_path, "-i", src_in, "-o", src_out, "-n", name, "-s", "4", "-f", "png"]
        if tta:
            cmd.append("-x")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(cmd, cwd=os.path.dirname(exe_path), stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, creationflags=flags)
        # stderr carries per-tile percentages; drain it so the pipe never fills
        import collections
        import threading
        err_tail = collections.deque(maxlen=20)
        threading.Thread(target=lambda: err_tail.extend(proc.stderr), daemon=True).start()
        while proc.poll() is None:
            time.sleep(1)
            progress_cb(f"Upscaling textures… {len(os.listdir(src_out)):,} of {len(todo):,}")
        made = 0
        for flat in os.listdir(src_out):
            rel = names.get(flat)
            if not rel:
                continue
            dest = os.path.join(dst_dir, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.move(os.path.join(src_out, flat), dest)
            try:
                _finish(os.path.join(src_dir, rel), dest, half=output_scale == 2)
            except Exception:
                pass
            made += 1
            if made % 200 == 0:
                progress_cb(f"Finishing textures… {made:,} of {len(todo):,}")
        if made == 0:
            tail = b"".join(err_tail).decode(errors="replace").strip()[-300:]
            return False, f"Upscaling failed: {tail or 'Real-ESRGAN produced nothing'}"
        msg = f"Upscaled {_n(made, 'texture')}"
        extra = []
        if done_before:
            extra.append(f"{done_before:,} {'was' if done_before == 1 else 'were'} already done")
        if small:
            extra.append(f"{_n(small, 'tiny one')} left as {'it was' if small == 1 else 'they were'}")
        if made < len(todo):
            extra.append(f"{len(todo) - made:,} failed")
        return True, msg + (f" ({'; '.join(extra)})." if extra else ".")
    except Exception as e:
        return False, f"Upscaling error: {e}"
    finally:
        shutil.rmtree(stage, ignore_errors=True)


# ---------------------------------------------------------------- installed packs
_IGNORED_SUBDIRS = {TEXTURE_REPLACEMENT_SUBDIR.lower(), TEXTURE_DUMP_SUBDIR.lower()}


def is_link(path: str) -> bool:
    """A junction or symlink (a pack shared from another version of the game)."""
    try:
        return os.path.islink(path) or bool(getattr(os.path, "isjunction", lambda _p: False)(path)) or \
            (os.path.isdir(path) and os.path.realpath(path).lower() != os.path.abspath(path).lower())
    except OSError:
        return False


def pack_info(textures_dir: str, serial: str) -> dict:
    """What's installed for this serial: file count, size, where it really
    lives (when it's linked from another version), and any alternate-style
    folders a pack ships next to `replacements` (PCSX2 ignores those)."""
    root = os.path.join(textures_dir, serial)
    rep = replacement_textures_dir(textures_dir, serial)
    files = size = 0
    if os.path.isdir(rep):
        for r, _d, fs in os.walk(rep):
            for f in fs:
                files += 1
                try:
                    size += os.path.getsize(os.path.join(r, f))
                except OSError:
                    pass
    variants = sorted(d for d in (os.listdir(root) if os.path.isdir(root) else [])
                      if d.lower() not in _IGNORED_SUBDIRS and os.path.isdir(os.path.join(root, d)))
    linked = ""
    if is_link(rep):
        linked = os.path.basename(os.path.dirname(os.path.realpath(rep)))
    return {"files": files, "bytes": size, "variants": variants, "linked_from": linked}


def _empty_tree(path: str) -> bool:
    return all(not fs for _r, _d, fs in os.walk(path))


def link_pack(textures_dir: str, from_serial: str, to_serial: str) -> str:
    """Let `to_serial` use the pack installed for `from_serial` through a
    directory junction: no copy, no extra space, no admin rights. Returns the
    link's path. Refuses to touch a `replacements` folder that has files."""
    src = replacement_textures_dir(textures_dir, from_serial)
    dst = replacement_textures_dir(textures_dir, to_serial)
    if not os.path.isdir(src):
        raise FileNotFoundError(src)
    if os.path.lexists(dst):
        if is_link(dst):
            remove_pack_dir(dst)
        elif _empty_tree(dst):
            shutil.rmtree(dst)
        else:
            raise FileExistsError(f"{dst} already has textures in it")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        import _winapi
        _winapi.CreateJunction(os.path.realpath(src), dst)
    except (ImportError, AttributeError, OSError):
        os.symlink(os.path.realpath(src), dst, target_is_directory=True)
    return dst


def remove_pack_dir(path: str) -> None:
    """Remove an installed pack's `replacements` folder. If it's a link to
    another version's pack, only the link goes -- never the pack itself."""
    if not os.path.lexists(path):
        return
    if is_link(path):
        try:
            os.unlink(path)
        except OSError:
            os.rmdir(path)
        return
    shutil.rmtree(path, ignore_errors=True)
