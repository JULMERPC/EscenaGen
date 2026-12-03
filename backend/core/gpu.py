import gc
import threading
from contextlib import contextmanager

_HEAVY_LOCK = threading.Lock()


@contextmanager
def heavy_task():
    """Serializes every GPU/CPU-heavy model task (4 GB VRAM budget)."""
    with _HEAVY_LOCK:
        try:
            yield
        finally:
            free_memory()


def cuda_available() -> bool:
    try:
        import torch

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def ctranslate_cuda_available() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def free_memory() -> None:
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
