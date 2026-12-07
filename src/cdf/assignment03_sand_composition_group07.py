"""
Deterministische Höhenfeld-Simulation für Sand auf zwei parallelen Platten.

Grasshopper-Beispiel:
    from cdf.assignment03_sand_composition import simulate_sand
    TopMesh, BottomMesh, Streams, Done, Info = simulate_sand(
        Tick, Reset, TopPlate, Holes, SandVolume, PlateDistance,
        Friction, Scatter, Resolution, StepsPerTick, Iterations, Key
    )

Tick wird absichtlich nicht ausgewertet. Ein Grasshopper-Trigger löst lediglich
regelmäßige Neuberechnungen aus; der Simulationszustand liegt in sc.sticky.
Verbinde den Grasshopper-Trigger mit Tick und einen Button mit Reset. Der
Button sollte nur einen kurzen True-Impuls senden, damit die Simulation danach
mit den folgenden Trigger-Aufrufen weiterlaufen kann.
"""

import math

import Rhino.Geometry as rg
import scriptcontext as sc


def _sand_empty_result(message):
    """Liefert die festgelegte Rückgabeform bei ungültigen Eingaben."""
    return None, None, [], True, message


def _sand_curve_signature(curve):
    """Erstellt einen einfachen, deterministischen Fingerabdruck einer Kurve."""
    if curve is None:
        return None

    box = curve.GetBoundingBox(True)
    area_properties = rg.AreaMassProperties.Compute(curve)
    if area_properties is not None:
        center = area_properties.Centroid
        center_signature = (center.X, center.Y, center.Z)
    else:
        center_signature = None

    return (
        bool(curve.IsValid),
        bool(curve.IsClosed),
        float(curve.GetLength()),
        center_signature,
        (box.Min.X, box.Min.Y, box.Min.Z),
        (box.Max.X, box.Max.Y, box.Max.Z),
    )


def _sand_inputs_signature(top_plate, holes, sand_volume, plate_distance,
                           friction, scatter, resolution):
    """Fingerabdruck der Eingaben, die den physikalischen Zustand bestimmen."""
    return (
        _sand_curve_signature(top_plate),
        tuple(_sand_curve_signature(hole) for hole in holes),
        sand_volume,
        plate_distance,
        friction,
        scatter,
        resolution,
    )


def _sand_contains(curve, point, plane, tolerance):
    """Prüft, ob ein Punkt innerhalb oder auf dem Rand einer Kurve liegt."""
    result = curve.Contains(point, plane, tolerance)
    return (
        result == rg.PointContainment.Inside
        or result == rg.PointContainment.Coincident
    )


def _sand_nearest_active_index(x, y, nx, ny, active, active_indices):
    """Findet deterministisch die nächste gültige Rasterzelle."""
    if not active_indices:
        return None

    # Vom nächstgelegenen Rasterrand aus suchen, aber mit dem Originalpunkt
    # vergleichen, damit auch die nächste Zelle in einer konkaven Platte stimmt.
    target_x = min(max(x, 0), nx - 1)
    target_y = min(max(y, 0), ny - 1)
    max_radius = max(nx, ny)
    best_index = None
    best_distance = None

    for radius in range(max_radius + 1):
        x0 = max(0, target_x - radius)
        x1 = min(nx - 1, target_x + radius)
        y0 = max(0, target_y - radius)
        y1 = min(ny - 1, target_y + radius)

        for cell_y in range(y0, y1 + 1):
            for cell_x in range(x0, x1 + 1):
                if (abs(cell_x - target_x) != radius
                        and abs(cell_y - target_y) != radius):
                    continue
                index = cell_y * nx + cell_x
                if not active[index]:
                    continue
                distance = (
                    (cell_x - x) ** 2
                    + (cell_y - y) ** 2
                )
                if (best_distance is None or distance < best_distance
                        or (distance == best_distance and index < best_index)):
                    best_index = index
                    best_distance = distance

        # Außerhalb des untersuchten Quadrats liegt jede Zelle mindestens
        # radius + 1 Rastereinheiten entfernt.
        if (best_distance is not None
                and best_distance < (radius + 1) ** 2):
            return best_index

    return best_index


def _sand_make_kernel(sigma, resolution):
    """Erzeugt einen normierten Gauß-Kernel in Rasterkoordinaten."""
    if sigma < 0.5 * resolution:
        return [(0, 0, 1.0)]

    radius = int(math.ceil(2.0 * sigma / resolution))
    radius_squared = (2.0 * sigma / resolution) ** 2
    kernel = []
    total_weight = 0.0
    denominator = 2.0 * sigma * sigma

    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            distance_squared = (dx * resolution) ** 2 + (dy * resolution) ** 2
            if distance_squared > radius_squared:
                continue
            weight = math.exp(-distance_squared / denominator)
            kernel.append((dx, dy, weight))
            total_weight += weight

    return [
        (dx, dy, weight / total_weight)
        for dx, dy, weight in kernel
    ]


