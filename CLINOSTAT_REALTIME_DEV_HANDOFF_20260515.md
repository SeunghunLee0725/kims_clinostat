# Clinostat Realtime Control Developer Handoff

This document summarizes the realtime clinostat control work completed on 2026-05-15 and is intended for the next developer who needs to extend, debug, or deploy the system.

## Scope

The work in this handoff covers:

- realtime web controller updates under `web/`
- Windows-oriented runtime bundle under `web_windows/`
- installer scaffolding for Windows deployment
- sensor, motor control, UI, camera, and test updates

Recent related commits in `feat/realtime-control`:

- `9fadfe9` `Add Windows-ready web controller bundle`
- `eff9fb5` `Update realtime clinostat control UI and sensor support`
- `b17e7d7` `feat(web): npj Microgravity 실시간 메트릭 + 6개 논문 전략 + 카메라 스트리밍`

## Repository Layout

Relevant folders:

- `web/`
  - Linux-first realtime controller used during development and live hardware validation
- `web_windows/`
  - Windows-oriented copy for local Windows runtime and installer generation
- `web/static/`
  - desktop and mobile web UI
- `web/tests/`
  - focused regression tests for drive control, sensor parsing, and metrics

Important note:

- The repository root currently contains many unrelated untracked research/doc files.
- When committing controller work, stage only the controller-specific files unless you explicitly want to version the research artifacts.

## What Changed

### 1. IMU Sensor Support Was Reworked

Problem addressed:

- gravity acceleration and gyro values were not being loaded reliably from the connected WitMotion sensor

Key change:

- `web/sensor.py` was updated to support WitMotion/JY901 UART streaming first, with Modbus RTU as fallback

Implementation notes:

- JY901 stream packet parsing for `0x51`, `0x52`, `0x53`
  - acceleration
  - angular rate
  - Euler angles
- startup priming commands are sent after connect
  - unlock command
  - output content enable command
- requested baudrate is used as the first probe candidate
- sensor API default baudrate is `115200`

Why this matters:

- the actual field hardware was confirmed to produce usable values with this path
- gyro values `wx/wy/wz` are now surfaced in the UI

Validation:

- `web/tests/test_sensor.py`

### 2. Reverse Rotation Was Enabled for Both Axes

Problem addressed:

- advanced strategies such as Halton and Fibonacci require sign-aware velocity commands
- previous code path effectively clamped motor speed commands to positive values

Key changes:

- `web/modbus_rtu.py`
  - signed velocity encoding via two's complement
  - AC and BLDC velocity setters now accept negative RPM
- `web/control_loop.py`
  - strategy feedback uses executed angle integration rather than only commanded angle
  - slew-rate limiter added to avoid physically unrealistic jumps

Why this matters:

- reverse rotation was visually verified on the real device
- simulation-like target-chasing strategies are now much closer to actual hardware behavior

Validation:

- `web/tests/test_drive_control.py`

### 3. Operation Condition UI Replaced the Old Strategy Panel

Problem addressed:

- the old "paper strategy" UI was static and mixed selected state with applied state
- it was difficult to inspect formulas, tune parameters, and understand what was actually active

Key changes in `web/static/index.html`:

- section title renamed from `Paper Strategy` to `Operation Condition`
- strategy selection now renders:
  - selected condition
  - editable formula
  - editable parameters
  - active condition
  - applied formula
- formulas are rendered as parameter-substituted math-like expressions
- selected condition updates immediately on dropdown change
- applied condition updates when `Apply` or `Run` is used

Important state distinction:

- `Selected`
  - what the user currently chose in the dropdown
- `Active`
  - what the server has actually applied

This split is intentional and should be preserved.

### 4. Manual Operation Was Split by Axis

Problem addressed:

- outer axis and inner axis needed to be operated independently

Key changes:

- `Manual Operation` card added
- `Outer Axis` and `Inner Axis` have separate:
  - enable state
  - function type
  - base speed
  - amplitude
  - period
  - run/stop buttons
- `STOP ALL` was added

Behavior:

- manual operation clears the active strategy on the server side
- each axis can run independently
- disabled axes output zero via the control loop

Backend support:

- `web/control_loop.py`
- `web/server.py`

### 5. Mobile UI Was Brought to Feature Parity

Problem addressed:

- mobile UI still used old imperative DOM logic and old strategy/start-stop flow

Key changes in `web/static/mobile.html`:

- mobile now mirrors desktop control concepts
  - `Operation Condition`
  - `Manual Operation`
  - `STOP ALL`
- old `START/STOP` speed-function-only path removed
- same state-based rendering model as desktop
- selected vs active condition behavior is consistent with desktop

