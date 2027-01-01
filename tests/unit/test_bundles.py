# Requirements traced here: FR-PROF-008
"""Bundles in `tools.publish` (decision 0032 item 8): what each build holds, without building."""

import hashlib
import json
import shutil
import urllib.error
import zipfile
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from fontTools.ttLib import TTFont
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
from tools import publish

from cassim import bundle as repo_bundle
from cassim.app.about import BETA_MARK
from cassim.app.code_text import CODE_FONT_FILE, CODE_FONT_SOURCE
from cassim.app.home import APP_GLYPHS, HOME_FONT


def test_pyodide_download_retries_transient_server_failure() -> None:
    """FR-PWA-002: a temporary CDN failure must not break an offline build."""
    error = urllib.error.HTTPError("https://example.test", 503, "timeout", Message(), None)
    with (
        patch.object(
            publish.urllib.request, "urlopen", side_effect=[error, BytesIO(b"wheel")]
        ) as fetch,
        patch.object(publish.time, "sleep") as sleep,
    ):
        assert publish.download_pyodide("https://example.test") == b"wheel"
    assert fetch.call_count == 2
    sleep.assert_called_once_with(1)


@pytest.mark.parametrize(("code", "attempts"), [(404, 1), (503, 3)])
def test_pyodide_download_reports_persistent_failure(code: int, attempts: int) -> None:
    error = urllib.error.HTTPError("https://example.test", code, "failure", Message(), None)
    with (
        patch.object(publish.urllib.request, "urlopen", side_effect=error) as fetch,
        patch.object(publish.time, "sleep"),
        pytest.raises(urllib.error.HTTPError, match=str(code)),
    ):
        publish.download_pyodide("https://example.test")
    assert fetch.call_count == attempts


def test_all_and_one_bundle_per_built_device() -> None:
    found = publish.bundles()
    assert found["all"].product == "CASSim"
    assert publish.product_for_site(found["all"], "CASSim-calc") == "CASSimᵝ"
    assert publish.product_for_site(found["all"], "CASSim-app") == "CASSim"
    assert found["tin"].devices == ("nspire",)
    assert found["tin"].product == "CASSim Noether"
    assert publish.product_for_site(found["tin"], "CASSim Noether") == "CASSim Noether"


def test_browser_shortcut_guards_cover_each_bundled_device() -> None:
    bundle = publish.bundles()["all"]
    app_shortcuts = publish.computer_shortcuts(bundle)
    assert "ctrl+s" in app_shortcuts
    assert "ctrl+r" in app_shortcuts
    assert "ctrl+=" in app_shortcuts
    assert set(app_shortcuts) >= publish.ALWAYS_BLOCK_BROWSER_SHORTCUTS
    assert "ctrl+p" not in app_shortcuts
    assert "F5" not in app_shortcuts
    # Pseudocode's own shortcuts (code review, 2026-12-19: Alt+T opened Firefox's Tools menu)
    assert {"alt+t", "alt+s", "alt+p", "alt+c", "ctrl+Enter"} <= set(app_shortcuts)


def test_beta_bundle_marks_its_icons_without_changing_stable_artwork(tmp_path: Path) -> None:
    stable_dir = tmp_path / "stable"
    beta_dir = tmp_path / "beta"
    stable_dir.mkdir()
    beta_dir.mkdir()
    all_bundle = publish.bundles()["all"]
    stable = publish.Bundle("all", "CASSim", all_bundle.devices, "CASSim-app")
    beta = publish.Bundle("all", "CASSimᵝ", all_bundle.devices, "CASSim-calc")
    publish.write_icons(stable_dir, stable)
    publish.write_icons(beta_dir, beta)

    for filename, size in (
        ("favicon.png", 64),
        ("icons/icon-192.png", 192),
        ("icons/icon-512.png", 512),
    ):
        expected = BytesIO()
        publish.draw_icon(size).save(expected, format="PNG")
        stable_image = (stable_dir / filename).read_bytes()
        beta_image = (beta_dir / filename).read_bytes()
        assert stable_image == expected.getvalue()
        assert stable_image != beta_image

    assert (stable_dir / "icons/icon-maskable-512.png").read_bytes() != (
        beta_dir / "icons/icon-maskable-512.png"
    ).read_bytes()