def _sand_plane_parameters(plane, point):
    """Gibt die lokalen U/V-Koordinaten eines Weltpunkts zurück."""
    result = plane.ClosestParameter(point)
    if not result[0]:
        raise ValueError("Ein Punkt konnte nicht auf die Plattenebene projiziert werden.")
    return result[1], result[2]


def _sand_prepare(top_plate, holes, sand_volume, plate_distance, friction,
                  scatter, resolution, tolerance):
    """Erstellt Raster, Lochzellen und den anfänglichen Sandzustand."""
    if top_plate is None:
        raise ValueError("TopPlate fehlt.")
    if not top_plate.IsValid or not top_plate.IsClosed:
        raise ValueError("TopPlate muss eine gültige, geschlossene Kurve sein.")

    plane_result = top_plate.TryGetPlane()
    if not plane_result[0]:
        raise ValueError("TopPlate muss eben sein.")
    plane = plane_result[1]

    bounds = top_plate.GetBoundingBox(plane)
    min_x, min_y = bounds.Min.X, bounds.Min.Y
    max_x, max_y = bounds.Max.X, bounds.Max.Y
    nx = max(1, int(math.ceil((max_x - min_x) / resolution)))
    ny = max(1, int(math.ceil((max_y - min_y) / resolution)))
    cell_count = nx * ny

    active = [False] * cell_count
    centers = [None] * cell_count
    active_indices = []
    for y in range(ny):
        for x in range(nx):
            index = y * nx + x
            center = plane.PointAt(
                min_x + (x + 0.5) * resolution,
                min_y + (y + 0.5) * resolution
            )
            centers[index] = center
            if _sand_contains(top_plate, center, plane, tolerance):
                active[index] = True
                active_indices.append(index)

    if not active_indices:
        raise ValueError("TopPlate enthält bei dieser Resolution keine Rasterzellen.")

    hole_ids = [-1] * cell_count
    hole_cells = [[] for _ in holes]
    hole_centroids = [None] * len(holes)
    ignored_holes = []

    for hole_index, hole in enumerate(holes):
        if hole is None or not hole.IsValid or not hole.IsClosed:
            ignored_holes.append(hole_index)
            continue

        hole_plane_result = hole.TryGetPlane()
        if not hole_plane_result[0]:
            ignored_holes.append(hole_index)
            continue
        hole_plane = hole_plane_result[1]
        if (abs(hole_plane.DistanceTo(plane.Origin)) > tolerance
                or abs(abs(hole_plane.Normal * plane.Normal) - 1.0) > 1e-6):
            ignored_holes.append(hole_index)
            continue

        area_properties = rg.AreaMassProperties.Compute(hole)
        if area_properties is None:
            ignored_holes.append(hole_index)
            continue
        centroid = area_properties.Centroid
        hole_centroids[hole_index] = centroid

        assigned_cells = []
        for index in active_indices:
            if hole_ids[index] != -1:
                continue
            if _sand_contains(hole, centers[index], plane, tolerance):
                hole_ids[index] = hole_index
                assigned_cells.append(index)

        # Ein Loch kleiner als eine Zelle wird über seinen Schwerpunkt erfasst.
        if not assigned_cells and _sand_contains(
                top_plate, centroid, plane, tolerance):
            u, v = _sand_plane_parameters(plane, centroid)
            x = min(nx - 1, max(0, int(math.floor((u - min_x) / resolution))))
            y = min(ny - 1, max(0, int(math.floor((v - min_y) / resolution))))
            index = y * nx + x
            if active[index] and hole_ids[index] == -1:
                hole_ids[index] = hole_index
                assigned_cells.append(index)

        hole_cells[hole_index] = assigned_cells
        if not assigned_cells:
            # Das Loch liegt außerhalb der Platte oder ist vollständig
            # von einem Loch mit kleinerem Index überdeckt.
            hole_centroids[hole_index] = None

    non_hole_count = sum(
        1 for index in active_indices if hole_ids[index] == -1
    )
    if non_hole_count == 0:
        raise ValueError("Nach Abzug der Löcher bleiben keine Sandzellen übrig.")

    cell_area = resolution * resolution
    initial_height = sand_volume / (non_hole_count * cell_area)
    top_heights = [0.0] * cell_count
    for index in active_indices:
        if hole_ids[index] == -1:
            top_heights[index] = initial_height

    return {
        "plane": plane,
        "plate_curve": top_plate,
        "tolerance": tolerance,
        "min_x": min_x,
        "min_y": min_y,
        "nx": nx,
        "ny": ny,
        "active": active,
        "active_indices": active_indices,
        "centers": centers,
        "hole_ids": hole_ids,
        "hole_cells": hole_cells,
        "hole_curves": holes,
        "hole_centroids": hole_centroids,
        "top": top_heights,
        "initial_height": initial_height,
        "bottom": [0.0] * cell_count,
        "cell_area": cell_area,
        "last_falls": [0.0] * len(holes),
        "iteration": 0,
        "done": False,
        "ignored_holes": ignored_holes,
        "slope_limit": min(friction, math.tan(math.radians(40.0))),
        "solver_version": 7,
    }


