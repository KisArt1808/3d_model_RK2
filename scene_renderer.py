import math


WIDTH, HEIGHT = 480, 320
NEAR, FAR = 0.35, 90.0
F = 1 / math.tan(math.radians(18))
PROJECTION = (
    (F * HEIGHT / WIDTH, 0, 0, 0),
    (0, F, 0, 0),
    (0, 0, -(FAR + NEAR) / (FAR - NEAR), -2 * FAR * NEAR / (FAR - NEAR)),
    (0, 0, -1, 0),
)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


def unit(v):
    length = math.hypot(*v) or 1
    return tuple(x / length for x in v)


def multiply(matrix, vector):
    return tuple(dot(row, vector) for row in matrix)


def rotation_matrices(angles):
    x, y, z = map(math.radians, angles)
    cx, cy, cz = map(math.cos, (x, y, z))
    sx, sy, sz = map(math.sin, (x, y, z))
    rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    return rx, ry, rz


def rotate(point, rotations):
    rx, ry, rz = rotations
    after_x = multiply(rx, point)
    after_y = multiply(ry, after_x)
    return multiply(rz, after_y)


def norm2d(p1, p2):
    return p1[1] - p2[1], p2[0] - p1[0]


def triangulate(face, vertices):
    if len(face) == 3:
        return [face]
    points = [sub(vertices[i], vertices[face[0]]) for i in face]
    edges = [cross(p, points[(i + 1) % len(points)]) for i, p in enumerate(points)]
    axis = max(range(3), key=lambda k: abs(sum(edge[k] for edge in edges)))
    flat = [tuple(x for k, x in enumerate(p) if k != axis) for p in points]

    def edge(a, b, p):
        return dot(norm2d(a, b), sub(p, a))

    area = sum(edge((0, 0), p, flat[(i + 1) % len(flat)]) for i, p in enumerate(flat))
    if abs(area) < 1e-12:
        return []
    sign = math.copysign(1, area)
    ring = list(range(len(face)))
    triangles = []
    while len(ring) > 3:
        for i, b in enumerate(ring):
            a, c = ring[i - 1], ring[(i + 1) % len(ring)]
            p, q, r = flat[a], flat[b], flat[c]
            if sign * edge(p, q, r) <= 1e-12:
                continue
            if any(
                min(sign * edge(p, q, flat[j]), sign * edge(q, r, flat[j]),
                    sign * edge(r, p, flat[j])) > 1e-12
                for j in ring if j not in (a, b, c)
            ):
                continue
            triangles.append((face[a], face[b], face[c]))
            ring.pop(i)
            break
        else:
            raise ValueError(f"Cannot triangulate OBJ face {face}")
    triangles.append(tuple(face[i] for i in ring))
    return triangles


def load_obj(filename):
    vertices, triangles = [], []
    group = "stone"
    with filename.open(encoding="utf-8") as file:
        for line in file:
            parts = line.partition("#")[0].split()
            if not parts:
                continue
            if parts[0] == "v":
                vertices.append(tuple(map(float, parts[1:4])))
            elif parts[0] == "g" and len(parts) > 1:
                group = parts[1]
            elif parts[0] == "f":
                indices = [int(token.split("/")[0]) for token in parts[1:]]
                indices = [i - 1 if i > 0 else len(vertices) + i for i in indices]
                triangles.extend((tri, group) for tri in triangulate(indices, vertices))
    return vertices, triangles


def fit_and_place(vertices, target_size):
    bounds = [(min(axis), max(axis)) for axis in zip(*vertices)]
    midpoint = tuple((low + high) / 2 for low, high in bounds)
    scale = target_size / max(high - low for low, high in bounds)
    return [tuple(x * scale for x in sub(p, midpoint)) for p in vertices]