def test_icon_font_draws_beta_not_a_missing_glyph() -> None:
    font = ImageFont.truetype(publish.ICON_FONT, 96)
    beta = Image.new("L", (160, 160))
    missing = Image.new("L", (160, 160))
    ImageDraw.Draw(beta).text((10, 10), "β", fill=255, font=font)
    ImageDraw.Draw(missing).text((10, 10), "\u2603", fill=255, font=font)  # not in the subset
    assert beta.getbbox() is not None
    assert ImageChops.difference(beta, missing).getbbox() is not None

    stable = publish.draw_icon(192)
    marked = publish.draw_icon(192, beta=True)
    assert ImageChops.difference(stable.convert("RGB"), marked.convert("RGB")).getbbox()


@pytest.mark.parametrize("bundle_name", ["tin", "cp", "pseudo", "sci"])
def test_single_app_icons_carry_their_home_symbol(tmp_path: Path, bundle_name: str) -> None:
    """A single-app site's icon has its Home symbol where the testing icon has β, so each
    installed app is told apart from the all-in-one app and from the others."""
    bundle = publish.bundles()[bundle_name]
    publish.write_icons(tmp_path, bundle)
    icon = Image.open(tmp_path / "icons/icon-192.png").convert("RGB")
    plain = publish.draw_icon(192).convert("RGB")
    beta = publish.draw_icon(192, beta=True).convert("RGB")
    assert ImageChops.difference(icon, plain).getbbox()
    assert ImageChops.difference(icon, beta).getbbox()
    others = {
        name: publish.draw_icon(192, mark=name).convert("RGB")
        for name in publish.ICON_MARKS
        if name != bundle.devices[0]
    }
    assert all(ImageChops.difference(icon, other).getbbox() for other in others.values())


FLET_ICON_FILES = (  # the names Flet's web client ships its own artwork under
    "favicon.png",
    "icons/icon-192.png",
    "icons/icon-512.png",
    "icons/icon-maskable-192.png",
    "icons/icon-maskable-512.png",
    "icons/apple-touch-icon-192.png",
    "icons/loading-animation.png",
)


def close_to(image: Image.Image, expected: Image.Image) -> bool:
    """The same artwork, allowing for small differences between font-rendering versions."""
    diff = ImageChops.difference(image.convert("RGB"), expected.convert("RGB")).convert("L")
    return ImageStat.Stat(diff).mean[0] < 2


def drawn(filename: str, size: int, mark: str = "") -> Image.Image:
    """The icon as `write_icons` makes `filename`: the iOS icon is the artwork on the theme
    colour, as iOS paints transparent corners black. Compared with its transparent corners, it
    starts 0.75 from the limit, and a Linux font rendering took it over (batch PR #187)."""
    icon = publish.draw_icon(size, mark=mark)
    if "apple-touch" not in filename:
        return icon
    touch = Image.new("RGBA", (size, size), publish.THEME)
    touch.paste(icon, (0, 0), icon)
    return touch


@pytest.mark.parametrize("bundle_name", ["all", "tin"])
def test_every_icon_flet_ships_is_replaced_by_the_bundles_own(
    tmp_path: Path, bundle_name: str
) -> None:
    """FR-PWA-001: the tab icon, the installed icons, the iOS icon and the loading image are all
    the bundle's artwork, so no Flet icon is left in a site."""
    bundle = publish.bundles()[bundle_name]
    publish.write_icons(tmp_path, bundle)
    mark = "" if bundle_name == "all" else bundle.devices[0]
    for filename in FLET_ICON_FILES:
        image = Image.open(tmp_path / filename)
        assert image.width == image.height
        if "maskable" not in filename:  # the maskable ones hold the artwork at a smaller scale
            assert close_to(image, drawn(filename, image.width, mark)), filename
    touch = Image.open(tmp_path / "icons/apple-touch-icon-192.png").convert("RGBA")
    # Opaque: iOS paints transparent corners black.
    assert touch.getchannel("A").getextrema() == (255, 255)


