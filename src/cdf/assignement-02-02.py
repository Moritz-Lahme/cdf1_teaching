"""
Assignment 02-02: connected two-tile Truchet floor pattern.
"""

import math
import random
import System.Drawing

import Rhino.Geometry as rg


def create_connected_truchet(
    base_point=None,
    x_count=10,
    y_count=10,
    spacing=1.0,
    weight_a=50,
    weight_b=50,
    seed=0,
):
    """
    Create individual arcs and grid lines for a weighted binary Truchet pattern.
    """
    if base_point is None:
        base_point = rg.Point3d(0.0, 0.0, 0.0)
    elif hasattr(base_point, "X") and hasattr(base_point, "Y") and hasattr(base_point, "Z"):
        base_point = rg.Point3d(
            float(base_point.X),
            float(base_point.Y),
            float(base_point.Z),
        )
    else:
        raise TypeError("base_point must be a Rhino Point3d.")

    x_count = max(1, int(x_count))
    y_count = max(1, int(y_count))
    spacing = float(spacing)
    weight_a = float(weight_a)
    weight_b = float(weight_b)

    if spacing <= 0:
        raise ValueError("spacing must be greater than zero.")
    if weight_a < 0 or weight_b < 0:
        raise ValueError("weights must not be negative.")
    if weight_a + weight_b <= 0:
        raise ValueError("at least one weight must be greater than zero.")

    if isinstance(seed, (list, tuple)):
        seed = seed[0] if seed else 0

    rng = random.Random(int(seed))
    cell_count = x_count * y_count
    total_weight = weight_a + weight_b
    exact_counts = [
        cell_count * weight_a / total_weight,
        cell_count * weight_b / total_weight,
    ]
    counts = [int(value) for value in exact_counts]
    remaining = cell_count - sum(counts)
    remainder_order = sorted(
        range(2),
        key=lambda index: exact_counts[index] - counts[index],
        reverse=True,
    )
    for index in remainder_order[:remaining]:
        counts[index] += 1

    assignments = []
    for orientation, count in enumerate(counts):
        assignments.extend([orientation] * count)
    rng.shuffle(assignments)

    radius = spacing * 0.5
    arcs = []
    orientations = []
    grid_lines = []

    def make_arc(center, start_angle, end_angle):
        start = rg.Point3d(
            center.X + radius * math.cos(start_angle),
            center.Y + radius * math.sin(start_angle),
            center.Z,
        )
        middle_angle = (start_angle + end_angle) * 0.5
        middle = rg.Point3d(
            center.X + radius * math.cos(middle_angle),
            center.Y + radius * math.sin(middle_angle),
            center.Z,
        )
        end = rg.Point3d(
            center.X + radius * math.cos(end_angle),
            center.Y + radius * math.sin(end_angle),
            center.Z,
        )
        return rg.Arc(start, middle, end).ToNurbsCurve()

    for row in range(y_count + 1):
        y = base_point.Y + row * spacing
        grid_lines.append(
            rg.LineCurve(
                rg.Point3d(base_point.X, y, base_point.Z),
                rg.Point3d(base_point.X + x_count * spacing, y, base_point.Z),
            )
        )

    for column in range(x_count + 1):
        x = base_point.X + column * spacing
        grid_lines.append(
            rg.LineCurve(
                rg.Point3d(x, base_point.Y, base_point.Z),
                rg.Point3d(x, base_point.Y + y_count * spacing, base_point.Z),
            )
        )

    for row in range(y_count):
        for column in range(x_count):
            x0 = base_point.X + column * spacing
            y0 = base_point.Y + row * spacing
            lower_left = rg.Point3d(x0, y0, base_point.Z)
            lower_right = rg.Point3d(x0 + spacing, y0, base_point.Z)
            upper_left = rg.Point3d(x0, y0 + spacing, base_point.Z)
            upper_right = rg.Point3d(x0 + spacing, y0 + spacing, base_point.Z)

            orientation = assignments[row * x_count + column]
            orientations.append(orientation)

            if orientation == 0:
                arcs.append(make_arc(lower_left, 0.0, math.pi * 0.5))
                arcs.append(make_arc(upper_right, math.pi, math.pi * 1.5))
            else:
                arcs.append(make_arc(upper_left, math.pi * 1.5, math.pi * 2.0))
                arcs.append(make_arc(lower_right, math.pi * 0.5, math.pi))

    return arcs, orientations, grid_lines


