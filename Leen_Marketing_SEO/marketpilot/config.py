"""Runtime paths for local MarketPilot development.

The posts export ships under the project ``data`` directory. Deployments can
override it with MARKETPILOT_POSTS_CSV without changing application code.
"""
import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
_LOCAL_POSTS_CSV = (
    PROJECT_ROOT
    / "data"
    / "MarketPilot - LeMoN Data"
    / "05_Marketing"
    / "6a_posts_last_6_months.csv"
)

# Keep a string path for compatibility with existing callers and tests.
POSTS_CSV = os.environ.get("MARKETPILOT_POSTS_CSV", str(_LOCAL_POSTS_CSV))
