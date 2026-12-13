import json
import math
from pathlib import Path

from scene_renderer import sub


ROOT = Path(__file__).resolve().parent
FRAME_COUNT, DELAY_CS = 60, 6
HEADER = (
    "frame", "t_s", "center_x", "center_y", "center_z",
    "object_x_deg", "object_y_deg", "object_z_deg",
    "light_x", "light_y", "light_z", "camera_x", "camera_y", "camera_z",
    "view_x_deg", "view_y_deg", "view_z_deg",
)


def round_trip_angles(frame):
    phase = math.tau * frame / FRAME_COUNT
    return 16 * math.sin(phase), -23 + 26 * math.cos(phase), 8 * math.sin(2 * phase)


def generate_trajectory():
    samples = []
    for frame in range(FRAME_COUNT):
        t = math.tau * frame / FRAME_COUNT
        angles = round_trip_angles(frame)
        center = (1.25 * math.sin(t), 0.35 + 0.28 * math.sin(2 * t), 0.50 * math.cos(t))
        light = (4.8 * math.cos(t + 2.2), 5.2, 4.8 * math.sin(t + 2.2))
        camera = (-3.15 + 0.55 * math.sin(t), 2.45 + 0.38 * math.cos(t), 8.6 + 0.50 * math.cos(t))
        dx, dy, dz = sub((0, -0.02, 0), camera)
        view = (math.degrees(math.atan2(dy, math.hypot(dx, dz))),
                math.degrees(math.atan2(-dx, -dz)), 0)
        values = (frame, frame * DELAY_CS / 100, *center, *angles, *light, *camera, *view)
        samples.append(dict(zip(HEADER, (round(value, 8) for value in values))))
    return samples


def main():
    samples = generate_trajectory()
    (ROOT / "trajectory.json").write_text(json.dumps(samples, indent=2) + "\n", encoding="utf-8")
    print(f"{len(samples)} samples written to trajectory.json")


if __name__ == "__main__":
    main()
