"""
Self-contained differential-growth lotus logic.
"""

import math
import random

import Rhino.Geometry as rg


def _flatten(value):
    if value is None:
        return []
    if hasattr(value, "Value"):
        value = value.Value
    if hasattr(value, "Branches"):
        flattened = []
        for branch in value.Branches:
            flattened.extend(_flatten(branch))
        return flattened
    if isinstance(value, (list, tuple)):
        flattened = []
        for item in value:
            flattened.extend(_flatten(item))
        return flattened
    return [value]


def _line_geometry(value):
    if hasattr(value, "Geometry"):
        value = value.Geometry
    if isinstance(value, rg.LineCurve):
        return value.Line
    if isinstance(value, rg.Curve):
        return rg.Line(value.PointAtStart, value.PointAtEnd)
    if hasattr(value, "From") and hasattr(value, "To"):
        return value
    return None


def lotus_logic(
    center=None,
    plane=None,
    first_row_count=5,
    count_increase=5,
    row_count=4,
    line_length=8.0,
    open_amount=1.0,
    iterations=100,
    seed=1,
):
    """
    Grow lotus-like lines with differential growth.

    All rows share the same center point. New points grow toward target rings,
    then spring forces and collision forces relax their positions.
    """
    if center is None:
        center = rg.Point3d(0, 0, 0)
    elif hasattr(center, "X") and hasattr(center, "Y") and hasattr(center, "Z"):
        center = rg.Point3d(float(center.X), float(center.Y), float(center.Z))
    else:
        raise TypeError("center must be a Rhino Point3d")

    if plane is None:
        plane = rg.Plane.WorldXY

    first_row_count = max(1, int(first_row_count))
    count_increase = max(0, int(count_increase))
    row_count = max(0, int(row_count))
    line_length = max(0.0, float(line_length))
    open_amount = max(0.0, min(1.0, float(open_amount)))
    iterations = max(0, int(iterations))
    rng = random.Random(seed)

    lines = []
    if row_count == 0:
        return lines

    points = [[float(center.X), float(center.Y), float(center.Z)]]
    fixed = [True]
    springs = []
    collision_distance = max(line_length * 0.08, 0.1)

    def add_spring(i, j, rest, stiffness):
        springs.append((i, j, rest, stiffness))

    def relax(steps):
        for _ in range(steps):
            for i, j, rest, stiffness in springs:
                a = points[i]
                b = points[j]
                dx = b[0] - a[0]
                dy = b[1] - a[1]
                dz = b[2] - a[2]
                distance = math.sqrt(dx * dx + dy * dy + dz * dz)
                if distance < 1e-9:
                    continue

                move = stiffness * (distance - rest) / distance
                if fixed[i] and fixed[j]:
                    continue
                if fixed[i]:
                    b[0] -= dx * move
                    b[1] -= dy * move
                    b[2] -= dz * move
                elif fixed[j]:
                    a[0] += dx * move
                    a[1] += dy * move
                    a[2] += dz * move
                else:
                    move *= 0.5
                    a[0] += dx * move
                    a[1] += dy * move
                    a[2] += dz * move
                    b[0] -= dx * move
                    b[1] -= dy * move
                    b[2] -= dz * move

            grid = {}
            for index, point in enumerate(points):
                key = (
                    int(math.floor(point[0] / collision_distance)),
                    int(math.floor(point[1] / collision_distance)),
                    int(math.floor(point[2] / collision_distance)),
                )
                grid.setdefault(key, []).append(index)

            for (cx, cy, cz), members in grid.items():
                for ox in (-1, 0, 1):
                    for oy in (-1, 0, 1):
                        for oz in (-1, 0, 1):
                            others = grid.get((cx + ox, cy + oy, cz + oz))
                            if not others:
                                continue
                            for i in members:
                                for j in others:
                                    if j <= i or (fixed[i] and fixed[j]):
                                        continue
                                    a = points[i]
                                    b = points[j]
                                    dx = b[0] - a[0]
                                    dy = b[1] - a[1]
                                    dz = b[2] - a[2]
                                    d2 = dx * dx + dy * dy + dz * dz
                                    if d2 >= collision_distance * collision_distance:
                                        continue
                                    if d2 < 1e-12:
                                        dx, dy, dz = 1e-6, 0.0, 0.0
                                        d2 = dx * dx

                                    distance = math.sqrt(d2)
                                    push = (
                                        (collision_distance - distance)
                                        / distance
                                        * 0.5
                                    )
                                    if fixed[i]:
                                        b[0] += dx * push
                                        b[1] += dy * push
                                        b[2] += dz * push
                                    elif fixed[j]:
                                        a[0] -= dx * push
                                        a[1] -= dy * push
                                        a[2] -= dz * push
                                    else:
                                        push *= 0.5
                                        a[0] -= dx * push
                                        a[1] -= dy * push
                                        a[2] -= dz * push
                                        b[0] += dx * push
                                        b[1] += dy * push
                                        b[2] += dz * push

            center_x = float(center.X)
            center_y = float(center.Y)
            center_z = float(center.Z)
            for index in range(1, len(points)):
                dx = points[index][0] - center_x
                dy = points[index][1] - center_y
                dz = points[index][2] - center_z
                distance = math.sqrt(dx * dx + dy * dy + dz * dz)
                if distance > 1e-9:
                    scale = line_length / distance
                    points[index][0] = center_x + dx * scale
                    points[index][1] = center_y + dy * scale
                    points[index][2] = center_z + dz * scale

    previous_row = []

    for row_index in range(row_count):
        row_fraction = (row_index + 1) / float(row_count)
        line_count = first_row_count + row_index * count_increase
        spacing = 360.0 / line_count
        stagger = spacing * 0.5 if row_index % 2 else 0.0
        row_offset = stagger * open_amount

        tilt_angle = math.radians(90.0 * open_amount * row_fraction)
        radial_distance = line_length * math.sin(tilt_angle)
        vertical_distance = line_length * math.cos(tilt_angle)
        target_length = line_length
        circumferential_spacing = (
            2.0 * math.pi * radial_distance / line_count
            if radial_distance > 0.0
            else collision_distance
        )

        current_row = []
        for line_index in range(line_count):
            angle = math.radians(line_index * spacing + row_offset)

            if first_row_count == 1 and row_index == 0:
                target_x = float(center.X)
                target_y = float(center.Y)
                target_z = (
                    float(center.Z)
                    + float(plane.ZAxis.Z) * line_length
                )
            else:
                target_x = (
                    float(center.X)
                    + float(plane.XAxis.X) * radial_distance * math.cos(angle)
                    + float(plane.YAxis.X) * radial_distance * math.sin(angle)
                )
                target_y = (
                    float(center.Y)
                    + float(plane.XAxis.Y) * radial_distance * math.cos(angle)
                    + float(plane.YAxis.Y) * radial_distance * math.sin(angle)
                )
                target_z = (
                    float(center.Z)
                    + float(plane.ZAxis.Z) * vertical_distance
                )

            point_index = len(points)
            points.append([target_x, target_y, target_z])
            fixed.append(False)
            current_row.append(point_index)

            add_spring(0, point_index, target_length, 0.75)
            if previous_row:
                parent_index = min(
                    len(previous_row) - 1,
                    int(line_index * len(previous_row) / line_count),
                )
                add_spring(
                    previous_row[parent_index],
                    point_index,
                    line_length / max(1, row_count),
                    0.25,
                )

        for line_index in range(line_count):
            next_index = (line_index + 1) % line_count
            add_spring(
                current_row[line_index],
                current_row[next_index],
                max(circumferential_spacing, 0.1),
                0.8,
            )

        relax(iterations)

        for point_index in current_row:
            end_point = rg.Point3d(
                points[point_index][0],
                points[point_index][1],
                points[point_index][2],
            )
            lines.append(rg.Line(center, end_point))

        previous_row = current_row

    return lines