def _sand_slump(heights, active, nx, ny, maximum_difference, cell_area):
    """Berechnet einen gleichzeitigen Abrutschschritt und erhält das Volumen."""
    flows = []
    outgoing = [0.0] * len(heights)
    diagonal_difference = maximum_difference * math.sqrt(2.0)

    for y in range(ny):
        for x in range(nx):
            index = y * nx + x
            if not active[index]:
                continue
            neighbors = []
            if x + 1 < nx:
                neighbors.append((index + 1, maximum_difference))
            if y + 1 < ny:
                neighbors.append((index + nx, maximum_difference))
            if x + 1 < nx and y + 1 < ny:
                neighbors.append((index + nx + 1, diagonal_difference))
            if x > 0 and y + 1 < ny:
                neighbors.append((index + nx - 1, diagonal_difference))

            for neighbor, allowed_difference in neighbors:
                if not active[neighbor]:
                    continue
                difference = heights[index] - heights[neighbor]
                if difference > allowed_difference:
                    amount = 0.05 * (difference - allowed_difference)
                    flows.append((index, neighbor, amount))
                    outgoing[index] += amount
                elif -difference > allowed_difference:
                    amount = 0.05 * (-difference - allowed_difference)
                    flows.append((neighbor, index, amount))
                    outgoing[neighbor] += amount

    changes = [0.0] * len(heights)
    moved_volume = 0.0
    for source, destination, amount in flows:
        if outgoing[source] > heights[source]:
            amount *= heights[source] / outgoing[source]
        changes[source] -= amount
        changes[destination] += amount
        moved_volume += amount * cell_area

    for index in range(len(heights)):
        if active[index]:
            heights[index] = max(0.0, heights[index] + changes[index])

    return moved_volume


def _sand_iteration(state, kernel, maximum_difference):
    """Führt Durchrieseln und bis zu zehn Abrutschschritte je Platte aus."""
    nx, ny = state["nx"], state["ny"]
    active = state["active"]
    active_indices = state["active_indices"]
    cell_area = state["cell_area"]
    top = state["top"]
    bottom = state["bottom"]
    hole_cells = state["hole_cells"]
    falls = [0.0] * len(hole_cells)
    moved_volume = 0.0
    nearest_cache = {}

    for hole_index, cells in enumerate(hole_cells):
        if not cells:
            continue
        fallen_volume = sum(top[index] * cell_area for index in cells)
        if fallen_volume <= 0.0:
            continue
        falls[hole_index] = fallen_volume
        moved_volume += fallen_volume
        for index in cells:
            top[index] = 0.0

        share = fallen_volume / len(cells)
        for source in cells:
            source_x, source_y = source % nx, source // nx
            for dx, dy, weight in kernel:
                target_x, target_y = source_x + dx, source_y + dy
                if (0 <= target_x < nx and 0 <= target_y < ny
                        and active[target_y * nx + target_x]):
                    target = target_y * nx + target_x
                else:
                    target_key = (target_x, target_y)
                    target = nearest_cache.get(target_key)
                    if target is None:
                        target = _sand_nearest_active_index(
                            target_x, target_y, nx, ny, active, active_indices
                        )
                        nearest_cache[target_key] = target
                if target is not None:
                    bottom[target] += share * weight / cell_area

    for unused in range(10):
        moved_volume += _sand_slump(
            top, active, nx, ny, maximum_difference, cell_area
        )
        moved_volume += _sand_slump(
            bottom, active, nx, ny, maximum_difference, cell_area
        )

    state["last_falls"] = falls
    state["iteration"] += 1
    return moved_volume


def _sand_corner_height(heights, active, nx, ny, x, y):
    """Mittelt die Höhen der angrenzenden aktiven Rasterzellen."""
    total = 0.0
    count = 0
    for cell_y in (y - 1, y):
        for cell_x in (x - 1, x):
            if 0 <= cell_x < nx and 0 <= cell_y < ny:
                index = cell_y * nx + cell_x
                if active[index]:
                    total += heights[index]
                    count += 1
    return total / count if count else 0.0


