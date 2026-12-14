#!/usr/bin/env python3
"""Launcher that sets GPU-selection hints before Pyglet opens a GL context.

Linux note: GLX device choice is owned by the display server.  These variables
are hints for the NVIDIA PRIME/offload stack; the app prints the renderer the
driver actually gave it, so a mismatch is visible rather than hidden.
"""
from __future__ import annotations

import os
import sys


def main() -> int:
    argv = sys.argv[1:]
    if "--gpu" in argv:
        index = argv.index("--gpu")
        try:
            gpu = int(argv[index + 1])
        except (IndexError, ValueError):
            print("--gpu needs a device index (0 or 1)", file=sys.stderr)
            return 2
        os.environ.setdefault("__NV_PRIME_RENDER_OFFLOAD", "1")
        os.environ.setdefault("__GLX_VENDOR_LIBRARY_NAME", "nvidia")
        if gpu == 1:
            os.environ["DRI_PRIME"] = "1"
            os.environ["__VK_LAYER_NV_optimus"] = "NVIDIA_only"
        del argv[index:index + 2]
    # The renderer imports Pyglet, which creates no context until the Window.
    from workbench.render.app import main as app_main
    return app_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
