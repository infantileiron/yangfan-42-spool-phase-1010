from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class ReelRun:
    batch: str
    angles: tuple[float, ...]


def group_angles(rows):
    grouped = {}
    by_frame = defaultdict(lambda: {"参考": [], "复验": []})
    for row in sorted(rows, key=lambda item: item["sample_id"]):
        batch = row["batch"]
        frame, split = row["frame"], row["split"]
        settings, angles = grouped.setdefault(batch, ((frame, split), []))
        if settings != (frame, split):
            raise ValueError(f"批号 {batch} 同时跨绕线架或跨参考与复验分组。")
        angles.append(row["phase_deg"] % 360)
    for batch, ((frame, split), angles) in sorted(grouped.items()):
        by_frame[frame][split].append(ReelRun(batch, tuple(angles)))
    for frame, groups in by_frame.items():
        for label, min_count in (("参考", 48), ("复验", 24)):
            batches = groups[label]
            if len(batches) < 2 or sum(len(batch.angles) for batch in batches) < min_count:
                raise ValueError(f"{frame} 的{label}组至少需要 2 批、{min_count} 条角度测次。")
    return by_frame