def _sand_sample_in_sand_region(u, v, state, hole_curves, cache):
    """Prüft Platte und Löcher an einem Rasterpunkt."""
    cache_key = (u, v)
    if cache_key not in cache:
        point = state["plane"].PointAt(u, v)
        cache[cache_key] = (
            _sand_contains(
                state["plate_curve"], point, state["plane"],
                state["tolerance"]
            )
            and not any(
                _sand_contains(
                    curve, point, state["plane"], state["tolerance"]
                )
                for curve in hole_curves
            )
        )
    return cache[cache_key]


def _sand_region_edge_intersection(start, end, state, hole_curves, cache):
    """Findet per Bisektion eine Platten- oder Lochkante."""
    left = start
    right = end
    left_is_outside = start[3]

    for unused in range(28):
        middle_u = 0.5 * (left[0] + right[0])
        middle_v = 0.5 * (left[1] + right[1])
        middle_height = 0.5 * (left[2] + right[2])
        middle_is_outside = _sand_sample_in_sand_region(
            middle_u, middle_v, state, hole_curves, cache
        )
        middle = (
            middle_u, middle_v, middle_height, middle_is_outside
        )
        if middle_is_outside == left_is_outside:
            left = middle
        else:
            right = middle

    return (
        0.5 * (left[0] + right[0]),
        0.5 * (left[1] + right[1]),
        0.5 * (left[2] + right[2]),
        True,
    )


def _sand_clip_triangle(triangle, state, hole_curves, outside_cache):
    """Schneidet ein Rasterdreieck an Platten- und Lochkurven aus."""
    if all(vertex[3] for vertex in triangle):
        return triangle
    if not any(vertex[3] for vertex in triangle):
        return []

    clipped = []
    for index, start in enumerate(triangle):
        end = triangle[(index + 1) % len(triangle)]
        if start[3] and end[3]:
            clipped.append(end)
        elif start[3] and not end[3]:
            clipped.append(_sand_region_edge_intersection(
                start, end, state, hole_curves, outside_cache
            ))
        elif not start[3] and end[3]:
            clipped.append(_sand_region_edge_intersection(
                start, end, state, hole_curves, outside_cache
            ))
            clipped.append(end)
    return clipped


