"""
Geometry basics -- reusable Rhino.Geometry functions for Grasshopper.

Adding a new function with Copilot
-----------------------------------
1. Open this file and select this chat model, then ask Copilot something like:
   "Add a function here, all in Rhino geometry, that builds a <your shape/idea>.
   Follow the same style as create_cone / create_fractal_tree (defaults for
   optional inputs, a docstring listing params, return a Rhino.Geometry object)."
2. Once the function is added, ask Copilot:
   "Give me the Python code to use this function in a Grasshopper GHPython 3
   component, importing it from computational_design_and_fabrication."
3. Copy the snippet Copilot gives you into a GHPython component, wire up the
   inputs as sliders/panels, and set the output variable (e.g. `a`).
"""

import math
import Rhino.Geometry as rg
import random

def create_fractal_tree(
    base_point=None,
    base_plane=None,
    length=10.0,
    angle=25.0,
    length_factor=0.7,
    depth=8,
    branch_count=2,
):
    """
    Build a fractal (recursively branching) tree as a list of line segments.

    base_point    : Rhino.Geometry.Point3d -- start point of the trunk
    base_plane    : Rhino.Geometry.Plane   -- plane whose YAxis is the trunk
                     direction and ZAxis is the branching rotation axis
    length        : float -- trunk length
    angle         : float -- angle in degrees between sibling branches
    length_factor : float -- length multiplier applied at each new generation
    depth         : int   -- number of recursive branching generations
    branch_count  : int   -- number of branches spawned at each node

    Returns a list of Rhino.Geometry.Line.
    """
    if base_point is None:
        base_point = rg.Point3d(0, 0, 0)
    if base_plane is None:
        base_plane = rg.Plane.WorldXY

    lines = []

    def _grow(start, direction, branch_length, remaining_depth):
        if remaining_depth <= 0 or branch_length <= 1e-6:
            return

        end = start + direction * branch_length
        lines.append(rg.Line(start, end))

        if branch_count <= 1:
            offsets = [0.0]
        else:
            span = angle * (branch_count - 1)
            offsets = [-span / 2.0 + i * angle for i in range(branch_count)]

        for offset in offsets:
            rotated_direction = rg.Vector3d(direction)
            rotated_direction.Rotate(math.radians(offset), base_plane.ZAxis)
            _grow(end, rotated_direction, branch_length * length_factor, remaining_depth - 1)

    _grow(base_point, base_plane.YAxis, length, depth)

    return lines


