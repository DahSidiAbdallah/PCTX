"""AI upscaling helpers that don't need the Real-ESRGAN program."""
import os

from PySide6.QtGui import QColor, QImage

import texture_upscale as tu


def _img(path, w, h, alpha):
    im = QImage(w, h, QImage.Format_ARGB32)
    im.fill(QColor(200, 100, 50, alpha))
    im.save(path)


def test_finish_clamps_alpha_to_the_original_and_halves_for_2x(tmp_path):
    src, out = str(tmp_path / "src.png"), str(tmp_path / "out.png")
    _img(src, 8, 8, 128)            # PS2-style: 128 is opaque
    _img(out, 32, 32, 140)          # the model overshot
    tu._finish(src, out, half=True)
    im = QImage(out)
    assert (im.width(), im.height()) == (16, 16)
    assert tu._alpha_max(im) == 128


def test_plan_skips_done_and_tiny_textures(tmp_path):
    src, dst = tmp_path / "dumps", tmp_path / "replacements"
    os.makedirs(src / "sub")
    os.makedirs(dst)
    _img(str(src / "a.png"), 64, 64, 128)
    _img(str(src / "sub" / "b.png"), 64, 64, 128)
    _img(str(src / "tiny.png"), 8, 8, 128)
    _img(str(dst / "a.png"), 256, 256, 128)
    todo, done, small = tu.plan_upscale(str(src), str(dst), min_size=16)
    assert todo == [os.path.join("sub", "b.png")] and done == 1 and small == 1
    assert set(tu.plan_upscale(str(src), str(dst), min_size=0)[0]) == {os.path.join("sub", "b.png"), "tiny.png"}


def test_models_have_pinned_downloads():
    assert tu.model(tu.DEFAULT_MODEL).name == "ultrasharp-4x"
    assert tu.model("nope") is tu.MODELS[0]
    for m in tu.MODELS:
        for url, sha in m.files.values():
            assert url.startswith("https://raw.githubusercontent.com/upscayl/") and len(sha) == 64
    assert "/releases/download/v0.2.5.0/" in tu.REALESRGAN_ZIP