def _sand_make_top_mesh(state, heights):
    """Erzeugt ein geschlossenes Sandvolumen mit geglätteten Lochrändern."""
    nx, ny = state["nx"], state["ny"]
    plane = state["plane"]
    active = state["active"]
    hole_ids = state["hole_ids"]
    resolution = math.sqrt(state["cell_area"])
    mesh_heights = list(heights)
    hole_band_radius = 2.5
    hole_filter_radius = 2
    hole_smoothing_strength = 0.75
    hole_distances = [None] * len(heights)
    for cells in state["hole_cells"]:
        for hole_index in cells:
            hole_x, hole_y = hole_index % nx, hole_index // nx
            for cell_y in range(
                    max(0, hole_y - hole_filter_radius),
                    min(ny, hole_y + hole_filter_radius + 1)):
                for cell_x in range(
                        max(0, hole_x - hole_filter_radius),
                        min(nx, hole_x + hole_filter_radius + 1)):
                    cell_index = cell_y * nx + cell_x
                    if not active[cell_index]:
                        continue
                    distance = math.sqrt(
                        (cell_x - hole_x) ** 2 + (cell_y - hole_y) ** 2
                    )
                    if distance <= hole_band_radius and (
                            hole_distances[cell_index] is None
                            or distance < hole_distances[cell_index]):
                        hole_distances[cell_index] = distance

    for index, distance in enumerate(hole_distances):
        if distance is None:
            continue
        x, y = index % nx, index // nx
        weighted_height = 0.0
        total_weight = 0.0
        for neighbor_y in range(
                max(0, y - hole_filter_radius),
                min(ny, y + hole_filter_radius + 1)):
            for neighbor_x in range(
                    max(0, x - hole_filter_radius),
                    min(nx, x + hole_filter_radius + 1)):
                neighbor = neighbor_y * nx + neighbor_x
                if not active[neighbor] or hole_ids[neighbor] != -1:
                    continue
                offset_squared = (
                    (neighbor_x - x) ** 2 + (neighbor_y - y) ** 2
                )
                weight = math.exp(-0.5 * offset_squared)
                weighted_height += heights[neighbor] * weight
                total_weight += weight

        if total_weight == 0.0:
            if hole_ids[index] != -1:
                mesh_heights[index] = state["initial_height"]
            continue

        smoothed_height = weighted_height / total_weight
        if hole_ids[index] != -1:
            mesh_heights[index] = smoothed_height
        else:
            normalized_distance = distance / hole_band_radius
            smooth_falloff = (
                1.0 - normalized_distance * normalized_distance
                * (3.0 - 2.0 * normalized_distance)
            )
            blend = hole_smoothing_strength * smooth_falloff
            mesh_heights[index] = (
                heights[index] * (1.0 - blend)
                + smoothed_height * blend
            )
    hole_curves = [
        curve for curve, cells in zip(state["hole_curves"], state["hole_cells"])
        if cells
    ]
    outside_cache = {}
    mesh = rg.Mesh()
    vertex_cache = {}
    vertex_samples = []
    surface_triangles = []
    key_tolerance = max(1e-9, state["tolerance"] * 1e-3)

    def add_vertex(sample):
        u, v, height = sample[:3]
        key = (
            int(round(u / key_tolerance)),
            int(round(v / key_tolerance)),
            int(round(height / key_tolerance)),
        )
        if key in vertex_cache:
            return vertex_cache[key]
        point = plane.PointAt(u, v) + plane.Normal * height
        vertex_index = mesh.Vertices.Count
        mesh.Vertices.Add(point)
        vertex_samples.append((u, v))
        vertex_cache[key] = vertex_index
        return vertex_index

    def add_clipped_triangle(triangle):
        polygon = _sand_clip_triangle(
            triangle, state, hole_curves, outside_cache
        )
        if len(polygon) < 3:
            return
        first = add_vertex(polygon[0])
        for index in range(1, len(polygon) - 1):
            second = add_vertex(polygon[index])
            third = add_vertex(polygon[index + 1])
            if len({first, second, third}) == 3:
                mesh.Faces.AddFace(first, second, third)
                surface_triangles.append((first, second, third))

    for y in range(ny):
        for x in range(nx):
            cell_index = y * nx + x
            if not active[cell_index]:
                continue

            u0 = state["min_x"] + x * resolution
            u1 = u0 + resolution
            v0 = state["min_y"] + y * resolution
            v1 = v0 + resolution
            corners = (
                (u0, v0, _sand_corner_height(
                    mesh_heights, active, nx, ny, x, y
                )),
                (u1, v0, _sand_corner_height(
                    mesh_heights, active, nx, ny, x + 1, y
                )),
                (u1, v1, _sand_corner_height(
                    mesh_heights, active, nx, ny, x + 1, y + 1
                )),
                (u0, v1, _sand_corner_height(
                    mesh_heights, active, nx, ny, x, y + 1
                )),
            )
            center = (
                0.5 * (u0 + u1),
                0.5 * (v0 + v1),
                sum(corner[2] for corner in corners) / 4.0,
            )
            samples = [
                (u, v, height, _sand_sample_in_sand_region(
                    u, v, state, hole_curves, outside_cache
                ))
                for u, v, height in corners
            ]
            center_sample = (
                center[0], center[1], center[2],
                _sand_sample_in_sand_region(
                    center[0], center[1], state, hole_curves, outside_cache
                )
            )

            for corner_index in range(4):
                next_index = (corner_index + 1) % 4
                add_clipped_triangle((
                    center_sample, samples[corner_index], samples[next_index]
                ))

    base_indices = []
    for u, v in vertex_samples:
        base_indices.append(mesh.Vertices.Count)
        mesh.Vertices.Add(plane.PointAt(u, v))

    boundary_edges = {}
    for first, second, third in surface_triangles:
        for start, end in (
                (first, second), (second, third), (third, first)):
            edge_key = (min(start, end), max(start, end))
            if edge_key in boundary_edges:
                boundary_edges[edge_key][2] += 1
            else:
                boundary_edges[edge_key] = [start, end, 1]

        mesh.Faces.AddFace(
            base_indices[third], base_indices[second], base_indices[first]
        )

    for start, end, count in boundary_edges.values():
        if count == 1:
            mesh.Faces.AddFace(
                start, base_indices[start], base_indices[end], end
            )

    mesh.Normals.ComputeNormals()
    mesh.Compact()
    if not mesh.IsClosed:
        raise ValueError("Das obere Sandmesh konnte nicht geschlossen werden.")
    return mesh