def create_crochet_pseudosphere(
    rounds=4,
    first_round=12,
    increase=3,
    base_chain=4,
    stitch_width=1.0,
    stitch_height=2.0,
    iterations=150,
    seed=1,
    max_stitches=1500,
):
    """Build a crocheted hyperbolic form ("pseudosphere") as a mesh.

    The function follows the crochet pattern step by step:
      1. a small ring made of chain stitches,
      2. a first round of double crochets into the ring,
      3. more rounds, where every stitch gets `increase` new stitches.

    Each stitch is one mesh vertex. After every new round the stitches are
    relaxed like small springs: a stitch wants to keep its width and its
    height, and two stitches cannot be in the same place. Each round has more
    stitches than a flat circle has room for, so the surface has to ruffle.

    Params:
        rounds (int): Number of rounds worked into the ring. Default 4.
            Stitch count is multiplied by `increase` every round, so keep
            this low (5 rounds with increase 3 is already 972 stitches).
        first_round (int): Stitches in the first round. Default 12.
        increase (int): New stitches worked into each stitch. Default 3.
            1 gives a tube, 2 gives soft ruffles, 3 gives dense ruffles.
        base_chain (int): Chain stitches in the starting ring. Default 4.
            Only sets the size of the hole in the middle.
        stitch_width (float): Width of one stitch. Default 1.0.
        stitch_height (float): Height of one round. Default 2.0
            (a double crochet is about twice as tall as it is wide).
        iterations (int): Relaxation steps after each round. Default 150.
            More steps give a smoother result but take longer.
        seed (int): Seed for the small random offsets that let the surface
            ruffle. Same seed gives the same shape. Default 1.
        max_stitches (int): Safety limit on stitches in a single round.
            Rounds that would exceed it are skipped, so the form stops
            growing instead of freezing Rhino. Default 1500.

    Returns:
        Rhino.Geometry.Mesh: The crocheted surface. Each vertex is the top
        of one stitch, each ring of vertices is one round.
    """
    rng = random.Random(seed)

    points = []    # [x, y, z] of every stitch
    fixed = []     # True for stitches that must not move (the starting ring)
    springs = []   # (i, j, rest_length, stiffness)
    linked = set() # pairs joined by a spring, these are skipped in collision
    faces = []     # (a, b, c) vertex indices

    def add_spring(i, j, rest, stiffness):
        springs.append((i, j, rest, stiffness))
        linked.add((min(i, j), max(i, j)))

    # ------------------------------------------------------------------
    # 1 + 2. Starting ring (the joined chain). It stays fixed at the origin.
    # ------------------------------------------------------------------
    ring_radius = base_chain * stitch_width / (2.0 * math.pi)
    ring = []
    for i in range(first_round):
        angle = 2.0 * math.pi * i / first_round
        points.append([ring_radius * math.cos(angle),
                       ring_radius * math.sin(angle),
                       0.0])
        fixed.append(True)
        ring.append(i)

    # ------------------------------------------------------------------
    # Relaxation: springs keep stitch sizes, collisions keep stitches apart.
    # ------------------------------------------------------------------
    collision_distance = 0.9 * stitch_width

    def relax(steps):
        for _ in range(steps):
            # springs
            for i, j, rest, stiffness in springs:
                a = points[i]
                b = points[j]
                dx = b[0] - a[0]
                dy = b[1] - a[1]
                dz = b[2] - a[2]
                length = math.sqrt(dx * dx + dy * dy + dz * dz)
                if length < 1e-9:
                    continue
                move = stiffness * (length - rest) / length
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

            # collisions: sort stitches into a grid, compare only neighbours
            cell = collision_distance
            grid = {}
            for index, p in enumerate(points):
                key = (int(math.floor(p[0] / cell)),
                       int(math.floor(p[1] / cell)),
                       int(math.floor(p[2] / cell)))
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
                                    if j <= i:
                                        continue
                                    if fixed[i] and fixed[j]:
                                        continue
                                    if (i, j) in linked:
                                        continue
                                    a = points[i]
                                    b = points[j]
                                    dx = b[0] - a[0]
                                    dy = b[1] - a[1]
                                    dz = b[2] - a[2]
                                    d2 = dx * dx + dy * dy + dz * dz
                                    if d2 >= cell * cell or d2 < 1e-12:
                                        continue
                                    dist = math.sqrt(d2)
                                    push = (cell - dist) / dist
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

    # ------------------------------------------------------------------
    # 3 + 4. Work the rounds. Round 1 puts one stitch on each ring position,
    # every later round puts `increase` stitches into each stitch.
    # ------------------------------------------------------------------
    grow_from = {}  # stitch index -> index of the stitch it was worked into

    for round_index in range(rounds):
        per_stitch = 1 if round_index == 0 else increase
        if len(ring) * per_stitch > max_stitches:
            break  # next round would be too big, stop at the last one that fits
        new_ring = []
        children_of = []

        for parent in ring:
            p = points[parent]

            # growth direction: continue the line from grandparent to parent
            if parent in grow_from:
                g = points[grow_from[parent]]
                direction = [p[0] - g[0], p[1] - g[1], p[2] - g[2]]
            else:
                direction = [p[0], p[1], 0.0]
            size = math.sqrt(sum(c * c for c in direction)) or 1.0
            direction = [c / size for c in direction]

            children = []
            for _ in range(per_stitch):
                jitter = 0.3 * stitch_width
                points.append([
                    p[0] + direction[0] * stitch_height + rng.uniform(-jitter, jitter),
                    p[1] + direction[1] * stitch_height + rng.uniform(-jitter, jitter),
                    p[2] + direction[2] * stitch_height + rng.uniform(-jitter, jitter),
                ])
                fixed.append(False)
                child = len(points) - 1
                grow_from[child] = parent
                children.append(child)
                new_ring.append(child)
                # the post of the stitch
                add_spring(parent, child, stitch_height, 1.0)
            children_of.append(children)

        count = len(new_ring)
        for k in range(count):
            # top of the round: every stitch is one stitch_width wide
            add_spring(new_ring[k], new_ring[(k + 1) % count], stitch_width, 1.0)
            # weak spring to the stitch after next, keeps the round smooth
            if count > 4:
                add_spring(new_ring[k], new_ring[(k + 2) % count],
                           2.0 * stitch_width, 0.15)

        # faces between the old round and the new round
        parents = len(ring)
        for j in range(parents):
            children = children_of[j]
            next_parent = ring[(j + 1) % parents]
            next_child = children_of[(j + 1) % parents][0]
            for k in range(len(children) - 1):
                faces.append((ring[j], children[k], children[k + 1]))
            faces.append((ring[j], children[-1], next_child))
            faces.append((ring[j], next_child, next_parent))

        ring = new_ring
        relax(iterations)

    # ------------------------------------------------------------------
    # Build the Rhino mesh
    # ------------------------------------------------------------------
    mesh = rg.Mesh()
    for p in points:
        mesh.Vertices.Add(p[0], p[1], p[2])
    for a, b, c in faces:
        mesh.Faces.AddFace(a, b, c)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


