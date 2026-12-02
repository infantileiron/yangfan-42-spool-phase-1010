from random import Random


def demo_rows():
    rng = Random(421129)
    points = []
    recipes = [
        ("PH-R03", (357, 112), (358, 110), (360, 111)),
        ("PH-R07", (68, 212), (144, 305), (66, 213)),
        ("PH-R11", (176, 288), (175, 284), (177, 290)),
    ]
    for frame, reference, recheck_a, recheck_b in recipes:
        for split, tag, centers, count in [
            ("参考", "R1", reference, 40), ("参考", "R2", reference, 40),
            ("复验", "V1", recheck_a, 25), ("复验", "V2", recheck_b, 25),
        ]:
            batch = f"{frame}-{tag}"
            for index in range(count):
                center = centers[0] if index < count * 0.72 else centers[1]
                phase = round((center + rng.gauss(0, 3.4)) % 360, 3) % 360
                points.append({
                    "sample_id": f"{batch}-{index + 1:02}", "frame": frame, "batch": batch,
                    "split": split, "phase_deg": phase,
                })
    return points