def _sand_ground_boundary_points(state, face_mask, plate_offset):
    """Glättet die Pixelkontur und setzt den BottomMesh-Rand auf die Platte."""
    nx, ny = state["nx"], state["ny"]
    plane = state["plane"]
    resolution = math.sqrt(state["cell_area"])
    boundary_parameters = {}

    for y in range(ny + 1):
        for x in range(nx + 1):
            adjacent_sand = False
            adjacent_empty = False
            for cell_y in (y - 1, y):
                for cell_x in (x - 1, x):
                    if not (0 <= cell_x < nx and 0 <= cell_y < ny):
                        adjacent_empty = True
                        continue
                    index = cell_y * nx + cell_x
                    if face_mask[index]:
                        adjacent_sand = True
                    else:
                        adjacent_empty = True

            if adjacent_sand and adjacent_empty:
                boundary_parameters[(x, y)] = (
                    state["min_x"] + x * resolution,
                    state["min_y"] + y * resolution,
                )

    for unused in range(2):
        smoothed_parameters = {}
        for (x, y), (u, v) in boundary_parameters.items():
            neighbors = [
                boundary_parameters[(x + dx, y + dy)]
                for dy in (-1, 0, 1)
                for dx in (-1, 0, 1)
                if (dx != 0 or dy != 0)
                and (x + dx, y + dy) in boundary_parameters
            ]
            if not neighbors:
                smoothed_parameters[(x, y)] = (u, v)
                continue
            average_u = sum(point[0] for point in neighbors) / len(neighbors)
            average_v = sum(point[1] for point in neighbors) / len(neighbors)
            smoothed_parameters[(x, y)] = (
                0.5 * (u + average_u),
                0.5 * (v + average_v),
            )
        boundary_parameters = smoothed_parameters

    return {
        key: plane.PointAt(u, v) + plane.Normal * plate_offset
        for key, (u, v) in boundary_parameters.items()
    }


def _sand_make_mesh(state, heights, plate_offset, omit_holes,
                    only_sand=False):
    """Erzeugt ein Mesh aus dem Höhenfeld am Ende eines Trigger-Aufrufs."""
    if omit_holes:
        return _sand_make_top_mesh(state, heights)

    plane = state["plane"]
    nx, ny = state["nx"], state["ny"]
    active = state["active"]
    resolution = math.sqrt(state["cell_area"])
    mesh = rg.Mesh()

    if only_sand:
        face_mask = [
            active[index] and heights[index] > 1e-9
            for index in range(len(active))
        ]
    else:
        face_mask = active
    ground_boundary_points = (
        _sand_ground_boundary_points(state, face_mask, plate_offset)
        if only_sand else {}
    )

    for y in range(ny + 1):
        for x in range(nx + 1):
            height = _sand_corner_height(
                heights, face_mask, nx, ny, x, y
            )
            ground_point = ground_boundary_points.get((x, y))
            if ground_point is not None:
                point = ground_point
            else:
                point = plane.PointAt(
                    state["min_x"] + x * resolution,
                    state["min_y"] + y * resolution
                )
                point = point + plane.Normal * (plate_offset + height)
            mesh.Vertices.Add(point)

    row_size = nx + 1
    for y in range(ny):
        for x in range(nx):
            index = y * nx + x
            if not active[index]:
                continue
            if only_sand and not face_mask[index]:
                continue
            lower_left = y * row_size + x
            lower_right = lower_left + 1
            upper_left = lower_left + row_size
            upper_right = upper_left + 1
            if only_sand and any(
                    key in ground_boundary_points
                    for key in ((x, y), (x + 1, y),
                                (x + 1, y + 1), (x, y + 1))):
                center = plane.PointAt(
                    state["min_x"] + (x + 0.5) * resolution,
                    state["min_y"] + (y + 0.5) * resolution
                )
                center = center + plane.Normal * (
                    plate_offset + heights[index]
                )
                center_index = mesh.Vertices.Count
                mesh.Vertices.Add(center)
                mesh.Faces.AddFace(center_index, lower_left, lower_right)
                mesh.Faces.AddFace(center_index, lower_right, upper_right)
                mesh.Faces.AddFace(center_index, upper_right, upper_left)
                mesh.Faces.AddFace(center_index, upper_left, lower_left)
            else:
                mesh.Faces.AddFace(
                    lower_left, lower_right, upper_right, upper_left
                )

    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def _sand_interpolate_height(state, heights, u, v):
    """Liefert die Höhe der Rasterzelle am angegebenen Plattenpunkt."""
    x = int(math.floor((u - state["min_x"]) / math.sqrt(state["cell_area"])))
    y = int(math.floor((v - state["min_y"]) / math.sqrt(state["cell_area"])))
    x = min(state["nx"] - 1, max(0, x))
    y = min(state["ny"] - 1, max(0, y))
    index = y * state["nx"] + x
    return heights[index] if state["active"][index] else 0.0


