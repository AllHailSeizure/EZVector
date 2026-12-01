extends Node

const SvgDocument = preload("res://src/Extensions/EZVector/SvgDocument.gd")

const IMAGE_TAB := 0
const CROP_TO_CONTENT := 1
const CROP_TO_SELECTION := 2

var _api: Node
var _format_id := -1


func _enter_tree() -> void:
	_api = get_node_or_null("/root/ExtensionsApi")
	if _api != null:
		_format_id = _api.export.add_export_option(
			{"description": "Layered SVG", "extension": ".svg"}, self, IMAGE_TAB, false
		)


func _exit_tree() -> void:
	if is_instance_valid(_api) and _format_id >= 0:
		_api.export.remove_export_option(_format_id)


func override_export(details: Dictionary) -> bool:
	var project = details["project"]
	var profile = project.export_profile
	var exporter = _api.export.autoload()
	var global = _api.general.get_global()
	var paths: PackedStringArray = details["export_paths"]
	var processed: Array = details["processed_images"]
	if processed.is_empty():
		global.popup_error("There are no frames or layers to export.")
		return false

	var layers: Array = exporter._calculate_layers_to_export(project)
	var selected_cels_only: bool = exporter._export_only_selected_cels(project)
	var selection: Image
	if profile.erase_unselected_area and project.has_selection:
		selection = project.selection_map.return_cropped_copy(project, project.size)

	for i in processed.size():
		var frame_index: int = processed[i].frame_index
		var split_layer: int = processed[i].layer_index
		var frame = project.frames[frame_index]
		var bounds := Rect2i(Vector2i.ZERO, project.size)
		if split_layer < 0:
			bounds = _export_bounds(project, exporter.blended_frames[frame], selection)

		var output_size := Vector2i(Vector2(bounds.size) * (profile.resize / 100.0))
		var svg := SvgDocument.new(bounds.size, output_size)
		var previous_order: Array = project.ordered_layers
		project.order_layers(frame_index)
		var ordered: Array = project.ordered_layers
		project.ordered_layers = previous_order

		for layer_index: int in ordered:
			var layer = project.layers[layer_index]
			if layer not in layers or (split_layer >= 0 and split_layer != layer_index):
				continue
			if selected_cels_only and not exporter._is_cel_selected(project, frame, layer_index):
				continue
			var cel = frame.cels[layer_index]
			var image: Image = layer.display_effects(cel)
			if layer.use_cel_image_for_effects:
				image = project.crop_image_to_project_size(image, cel.offset)
			if split_layer < 0 and selection != null:
				image = _mask_image(image, selection)
			if bounds != Rect2i(Vector2i.ZERO, image.get_size()):
				image = image.get_region(bounds)
			svg.add_layer(layer_index, layer.name, image, cel.get_final_opacity(layer))

		if not _save_svg(paths[i], svg.finish()):
			global.popup_error("Could not save %s." % paths[i].get_file())
			return false

	global.notification_label("File(s) exported")
	return true


func _export_bounds(project, preview: Image, selection: Image) -> Rect2i:
	var canvas := Rect2i(Vector2i.ZERO, project.size)
	var bounds := canvas
	match int(project.export_profile.crop_mode):
		CROP_TO_CONTENT:
			var content := _mask_image(preview, selection) if selection != null else preview
			bounds = content.get_used_rect()
		CROP_TO_SELECTION:
			if project.has_selection:
				bounds = project.selection_map.get_used_rect()
	return bounds if bounds.has_area() else canvas


func _mask_image(image: Image, mask: Image) -> Image:
	var result := Image.create_empty(image.get_width(), image.get_height(), false, image.get_format())
	var bounds := Rect2i(Vector2i.ZERO, image.get_size())
	result.blit_rect_mask(image, mask, bounds, Vector2i.ZERO)
	return result


func _save_svg(path: String, svg: String) -> bool:
	if OS.has_feature("web"):
		JavaScriptBridge.download_buffer(svg.to_utf8_buffer(), path.get_file(), "image/svg+xml")
		return true
	var file := FileAccess.open(path, FileAccess.WRITE)
	return file != null and file.store_string(svg)