def test_a_local_run_has_the_plain_cassim_icons() -> None:
    """FR-PWA-001: `cassim` and `cassim --web` run from the source tree, where nothing draws
    icons, so the plain artwork is committed in the app's assets (`--dev-icons` redraws it)."""
    for filename in FLET_ICON_FILES:
        image = Image.open(publish.APP_ASSETS / filename)
        if "maskable" not in filename:
            assert close_to(image, drawn(filename, image.width)), filename
    window = Image.open(publish.APP_ASSETS / publish.WINDOW_ICON)
    assert window.format == "ICO"
    assert {size[0] for size in window.info["sizes"]} == set(publish.WINDOW_ICON_SIZES)
    assert close_to(window, publish.draw_icon(window.width))


def test_dev_icons_command_writes_the_window_icon(tmp_path: Path) -> None:
    publish.write_dev_icons(tmp_path)
    assert (tmp_path / "favicon.png").is_file()
    assert Image.open(tmp_path / publish.WINDOW_ICON).format == "ICO"


def test_the_engine_packages_come_from_the_devices() -> None:
    assert publish.bundles()["tin"].engine_packages == ["sympy", "mpmath"]


def test_only_a_bundle_with_the_nspire_ships_openpyxl() -> None:
    """The spreadsheet's XLSX Import and Export is the Nspire's; the other single-app builds
    leave openpyxl out of their app archive."""
    found = {name: b.app_packages for name, b in publish.bundles().items()}
    assert found["tin"] == found["all"] == ["openpyxl", "et_xmlfile"]
    assert found["pseudo"] == found["sci"] == found["cp"] == []


def test_files_a_canvaskit_build_never_loads_are_removed(tmp_path: Path) -> None:
    """Flutter's other renderers, symbol files and Pyodide's launchers are not published (nor
    precached), and the skwasm build leaves the loader's list; a changed list stops the build."""
    keep = [
        "main.dart.js",
        "canvaskit/canvaskit.wasm",
        "canvaskit/chromium/canvaskit.wasm",
        "pyodide/pyodide.asm.wasm",
        "pyodide/python_stdlib.zip",
    ]
    drop = [
        "main.dart.wasm",
        "main.dart.mjs",
        "canvaskit/skwasm.wasm",
        "canvaskit/wimp.js",
        "canvaskit/skwasm_heavy.wasm",
        "canvaskit/webparagraph/canvaskit.wasm",
        "canvaskit/webparagraph/chromium/canvaskit.wasm",  # the whole folder goes
        "canvaskit/canvaskit.js.symbols",
        "canvaskit/chromium/canvaskit.js.symbols",
        "pyodide/python.exe",
        "pyodide/python",
        "pyodide/pyodide.d.ts",
        "rive_native/wasm/rive_native.wasm",
        "assets/packages/flet_fluent_ui/fonts/FluentSystemIcons-Resizable.ttf",
    ]
    for name in keep + drop:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"x" * 1000)
    boot = tmp_path / "flutter_bootstrap.js"
    canvaskit = '{"compileTarget":"dart2js","renderer":"canvaskit","mainJsPath":"main.dart.js"}'
    boot.write_text(f'{{"builds":[{publish.SKWASM_BUILD}{canvaskit}]}}', encoding="utf-8")
    assert publish.remove_unused_files(tmp_path) == pytest.approx(len(drop) * 1000 / 1e6)
    assert all((tmp_path / name).exists() for name in keep)
    assert not any((tmp_path / name).exists() for name in drop)
    assert boot.read_text(encoding="utf-8") == f'{{"builds":[{canvaskit}]}}'
    with pytest.raises(SystemExit, match="build list changed"):
        publish.remove_unused_files(tmp_path)


