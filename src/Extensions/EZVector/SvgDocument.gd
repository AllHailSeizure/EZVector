extends RefCounted

# Clockwise directions in SVG coordinates.
const DIRECTIONS := [Vector2i.RIGHT, Vector2i.DOWN, Vector2i.LEFT, Vector2i.UP]
const EDGE_STARTS := [Vector2i(1, 0), Vector2i(1, 1), Vector2i(0, 1), Vector2i.ZERO]
const GROUP := '  <g id="layer-%d" inkscape:label="%s" opacity="%.8f">'

var _lines := PackedStringArray()


func _init(size: Vector2i, output_size: Vector2i) -> void:
	_lines.append('<?xml version="1.0" encoding="UTF-8"?>')
	_lines.append(
		'<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"'
		+ ' width="%d" height="%d" viewBox="0 0 %d %d" preserveAspectRatio="none" shape-rendering="crispEdges">'
		% [maxi(1, output_size.x), maxi(1, output_size.y), size.x, size.y]
	)


func add_layer(index: int, layer_name: String, image: Image, opacity: float) -> void:
	var label := layer_name.xml_escape(true)
	_lines.append(GROUP % [index, label, clampf(opacity, 0.0, 1.0)])
	_lines.append("    <title>%s</title>" % label)
	var size := image.get_size()
	var colors := PackedInt32Array()
	colors.resize(size.x * size.y)
	var visited := PackedByteArray()
	visited.resize(colors.size())
	for y in size.y:
		for x in size.x:
			var rgba := image.get_pixel(x, y).to_rgba32()
			if (rgba & 0xff) != 0:
				colors[y * size.x + x] = rgba

	for i in colors.size():
		var rgba := colors[i]
		if rgba == 0 or visited[i] != 0:
			continue
		var edges := _component_edges(i, colors, visited, size)
		var contours := PackedStringArray()
		while not edges.is_empty():
			contours.append(_take_contour(edges))

		var rgb := (rgba >> 8) & 0xffffff
		var alpha := rgba & 0xff
		_lines.append(
			'    <path fill="#%06x" fill-opacity="%.8f" fill-rule="evenodd" d="%s"/>'
			% [rgb, alpha / 255.0, " ".join(contours)]
		)
	_lines.append("  </g>")


func finish() -> String:
	return "\n".join(_lines) + "\n</svg>\n"


func _component_edges(
	start: int, colors: PackedInt32Array, visited: PackedByteArray, size: Vector2i
) -> Dictionary[Vector2i, int]:
	# A bit at a vertex denotes an outgoing edge, with the solid pixel on its right.
	var edges: Dictionary[Vector2i, int] = {}
	var bounds := Rect2i(Vector2i.ZERO, size)
	var pending := PackedInt32Array([start])
	var rgba := colors[start]
	visited[start] = 1
	var next := 0
	while next < pending.size():
		var index := pending[next]
		next += 1
		@warning_ignore("integer_division")
		var pixel := Vector2i(index % size.x, index / size.x)
		for direction in DIRECTIONS.size():
			var neighbor: Vector2i = pixel + DIRECTIONS[direction]
			if bounds.has_point(neighbor):
				var neighbor_index := neighbor.y * size.x + neighbor.x
				if colors[neighbor_index] == rgba:
					if visited[neighbor_index] == 0:
						visited[neighbor_index] = 1
						pending.append(neighbor_index)
					continue
			var vertex: Vector2i = pixel + EDGE_STARTS[direction]
			var clockwise := (direction + 1) % DIRECTIONS.size()
			edges[vertex] = edges.get(vertex, 0) | (1 << clockwise)
	return edges


func _take_contour(edges: Dictionary[Vector2i, int]) -> String:
	var start := Vector2i.ZERO
	for vertex: Vector2i in edges:
		start = vertex
		break
	var direction := _outgoing_direction(edges[start], 0)
	var first_direction := direction
	var vertex := start
	var corners: Array[Vector2i] = []
	while true:
		var remaining := edges[vertex] & ~(1 << direction)
		if remaining == 0:
			edges.erase(vertex)
		else:
			edges[vertex] = remaining
		vertex += DIRECTIONS[direction]
		if vertex == start:
			break
		# At a corner shared by two contours, keep the solid pixel to the right.
		var next := _outgoing_direction(edges[vertex], (direction + 1) % DIRECTIONS.size())
		if next != direction:
			corners.append(vertex)
		direction = next

	if direction != first_direction:
		corners.push_front(start)
	var path := PackedStringArray(["M%d %d" % [corners[0].x, corners[0].y]])
	for i in range(1, corners.size()):
		var corner := corners[i]
		if corner.x == corners[i - 1].x:
			path.append("V%d" % corner.y)
		else:
			path.append("H%d" % corner.x)
	path.append("Z")
	return " ".join(path)


func _outgoing_direction(mask: int, first: int) -> int:
	for offset in DIRECTIONS.size():
		var direction := (first - offset + DIRECTIONS.size()) % DIRECTIONS.size()
		if mask & (1 << direction):
			return direction
	return -1
