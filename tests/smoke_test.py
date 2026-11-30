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
"""

PROBE_SCENE = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://src/Extensions/CISmokeTest/Main.gd" id="1"]

[node name="Main" type="Node"]
script = ExtResource("1")
"""


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("--load-only", "--require-tool"):
        raise SystemExit("Usage: python smoke_test.py /path/to/Pixelorama --load-only|--require-tool")
    load_only = sys.argv[2] == "--load-only"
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
                ),
            )

        env = os.environ.copy()
        env["HOME"] = str(profile)
        env["XDG_DATA_HOME"] = str(data)
        env["XDG_CONFIG_HOME"] = str(profile / "config")
        env["XDG_CACHE_HOME"] = str(profile / "cache")
        result = subprocess.run(
            [str(executable), "--headless", "--fixed-fps", "60", "--quit-after", "1200"],
            env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120,
        )
        print(result.stdout)
        errors = [
            line for line in result.stdout.splitlines()
            if ("SCRIPT ERROR:" in line or "ERROR:" in line or "Incompatible API" in line)
            and '!actions.custom_samplers.has(function->arguments[j].tex_builtin)' not in line
        ]
        if result.returncode or f"SMOKE TEST PASSED: {plugin} " not in result.stdout or errors:
            raise SystemExit("Pixelorama extension smoke test failed")


if __name__ == "__main__":
    main()
