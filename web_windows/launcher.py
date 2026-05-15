import os
import threading
import time
import webbrowser

import uvicorn

from server import app


def _open_browser(host: str, port: int) -> None:
    if os.getenv("CLINOSTAT_NO_BROWSER") == "1":
        return
    time.sleep(1.5)
    webbrowser.open(f"http://{host}:{port}")


def main() -> None:
    host = os.getenv("CLINOSTAT_HOST", "127.0.0.1")
    port = int(os.getenv("CLINOSTAT_PORT", "8000"))
    threading.Thread(target=_open_browser, args=(host, port), daemon=True).start()
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
