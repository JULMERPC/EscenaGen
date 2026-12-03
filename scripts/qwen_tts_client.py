"""Use the isolated Qwen environment to call the local, already loaded model."""
import json
import shutil
import sys
from pathlib import Path


def main(request_path, result_path):
    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    try:
        from gradio_client import Client, handle_file
        client = Client(request["url"], verbose=False, download_files=request["download_dir"])
        audio, status = client.predict(
            handle_file(request["reference_audio"]), request["reference_text"], False,
            request["text"], "Spanish", api_name="/run_voice_clone",
        )
        if not audio or not Path(audio).is_file():
            raise RuntimeError(status or "Qwen no devolvió un archivo de audio")
        shutil.copyfile(audio, request["output"])
        result = {"path": request["output"], "status": status}
        code = 0
    except Exception as exc:
        result = {"error": str(exc)}
        code = 1
    Path(result_path).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