def test_the_pages_scripts_are_written_as_they_are(tmp_path: Path) -> None:
    """NFR-PORT-002: one lost backslash stopped every script beside it (2027-01-01)."""
    index = tmp_path / "index.html"
    index.write_text("<html><head></head><body></body></html>", encoding="utf-8")
    bootstrap = tmp_path / "flutter_bootstrap.js"
    bootstrap.write_text("load({serviceWorkerSettings: {a: 1}, b: 2})", encoding="utf-8")
    publish.patch_index(tmp_path, publish.bundles()["all"], cdn=False)
    page = index.read_text(encoding="utf-8")
    for script in (publish.ORIENTATION_SCRIPT, publish.KEYS_SCRIPT, publish.CODE_SCRIPT):
        assert script in page
    assert publish.COVER_SCRIPT in page


def test_fallback_fonts_are_served_at_the_version_flutter_asks_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FR-PWA-002: Flutter 3.50 asked for later versions of the same files, and the keypad's
    raised x was drawn as a box."""
    font = tmp_path / "fonts" / "notosans" / "v37" / "a-b_c.118.woff2"
    font.parent.mkdir(parents=True)
    font.write_bytes(b"font")
    monkeypatch.setattr(publish, "FALLBACK_FONTS", tmp_path / "fonts")
    engine = tmp_path / "main.dart.js"
    engine.write_text('x=["notosans/v42/a-b_c.118.woff2","notosans/v42/other.woff2"]', "utf-8")
    publish.vendor_fallback_fonts(tmp_path)
    served = tmp_path / "assets" / "fonts" / "notosans"
    assert [f.relative_to(served).as_posix() for f in served.rglob("*.woff2")] == [
        "v42/a-b_c.118.woff2"
    ]
    engine.write_text('x=["notosans/v43/renamed.woff2"]', "utf-8")
    with pytest.raises(SystemExit, match="no longer asks"):
        publish.vendor_fallback_fonts(tmp_path)


def test_a_bundle_copies_only_its_devices_and_writes_its_own_list(tmp_path: Path) -> None:
    """FR-PROF-008: a bundle holds nothing another device needs."""
    devices = publish.ROOT / "src" / "cassim" / "devices"
    fake = devices / "zzspike"
    fake.mkdir()
    try:
        (fake / "__init__.py").write_text("", encoding="utf-8")
        publish.copy_package(tmp_path, publish.bundles()["tin"], ui=False, source="CASSim Noether")
    finally:
        (fake / "__init__.py").unlink()
        fake.rmdir()
    copied = tmp_path / "cassim"
    assert (copied / "devices" / "nspire" / "keymap.py").exists()
    assert not (copied / "devices" / "zzspike").exists()
    assert not (copied / "devices" / "nspire" / "ui").exists()
    assert not (copied / "app").exists()
    text = (copied / "bundle.py").read_text(encoding="utf-8")
    assert "NAME = 'tin'" in text
    assert "DEVICES = ('nspire',)" in text
    assert "SOURCE = 'CASSim Noether'" in text


def test_the_ui_build_keeps_the_views(tmp_path: Path) -> None:
    publish.copy_package(tmp_path, publish.bundles()["all"], ui=True)
    assert (tmp_path / "cassim" / "devices" / "nspire" / "ui" / "app.py").exists()
    assert (tmp_path / "cassim" / "app" / "main.py").exists()
    # The built-in lessons are data beside their code (decision 0050, FR-TUT-012)
    for device in ("nspire", "classpad"):
        assert (tmp_path / "cassim" / "devices" / device / "lessons.json").exists()


def test_homes_letters_are_in_a_font_loaded_before_the_first_frame(tmp_path: Path) -> None:
    """Roadmap 0.4.2: Home's double-struck N, C and P showed as boxes until a fallback font
    arrived. The build cuts Noto Sans Math to those letters and lists it in Flutter's font
    manifest, which Flutter loads before it draws; a rebuild replaces the entry, not adds one."""
    assets = tmp_path / "assets"
    assets.mkdir()
    roboto = {"family": "Roboto", "fonts": [{"asset": "fonts/roboto.woff2"}]}
    (assets / "FontManifest.json").write_text(json.dumps([roboto]), encoding="utf-8")
    publish.add_home_font(tmp_path)
    publish.add_home_font(tmp_path)
    families = json.loads((assets / "FontManifest.json").read_text(encoding="utf-8"))
    assert families == [
        roboto,
        {"family": HOME_FONT, "fonts": [{"asset": "fonts/cassim-home.ttf"}]},
    ]
    font = assets / "fonts" / "cassim-home.ttf"
    cmap = TTFont(font).getBestCmap() or {}
    assert all(ord(letter) in cmap for letter in APP_GLYPHS.values())
    assert font.stat().st_size < 20_000  # the letters, not the 600 kB font


def test_the_beta_mark_is_copied_into_the_text_font(tmp_path: Path) -> None:
    """Simon, 2026-12-19: the beta mark after CASSim showed as a box until a fallback font
    came. The build copies its glyph into Roboto, which Flutter loads before the first frame,
    scaled to Roboto's units; a second run leaves it as it is. So it does the symbols Flutter
    3.47 would take from a colour emoji font (FR-PWA-002)."""
    fonts = tmp_path / "assets" / "fonts"
    fonts.mkdir(parents=True)
    roboto = fonts / "roboto.woff2"
    flet_web = pytest.importorskip("flet_web", reason="Roboto comes with flet-web (web group)")
    shutil.copyfile(
        Path(flet_web.__file__).parent / "web" / "assets" / "fonts" / roboto.name, roboto
    )
    codes = [ord(char) for char in BETA_MARK + publish.TEXT_SYMBOLS]
    old = TTFont(roboto)
    assert not set(codes) & set(old.getBestCmap() or {})
    publish.add_text_glyphs(tmp_path)
    font = TTFont(roboto)
    cmap = font.getBestCmap() or {}
    zero, _ = font["hmtx"][cmap[ord("0")]]
    assert zero == old["hmtx"][(old.getBestCmap() or {})[ord("0")]][0]  # the rest is untouched
    for code in codes:
        width, _ = font["hmtx"][cmap[code]]
        assert 0.5 * zero < width < 2.6 * zero, chr(code)  # in Roboto's units, not Noto's
    before = roboto.read_bytes()
    publish.add_text_glyphs(tmp_path)
    assert roboto.read_bytes() == before


def test_the_maths_fonts_load_before_the_first_frame(tmp_path: Path) -> None:
    """FR-PWA-002: Flet 1.1 loads KaTeX's fonts for its own Markdown only, and our maths is drawn
    on a canvas. They join the fonts loaded at the start, once; without them the build stops."""
    assets = tmp_path / "assets"
    assets.mkdir()
    katex = {"family": "packages/flutter_math_fork/KaTeX_Main", "fonts": [{"asset": "main.ttf"}]}
    first, later = assets / "FontManifest.json", assets / "DeferredFontManifest.json"
    first.write_text('[{"family": "Roboto", "fonts": []}]', encoding="utf-8")
    later.write_text(json.dumps([katex, {"family": "Lucide", "fonts": []}]), encoding="utf-8")
    for _ in range(2):
        publish.load_maths_fonts_first(tmp_path)
        families = json.loads(first.read_text(encoding="utf-8"))
        assert [f["family"] for f in families] == ["Roboto", katex["family"]]
    first.write_text("[]", encoding="utf-8")
    later.write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit, match="KaTeX"):
        publish.load_maths_fonts_first(tmp_path)


def test_the_standard_library_is_compressed_whole(tmp_path: Path) -> None:
    """FR-PWA-002: the site keeps every file of Flet's stored library, in a smaller zip."""
    path = tmp_path / "pyodide" / "python_stdlib.zip"
    path.parent.mkdir()
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("ast.pyc", b"code " * 1000)
        archive.writestr("asyncio/__init__.pyc", b"more " * 1000)
    before = path.stat().st_size
    publish.compress_stdlib(tmp_path)
    assert path.stat().st_size < before / 4
    with zipfile.ZipFile(path) as archive:
        assert archive.namelist() == ["ast.pyc", "asyncio/__init__.pyc"]
        assert archive.read("ast.pyc") == b"code " * 1000