def create_lotus_petals(
    lines,
    petal_width=3.0,
    petal_thickness=0.35,
    tip_curl=0.8,
    length_segments=10,
    width_segments=6,
):
    """
    Build one natural lotus-petal mesh for each growth line.

    lines          : iterable of Rhino.Geometry.Line centerlines
    petal_width    : maximum width across the petal
    petal_thickness: lift of the side margins
    tip_curl       : upward curl at the tip
    length_segments: subdivisions along each petal
    width_segments : subdivisions across each petal

    Returns:
        list[Rhino.Geometry.Mesh]
    """
    if lines is None:
        return []

    line_items = _flatten(lines)
    length_segments = max(2, int(length_segments))
    width_segments = max(2, int(width_segments))
    petal_width = max(0.001, float(petal_width))
    petal_thickness = max(0.0, float(petal_thickness))
    tip_curl = float(tip_curl)

    meshes = []

    for line_value in line_items:
        line = _line_geometry(line_value)
        if line is None:
            continue

        start = line.From
        end = line.To
        direction = rg.Vector3d(end - start)
        length = direction.Length
        if length < 1e-9:
            continue
        direction.Unitize()

        reference = rg.Vector3d(0.0, 0.0, 1.0)
        if abs(direction.X * reference.X + direction.Y * reference.Y + direction.Z * reference.Z) > 0.9:
            reference = rg.Vector3d(0.0, 1.0, 0.0)

        side = rg.Vector3d.CrossProduct(direction, reference)
        if side.Length < 1e-9:
            side = rg.Vector3d.CrossProduct(direction, rg.Vector3d(0.0, 1.0, 0.0))
        side.Unitize()
        normal = rg.Vector3d.CrossProduct(side, direction)
        normal.Unitize()

        mesh = rg.Mesh()
        section_indices = []

        for length_index in range(length_segments + 1):
            t = length_index / float(length_segments)
            section_point = rg.Point3d(start)
            section_point += direction * (length * t)
            section_indices.append([])

            width_profile = math.sin(math.pi * t) ** 0.75
            width_profile *= 0.75 + 0.25 * (1.0 - t)
            half_width = petal_width * 0.5 * max(0.025, width_profile)

            curl_offset = tip_curl * t * t * t
            margin_lift = petal_thickness * math.sin(math.pi * t)

            for width_index in range(width_segments + 1):
                u = width_index / float(width_segments)
                side_fraction = 2.0 * u - 1.0

                ridge_shape = side_fraction * side_fraction
                point = rg.Point3d(section_point)
                point += side * (half_width * side_fraction)
                point += normal * (
                    margin_lift * ridge_shape
                    + curl_offset
                )
                section_indices[-1].append(mesh.Vertices.Add(point))

        for length_index in range(length_segments):
            for width_index in range(width_segments):
                a = section_indices[length_index][width_index]
                b = section_indices[length_index][width_index + 1]
                c = section_indices[length_index + 1][width_index]
                d = section_indices[length_index + 1][width_index + 1]
                mesh.Faces.AddFace(a, c, d)
                mesh.Faces.AddFace(a, d, b)

        base_center = rg.Point3d(start)
        base_center += normal * (petal_thickness * 0.15)
        base_index = mesh.Vertices.Add(base_center)
        for width_index in range(width_segments):
            mesh.Faces.AddFace(
                base_index,
                section_indices[0][width_index],
                section_indices[0][width_index + 1],
            )

        tip_center = rg.Point3d(end)
        tip_center += normal * tip_curl
        tip_index = mesh.Vertices.Add(tip_center)
        last_section = section_indices[-1]
        for width_index in range(width_segments):
            mesh.Faces.AddFace(
                tip_index,
                last_section[width_index + 1],
                last_section[width_index],
            )

        mesh.Faces.CullDegenerateFaces()
        mesh.Vertices.CullUnused()
        mesh.Normals.ComputeNormals()
        mesh.UnifyNormals()
        mesh.Compact()
        meshes.append(mesh)

    return meshes


