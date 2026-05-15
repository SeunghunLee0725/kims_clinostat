"""
클리노스텟 웹 제어 서버
- FastAPI + WebSocket
- REST API: 연결/해제, 파라미터 설정
- WebSocket: 실시간 상태 브로드캐스트 (20Hz)
"""

import asyncio
import glob
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Any

import serial.tools.list_ports
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel

from modbus_rtu import ACServo, BLDCMotor
from sensor import WitMotionSensor
from control_loop import ControlLoop
from strategies import STRATEGY_REGISTRY, STRATEGY_PRESETS, make_strategy
from camera import camera

# === 하드웨어 인스턴스 ===
ac_servo = ACServo()
bldc_motor = BLDCMotor()
sensor = WitMotionSensor()
control = ControlLoop(ac_servo, bldc_motor, sensor)

# === WebSocket 클라이언트 관리 ===
ws_clients: set[WebSocket] = set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    # 종료 시 정리
    control.stop()
    ac_servo.disconnect()
    bldc_motor.disconnect()
    sensor.disconnect()
    camera.stop()


app = FastAPI(title="Clinostat Controller", lifespan=lifespan)

def _resource_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent


def _data_root() -> Path:
    if getattr(sys, "frozen", False):
        if os.name == "nt":
            base = Path(os.getenv("LOCALAPPDATA", Path.home()))
            return base / "ClinostatController"
        return Path.home() / ".clinostat_controller"
    return Path(__file__).resolve().parent


def _windows_registry_ports() -> list[str]:
    if os.name != "nt":
        return []
    try:
        import winreg
    except ImportError:
        return []
    ports = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
            idx = 0
            while True:
                _, value, _ = winreg.EnumValue(key, idx)
                ports.append(str(value))
                idx += 1
    except OSError:
        pass
    return sorted(set(ports), key=_port_sort_key)


def _port_sort_key(device: str):
    upper = device.upper()
    if upper.startswith("COM"):
        try:
            return (0, int(upper[3:]))
        except ValueError:
            return (0, upper)
    return (1, device)


def _linux_fallback_ports():
    ports = []
    for pattern in ("/dev/ttyUSB*", "/dev/ttyACM*", "/dev/ttyS*"):
        for path in sorted(glob.glob(pattern)):
            ports.append(type("PortInfo", (), {
                "device": path,
                "vid": None,
                "pid": None,
                "location": None,
            })())
    return ports


RESOURCE_DIR = _resource_root()
DATA_DIR = _data_root()
STATIC_DIR = RESOURCE_DIR / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _safe_comports():
    try:
        return list(serial.tools.list_ports.comports())
    except Exception:
        if os.name == "nt":
            return [
                type("PortInfo", (), {
                    "device": port,
                    "vid": None,
                    "pid": None,
                    "location": None,
                })()
                for port in _windows_registry_ports()
            ]
        return _linux_fallback_ports()


# === Pydantic 모델 ===

class PortConfig(BaseModel):
    port: str
    baudrate: int = 38400


class SensorPortConfig(BaseModel):
    port: str
    baudrate: int = 115200


class SpeedFuncConfig(BaseModel):
    enabled: bool = True
    func_type: str = "constant"
    base_speed: float = 500
    amplitude: float = 300
    period: float = 10


class ControlConfig(BaseModel):
    outer: SpeedFuncConfig
    inner: SpeedFuncConfig


class StrategyConfig(BaseModel):
    name: str          # e.g. "fibonacci_lattice_dwell"; "" or "none" clears
    params: dict[str, Any] = {}


# 결과 덤프 저장 위치
RUNS_DIR = DATA_DIR / "runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)


# === 페이지 ===

@app.get("/")
async def index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/m")
@app.get("/mobile")
async def mobile():
    return FileResponse(str(STATIC_DIR / "mobile.html"))


# === 시리얼 포트 목록 ===

@app.get("/api/ports")
async def list_ports():
    ports = sorted([p.device for p in _safe_comports()], key=_port_sort_key)
    return {"ports": ports}


