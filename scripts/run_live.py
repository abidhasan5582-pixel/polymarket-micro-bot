#!/usr/bin/env python3
"""Run the Polymarket bot in live mode.

WARNING: This will trade with real USDC on Polygon.
Set demo: false in config/settings.yaml before running.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.main import main

if __name__ == "__main__":
    asyncio.run(main())
