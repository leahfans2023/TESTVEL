from __future__ import annotations

import argparse
import threading
import time
from typing import Any, Dict

import uvicorn

from .config import ConfigManager
from .pipeline import DetectionPipeline
from .ui.server import create_app


def run(config_path: str, schema_path: str | None = None) -> None:
    cfg_mgr = ConfigManager(config_path, schema_path)
    pipeline = DetectionPipeline(cfg_mgr.get())
    pipeline.start()

    # share state with UI
    state: Dict[str, Any] = pipeline.get_ui_state()
    app = create_app(state)

    def _watch_config_updates() -> None:
        while True:
            time.sleep(0.1)
            upd = state.pop("config_update", None)
            if upd is not None:
                try:
                    new_cfg = cfg_mgr.update(upd)
                    pipeline.cfg = new_cfg
                except Exception:
                    pass

    threading.Thread(target=_watch_config_updates, daemon=True).start()

    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--schema", default="/workspace/app/schema.json")
    args = parser.parse_args()
    run(args.config, args.schema)

