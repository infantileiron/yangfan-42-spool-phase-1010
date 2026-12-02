"""夜班补测：按各批已测次数和命中数，估计补足预定测次后整架通过原验收门槛的机会。"""
from math import exp, lgamma

from .dispatch import MAX_COVERAGE_SHIFT, MIN_BATCH_RATE, MIN_HOLDOUT

PRIOR_STRENGTH = 8.0


def _log_predictive(extra, draws, alpha, beta):
    """Beta-二项后验预测：再测 draws 次恰好命中 extra 次的对数概率。"""
    return (
        lgamma(draws + 1) - lgamma(extra + 1) - lgamma(draws - extra + 1)
        + lgamma(extra + alpha) + lgamma(draws - extra + beta) - lgamma(draws + alpha + beta)
        - lgamma(alpha) - lgamma(beta) + lgamma(alpha + beta)
    )


def pass_chance(batches, mass, target):
    """batches 为各复验批（已测次数, 命中数），补足到 target 后整架过原验收门槛的精确概率。

    各批追加测次的命中率服从以模型窗口概率为先验的 Beta 后验，
    用动态规划枚举总命中分布，再按总命中、单批命中与概率差三道门槛求和。
    """
    prior = min(max(mass, 1e-6), 1 - 1e-6)
    alpha0, beta0 = prior * PRIOR_STRENGTH, (1 - prior) * PRIOR_STRENGTH
    dist = {0: 1.0}
    total = 0
    for measured, hits in batches:
        planned = max(measured, target)
        draws = planned - measured
        total += planned
        alpha, beta = hits + alpha0, measured - hits + beta0
        floor = 0
        while floor <= draws and (hits + floor) / planned < MIN_BATCH_RATE:
            floor += 1
        if floor > draws:
            return 0.0
        updated = {}
        for extra in range(floor, draws + 1):
            weight = exp(_log_predictive(extra, draws, alpha, beta))
            if weight == 0.0:
                continue
            for done, share in dist.items():
                key = done + hits + extra
                updated[key] = updated.get(key, 0.0) + share * weight
        dist = updated
    chance = 0.0
    for hits_total, share in dist.items():
        blind = hits_total / total
        if blind >= MIN_HOLDOUT and abs(blind - mass) <= MAX_COVERAGE_SHIFT:
            chance += share
    return chance


def allocate(frames, slots):
    """按过关机会从高到低整架排约；剩余时段不够一整架时跳过，继续看下一架。"""
    ranked = sorted(
        (frame for frame in frames if frame["needed"] > 0 and frame["chance"] and frame["chance"] > 0),
        key=lambda frame: (-frame["chance"], frame["needed"], frame["frame"]),
    )
    chosen, remaining = [], slots
    for frame in ranked:
        if frame["needed"] <= remaining:
            chosen.append(frame)
            remaining -= frame["needed"]
    return chosen