@app.get("/api/ports/detect")
async def detect_ports():
    """USB VID/PID로 장치 자동 감지.
    - AC Servo: FTDI FT232 (0403:6001) RS-485 동글
    - BLDC: Oriental Motor BLVD-KRD (1aa2:1405) - 두 인터페이스 중 intf 0x02가 Modbus
    - 센서: WitMotion (1a86:7523) CH340
    """
    result = {"ac_servo": None, "bldc": None, "sensor": None}
    bldc_candidates = []  # (interface_num, device_path)

    for p in _safe_comports():
        if p.vid is None or p.pid is None:
            continue
        vid, pid = p.vid, p.pid
        if (vid, pid) == (0x0403, 0x6001):
            result["ac_servo"] = p.device
        elif (vid, pid) == (0x1aa2, 0x1405):
            # BLDC 두 인터페이스 중 intf 0x02 우선
            intf_num = None
            try:
                # location 예: "3-1.4.3:1.2" → 마지막 ".N" = interface
                if p.location:
                    intf_num = int(p.location.rsplit(".", 1)[-1])
            except Exception:
                pass
            bldc_candidates.append((intf_num, p.device))
        elif (vid, pid) == (0x1a86, 0x7523):
            result["sensor"] = p.device

    # BLDC 선택: intf=2 우선, 없으면 intf 높은 쪽
    if bldc_candidates:
        bldc_candidates.sort(key=lambda x: (-(x[0] or 0), x[1]))
        for intf, dev in bldc_candidates:
            if intf == 2:
                result["bldc"] = dev
                break
        if not result["bldc"]:
            result["bldc"] = bldc_candidates[0][1]

    return result


# === AC Servo 연결 ===

@app.post("/api/ac/connect")
async def ac_connect(config: PortConfig):
    try:
        ac_servo.connect(config.port, config.baudrate)
        return {"ok": True, "connected": ac_servo.connected}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/ac/disconnect")
async def ac_disconnect():
    ac_servo.disconnect()
    return {"ok": True, "connected": False}


@app.post("/api/ac/comm-test")
async def ac_comm_test():
    resp = ac_servo.comm_test()
    if resp:
        return {"ok": True, "response": resp.hex(), "length": len(resp)}
    return {"ok": False, "error": "No response"}




@app.post("/api/ac/diagnose")
async def ac_diagnose():
    """포트 심층 진단: 수신 데이터 확인 + 여러 slave ID/baudrate 조합 테스트"""
    import serial as ser
    import time
    from modbus_rtu import crc16
    import struct

    port_name = None
    if ac_servo.connected and ac_servo.port:
        port_name = ac_servo.port.name
        ac_servo.disconnect()

    if not port_name:
        ports = sorted([p.device for p in ser.tools.list_ports.comports()], key=_port_sort_key)
        if not ports:
            return {"ok": False, "error": "No USB serial port found"}
        port_name = ports[0]

    results = []

    # 1단계: 포트 열자마자 장치가 혼자 보내는 데이터 있는지 확인
    passive_data = ""
    try:
        port = ser.Serial(port_name, 115200, timeout=1.0)
        port.dtr = True
        port.rts = True
        time.sleep(0.5)
        incoming = port.read(port.in_waiting or 256)
        if incoming:
            passive_data = incoming.hex()
            try:
                passive_data += f" (ascii: {incoming.decode('ascii', errors='replace')})"
            except Exception:
                pass
        port.close()
    except Exception as e:
        passive_data = f"error: {e}"

    # 2단계: baudrate + slave ID 조합 테스트
    test_baudrates = [115200, 230400, 500000, 9600, 38400, 57600, 460800, 921600]
    test_slave_ids = [1, 0, 2, 3]

    for baud in test_baudrates:
        for sid in test_slave_ids:
            try:
                # FC 03h: Read Holding Register (addr=0x0003, qty=1)
                frame = struct.pack(">BBH H", sid, 0x03, 0x0003, 1)
                crc_val = crc16(frame)
                frame += struct.pack("<H", crc_val)

                port = ser.Serial(port_name, baud, timeout=0.5, write_timeout=0.5)
                port.dtr = True
                port.rts = True
                time.sleep(0.02)
                port.reset_input_buffer()
                port.write(frame)
                port.flush()
                time.sleep(0.15)
                resp = port.read(port.in_waiting or 64)
                port.close()

                if len(resp) > 0:
                    results.append({
                        "baudrate": baud,
                        "slave_id": sid,
                        "response": resp.hex(),
                        "length": len(resp),
                        "ok": True,
                    })
                    # 찾으면 바로 리턴
                    return {
                        "port": port_name,
                        "passive_data": passive_data,
                        "found": True,
                        "match": {"baudrate": baud, "slave_id": sid, "response": resp.hex()},
                        "tested": len(results),
                    }
            except Exception:
                pass

    return {
        "port": port_name,
        "passive_data": passive_data,
        "found": False,
        "tested": len(test_baudrates) * len(test_slave_ids),
        "message": "No Modbus response from any baudrate/slave_id combination",
    }


# === BLDC 연결 ===

@app.post("/api/bldc/connect")
async def bldc_connect(config: PortConfig):
    try:
        bldc_motor.connect(config.port, config.baudrate)
        return {"ok": True, "connected": bldc_motor.connected}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/bldc/disconnect")
async def bldc_disconnect():
    bldc_motor.disconnect()
    return {"ok": True, "connected": False}


