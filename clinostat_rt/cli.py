"""CLI entry point for real-time clinostat controller."""

import argparse
import logging
import sys

from clinostat_rt.comm.dac_output import DACOutput
from clinostat_rt.comm.modbus_reader import ModbusEncoderReader
from clinostat_rt.comm.position_estimator import (
    HybridPositionSource,
    SoftwarePositionEstimator,
)
from clinostat_rt.control_loop import RealTimeController
from clinostat_rt.logger import DataLogger
from clinostat_rt.strategies import STRATEGY_REGISTRY
from clinostat_rt.strategies.base import DualAxisStrategyBase


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Real-time 2-axis clinostat controller with encoder feedback"
    )
    parser.add_argument(
        "--strategy",
        choices=list(STRATEGY_REGISTRY.keys()),
        default="reciprocal",
        help="Control strategy (default: reciprocal)",
    )
    parser.add_argument(
        "--w-max", type=float, default=0.5,
        help="Maximum angular velocity for motor 1 in rad/s (default: 0.5)",
    )
    parser.add_argument(
        "--w-min", type=float, default=0.1,
        help="Minimum angular velocity for motor 1 in rad/s (default: 0.1)",
    )
    parser.add_argument(
        "--duration", type=float, default=7200.0,
        help="Run duration in seconds (default: 7200 = 2 hours)",
    )
    parser.add_argument(
        "--dt", type=float, default=0.01,
        help="Control loop timestep in seconds (default: 0.01 = 100Hz)",
    )
    parser.add_argument(
        "--port", type=str, default="/dev/ttyUSB0",
        help="Serial port for Modbus RTU (default: /dev/ttyUSB0)",
    )
    parser.add_argument(
        "--modbus-slave", type=int, default=1,
        help="Modbus slave address of inner-axis servo (default: 1)",
    )
    parser.add_argument(
        "--log-file", type=str, default=None,
        help="CSV output file path (default: no logging)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Run without hardware (DAC and Modbus replaced by stubs)",
    )
    parser.add_argument(
        "--speed-ratio", type=int, default=5,
        help="Speed ratio for adaptive blend alpha lookup (default: 5)",
    )
    parser.add_argument(
        "--alpha", type=float, default=None,
        help="Override adaptive blend alpha (default: auto from speed ratio)",
    )
    parser.add_argument(
        "--t-switch", type=float, default=30.0,
        help="Adaptive blend switching period in seconds (default: 30)",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true",
        help="Enable debug logging",
    )
    return parser.parse_args(argv)


def build_strategy(args: argparse.Namespace):
    """Construct the selected strategy with CLI parameters."""
    cls = STRATEGY_REGISTRY[args.strategy]
    kwargs = {"w_max": args.w_max, "w_min": args.w_min, "dt": args.dt}

    if args.strategy == "adaptive_blend":
        kwargs["alpha"] = args.alpha
        kwargs["speed_ratio"] = args.speed_ratio
        kwargs["t_switch"] = args.t_switch
    elif args.strategy == "motor2_comod":
        kwargs["w2_base"] = 0.1
        kwargs["w2_min"] = 0.01

    return cls(**kwargs)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )

    # Build components
    strategy = build_strategy(args)

    if args.dry_run:
        modbus = None
    else:
        modbus = ModbusEncoderReader(
            port=args.port, slave_id=args.modbus_slave, gear_ratio=3
        )
        if not modbus.connect():
            logging.warning(
                "Modbus connection failed — falling back to software estimation"
            )
            modbus = None

    estimator = SoftwarePositionEstimator()
    position_source = HybridPositionSource(modbus, estimator)
    dac = DACOutput(dry_run=args.dry_run)
    data_logger = DataLogger(args.log_file) if args.log_file else None

    controller = RealTimeController(
        strategy=strategy,
        position_source=position_source,
        dac=dac,
        data_logger=data_logger,
        dt=args.dt,
    )

    logging.info(
        "Strategy=%s, w_max=%.3f, duration=%.3fs, dry_run=%s",
        args.strategy, args.w_max, args.duration, args.dry_run,
    )
    controller.run(args.duration)


if __name__ == "__main__":
    main()