def _sand_make_streams(state, plate_distance):
    """Erzeugt für zuletzt aktive Löcher senkrechte Darstellungslinien."""
    streams = []
    plane = state["plane"]
    for hole_index, fallen_volume in enumerate(state["last_falls"]):
        centroid = state["hole_centroids"][hole_index]
        if fallen_volume <= 0.0 or centroid is None:
            continue
        u, v = _sand_plane_parameters(plane, centroid)
        lower_height = _sand_interpolate_height(
            state, state["bottom"], u, v
        )
        start = centroid
        end = (
            plane.PointAt(u, v)
            + plane.Normal * (-plate_distance + lower_height)
        )
        streams.append(rg.LineCurve(start, end))
    return streams


def _sand_volume(heights, active, cell_area):
    """Berechnet das Volumen eines Höhenfeldes."""
    return sum(heights[index] for index, is_active in enumerate(active)
               if is_active) * cell_area


def _sand_info(state, total_volume, friction, scatter, plate_distance,
               resolution, hole_count, warning_messages):
    """Baut den Statusbericht für den Grasshopper-Ausgang Info."""
    top_volume = _sand_volume(
        state["top"], state["active"], state["cell_area"]
    )
    bottom_volume = _sand_volume(
        state["bottom"], state["active"], state["cell_area"]
    )
    highest_pile = max(
        (state["bottom"][index] for index in state["active_indices"]),
        default=0.0
    )
    angle = math.degrees(math.atan(state["slope_limit"]))
    sigma = scatter * plate_distance
    cell_counts = [
        "{}:{}".format(index, len(cells))
        for index, cells in enumerate(state["hole_cells"])
        if cells
    ]
    if cell_counts:
        hole_text = ", ".join(cell_counts)
    else:
        hole_text = "keine belegten Löcher"

    percent = 100.0 * bottom_volume / total_volume
    parts = [
        "Iteration: {}".format(state["iteration"]),
        "Volumen oben: {:.6g}".format(top_volume),
        "Volumen unten: {:.6g}".format(bottom_volume),
        "Anteil unten: {:.2f}%".format(percent),
        "Schüttwinkel: {:.2f}°".format(angle),
        "sigma: {:.6g}".format(sigma),
        "Höchster Haufen: {:.6g}".format(highest_pile),
        "Löcher (Index:Zellen): {}".format(hole_text),
        "Rasterauflösung: {:.6g}".format(resolution),
    ]
    if hole_count == 0:
        parts.append("Keine Löcher: Es rieselt kein Sand durch.")
    if state["ignored_holes"]:
        parts.append(
            "Ignorierte ungültige/nicht koplanare Löcher: {}".format(
                ", ".join(str(index) for index in state["ignored_holes"])
            )
        )
    parts.extend(warning_messages)
    return " | ".join(parts)


