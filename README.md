# EZVector

EZVector exports editable vector pixel art from Pixelorama 1.2.4. Each exported artwork layer becomes one selectable SVG group with its original name. Pixels of the same color and opacity that share an edge form a filled path along the pixel grid. The paths preserve holes and square corners.

## Install and export

1. In Pixelorama, open **Edit → Preferences → Extensions**.
2. Choose **Add Extension**, select `dist/EZVector.zip`, and enable **EZVector**.
3. Open **File → Export**. On the **Image** tab, choose **Layered SVG** as the file format and export. Use the layer selector to control which layers are included.
4. Open the SVG in a vector editor. Select a group to move the whole layer, or enter the group to edit individual paths.

The exporter writes one SVG per exported frame and includes all visible artwork layers by default. Leave **Split Layers** off to keep them in one file per frame. The resize setting changes the SVG dimensions and keeps paths on the original pixel grid.

This version exports layer and pixel opacity with normal SVG compositing. Each visible child layer inside a Pixelorama folder exports as its own group. Clipping masks and special blend modes can look different in the SVG.

## Build and verify

Run `python build.py` with Godot on your path or set `GODOT` to its executable. This generates `dist/EZVector.zip`.

Run `python tests/smoke_test.py /path/to/Pixelorama --require-export` to check the packaged exporter in Pixelorama.

## Releasing

In GitHub, open **Actions → Release → Run workflow**, choose the repository's default branch, and enter a version tag such as `v0.1`. The workflow requires passing CI for that commit, builds the ZIP and PCK, creates the tag, and publishes both packages with their SHA-256 checksums. Use the PCK and its checksum for the Pixelorama Extension Explorer catalog.