@app.post("/api/bldc/comm-test")
async def bldc_comm_test():
    resp = bldc_motor.comm_test()
    if resp:
        return {"ok": True, "response": resp.hex()}
    return {"ok": False, "error": "No response"}




# === 센서 연결 ===

@app.post("/api/sensor/connect")
async def sensor_connect(config: SensorPortConfig):
    try:
        sensor.connect(config.port, config.baudrate)
        return {"ok": True, "connected": sensor.connected}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/sensor/disconnect")
async def sensor_disconnect():
    sensor.disconnect()
    return {"ok": True, "connected": False}


# === 제어 ===

@app.post("/api/control/start")
async def control_start(config: ControlConfig):
    control.apply_speed_config(config.outer, config.inner)
    if not control.running:
        control.start()
    return {"ok": True, "running": True, "config": control.speed_config_snapshot()}


@app.post("/api/control/config")
async def control_config(config: ControlConfig):
    control.apply_speed_config(config.outer, config.inner)
    return {"ok": True, "running": control.running, "config": control.speed_config_snapshot()}


@app.post("/api/control/stop")
async def control_stop():
    control.stop()
    return {"ok": True, "running": False}


@app.get("/api/control/status")
async def control_status():
    return {
        "running": control.running,
        "ac_connected": ac_servo.connected,
        "bldc_connected": bldc_motor.connected,
        "sensor_connected": sensor.connected,
        "strategy": control.state.strategy_name,
        "strategy_params": control.state.strategy_params,
        "config": control.speed_config_snapshot(),
    }


# === 전략 (논문 기반) ===

@app.get("/api/strategies")
async def list_strategies():
    """등록된 전략 + 권장 파라미터 + 한글 설명."""
    items = []
    for name in STRATEGY_REGISTRY.keys():
        preset = STRATEGY_PRESETS.get(name, {})
        items.append({
            "name": name,
            "description": preset.get("description", ""),
            "params": preset.get("params", {}),
            "formula": preset.get("formula", []),
        })
    return {"strategies": items, "current": control.state.strategy_name}


@app.post("/api/strategy")
async def set_strategy(cfg: StrategyConfig):
    """전략을 설정. name='' 또는 'none' 이면 속도함수 모드로 복귀."""
    if not cfg.name or cfg.name.lower() == "none":
        control.set_strategy(None)
        control.set_strategy_params({})
        return {"ok": True, "strategy": ""}
    if cfg.name not in STRATEGY_REGISTRY:
        return {"ok": False, "error": f"Unknown strategy: {cfg.name}"}
    try:
        # 프리셋 기본값 + 사용자 override
        preset = STRATEGY_PRESETS.get(cfg.name, {}).get("params", {})
        params = {**preset, **(cfg.params or {})}
        strat = make_strategy(cfg.name, **params)
        control.set_strategy(strat)
        control.set_strategy_params(params)
        return {"ok": True, "strategy": cfg.name, "params": params}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# === 메트릭 / 단위구 산점 ===

@app.get("/api/sphere")
async def sphere_points(source: str = "cmd", max_points: int = 800):
    """단위구 산점도용 다운샘플 점 목록. source ∈ {cmd, meas}."""
    pts = control.get_sphere_points(source=source, max_points=max_points)
    return {"source": source, "n": len(pts), "points": pts}


# === 카메라 (USB 웹캠) ===

@app.get("/api/camera/status")
async def camera_status():
    return camera.status()


@app.get("/api/camera/snapshot")
async def camera_snapshot():
    """현재 프레임 1장을 JPEG으로 반환."""
    jpeg = camera.snapshot(timeout=3.0)
    if jpeg is None:
        return Response(content=b"camera unavailable", status_code=503,
                        media_type="text/plain")
    return Response(content=jpeg, media_type="image/jpeg",
                    headers={"Cache-Control": "no-store"})


@app.get("/api/camera/stream")
async def camera_stream():
    """multipart/x-mixed-replace MJPEG 스트림 — <img src=...> 가 곧장 표시."""
    gen = camera.mjpeg_generator()
    return StreamingResponse(
        gen,
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/run/save")
async def save_run():
    """현재 메트릭 누적값을 JSON 으로 덤프."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = RUNS_DIR / f"run_{ts}.json"
    summary = control.metrics_run_summary()
    summary["timestamp"] = ts
    with open(path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    return {"ok": True, "path": str(path), "summary": summary}


# === WebSocket ===

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            data = control.state.to_dict()
            if not control.running and sensor.connected:
                data["sensor"] = sensor.get_data()
            await ws.send_json(data)
            await asyncio.sleep(0.1)
    except (WebSocketDisconnect, Exception):
        pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