def simulate_sand(
    Tick=None,
    Reset=False,
    TopPlate=None,
    Holes=None,
    SandVolume=1.0,
    PlateDistance=10.0,
    Friction=0.65,
    Scatter=0.05,
    Resolution=0.5,
    StepsPerTick=5,
    Iterations=2000,
    Key="sand_sim",
):
    """
    Simuliert deterministisch Sand, der durch Löcher auf eine untere Platte rieselt.

    Parameter
    ---------
    Tick : beliebig
        Trigger-Eingang; wird nur verwendet, um Grasshopper neu berechnen zu lassen.
    Reset : bool
        Eine steigende Flanke setzt den Zustand zurück. In diesem Aufruf wird
        noch nicht iteriert; danach läuft die Simulation beim nächsten Tick weiter.
    TopPlate : Rhino.Geometry.Curve
        Geschlossene, ebene Kurve als Umriss beider Platten.
    Holes : Liste von Rhino.Geometry.Curve
        Geschlossene, koplanare Kurven der Löcher.
    SandVolume : float
        Anfängliches Sandvolumen auf der oberen Platte.
    PlateDistance : float
        Abstand der Platten entgegen der Normalen von TopPlate.
    Friction : float
        Reibungsparameter; Schüttwinkel ist atan(Friction).
    Scatter : float
        Streuung pro Längeneinheit Fallhöhe.
    Resolution : float
        Kantenlänge einer quadratischen Rasterzelle.
    StepsPerTick : int
        Maximale Iterationszahl pro Grasshopper-Aufruf.
    Iterations : int
        Obergrenze für die Gesamtzahl an Iterationen.
    Key : str
        Eigenständiger Schlüssel in scriptcontext.sticky.

    Returns
    -------
    tuple
        (TopMesh, BottomMesh, Streams, Done, Info)
        TopMesh ist ein geschlossenes Volumen, das am Umriss und an den
        Löchern der oberen Platte beschnitten wird.
    """
    holes = [] if Holes is None else list(Holes)
    try:
        sand_volume = float(SandVolume)
        plate_distance = float(PlateDistance)
        friction = float(Friction)
        scatter = float(Scatter)
        resolution = float(Resolution)
        steps_per_tick = int(StepsPerTick)
        max_iterations = int(Iterations)
    except (TypeError, ValueError):
        return _sand_empty_result(
            "Fehler: Zahlenwerte und Iterationsgrenzen sind ungültig."
        )

    numeric_values = (
        sand_volume, plate_distance, friction, scatter, resolution
    )
    if not all(math.isfinite(value) for value in numeric_values):
        return _sand_empty_result("Fehler: Zahlenwerte müssen endlich sein.")
    if sand_volume <= 0.0:
        return _sand_empty_result("Fehler: SandVolume muss größer als 0 sein.")
    if plate_distance <= 0.0:
        return _sand_empty_result("Fehler: PlateDistance muss größer als 0 sein.")
    if resolution <= 0.0:
        return _sand_empty_result("Fehler: Resolution muss größer als 0 sein.")
    if friction <= 0.0:
        return _sand_empty_result("Fehler: Friction muss größer als 0 sein.")
    if scatter < 0.0:
        return _sand_empty_result("Fehler: Scatter darf nicht negativ sein.")
    if not math.isfinite(scatter * plate_distance):
        return _sand_empty_result(
            "Fehler: Scatter und PlateDistance ergeben einen ungültigen sigma-Wert."
        )
    if steps_per_tick < 1:
        return _sand_empty_result("Fehler: StepsPerTick muss mindestens 1 sein.")
    if max_iterations < 1:
        return _sand_empty_result("Fehler: Iterations muss mindestens 1 sein.")
    if not isinstance(Key, str) or not Key:
        return _sand_empty_result("Fehler: Key muss ein nichtleerer Text sein.")

    tolerance = 0.001
    if sc.doc is not None:
        tolerance = sc.doc.ModelAbsoluteTolerance
    try:
        signature = _sand_inputs_signature(
            TopPlate, holes, sand_volume, plate_distance, friction,
            scatter, resolution
        )
    except (AttributeError, TypeError, ValueError):
        return _sand_empty_result(
            "Fehler: TopPlate und Holes müssen gültige Rhino-Kurven sein."
        )

    sticky_key = Key
    state_record = sc.sticky.get(sticky_key)
    reset_pressed = bool(Reset)
    reset_was_pressed = (
        state_record.get("reset_input", False)
        if state_record is not None else False
    )
    reset_clicked = reset_pressed and not reset_was_pressed
    saved_state = (
        state_record.get("state", {})
        if state_record is not None else {}
    )
    required_state_keys = (
        "plate_curve", "hole_curves", "hole_cells", "slope_limit",
        "initial_height",
        "tolerance", "solver_version",
    )
    state_is_current = (
        isinstance(saved_state, dict)
        and all(key in saved_state for key in required_state_keys)
        and saved_state.get("solver_version") == 7
    )
    restart = (
        reset_clicked
        or state_record is None
        or not state_is_current
        or "signature" not in state_record
        or state_record["signature"] != signature
    )
    if restart:
        try:
            state = _sand_prepare(
                TopPlate, holes, sand_volume, plate_distance, friction,
                scatter, resolution, tolerance
            )
        except (AttributeError, TypeError, ValueError, IndexError) as error:
            return _sand_empty_result("Fehler: {}".format(error))
        state_record = {
            "signature": signature,
            "state": state,
            "reset_input": reset_pressed,
        }
        sc.sticky[sticky_key] = state_record
    else:
        state = state_record["state"]
        state_record["reset_input"] = reset_pressed

    sigma = scatter * plate_distance
    kernel = _sand_make_kernel(sigma, resolution)
    maximum_difference = state["slope_limit"] * resolution
    warning_messages = []
    if len(state["active_indices"]) > 40000:
        warning_messages.append(
            "Warnung: Mehr als 40000 aktive Zellen; Resolution vergrößern."
        )

    total_sand = sand_volume
    convergence_limit = 1e-6 * total_sand
    for unused_step in range(steps_per_tick):
        if reset_clicked:
            break
        if state["done"] or state["iteration"] >= max_iterations:
            state["done"] = True
            break
        moved_volume = _sand_iteration(
            state, kernel, maximum_difference
        )
        if moved_volume < convergence_limit:
            state["done"] = True
        if state["iteration"] >= max_iterations:
            state["done"] = True

    sc.sticky[sticky_key] = state_record
    top_mesh = _sand_make_mesh(state, state["top"], 0.0, True)
    bottom_mesh = _sand_make_mesh(
        state, state["bottom"], -plate_distance, False, only_sand=True
    )
    streams = _sand_make_streams(state, plate_distance)
    info = _sand_info(
        state, total_sand, friction, scatter, plate_distance,
        resolution, len(holes), warning_messages
    )
    return top_mesh, bottom_mesh, streams, state["done"], info