Practical outcome:

- mobile can now be used for real hardware control with the same mental model as desktop

### 6. Camera Layout and Resize Behavior Were Fixed

Problems addressed:

- camera panel only reacted correctly after full refresh
- enlarge behavior worked but shrink behavior did not
- stream aspect ratio was hard-coded and did not reflect the actual feed

Key changes:

- `web/static/index.html`
- `web/static/mobile.html`

Camera UI behavior now:

- initial aspect ratio comes from `/api/camera/status`
- actual image `naturalWidth/naturalHeight` overrides once frames arrive
- camera frame width and height are recalculated on:
  - stream start
  - frame load
  - browser window resize

Implementation notes:

- CSS custom properties hold native width/height and aspect ratio
- resize logic calculates real frame dimensions based on host width and viewport height

Important scope note:

- camera-related UI and backend adjustments were introduced for the current user's operating setup and monitoring workflow
- treat camera support as environment-specific rather than core clinostat-control logic
- if another deployment does not use a USB monitoring camera, these changes can be considered optional
- do not let camera convenience logic drive core motor/sensor architecture decisions

### 7. Windows-Oriented Runtime Bundle Was Added

New folder:

- `web_windows/`

Purpose:

- keep the Linux-first `web/` intact
- provide a Windows-oriented version that another developer can run or package on Windows

Key differences from `web/`:

- `web_windows/camera.py`
  - Windows camera backend fallback order:
    - `CAP_DSHOW`
    - `CAP_MSMF`
    - `CAP_ANY`
  - default camera device becomes `0` on Windows
- `web_windows/server.py`
  - COM-port friendly fallback enumeration
  - Windows/PyInstaller-aware resource and data path handling
  - bundled run data written under `%LOCALAPPDATA%\ClinostatController\runs`
- `web_windows/launcher.py`
  - launches the browser automatically after the server starts
- `web_windows/run_windows.bat`
  - local Python runtime entrypoint
- `web_windows/build_windows.bat`
  - PyInstaller build entrypoint
- `web_windows/requirements.txt`
  - uses `opencv-python` instead of `opencv-python-headless`

### 8. Windows Installer Scaffolding Was Added

Installer-related files:

- `web_windows/installer/ClinostatController.iss`
- `web_windows/build_installer.bat`

What this provides:

- Inno Setup script for packaging the PyInstaller output into a Windows installer
- one-step batch wrapper that:
  - builds the app bundle if missing
  - locates `ISCC.exe`
  - creates `installer_output\ClinostatController-Setup-0.1.0.exe`

Important limitation:

- final installer build must be executed on Windows
- this Linux environment cannot produce the final Windows installer binary
- camera support in the Windows bundle is still considered user-environment-specific convenience support, not a guaranteed deployment requirement

## Backend Design Notes

### `web/server.py`

Endpoints added or extended:

- `/api/control/start`
- `/api/control/config`
- `/api/control/status`
- `/api/strategies`
- `/api/strategy`
- `/api/camera/status`

Important response additions:

- `strategy_params`
- `config`
- per-strategy `formula`

Behavior to preserve:

- `control_status()` is the main hydration endpoint for frontend state
- the frontend expects this endpoint to fully reconstruct:
  - running state
  - connection state
  - active strategy
  - active strategy params
  - current manual axis config

### `web/control_loop.py`

Important additions:

- `SpeedFunctionParams.enabled`
- `apply_speed_config(...)`
- `speed_config_snapshot()`
- `set_strategy_params(...)`
- slew-rate limiting

Behavioral detail:

- when an axis is disabled, output should remain zero
- strategy and manual operation should remain mutually exclusive in runtime behavior

### `web/strategies.py`

Strategy metadata now includes:

- `description`
- default `params`
- `formula`

Frontend dependency:

- the UI uses this metadata to build the Operation Condition panel
- if you add a new strategy, update `STRATEGY_PRESETS` accordingly

If you add a new strategy:

1. implement the class
2. register it in `STRATEGY_REGISTRY`
3. add `description`, `params`, and `formula` in `STRATEGY_PRESETS`
4. if you want substituted math rendering, update the frontend formula renderer for the new strategy name

## Frontend State Model

Both desktop and mobile now follow the same pattern.

Main client state:

- `running`
- `selectedStrategy`
- `activeStrategy`
- `activeStrategyParams`
- `strategyParams`
- `strategies`
- `strategyMap`
- `controlConfig`

Rendering model:

- state is mutated through small helper functions
- UI subtrees are regenerated from state
- WebSocket updates synchronize `running`, `activeStrategy`, and `activeStrategyParams`

This is not React itself, but it is intentionally React-like state-driven rendering.

