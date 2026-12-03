# AI Recap Studio — Roadmap

Aplicación local para generar videos promocionales verticales (9:16) de películas,
series y animes a partir de material audiovisual autorizado, seleccionando escenas
reales relacionadas con la narración.

---

## Estado actual

| Fase | Estado | Verificación |
|---|---|---|
| 0. Diagnóstico | ✅ completada | comandos reales, ver abajo |
| 1. Dependencias | ⏳ pendiente de autorización | resolución `uv` OK (126 paquetes) |
| 2. Importación + escenas | 🔨 código escrito, sin probar | falta instalar deps |
| 3. Transcripción + CLIP | ⬜ pendiente | |
| 4. Guion + selección de clips | ⬜ pendiente | |
| 5. Narración (Kokoro) | ⬜ pendiente | |
| 6. Edición + render | ⬜ pendiente | |
| 7. Interfaz | ⬜ pendiente | |
| 8. Integración y optimización | ⬜ pendiente | |

Regla: no se avanza de fase sin un test real que pase.

---

## Diagnóstico verificado (2026-12-02)

| Componente | Estado | Detalle |
|---|---|---|
| OS | ✅ | Windows 11 Pro, build 26300 |
| CPU | ✅ | Intel i5-11260H, 6C/12T |
| RAM | ✅ | 23.7 GB |
| GPU | ⚠️ | RTX 3050 Laptop, **4096 MiB VRAM**, driver 621.40, 463 MiB usados en idle |
| NVENC | ✅ | encode real `h264_nvenc` 1080×1920 verificado |
| FFmpeg / FFprobe | ✅ | 9.0.2 full build (nvenc, nvdec, libass, freetype, x264/x265) |
| Python | ✅ | 3.12.14 gestionado por `uv` (3.9/3.13/3.14 también presentes) |
| uv | ✅ | 0.12.6 |
| Node / npm | ✅ | 26.1.0 / 11.13.0 |
| Git | ✅ | 2.54.0 |
| Ollama | ❌ | no instalado (instalación previa abortada por el usuario) |
| PyTorch | ❌ | no instalado |
| Disco C | ⚠️ | 46.9 GB libres |
| Disco D | ✅ | 221.8 GB libres |
| Puertos | ✅ | 8100 libre. **8000/9500 ocupados por `godot_ai`** → no usar |
| LongPaths / DevMode | ✅ | activos |

### Resolución de dependencias (dry-run, Python 3.12)

`fastapi 0.165.0`, `scenedetect 0.7.3`, `open-clip-torch 4.2.2`,
`faster-whisper 1.2.1` (+ `ctranslate2 4.9.1`), `kokoro 0.9.4` (+ `misaki 0.9.4`,
`espeakng-loader 0.2.4`), `torch 2.15.0`, `torchvision 0.29.2`.
Sin conflictos de resolución.

---

## Decisiones técnicas

1. **Python 3.12** (no 3.11). Resolución verificada; evita wheels faltantes de 3.13/3.14.
   Aislado en `backend/.venv` con `uv`.
2. **Raíz del proyecto = directorio de trabajo actual**
   (`D:\CasGitHup\generador de video`). Si preferís `D:\AI-Recap-Studio`, se mueve.
3. **Puerto backend 8100**. 8000/9500 están tomados por `godot_ai`.
4. **SQLite con `sqlite3` + `aiosqlite`**, sin ORM. Esquema explícito, migraciones por SQL.
5. **PySceneDetect solo para cortes**. Los fotogramas representativos se extraen con
   FFmpeg (`-ss` + `-frames:v 1`), no leyendo el video frame por frame.
6. **Proxies**: detección sobre video original con `frame_skip`; miniaturas a 320 px.
7. **Caché por hash**: `sha256(archivo + parámetros)`. Reprocesar la misma película
   devuelve los mismos cortes sin volver a analizar.
8. **GPU secuencial**: un único `ThreadPoolExecutor(max_workers=1)` para tareas pesadas
   y lock global de modelo. Con 4 GB no se solapan CLIP, Whisper y Ollama.
9. **Torch CUDA** desde el índice oficial (`cu128`, fallback `cu126`, fallback CPU).
   El render usa NVENC por FFmpeg, no torch.
10. **Nada de video generativo local** (SVD/AnimateDiff/Wan): no entra en 4 GB.
    Los clips salen del material original del usuario.

---

## Fases y tareas

### Fase 1 — Dependencias (pendiente de autorización)
- [x] Estructura de carpetas
- [x] `backend/requirements.txt` + `backend/pyproject.toml`
- [x] `.env.example`, `.gitignore`
- [x] Scripts `setup/start/stop/status/test`
- [ ] Instalar torch CUDA + deps (≈3.5 GB)
- [ ] Descargar CLIP ViT-B/32 (≈350 MB)
- [ ] Descargar Whisper small (≈500 MB)
- [ ] Descargar Kokoro-82M + voces ES (≈330 MB)
- [ ] Instalar Ollama + `qwen2.5:3b-instruct-q4_K_M` (≈2.9 GB)

### Fase 2 — Importación y escenas
- [x] `media_probe` (ffprobe → duración, resolución, fps, códecs, pistas)
- [x] Detector de escenas + miniaturas + caché
- [x] API de proyectos / media / escenas
- [ ] Prueba real con un clip de 30 s

### Fase 3 — Transcripción y análisis visual
- [ ] Faster-Whisper (small, int8, GPU con fallback CPU)
- [ ] Asociación diálogo ↔ escena
- [ ] OpenCLIP ViT-B/32 + embeddings cacheados
- [ ] Búsqueda semántica por similitud coseno

