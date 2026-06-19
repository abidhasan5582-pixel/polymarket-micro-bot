#!/usr/bin/env python3
"""Run the Polymarket $30 bot in demo (shadow) mode."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.main import main

if __name__ == "__main__":
    asyncio.run(main())