def create_joined_face_pattern(
    base_point=None,
    x_count=10,
    y_count=10,
    spacing=1.0,
    weight_a=50,
    weight_b=50,
    seed=0,
    fill_color=(30, 150, 220),
):
    """
    Join arcs, close planar faces, and return the colored alternating regions.
    """
    arcs, _, _ = create_connected_truchet(
        base_point=base_point,
        x_count=x_count,
        y_count=y_count,
        spacing=spacing,
        weight_a=weight_a,
        weight_b=weight_b,
        seed=seed,
    )

    if base_point is None:
        base_point = rg.Point3d(0.0, 0.0, 0.0)
    elif hasattr(base_point, "X") and hasattr(base_point, "Y") and hasattr(base_point, "Z"):
        base_point = rg.Point3d(
            float(base_point.X),
            float(base_point.Y),
            float(base_point.Z),
        )

    spacing = float(spacing)
    x_count = max(1, int(x_count))
    y_count = max(1, int(y_count))
    tolerance = 0.001

    joined_curves = rg.Curve.JoinCurves(arcs, tolerance)
    if not joined_curves:
        joined_curves = []

    outline = rg.PolylineCurve([
        rg.Point3d(base_point.X, base_point.Y, base_point.Z),
        rg.Point3d(base_point.X + x_count * spacing, base_point.Y, base_point.Z),
        rg.Point3d(base_point.X + x_count * spacing, base_point.Y + y_count * spacing, base_point.Z),
        rg.Point3d(base_point.X, base_point.Y + y_count * spacing, base_point.Z),
        rg.Point3d(base_point.X, base_point.Y, base_point.Z),
    ])

    face_breps = rg.Brep.CreatePlanarBreps(
        [outline] + list(arcs),
        tolerance,
    )
    if not face_breps:
        face_breps = []

    if hasattr(fill_color, "R") and hasattr(fill_color, "G") and hasattr(fill_color, "B"):
        fill_rgb = (
            int(fill_color.R),
            int(fill_color.G),
            int(fill_color.B),
        )
    elif isinstance(fill_color, (list, tuple)) and len(fill_color) >= 3:
        fill_rgb = (
            int(max(0, min(255, fill_color[0]))),
            int(max(0, min(255, fill_color[1]))),
            int(max(0, min(255, fill_color[2]))),
        )
    else:
        raise TypeError("fill_color must be a Rhino/Grasshopper Color or RGB tuple.")

    color = System.Drawing.Color.FromArgb(
        255,
        fill_rgb[0],
        fill_rgb[1],
        fill_rgb[2],
    )

    neighbors = [[] for _ in range(len(face_breps))]
    edge_faces = {}

    for face_index, brep in enumerate(face_breps):
        for edge in brep.Edges:
            curve = edge.DuplicateCurve()
            domain = curve.Domain
            middle = curve.PointAt((domain.T0 + domain.T1) * 0.5)
            key = (
                round(middle.X, 5),
                round(middle.Y, 5),
                round(middle.Z, 5),
            )
            edge_faces.setdefault(key, []).append(face_index)

    for face_indices in edge_faces.values():
        unique_indices = list(set(face_indices))
        for face_index in unique_indices:
            for neighbor in unique_indices:
                if neighbor != face_index and neighbor not in neighbors[face_index]:
                    neighbors[face_index].append(neighbor)

    face_colors = [-1] * len(face_breps)
    for start in range(len(face_breps)):
        if face_colors[start] >= 0:
            continue
        face_colors[start] = 0
        stack = [start]
        while stack:
            current = stack.pop()
            wanted = 1 - face_colors[current]
            for neighbor in neighbors[current]:
                if face_colors[neighbor] < 0:
                    face_colors[neighbor] = wanted
                    stack.append(neighbor)

    filled_faces = []
    for face_index, brep in enumerate(face_breps):
        if face_colors[face_index] != 0:
            continue
        mesh_parts = rg.Mesh.CreateFromBrep(
            brep,
            rg.MeshingParameters.Default,
        )
        for mesh in mesh_parts:
            mesh.VertexColors.CreateMonotoneMesh(color)
            mesh.Normals.ComputeNormals()
            mesh.UnifyNormals()
            filled_faces.append(mesh)

    return joined_curves, outline, filled_faces, face_breps
