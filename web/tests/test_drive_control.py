import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from control_loop import ControlLoop  # noqa: E402
from modbus_rtu import to_u16, to_u32  # noqa: E402


def test_signed_velocity_encodes_as_twos_complement():
    assert to_u16(-1) == 0xFFFF
    assert to_u16(-3000) == 0xF448
    assert to_u32(-1) == 0xFFFFFFFF
    assert to_u32(-4000) == 0xFFFFF060


def test_slew_limiter_caps_delta_per_tick():
    limited = ControlLoop._slew_limit(target=5.0, current=-5.0, max_rate_rpm_s=50.0, dt=0.05)
    assert math.isclose(limited, -2.5)

    limited = ControlLoop._slew_limit(target=-5.0, current=5.0, max_rate_rpm_s=50.0, dt=0.05)
    assert math.isclose(limited, 2.5)

    limited = ControlLoop._slew_limit(target=1.0, current=0.0, max_rate_rpm_s=50.0, dt=0.05)
    assert math.isclose(limited, 1.0)