## Test Coverage

Primary regression tests:

- `web/tests/test_drive_control.py`
- `web/tests/test_sensor.py`
- `web/tests/test_metrics.py`
- same copies exist under `web_windows/tests/`

Most recently verified commands:

```bash
./web/venv/bin/pytest web/tests/test_drive_control.py web/tests/test_sensor.py web/tests/test_metrics.py -q
./web/venv/bin/pytest 20260323_clinostat_paper/web_windows/tests/test_drive_control.py 20260323_clinostat_paper/web_windows/tests/test_sensor.py 20260323_clinostat_paper/web_windows/tests/test_metrics.py -q
```

Expected result:

- `17 passed`

Also verified:

```bash
./web/venv/bin/python -m py_compile 20260323_clinostat_paper/web_windows/server.py 20260323_clinostat_paper/web_windows/camera.py 20260323_clinostat_paper/web_windows/launcher.py 20260323_clinostat_paper/web_windows/control_loop.py 20260323_clinostat_paper/web_windows/modbus_rtu.py 20260323_clinostat_paper/web_windows/sensor.py 20260323_clinostat_paper/web_windows/strategies.py
```

## Real Hardware Validation Notes

Confirmed during this work:

- reverse rotation physically occurred and was visually confirmed via camera
- gyro values were observed after the sensor changes

Known environment-specific blockers encountered:

- some sandboxed sessions cannot reopen serial ports even if the already-running system can
- ThinkPad LED/ThinkLight control was visible in sysfs but blocked by permissions in this environment

These were environment issues, not controller code issues.

## Windows Build Instructions

### Local Python Run

On Windows:

```bat
cd web_windows
run_windows.bat
```

### Build App Bundle

On Windows:

```bat
cd web_windows
build_windows.bat
```

Expected output:

- `dist\ClinostatController\ClinostatController.exe`

### Build Installer

Requirements:

- Python 3.11
- Inno Setup 6

On Windows:

```bat
cd web_windows
build_installer.bat
```

Expected output:

- `installer_output\ClinostatController-Setup-0.1.0.exe`

## Known Remaining Risks

### Git Push in This Environment

Commits were created locally, but HTTPS push failed in this environment because the Git HTTPS remote helper is missing.

Observed error:

```text
git: 'remote-https' is not a git command
```

This means:

- local commits are safe
- push must be retried from an environment with:
  - normal Git HTTPS support, or
  - working SSH credentials and SSH remote URL

### Windows EXE Not Built Yet

The Windows-oriented source and installer scripts are prepared, but:

- the final `.exe`
- the final `Setup.exe`

have not been produced inside this Linux environment.

### Camera Handling Is User-Environment-Specific

The camera path was useful for this user's monitoring and validation flow, but it should not be assumed to be universally required.

Implications:

- deployments without camera monitoring may not need this feature at all
- camera backend choice and layout behavior may need adjustment per machine
- failures in camera open/resize behavior should be triaged separately from motor/sensor/control issues

### Formula Renderer Is Strategy-Specific

Applied and editable formulas are rendered as math-like expressions in the UI. This renderer is currently strategy-name-aware.

If you add a new strategy and want nice substituted formulas:

- update the frontend formula rendering helper in:
  - `web/static/index.html`
  - `web/static/mobile.html`

## Recommended Next Steps

1. Push the local commits from a fully provisioned Git environment.
2. On a real Windows machine:
   - run `web_windows/build_windows.bat`
   - run `web_windows/build_installer.bat`
3. Test:
   - COM port detection
   - camera open behavior
   - installer-generated shortcuts
   - data save path under `%LOCALAPPDATA%`
4. If Windows distribution will be recurring:
   - add versioning policy
   - add app icon
   - add signed installer workflow

## Files Most Likely To Need Attention Later

- `web/server.py`
- `web/control_loop.py`
- `web/sensor.py`
- `web/modbus_rtu.py`
- `web/strategies.py`
- `web/static/index.html`
- `web/static/mobile.html`
- `web_windows/server.py`
- `web_windows/camera.py`
- `web_windows/build_windows.bat`
- `web_windows/build_installer.bat`
- `web_windows/installer/ClinostatController.iss`

## Summary

The realtime controller is now materially beyond the original state:

- sensor stream handling works for the observed hardware path
- signed reverse rotation is implemented and hardware-validated
- desktop and mobile UIs use the same operation/manual control model
- camera sizing reacts properly to real-time viewport changes
- a Windows-oriented runtime copy exists
- installer scaffolding exists for Windows packaging

The main remaining non-code task is building and pushing from a Windows-capable or fully provisioned Git environment.
