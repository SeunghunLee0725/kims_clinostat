"""Gravity vector and taSMG metrics matching Kim et al. equations."""

import numpy as np


def gravity_vector(theta: float, phi: float) -> tuple[float, float, float]:
    """Compute instantaneous gravity vector in the sample frame (Eq. 11).

    Args:
        theta: Inner-axis angle (radians).
        phi: Outer-axis angle (radians).

    Returns:
        (gx, gy, gz) components normalized to 1 G.
    """
    cos_t = np.cos(theta)
    return (
        cos_t * np.sin(phi),      # gx
        -np.sin(theta),           # gy
        -cos_t * np.cos(phi),     # gz
    )


def tasmg_magnitude(
    gx_sum: float, gy_sum: float, gz_sum: float, count: int
) -> float:
    """Compute time-averaged simulated microgravity magnitude.

    Args:
        gx_sum, gy_sum, gz_sum: Cumulative sums of gravity components.
        count: Number of samples accumulated.

    Returns:
        |g_bar(t)| in G units.
    """
    if count == 0:
        return 1.0
    return float(np.sqrt(
        (gx_sum / count) ** 2
        + (gy_sum / count) ** 2
        + (gz_sum / count) ** 2
    ))
