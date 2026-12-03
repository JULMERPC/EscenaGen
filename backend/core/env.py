"""Keeps every model/tool cache inside the project so nothing lands on C:."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CACHE_ROOT = PROJECT_ROOT / ".cache"

_CACHE_VARS = {
    "HF_HOME": "huggingface",
    "HF_HUB_CACHE": "huggingface/hub",
    "TRANSFORMERS_CACHE": "huggingface/transformers",
    "TORCH_HOME": "torch",
    "XDG_CACHE_HOME": "xdg",
    "NUMBA_CACHE_DIR": "numba",
    "MPLCONFIGDIR": "matplotlib",
}


def configure_cache_env() -> None:
    for variable, subdir in _CACHE_VARS.items():
        target = CACHE_ROOT / subdir
        target.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault(variable, str(target))
    # Xet downloads stall on some VPN/proxy setups; plain HTTP is slower but reliable.
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")


configure_cache_env()
