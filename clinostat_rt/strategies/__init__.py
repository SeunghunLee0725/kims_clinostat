"""Control strategy registry."""

from clinostat_rt.strategies.constant import ConstantStrategy
from clinostat_rt.strategies.sinusoidal import SinusoidalStrategy
from clinostat_rt.strategies.reciprocal_sinusoidal import ReciprocalSinusoidalStrategy
from clinostat_rt.strategies.halton import HaltonStrategy
from clinostat_rt.strategies.adaptive_blend import AdaptiveBlendStrategy
from clinostat_rt.strategies.motor2_comod import Motor2ComodStrategy

STRATEGY_REGISTRY: dict[str, type] = {
    "constant": ConstantStrategy,
    "sinusoidal": SinusoidalStrategy,
    "reciprocal": ReciprocalSinusoidalStrategy,
    "halton": HaltonStrategy,
    "adaptive_blend": AdaptiveBlendStrategy,
    "motor2_comod": Motor2ComodStrategy,
}

__all__ = [
    "STRATEGY_REGISTRY",
    "ConstantStrategy",
    "SinusoidalStrategy",
    "ReciprocalSinusoidalStrategy",
    "HaltonStrategy",
    "AdaptiveBlendStrategy",
    "Motor2ComodStrategy",
]