def test_a_build_without_canvaskit_is_refused(tmp_path: Path) -> None:
    """FR-PWA-002: the files of Flutter's other renderers are removed from every site."""
    index = tmp_path / "index.html"
    index.write_text('flet.webRenderer="canvaskit"', encoding="utf-8")
    publish.check_renderer(tmp_path)
    index.write_text('flet.webRenderer="auto"', encoding="utf-8")
    with pytest.raises(SystemExit, match="CanvasKit"):
        publish.check_renderer(tmp_path)


def test_offline_manifest_hashes_the_published_files(tmp_path: Path) -> None:
    """FR-PWA-002/004: each installation is verified against its own build."""
    (tmp_path / "index.html").write_text("app", encoding="utf-8")
    (tmp_path / "flutter_service_worker.js").write_text("old", encoding="utf-8")
    publish.add_offline_cache(tmp_path, "test")
    files = json.loads((tmp_path / "precache.json").read_text(encoding="utf-8"))
    worker = (tmp_path / "flutter_service_worker.js").read_text(encoding="utf-8")
    assert "flutter_service_worker.js" not in files
    assert hashlib.sha256(b"app").hexdigest() in worker
    first = json.loads((tmp_path / "version.json").read_text(encoding="utf-8"))
    (tmp_path / "index.html").write_text("new app", encoding="utf-8")
    publish.add_offline_cache(tmp_path, "test")
    second = json.loads((tmp_path / "version.json").read_text(encoding="utf-8"))
    assert first != second


