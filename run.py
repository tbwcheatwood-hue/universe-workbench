#!/usr/bin/env python3
"""Launcher that sets GPU-selection hints before Pyglet opens a GL context.

Linux note: GLX device choice is owned by the display server.  These variables
are hints for the NVIDIA PRIME/offload stack; the app prints the renderer the
driver actually gave it, so a mismatch is visible rather than hidden.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _use_local_venv() -> None:
    """Make ./run.py use the checkout's environment, like ./run.sh does."""
    root = Path(__file__).resolve().parent
    python = root / ".venv" / "bin" / "python"
    if python.is_file() and Path(sys.executable).absolute() != python.absolute():
        os.execv(str(python), [str(python), str(Path(__file__).resolve()), *sys.argv[1:]])


def main() -> int:
    _use_local_venv()
    argv = sys.argv[1:]
    if "--gpu" in argv:
        index = argv.index("--gpu")
        try:
            gpu = int(argv[index + 1])
        except (IndexError, ValueError):
            print("--gpu needs a device index (0 or 1)", file=sys.stderr)
            return 2
        if gpu not in (0, 1):
            print("--gpu needs a device index (0 or 1)", file=sys.stderr)
            return 2
        os.environ.setdefault("__NV_PRIME_RENDER_OFFLOAD", "1")
        os.environ.setdefault("__GLX_VENDOR_LIBRARY_NAME", "nvidia")
        if gpu == 1:
            os.environ["DRI_PRIME"] = "1"
            os.environ["__VK_LAYER_NV_optimus"] = "NVIDIA_only"
        del argv[index:index + 2]
    # The renderer imports Pyglet, which creates no context until the Window.
    try:
        from workbench.render.app import main as app_main
        return app_main(argv)
    except ModuleNotFoundError as exc:
        print(f"Missing Python package {exc.name!r}. Run ./setup.sh first.", file=sys.stderr)
        return 2
    except Exception as exc:
        if exc.__class__.__name__ == "NoSuchDisplayException" or "display" in str(exc).lower():
            print("Universe Workbench needs a graphical display (X11 or XWayland).", file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    raise SystemExit(main())
