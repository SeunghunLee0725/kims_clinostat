# Clinostat Windows Version

`web_windows/` is a Windows-oriented copy of the realtime clinostat controller.

## What changed

- COM port friendly server fallback
- Windows camera backend selection (`CAP_DSHOW`, `CAP_MSMF`, fallback `CAP_ANY`)
- PyInstaller-friendly resource path handling
- Browser launcher entrypoint
- Windows batch scripts for run/build

## Run on Windows

1. Install Python 3.11.
2. Open `cmd` in this folder.
3. Run:

```bat
run_windows.bat
```

The server starts on `http://127.0.0.1:8000` and opens the browser automatically.

## Build EXE on Windows

Build must be done on Windows. Cross-building the final `.exe` from Linux is not supported here.

```bat
build_windows.bat
```

Output:

- `dist\ClinostatController\ClinostatController.exe`

## Build Installer on Windows

1. Install Inno Setup 6.
2. Build the app bundle first, or let the installer script build it automatically.
3. Run:

```bat
build_installer.bat
```

Output:

- `installer_output\ClinostatController-Setup-0.1.0.exe`

Installer script:

- `installer\ClinostatController.iss`

## Notes

- Camera defaults to device `0` on Windows.
- Saved run JSON files are written under `%LOCALAPPDATA%\ClinostatController\runs` when bundled.
- Serial auto-detect still prefers USB VID/PID matches when pyserial reports them.
- Final installer build must be executed on Windows because Inno Setup is Windows-only.