def test_missing_bootstrap_assets_reject_offline_build(tmp_path: Path) -> None:
    """FR-PWA-002: a partial build must not be presented as an offline installation."""
    with pytest.raises(SystemExit, match="missing required assets"):
        publish.check_offline_assets(tmp_path)


def test_a_download_with_the_wrong_hash_is_refused() -> None:
    """NFR-MAINT-005: a wheel that does not match its recorded SHA-256 never reaches a site."""
    good = hashlib.sha256(b"wheel").hexdigest()
    assert publish.verified(b"wheel", good, "a.whl") == b"wheel"
    with pytest.raises(RuntimeError, match="SHA-256 is"):
        publish.verified(b"tampered", good, "a.whl")


def test_pyodide_wheel_is_checked_against_the_pyodide_lock(tmp_path: Path) -> None:
    """NFR-MAINT-005: a Pyodide package is checked on download and again when the cache is used."""
    lock = {
        "packages": {"six": {"file_name": "six.whl", "sha256": hashlib.sha256(b"six").hexdigest()}}
    }
    with (
        patch.object(publish, "WHEELS", tmp_path),
        patch.object(publish, "lock_file", return_value=lock),
        patch.object(publish, "pyodide_version", return_value="1.0"),
        patch.object(publish, "download_pyodide", return_value=b"other"),
        pytest.raises(RuntimeError, match="SHA-256 is"),
    ):
        publish.pyodide_wheel(tmp_path, "six")
    assert not (tmp_path / "six.whl").exists()
    with (
        patch.object(publish, "WHEELS", tmp_path),
        patch.object(publish, "lock_file", return_value=lock),
        patch.object(publish, "pyodide_version", return_value="1.0"),
        patch.object(publish, "download_pyodide", return_value=b"six"),
    ):
        assert publish.pyodide_wheel(tmp_path, "six").read_bytes() == b"six"
        (tmp_path / "six.whl").write_bytes(b"changed on disk")
        with pytest.raises(RuntimeError, match="SHA-256 is"):
            publish.pyodide_wheel(tmp_path, "six")


