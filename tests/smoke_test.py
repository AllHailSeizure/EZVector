"""Verify that the packaged extension starts in Pixelorama."""

import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

PROBE_SCRIPT = """
extends Node

func _ready() -> void:
    var plugin_name: String = __PLUGIN_NAME__
    var plugin_path := "res://src/Extensions/%s/" % plugin_name
    for frame in 120:
        await get_tree().process_frame
        var api = get_node_or_null("/root/ExtensionsApi")
        var tools = get_node_or_null("/root/Tools")
        if api == null or tools == null:
            continue
        var nodes: Array = api.get_main_nodes(plugin_name)
        if nodes.is_empty() or nodes[0].get_script() == null:
            continue
        if __REQUIRE_EXPORT__:
            if await _test_layered_export(api):
                print("SMOKE TEST PASSED: ", plugin_name, " exported layered SVG")
                get_tree().quit(0)
            else:
                get_tree().quit(1)
            return
        if __LOAD_ONLY__:
            print("SMOKE TEST PASSED: ", plugin_name, " extension loaded")
            get_tree().quit(0)
            return
        for tool in tools.tools.values():
            if tool.scene_path.begins_with(plugin_path):
                print("SMOKE TEST PASSED: ", plugin_name, " registered ", tool.name)
                get_tree().quit(0)
                return
    push_error("Smoke test did not find the extension and its registered tool")
    get_tree().quit(1)

func _test_layered_export(api: Node) -> bool:
    var global = api.general.get_global()
    var exporter = api.export.autoload()
    var format_id: int = exporter.custom_file_formats.get("LAYERED_SVG", -1)
    if format_id not in global.export_dialog.image_exports:
        push_error("Layered SVG is missing from the export dialog")
        return false

    var project = api.project.current_project
    project.size = Vector2i(8, 7)
    var base := Image.create_empty(6, 5, false, Image.FORMAT_RGBA8)
    # A red ring with an isolated red pixel touching its exterior at a corner.
    base.fill_rect(Rect2i(0, 0, 4, 4), Color.RED)
    base.fill_rect(Rect2i(1, 1, 2, 2), Color.TRANSPARENT)
    base.set_pixel(4, 4, Color.RED)
    base.set_pixel(5, 0, Color.BLUE)
    var base_layer = project.layers[0]
    base_layer.name = "Ink & <Paint>"
    project.frames[0].cels[0].get_image().copy_from_custom(base)
    project.frames[0].cels[0].offset = Vector2i(1, 1)

    var overlay := Image.create_empty(6, 5, false, Image.FORMAT_RGBA8)
    overlay.set_pixel(0, 0, Color.LIME)
    overlay.set_pixel(5, 4, Color(0, 1, 0, 0.5))
    var top_layer := PixelLayer.new(project, "Highlights")
    top_layer.opacity = 0.5
    var top_cel := top_layer.new_cel_from_image(overlay)
    top_cel.offset = Vector2i(1, 1)
    project.add_layers([top_layer], PackedInt32Array([1]), [[top_cel]])

    var hidden := PixelLayer.new(project, "Hidden")
    hidden.visible = false
    project.add_layers([hidden], PackedInt32Array([2]), [[hidden.new_empty_cel()]])

    var profile = project.export_profile
    profile.file_format = format_id
    profile.directory_path = "user://"
    profile.file_name = "layered"
    exporter.cache_blended_frames(project)
    exporter.process_data(project)
    if not await exporter.export_processed_images(true, global.export_dialog, project):
        return false

    var svg := FileAccess.get_file_as_string("user://layered.svg")
    if (
        svg.count("<g ") != 2 or svg.count("<path ") != 5
        or svg.contains("<rect") or svg.contains("<image")
        or svg.find("Ink &amp; &lt;Paint&gt;") < 0
        or svg.find("Ink &amp; &lt;Paint&gt;") >= svg.find("Highlights")
    ):
        push_error("SVG did not preserve the layer names, stack, or connected paths")
        return false

    var expected := Image.create_empty(8, 7, false, Image.FORMAT_RGBA8)
    expected.blit_rect(base, Rect2i(0, 0, 6, 5), Vector2i(1, 1))
    expected.set_pixel(1, 1, Color(0.5, 0.5, 0))
    expected.set_pixel(6, 5, Color(0, 1, 0, 0.25))
    if not _has_pixels(svg, expected):
        return false

    profile.crop_mode = exporter.CropMode.CONTENT
    profile.resize = 200
    profile.file_name = "cropped"
    exporter.process_data(project)
    if not await exporter.export_processed_images(true, global.export_dialog, project):
        return false
    var cropped := FileAccess.get_file_as_string("user://cropped.svg")
    expected = expected.get_region(Rect2i(1, 1, 6, 5))
    expected.resize(12, 10, Image.INTERPOLATE_NEAREST)
    if not _has_pixels(cropped, expected):
        return false

    project.selection_map.set_pixel(1, 1, Color.WHITE)
    project.selection_map.set_pixel(3, 1, Color.WHITE)
    project.has_selection = true
    profile.erase_unselected_area = true
    profile.crop_mode = exporter.CropMode.SELECTION
    profile.resize = 100
    profile.file_name = "selection"
    exporter.process_data(project)
    if not await exporter.export_processed_images(true, global.export_dialog, project):
        return false
    var selected := FileAccess.get_file_as_string("user://selection.svg")
    expected = Image.create_empty(3, 1, false, Image.FORMAT_RGBA8)
    expected.set_pixel(0, 0, Color(0.5, 0.5, 0))
    expected.set_pixel(2, 0, Color.RED)
    return _has_pixels(selected, expected)


func _has_pixels(svg: String, expected: Image) -> bool:
    var actual := Image.new()
    if actual.load_svg_from_string(svg) != OK or actual.get_size() != expected.get_size():
        push_error("SVG did not render at the expected size")
        return false
    for y in actual.get_height():
        for x in actual.get_width():
            var got := actual.get_pixel(x, y)
            var want := expected.get_pixel(x, y)
            var tolerance := 2.0 / 255.0
            if (
                absf(got.a - want.a) > tolerance
                or (want.a > 0 and (
                    absf(got.r - want.r) > tolerance
                    or absf(got.g - want.g) > tolerance
                    or absf(got.b - want.b) > tolerance
                ))
            ):
                push_error("Rendered pixel (%d, %d) is %s, expected %s" % [x, y, got, want])
                return false
    return true
"""