# ======================================================================
# Tangent sphere growth
# ======================================================================


def random_unit_vector():
    """Return a random direction on the unit sphere."""
    z = random.uniform(-1.0, 1.0)
    t = random.uniform(0.0, 2.0 * math.pi)
    r = math.sqrt(1.0 - z * z)
    return rg.Vector3d(r * math.cos(t), r * math.sin(t), z)


def rotate_vector(v, axis, angle_rad):
    """Rotate vector v around axis by angle (radians).

    Params:
        v (Rhino.Geometry.Vector3d): Vector to rotate. It is not changed.
        axis (Rhino.Geometry.Vector3d): Rotation axis.
        angle_rad (float): Rotation angle in radians.

    Returns:
        Rhino.Geometry.Vector3d: The rotated copy of v.
    """
    # 1.1 -- copy the input vector and the axis
    vv = rg.Vector3d(v)
    ax = rg.Vector3d(axis)

    # 1.2 -- the axis must be unit length
    ax.Unitize()

    # 1.3 -- build a Rhino rotation transform around the world origin
    xform = rg.Transform.Rotation(
        angle_rad,
        ax,
        rg.Point3d.Origin,
    )

    # 1.4 -- apply the transform to the vector (in place)
    vv.Transform(xform)

    return vv


def random_deflect(dir_vec, angle_max):
    """Deflect a direction vector by a random small rotation.

    Idea:
      - build a plane perpendicular to the direction,
      - pick a random axis in that plane,
      - rotate by a random angle up to angle_max.

    Params:
        dir_vec (Rhino.Geometry.Vector3d): Direction to deflect.
        angle_max (float): Largest deflection angle in radians.

    Returns:
        Rhino.Geometry.Vector3d: The deflected direction.
    """
    # 1.5 -- copy and unitize the incoming direction
    d = rg.Vector3d(dir_vec)
    d.Unitize()

    # choose a helper vector that is not (nearly) parallel to d
    helper = rg.Vector3d(0, 0, 1)
    if abs(rg.Vector3d.Multiply(d, helper)) > 0.95:
        helper = rg.Vector3d(0, 1, 0)

    # 1.6 -- build a perpendicular frame U, V around d
    U = rg.Vector3d.CrossProduct(d, helper)
    U.Unitize()
    V = rg.Vector3d.CrossProduct(d, U)
    V.Unitize()

    # 1.7 -- pick a random axis in the perpendicular plane
    phi = random.uniform(0.0, 2.0 * math.pi)
    axis = U * math.cos(phi) + V * math.sin(phi)

    # 1.8 -- rotate by a random angle up to angle_max
    ang = random.uniform(0.0, angle_max)
    return rotate_vector(d, axis, ang)


def cell_key(pt, cs):
    """Map a 3D point to a grid cell index (ix, iy, iz) for cell size cs."""
    return (
        int(math.floor(pt.X / cs)),
        int(math.floor(pt.Y / cs)),
        int(math.floor(pt.Z / cs)),
    )


