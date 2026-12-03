import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows SAPI only")

pytest.importorskip("soundfile")

from backend.services.text_to_speech import sapi_service


def test_sapi_lists_voices_and_synthesizes():
    voices = sapi_service.list_voices()
    assert voices, "No SAPI voices installed"
    result = sapi_service.synthesize("Prueba de narracion para el recap.", speed=1.0)
    path = Path(result["path"])
    assert path.exists() and path.stat().st_size > 1000
    assert result["duration"] > 0.3