def color_lotus_petals(
    petals,
    lines=None,
    tip_color=(235, 75, 125),
    middle_color=(255, 190, 205),
    base_color=(255, 238, 205),
    margin_strength=0.18,
    variation=0.06,
    seed=1,
):
    """
    Apply a natural lotus-petal color pattern to a list of meshes.

    petals        : iterable of Rhino.Geometry.Mesh
    lines         : matching lotus centerlines; strongly improves tip/base mapping
    tip_color     : RGB triplet or System.Drawing.Color
    middle_color  : RGB triplet or System.Drawing.Color
    base_color    : RGB triplet or System.Drawing.Color
    margin_strength: amount of edge pale-lightening, from 0.0 to 1.0
    variation     : subtle deterministic irregularity, from 0.0 to 1.0
    seed          : deterministic variation seed

    Returns:
        the input meshes, with vertex colors assigned
    """
    if petals is None:
        return []

    def to_rgb(value, fallback):
        if hasattr(value, "R") and hasattr(value, "G") and hasattr(value, "B"):
            return (
                max(0, min(255, int(value.R))),
                max(0, min(255, int(value.G))),
                max(0, min(255, int(value.B))),
            )
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            return tuple(
                max(0, min(255, int(component)))
                for component in value[:3]
            )
        return fallback

    def mix(first, second, amount):
        amount = max(0.0, min(1.0, float(amount)))
        return tuple(
            int(round(first[index] * (1.0 - amount) + second[index] * amount))
            for index in range(3)
        )

    import System.Drawing

    tip_rgb = to_rgb(tip_color, (235, 75, 125))
    middle_rgb = to_rgb(middle_color, (255, 190, 205))
    base_rgb = to_rgb(base_color, (255, 238, 205))
    margin_strength = max(0.0, min(1.0, float(margin_strength)))
    variation = max(0.0, min(1.0, float(variation)))
    seed = int(seed)

    mesh_items = _flatten(petals)
    line_items = _flatten(lines)
    colored_meshes = []

    for mesh_index, mesh in enumerate(mesh_items):
        if not hasattr(mesh, "Vertices"):
            continue
        if mesh.Vertices.Count == 0:
            continue

        start = None
        end = None

        if mesh_index < len(line_items):
            line = _line_geometry(line_items[mesh_index])
            if hasattr(line, "From") and hasattr(line, "To"):
                start = rg.Point3d(line.From)
                end = rg.Point3d(line.To)

        if start is None:
            bounding_box = mesh.GetBoundingBox(True)
            start = bounding_box.Min
            end = bounding_box.Max

        direction = rg.Vector3d(end - start)
        length_squared = direction * direction
        if length_squared < 1e-12:
            bounding_box = mesh.GetBoundingBox(True)
            start = bounding_box.Min
            end = bounding_box.Max
            direction = rg.Vector3d(end - start)
            length_squared = direction * direction
        if length_squared < 1e-12:
            colored_meshes.append(mesh)
            continue

        vertices = [mesh.Vertices[index] for index in range(mesh.Vertices.Count)]
        perpendicular_distances = []

        for point in vertices:
            offset = rg.Vector3d(point - start)
            axial = (offset * direction) / length_squared
            axial_point = rg.Point3d(start)
            axial_point += direction * axial
            perpendicular = rg.Point3d(point) - axial_point
            perpendicular_distances.append(perpendicular.Length)

        maximum_cross_distance = max(perpendicular_distances)
        if maximum_cross_distance < 1e-9:
            maximum_cross_distance = 1.0

        mesh.VertexColors.Clear()

        for vertex_index, point in enumerate(vertices):
            offset = rg.Vector3d(point - start)
            t = (offset * direction) / length_squared
            t = max(0.0, min(1.0, float(t)))

            if t < 0.55:
                rgb = mix(base_rgb, middle_rgb, t / 0.55)
            else:
                rgb = mix(middle_rgb, tip_rgb, (t - 0.55) / 0.45)

            margin = perpendicular_distances[vertex_index] / maximum_cross_distance

            pale_edge = (255, 238, 225)
            rgb = mix(rgb, pale_edge, margin_strength * margin)

            hash_value = (
                vertex_index * 0.61803398875
                + t * 1.913
                + mesh_index * 0.731
                + seed * 0.137
            )
            noise = hash_value * 12.9898
            noise = (noise - int(noise)) * 43758.5453
            noise = (noise - int(noise)) * 2.0 - 1.0
            streak = math.sin(t * math.pi * 6.0 + margin * math.pi) * 0.35
            irregularity = (noise + streak) * variation

            rgb = tuple(
                max(0, min(255, int(round(component * (1.0 + irregularity)))))
                for component in rgb
            )

            color = System.Drawing.Color.FromArgb(
                255,
                rgb[0],
                rgb[1],
                rgb[2],
            )
            mesh.VertexColors.Add(color)

        colored_meshes.append(mesh)

    return colored_meshes