### Fase 4 — Guion y selección
- [ ] Cliente Ollama + prompt anti-spoiler con sinopsis/transcripción
- [ ] JSON estructurado validado con Pydantic
- [ ] Matcher visual + diálogo + posición temporal
- [ ] Alternativas cuando la confianza es baja (nunca reemplazo silencioso)

### Fase 5 — Narración
- [ ] Kokoro ES (`ef_dora`, `em_alex`, `em_santa`), WAV en caché
- [ ] Duración real de voz → duración de escenas
- [ ] Previsualización y regeneración por segmento

### Fase 6 — Edición y render
- [ ] Corte 9:16 (centrado / fondo desenfocado / encuadre manual)
- [ ] Ken Burns, transiciones, música, ducking, normalización
- [ ] Subtítulos ASS/SRT + incrustado en zona segura
- [ ] H.264 NVENC con fallback libx264
- [ ] Remotion para capas animadas

### Fase 7 — Interfaz
- [ ] React + TS + Vite + Tailwind, estética oscura
- [ ] Dashboard, Nuevo proyecto, Biblioteca, Editor de guion, Editor de video, Exportación

### Fase 8 — Integración
- [ ] Video de 30 s end-to-end con audio y subtítulos sincronizados
- [ ] Perfilado de VRAM y tiempos

---

## Errores y correcciones

| Fecha | Error | Solución |
|---|---|---|
| 2026-12-02 | `uv pip install pyscenedetect` → paquete inexistente | el nombre en PyPI es `scenedetect` |
| 2026-12-02 | `uv pip install` sobre el Python de `uv` → "externally managed" | crear venv propio (`backend/.venv`) |
| 2026-12-02 | `winget install Ollama` abortado por el usuario | Ollama queda pendiente |

---

## Riesgos conocidos

- **4 GB VRAM**: CLIP + Whisper + Ollama nunca en paralelo. Whisper small int8 ≈1 GB,
  CLIP ViT-B/32 ≈0.6 GB, Qwen2.5 3B Q4 ≈2 GB.
- **OpenCV 5** rompe supuestos de PySceneDetect 0.7.x → se fija `<5`.
- **`edge-tts`** (servicio de Microsoft) queda descartado por ToS para contenido
  monetizado. Se usa Kokoro (Apache-2.0).
- **Node 26** puede romper deps de Remotion → fallback Node 22 LTS.
- **Spoilers**: el guion se valida contra la sinopsis y el nivel de spoiler elegido;
  nunca se inventan hechos fuera del material cargado.

---

## Licencias (uso comercial individual)

| Componente | Licencia | Uso comercial |
|---|---|---|
| PySceneDetect | BSD-3-Clause | sí |
| OpenCLIP (código) | MIT | sí |
| CLIP ViT-B/32 (pesos LAION) | MIT | sí |
| Faster-Whisper | MIT | sí |
| Whisper (pesos) | MIT | sí |
| Kokoro-82M | Apache-2.0 | sí |
| FFmpeg (build gyan) | GPL | sí (distribución binaria sujeta a GPL) |
| Remotion | Remotion License | gratis para individuos y ≤3 empleados |
| Ollama | MIT | sí |
| Qwen2.5 3B/7B | Apache-2.0 | sí |

---

## Registro 2026-12-02 (tarde) - integracion de IA real

- **PyAV 19 incompatible con faster-whisper 1.2.1** (v.open(metadata_errors=...) ya no existe).
  Solucion: decodificar audio con FFmpeg a f32le 16 kHz mono y pasar un 
p.ndarray a
  model.transcribe (sin PyAV). Ver ackend/services/transcription/whisper_service.py.
- **CTranslate2 reporta CUDA pero falta cublas64_12.dll**: whisper_device=auto ahora exige
  tambien 	orch.cuda.is_available(); ademas si el runtime falla, se reintenta en CPU y se
  fija el device a cpu. Whisper tiny en CPU transcribio el clip de prueba en espanol (prob 1.0).
- **El cliente de Hugging Face se cuelga** con las URLs xet-bridge (torch y CLIP quedaban en 0 B).
  Solucion: descargar con scripts/download-file.ps1 (curl -C - con reintentos y limite de
  velocidad) y cargar local:
  - CLIP: models/clip/open_clip_model.safetensors (605 MB) -> load_file + load_state_dict.
  - Kokoro: models/kokoro/kokoro-v1_0.pth (327 MB), config.json y oices/ef_dora.pt;
    se parchea hf_hub_download en kokoro.model/kokoro.pipeline para servir archivos locales.
- **Wheel de torch**: el nombre debe incluir el ABI (	orch-2.9.1+cpu-cp312-cp312-win_amd64.whl);
  torchvision debe emparejar (0.24.1+cpu para torch 2.9.1). torchvision 0.29.2 rompe con
  operator torchvision::nms does not exist.
- **Video sin pista de audio**: FFmpeg falla al decodificar; ahora se guarda un transcript vacio
  (NoAudioError) y el pipeline continua con matching visual por CLIP.
- **Bug corregido** en POST /api/projects/{id}/generate: pasaba project_id duplicado.
  Se agrego script_id opcional para reutilizar un guion existente sin Ollama, y el runner
  inyecta un callback de progreso en cualquier funcion que acepte progress.
- **Validado end-to-end** con demo.mp4 + guion manual: CLIP (local, CPU) + Kokoro espanol
  (ef_dora) + subtitulos ASS quemados + NVENC. Salida: 1080x1920, h264+aac, 6.17 s
  (output/af0bdcf854e044c28373605f31a021ae_5e587070.mp4). 13 tests pasan.
- **Ollama**: instalador de Windows pesa 1.95 GB (descargando con curl); luego
  ollama pull qwen2.5:3b (~1.9 GB). ETA depende de la red (~100 min el instalador a 335 KB/s).