def neighbor_keys(k):
    """Yield the 27 cell keys around and including cell k (3x3x3)."""
    x, y, z = k
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                yield (x + dx, y + dy, z + dz)


def can_place_tangent(center, r_child, grid, cs, eps=1e-6):
    """Check whether a sphere can be placed without overlapping others.

    Touching is allowed, overlapping is not. Two spheres overlap when
        distance < r_child + r_existing - eps

    Params:
        center (Rhino.Geometry.Point3d): Center of the new sphere.
        r_child (float): Radius of the new sphere.
        grid (dict): Spatial hash, cell key -> list of (center, radius).
        cs (float): Cell size of the grid.
        eps (float): Tolerance so touching spheres count as free. Default 1e-6.

    Returns:
        bool: True if the sphere fits.
    """
    k = cell_key(center, cs)

    # 2.2 -- only check spheres in nearby grid cells
    for nk in neighbor_keys(k):
        if nk not in grid:
            continue

        for (c2, r2) in grid[nk]:
            # 2.1 -- overlap rule
            if center.DistanceTo(c2) < (r_child + r2 - eps):
                return False

    return True


def add_to_grid(center, radius, grid, cs):
    """Store (center, radius) in its grid cell for fast lookup later."""
    key = cell_key(center, cs)
    # 2.3 -- store center and radius
    grid.setdefault(key, []).append((center, radius))