PROBE_SCENE = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://src/Extensions/CISmokeTest/Main.gd" id="1"]

[node name="Main" type="Node"]
script = ExtResource("1")
"""


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("--load-only", "--require-tool", "--require-export"):
        raise SystemExit("Usage: python smoke_test.py /path/to/Pixelorama --load-only|--require-tool|--require-export")
    load_only = sys.argv[2] == "--load-only"
    require_export = sys.argv[2] == "--require-export"
    executable = Path(sys.argv[1]).resolve()
    manifests = list(Path("src/Extensions").glob("*/extension.json"))
    if len(manifests) != 1:
        raise SystemExit("Expected one extension manifest.")
    manifest_path = manifests[0]
    plugin = json.loads(manifest_path.read_text(encoding="utf-8-sig"))["name"]
    if plugin != manifest_path.parent.name:
        raise SystemExit("The extension name must match its folder.")
    package = Path("dist") / (plugin + ".zip")
    if not package.is_file():
        raise SystemExit(f"Missing extension package: {package}")

    with tempfile.TemporaryDirectory(prefix="pixelorama-smoke-") as temporary:
        profile = Path(temporary)
        data = profile / "data"
        extensions = data / "pixelorama" / "extensions"
        extensions.mkdir(parents=True)
        (data / "pixelorama" / "config.ini").write_text(
            f"[extensions]\n{plugin}=true\nCISmokeTest=true\n", encoding="utf-8"
        )
        (extensions / package.name).write_bytes(package.read_bytes())
        manifest = {
            "name": "CISmokeTest",
            "display_name": "CI Smoke Test",
            "description": "Checks extension startup.",
            "author": "CI",
            "version": "0.1",
            "supported_api_versions": [10],
            "license": "MIT",
            "nodes": ["Main.tscn"],
        }
        with zipfile.ZipFile(extensions / "CISmokeTest.zip", "w") as archive:
            prefix = "src/Extensions/CISmokeTest/"
            archive.writestr(prefix + "extension.json", json.dumps(manifest))
            archive.writestr(prefix + "Main.tscn", PROBE_SCENE)
            archive.writestr(
                prefix + "Main.gd",
                PROBE_SCRIPT.replace("__PLUGIN_NAME__", json.dumps(plugin)).replace(
                    "__LOAD_ONLY__", "true" if load_only else "false"
                ).replace("__REQUIRE_EXPORT__", "true" if require_export else "false"),
            )

        env = os.environ.copy()
        env["APPDATA"] = str(data)
        env["LOCALAPPDATA"] = str(profile / "cache")
        env["XDG_DATA_HOME"] = str(data)
        env["XDG_CONFIG_HOME"] = str(profile / "config")
        env["XDG_CACHE_HOME"] = str(profile / "cache")
        log = profile / "pixelorama.log"
        result = subprocess.run(
            [str(executable), "--headless", "--fixed-fps", "60", "--quit-after", "1200",
             "--log-file", str(log)],
            env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120,
        )
        output = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else result.stdout
        print(output)
        errors = [
            line for line in output.splitlines()
            if ("SCRIPT ERROR:" in line or "ERROR:" in line or "Incompatible API" in line)
            and '!actions.custom_samplers.has(function->arguments[j].tex_builtin)' not in line
        ]
        if result.returncode or f"SMOKE TEST PASSED: {plugin} " not in output or errors:
            raise SystemExit("Pixelorama extension smoke test failed")


if __name__ == "__main__":
    main()