RANGES = {
    "sky": ((5, 9, 20), (22, 38, 64)),
    "ground": ((27, 29, 47), (110, 117, 137)),
    "ground_light": ((32, 34, 55), (125, 129, 151)),
    "star": ((88, 123, 156), (221, 240, 255)),
    "body": ((98, 109, 136), (252, 248, 231)),
    "glass": ((12, 31, 56), (93, 171, 210)),
    "dark": ((15, 20, 33), (73, 91, 112)),
    "metal": ((52, 61, 81), (174, 193, 214)),
    "engine": ((43, 42, 55), (164, 112, 82)),
}
STEPS = 21
RAMP = {name: index * STEPS for index, name in enumerate(RANGES)}
PALETTE = bytes(
    round(a + (b - a) * i / (STEPS - 1))
    for low, high in RANGES.values()
    for i in range(STEPS)
    for a, b in zip(low, high)
).ljust(768, b"\x00")
BACKGROUND = b"".join(bytes([8 + 10 * y // HEIGHT]) * WIDTH for y in range(HEIGHT))


def load_shuttle(path):
    vertices, faces = load_obj(path)
    # X is the longitudinal axis and Z is the vertical axis of the source.
    vertices = fit_and_place([(x, z, -y) for x, y, z in vertices], 5.2)
    materials = {"windows": "glass", "tiles": "dark", "enginside": "engine",
                 "engout": "metal", "engmount": "dark", "engrim": "metal"}
    return vertices, [(indices, materials.get(group, "body")) for indices, group in faces]


def prepare_faces(vertices, faces):
    prepared = []
    for (i, j, k), material in faces:
        normal = cross(sub(vertices[j], vertices[i]), sub(vertices[k], vertices[i]))
        if math.hypot(*normal) > 1e-12:
            prepared.append((i, j, k, unit(normal), RAMP[material], material))
    return prepared


def apply_rows(rows, x, y, z):
    return tuple(a * x + b * y + c * z for a, b, c in rows)


def project(point):
    x, y, z = point
    q = 1 / -z
    return ((PROJECTION[0][0] * x * q + 1) * WIDTH / 2,
            (1 - PROJECTION[1][1] * y * q) * HEIGHT / 2, q)


def clip_depth(polygon, limit, sign):
    clipped = []
    for i, b in enumerate(polygon):
        a = polygon[i - 1]
        da, db = sign * (-a[2] - limit), sign * (-b[2] - limit)
        if (da < 0) != (db < 0):
            ratio = da / (da - db)
            clipped.append(tuple(x + ratio * (y - x) for x, y in zip(a, b)))
        if db >= 0:
            clipped.append(b)
    return clipped


def is_Inner(d1, d2, d3):
    return (d1 >= 0 and d2 >= 0 and d3 >= 0) or (d1 <= 0 and d2 <= 0 and d3 <= 0)


def getZ(plane, x, y):
    a, b, d = plane
    return a * x + b * y + d


def raster(p1, p2, p3, color, image, z_buffer):
    x1, y1, q1 = p1
    x2, y2, q2 = p2
    x3, y3, q3 = p3
    min_x = max(0, math.ceil(min(x1, x2, x3) - 0.5))
    max_x = min(WIDTH - 1, math.floor(max(x1, x2, x3) - 0.5))
    min_y = max(0, math.ceil(min(y1, y2, y3) - 0.5))
    max_y = min(HEIGHT - 1, math.floor(max(y1, y2, y3) - 0.5))
    if min_x > max_x or min_y > max_y:
        return
    a, b, c = cross((x2-x1, y2-y1, q2-q1), (x3-x1, y3-y1, q3-q1))
    if abs(c) < 1e-10:
        return
    plane = (-a / c, -b / c, (a*x1 + b*y1 + c*q1) / c)
    nx1, ny1 = norm2d(p1, p2)
    nx2, ny2 = norm2d(p2, p3)
    nx3, ny3 = norm2d(p3, p1)
    for y in range(min_y, max_y + 1):
        py = y + 0.5
        edge1, edge2, edge3 = ny1*(py-y1), ny2*(py-y2), ny3*(py-y3)
        for x in range(min_x, max_x + 1):
            px = x + 0.5
            if is_Inner(nx1*(px-x1)+edge1, nx2*(px-x2)+edge2, nx3*(px-x3)+edge3):
                q = getZ(plane, px, py)
                index = y * WIDTH + x
                if q > z_buffer[index]:
                    z_buffer[index] = q
                    image[index] = color


def render_zbuffer(sample, shuttle, shuttle_faces, landscape, landscape_faces):
    center, angles = sample[2:5], sample[5:8]
    light, camera, view_angles = sample[8:11], sample[11:14], sample[14:17]
    axes = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    rotations = rotation_matrices(angles)
    world_rotation = tuple(zip(*(rotate(axis, rotations) for axis in axes)))
    camera_rotation = rotation_matrices(view_angles)
    view = tuple(rotate(axis, camera_rotation) for axis in axes)
    cx, cy, cz = center
    shuttle_world = []
    for point in shuttle:
        x, y, z = apply_rows(world_rotation, *point)
        shuttle_world.append((x + cx, y + cy, z + cz))
    image = bytearray(BACKGROUND)
    z_buffer = [-math.inf] * (WIDTH * HEIGHT)
    eye_x, eye_y, eye_z = camera
    light_x, light_y, light_z = light
    for vertices, faces, moving in ((landscape, landscape_faces, False),
                                    (shuttle_world, shuttle_faces, True)):
        camera_points = [apply_rows(view, x-eye_x, y-eye_y, z-eye_z) for x, y, z in vertices]
        projected = [project(p) if NEAR <= -p[2] <= FAR else None for p in camera_points]
        for i, j, k, normal, base, material in faces:
            a, b, c = projected[i], projected[j], projected[k]
            if a is not None and b is not None and c is not None:
                # Triangles narrower than one pixel can still hit a pixel center.
                if (math.ceil(min(a[0], b[0], c[0]) - .5) > math.floor(max(a[0], b[0], c[0]) - .5)
                    or math.ceil(min(a[1], b[1], c[1]) - .5) > math.floor(max(a[1], b[1], c[1]) - .5)):
                    continue
                polygon = (a, b, c)
            else:
                clipped = clip_depth([camera_points[i], camera_points[j], camera_points[k]], NEAR, 1)
                clipped = clip_depth(clipped, FAR, -1)
                if len(clipped) < 3:
                    continue
                polygon = [project(p) for p in clipped]
            x1, y1, z1 = vertices[i]
            x2, y2, z2 = vertices[j]
            x3, y3, z3 = vertices[k]
            x, y, z = (x1+x2+x3)/3, (y1+y2+y3)/3, (z1+z2+z3)/3
            nx, ny, nz = apply_rows(world_rotation, *normal) if moving else normal
            ex, ey, ez = eye_x-x, eye_y-y, eye_z-z
            if nx*ex + ny*ey + nz*ez < 0:
                nx, ny, nz = -nx, -ny, -nz
            lx, ly, lz = light_x-x, light_y-y, light_z-z
            distance = math.hypot(lx, ly, lz)
            diffuse = max(0, (nx*lx + ny*ly + nz*lz) / (distance or 1))
            intensity = 0.29 + 0.27*max(0, ny) + 0.92*diffuse/(1+0.045*distance**2)
            if material in ("body", "glass", "metal"):
                far_eye = math.hypot(ex, ey, ez) or 1
                inv = 1/(distance or 1)
                hx, hy, hz = lx*inv+ex/far_eye, ly*inv+ey/far_eye, lz*inv+ez/far_eye
                specular = (nx*hx + ny*hy + nz*hz) / (math.hypot(hx, hy, hz) or 1)
                intensity += 0.53 * max(0, specular) ** 16
            if material == "star":
                intensity = 0.92
            color = base + round((STEPS - 1) * min(1, intensity))
            for v in range(1, len(polygon) - 1):
                raster(polygon[0], polygon[v], polygon[v+1], color, image, z_buffer)
    return image