def grow_tangent_spheres(
    seed_pt=None,
    seed_radius=5.0,
    iterations=30,
    radius_decay=0.92,
    branch_chance=0.2,
    angle_max=0.8,
    min_radius=0.5,
    seed_dir=None,
    seed=None,
):
    """Grow a branching chain of touching spheres from a seed sphere.

    Every generation, each tip places one child sphere (sometimes two) that
    touches its parent. The child is a bit smaller and points in a slightly
    deflected direction. Children that would overlap an existing sphere are
    retried in another direction; growth stops when nothing fits anymore.

    Params:
        seed_pt (Rhino.Geometry.Point3d): Start point. Default world origin.
        seed_radius (float): Radius of the first sphere. Default 5.0.
        iterations (int): Maximum number of generations. Default 30.
        radius_decay (float): Shrink factor per generation. Default 0.92.
        branch_chance (float): Chance (0-1) that a tip gets a second child.
            Default 0.2.
        angle_max (float): Largest deflection per generation, in radians.
            Default 0.8. Below about 0.6 a second child never fits beside
            its sibling, so the growth does not branch.
        min_radius (float): Stop growing a branch when spheres get smaller
            than this. Default 0.5.
        seed_dir (Rhino.Geometry.Vector3d): Initial direction. None picks a
            random one. Default None.
        seed (int): Random seed; the same seed gives the same result.
            None gives a new result every time. Default None.

    Returns:
        tuple: (spheres, lines, tip_points)
            spheres    -- list of Rhino.Geometry.Sphere
            lines      -- list of Rhino.Geometry.Line, parent to child
            tip_points -- list of Rhino.Geometry.Point3d, the last tips
    """
    if seed_pt is None:
        seed_pt = rg.Point3d(0, 0, 0)
    if seed is not None:
        random.seed(seed)

    # STEP 3 -- initial direction: use seed_dir if given, otherwise random
    if seed_dir:
        # 3.1 -- copy and unitize seed_dir
        d0 = rg.Vector3d(seed_dir)
        d0.Unitize()
    else:
        d0 = random_unit_vector()

    spheres, lines = [], []

    # 4.1 -- cell size for the spatial hash. Two spheres can only collide
    # when their centers are closer than the sum of their radii, which is
    # at most 2 * seed_radius. With cells at least that big, checking the
    # 3x3x3 neighbouring cells is enough to find every possible collision.
    cell_size = max(2.0 * seed_radius, 2.0 * min_radius)

    grid = {}

    # 4.2 -- create the seed sphere and store it in the grid
    spheres.append(rg.Sphere(seed_pt, seed_radius))
    add_to_grid(seed_pt, seed_radius, grid, cell_size)

    # 4.3 -- tips are the active growth states: (point, direction, radius)
    tips = [(seed_pt, d0, seed_radius)]

    for i in range(iterations):

        new_tips = []

        # 4.4 -- grow from each active tip
        for (pt, d, r_parent) in tips:

            # child radius shrinks
            r_child = r_parent * radius_decay
            if r_child < min_radius:
                continue

            # 4.5 -- branching: usually 1 child, sometimes 2
            n_children = 1 + (1 if random.random() < branch_chance else 0)

            for c in range(n_children):

                # 4.6 -- try up to 20 directions to find a free placement
                for t in range(20):

                    # new direction = deflected parent direction
                    d_child = random_deflect(d, angle_max)
                    d_child.Unitize()

                    # 4.7 -- tangency rule:
                    # distance between centers = r_parent + r_child
                    step = r_parent + r_child
                    new_pt = pt + d_child * step

                    # 4.8 -- accept only if nothing overlaps
                    if can_place_tangent(new_pt, r_child, grid, cell_size, eps=1e-4):

                        spheres.append(rg.Sphere(new_pt, r_child))
                        add_to_grid(new_pt, r_child, grid, cell_size)

                        # connection line from parent to child
                        lines.append(rg.Line(pt, new_pt))

                        # the child becomes a new tip
                        new_tips.append((new_pt, d_child, r_child))
                        break  # placed, stop trying

        # 4.9 -- stop early if nothing new could be placed
        if not new_tips:
            break

        tips = new_tips

    # STEP 5 -- output only the tip points
    tip_points = [pt for (pt, d, r) in tips]

    return spheres, lines, tip_points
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

    def flatten(value):
        if value is None:
            return []
        if hasattr(value, "Value"):
            value = value.Value
        if hasattr(value, "Branches"):
            flattened = []
            for branch in value.Branches:
                flattened.extend(flatten(branch))
            return flattened
        if isinstance(value, (list, tuple)):
            flattened = []
            for item in value:
                flattened.extend(flatten(item))
            return flattened
        return [value]

    line_items = flatten(lines)
    length_segments = max(2, int(length_segments))
    width_segments = max(2, int(width_segments))
    petal_width = max(0.001, float(petal_width))
    petal_thickness = max(0.0, float(petal_thickness))
    tip_curl = float(tip_curl)

    meshes = []

    for line in line_items:
        if hasattr(line, "Geometry"):
            line = line.Geometry

        if isinstance(line, rg.LineCurve):
            line = line.Line
        elif isinstance(line, rg.Curve):
            line = rg.Line(line.PointAtStart, line.PointAtEnd)
        if not hasattr(line, "From") or not hasattr(line, "To"):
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
    lines         : matching lotus centerlines
    tip_color     : RGB triplet or System.Drawing.Color
    middle_color  : RGB triplet or System.Drawing.Color
    base_color    : RGB triplet or System.Drawing.Color
    margin_strength: amount of edge pale-lightening
    variation     : subtle deterministic irregularity
    seed          : deterministic variation seed
    """
    if petals is None:
        return []

    def flatten(value):
        if value is None:
            return []
        if hasattr(value, "Value"):
            value = value.Value
        if hasattr(value, "Branches"):
            flattened = []
            for branch in value.Branches:
                flattened.extend(flatten(branch))
            return flattened
        if isinstance(value, (list, tuple)):
            flattened = []
            for item in value:
                flattened.extend(flatten(item))
            return flattened
        return [value]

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

    mesh_items = flatten(petals)
    line_items = flatten(lines)
    colored_meshes = []

    for mesh_index, mesh in enumerate(mesh_items):
        if not hasattr(mesh, "Vertices") or mesh.Vertices.Count == 0:
            continue

        start = None
        end = None

        if mesh_index < len(line_items):
            line = line_items[mesh_index]
            if hasattr(line, "Geometry"):
                line = line.Geometry
            if isinstance(line, rg.LineCurve):
                line = line.Line
            elif isinstance(line, rg.Curve):
                line = rg.Line(line.PointAtStart, line.PointAtEnd)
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
            perpendicular = rg.Vector3d(
                point.X - axial_point.X,
                point.Y - axial_point.Y,
                point.Z - axial_point.Z,
            )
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
            rgb = mix(rgb, (255, 238, 225), margin_strength * margin)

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