def test_pypi_wheels_have_hashes_in_uv_lock() -> None:
    """NFR-MAINT-005: every wheel the build takes from PyPI can be checked against uv.lock."""
    lock = publish.tomllib.loads((publish.ROOT / "uv.lock").read_text(encoding="utf-8"))
    names = {
        wheel["url"].rsplit("/", 1)[-1]
        for package in lock["package"]
        for wheel in package.get("wheels", [])
    }
    for prefix in (
        f"flet-{publish.flet_version()}-",
        f"repath-{publish.REPATH_VERSION}-",
        f"openpyxl-{publish.package_version('openpyxl')}-",
        f"et_xmlfile-{publish.package_version('et_xmlfile')}-",
    ):
        found = [name for name in names if name.startswith(prefix)]
        assert found, prefix
        assert len(publish.locked_wheel_sha256(found[0])) == 64
    with pytest.raises(RuntimeError, match="not in uv"):
        publish.locked_wheel_sha256("nothing-0.0-py3-none-any.whl")


def test_only_the_testing_site_holds_the_devices_being_built() -> None:
    """FR-PROF-013: a device being built (`cassim.bundle.PREVIEW`; none since the ClassPad
    joined the bundle in 0.3.0, so one is patched in) is on the testing site's Home, and no
    stable site ships it until it is released."""
    built: list[publish.Bundle] = []

    class Staged(Exception):
        pass

    def stage(_version: str, chosen: publish.Bundle) -> None:
        built.append(chosen)
        raise Staged

    for source in ("CASSim-calc", "CASSim-app"):
        with (
            patch.object(repo_bundle, "PREVIEW", ("prime",)),
            patch.object(publish, "stage", stage),
            pytest.raises(Staged),
        ):
            publish.build(Path("unused"), "", source=source)
    testing, stable = built
    assert "prime" in testing.devices
    assert "prime" not in stable.devices
    assert "classpad" in stable.devices
    assert testing.devices[: len(stable.devices)] == stable.devices
    assert publish.with_preview(publish.bundles()["tin"]).devices == ("nspire",)


def test_each_single_app_site_has_its_own_description() -> None:
    """Decision 0048: a single-app site's manifest and page describe that app by its own name;
    the all-in-one sites keep the shared description."""
    sites = publish.bundles()
    assert publish.description(sites["all"]) == publish.DESCRIPTION
    for name, bundle in sites.items():
        if name == "all":
            continue
        (device,) = bundle.devices
        assert publish.description(bundle) == publish.DESCRIPTIONS[device]
    assert "Noether" in publish.DESCRIPTIONS["nspire"]
    assert "Cauchy" in publish.DESCRIPTIONS["classpad"]


def test_the_code_font_has_the_codes_symbols(tmp_path: Path) -> None:
    """Simon, 2026-12-20: the code's text field ignores a fallback font list and the code in
    colour under it does not, so the caret and selection drifted on a line with an arrow. The
    build gives the code one font with the symbols in it, each at Roboto Mono's scale."""
    publish.add_code_font(tmp_path)
    font = TTFont(tmp_path / CODE_FONT_FILE)
    have = font.getBestCmap() or {}
    for symbol in "←→≠≤≥⩽⩾∧∨√πθᴇⅇⅈ⁰⁻ˣ⌊⌋□▸●✔✘":
        assert ord(symbol) in have, symbol
    zero, _ = font["hmtx"][have[ord("0")]]
    arrow, _ = font["hmtx"][have[ord("←")]]
    assert 0.5 * zero < arrow < 2 * zero  # in Roboto Mono's units, not Noto's
    source = TTFont(publish.APP_ASSETS / CODE_FONT_SOURCE)
    assert font["hhea"].ascent == source["hhea"].ascent  # every row the same height
