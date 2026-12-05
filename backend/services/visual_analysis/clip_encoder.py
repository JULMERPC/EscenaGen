import logging
import uuid
from pathlib import Path
from typing import Any

import numpy as np

from ...core import repo
from ...core.config import settings
from ...core.gpu import cuda_available, heavy_task

logger = logging.getLogger("ai-recap.clip")

_model = None
_preprocess = None
_tokenizer = None
_device = "cpu"


def _weights_path() -> Path:
    return settings.path("models", "clip") / "open_clip_model.safetensors"


def get_clip():
    global _model, _preprocess, _tokenizer, _device
    if _model is None:
        import open_clip

        _device = "cuda" if cuda_available() else "cpu"
        logger.info("Loading OpenCLIP %s/%s on %s", settings.clip_model, settings.clip_pretrained, _device)
        local_weights = _weights_path()
        if local_weights.exists():
            model, _, preprocess = open_clip.create_model_and_transforms(
                settings.clip_model, pretrained=None
            )
            from safetensors.torch import load_file

            model.load_state_dict(load_file(str(local_weights)))
            logger.info("Loaded OpenCLIP weights from %s", local_weights)
        else:
            cache_dir = settings.path("models", "clip")
            try:
                model, _, preprocess = open_clip.create_model_and_transforms(
                    settings.clip_model,
                    pretrained=settings.clip_pretrained,
                    cache_dir=str(cache_dir),
                )
            except TypeError:
                model, _, preprocess = open_clip.create_model_and_transforms(
                    settings.clip_model, pretrained=settings.clip_pretrained
                )
        model.eval()
        if _device == "cuda":
            model = model.cuda()
        _model = model
        _preprocess = preprocess
        _tokenizer = open_clip.get_tokenizer(settings.clip_model)
    return _model, _preprocess, _tokenizer, _device


def _normalize(array: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(array, axis=-1, keepdims=True)
    norm[norm == 0] = 1.0
    return array / norm


def encode_images(paths: list[str | Path], batch_size: int = 8) -> np.ndarray:
    import torch
    from PIL import Image

    model, preprocess, _, device = get_clip()
    vectors: list[np.ndarray] = []
    with heavy_task(), torch.no_grad():
        for offset in range(0, len(paths), batch_size):
            batch_paths = paths[offset : offset + batch_size]
            tensors = []
            for path in batch_paths:
                with Image.open(path) as image:
                    tensors.append(preprocess(image.convert("RGB")))
            batch = torch.stack(tensors)
            if device == "cuda":
                batch = batch.cuda()
            features = model.encode_image(batch)
            features = features / features.norm(dim=-1, keepdim=True)
            vectors.append(features.detach().cpu().float().numpy())
    if not vectors:
        return np.empty((0, 512), dtype=np.float32)
    return _normalize(np.concatenate(vectors, axis=0)).astype(np.float32)


def encode_text(query: str) -> np.ndarray:
    import torch

    model, _, tokenizer, device = get_clip()
    with heavy_task(), torch.no_grad():
        tokens = tokenizer([query])
        if device == "cuda":
            tokens = tokens.cuda()
        features = model.encode_text(tokens)
        features = features / features.norm(dim=-1, keepdim=True)
        return features.detach().cpu().float().numpy()[0]


def embed_project_scenes(project_id: str, media_id: str,progress=None) -> dict[str, Any]:
    media = repo.get_media(media_id)
    if media is None or media["project_id"] != project_id:
        raise ValueError("Media not found for this project")

    scenes = [scene for scene in repo.list_scenes(project_id, media_id) if scene.get("thumbnail_path")]
    if not scenes:
        raise ValueError("No scenes with thumbnails. Run scene detection first.")

    repo.set_project_status(project_id, "embedding")
    try:
        from ..scene_detection.detector import extract_thumbnail
        paths=[];groups=[]
        samples=settings.path('cache','scene-samples',media['sha256'])
        for index,scene in enumerate(scenes):
            if progress:progress(f"Preparando tres muestras por escena · {index+1}/{len(scenes)}",.4*index/len(scenes))
            frames=[]
            for i,fraction in enumerate((.15,.5,.85)):
                target=samples/f"{scene['idx']:04d}_{scene['start_time']:.3f}_{scene['end_time']:.3f}_{i}.jpg"
                stamp=min(scene['end_time']-.001,scene['start_time']+scene['duration']*fraction)
                if target.exists() or extract_thumbnail(media['path'],stamp,target):frames.append(str(target))
            if not frames:frames=[scene['thumbnail_path']]
            repo.set_scene_frames(scene['id'],frames)
            groups.append((len(paths),len(frames)));paths.extend(frames)
        if progress:progress(f'Analizando {len(paths)} imágenes con CLIP',.45)
        vectors = encode_images(paths)
        out_dir = settings.path("cache", "embeddings", media["sha256"])
        for scene,(offset,count) in zip(scenes,groups):
            target = out_dir / f"{scene['idx']:04d}_{scene['start_time']:.3f}_{scene['end_time']:.3f}_multi.npy"
            temporary=target.with_suffix('.'+uuid.uuid4().hex+'.tmp')
            try:
                with temporary.open('wb') as handle:np.save(handle,vectors[offset:offset+count])
                temporary.replace(target)
            finally:temporary.unlink(missing_ok=True)
            repo.set_scene_embedding(scene["id"], str(target))
    except Exception:
        repo.set_project_status(project_id, "error")
        raise

    repo.set_project_status(project_id, "embedded")
    return {"media_id": media_id, "scenes_embedded": len(scenes)}


def needs_index(scene):
    try:
        vector=np.load(scene.get('embedding_path') or '',allow_pickle=False)
        return vector.ndim!=2 or not all(vector.shape) or not np.isfinite(vector).all()
    except (OSError,ValueError):return True


def frame_similarity(vector,query):
    frames=np.atleast_2d(vector)
    if frames.shape[1]!=len(query) or not np.isfinite(frames).all():raise ValueError('Invalid scene vectors')
    scores=_normalize(frames)@query
    return float(.7*scores.max()+.3*scores.mean())


def search_scenes(
    project_id: str,
    query: str,
    *,
    media_id: str | None = None,
    top_k: int = 10,
) -> list[dict[str, Any]]:
    scenes = repo.list_scenes(project_id, media_id)
    indexed = [scene for scene in scenes if scene.get("embedding_path")]
    if not indexed:
        raise ValueError("No scene embeddings found. Run the embeddings job first.")

    query_vector = encode_text(query)
    scored: list[dict[str, Any]] = []
    for scene in indexed:
        try:
            vector = np.load(scene["embedding_path"]).astype(np.float32)
        except (OSError, ValueError):
            continue
        try:similarity=frame_similarity(vector,query_vector)
        except ValueError:continue
        scored.append(
            {
                "scene_id": scene["id"],
                "media_id": scene["media_id"],
                "idx": scene["idx"],
                "start_time": scene["start_time"],
                "end_time": scene["end_time"],
                "duration": scene["duration"],
                "transcript": scene.get("transcript", ""),
                "thumbnail_path": scene.get("thumbnail_path"),
                "score": round(similarity, 4),
                "frame_samples":len(np.atleast_2d(vector)),
                'visual_description':scene.get('visual_description',''),
                'description_query_en':scene.get('description_query_en',''),
                'description_reviewed':bool(scene.get('description_reviewed')),
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[: max(1, top_k)]
