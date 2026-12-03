# AI Recap Studio

Crea promociones verticales con tus clips, narración en español y subtítulos. Funciona localmente en Windows. Los originales se conservan: la importación por ruta solo los lee.

## Abrir y crear un video

Haz doble clic en **Abrir AI Recap Studio.cmd**, o ejecuta:

```powershell
.\scripts\open.ps1
```

La interfaz está en http://127.0.0.1:8100.

1. Crea un proyecto con el título, estilo, sinopsis y duración deseada.
2. Importa un video por ruta o selección de archivo.
3. Usa **Escribir mi propio guion**, con una frase por línea, o **Generar guion** cuando Qwen esté instalado.
4. Puedes escuchar cada segmento y elegir una escena. Guarda los cambios antes de exportar.
5. Elige el encuadre y pulsa **Generar video completo**. Activa **Usar guion actual** para conservar tu texto y elecciones.

El botón completo detecta escenas, transcribe, busca material visual cuando hace falta, sintetiza la voz y renderiza. Los videos aparecen en el proyecto y en `output/`. La duración final depende de la voz; el objetivo de 30–90 segundos orienta el guion.

## Resident Evil: Noche Cero

La promoción está en `output/Resident Evil - Noche Cero - Promo.mp4`: 37.23 segundos, 1080 × 1920, H.264 + AAC. Usa diez clips aportados por el usuario y copias recortadas para quitar la interfaz de la grabación de pantalla. Incluye voz Kokoro, subtítulos y ambiente sonoro sintetizado localmente.

También está `output/Resident Evil - Noche Cero - Automatico.mp4`: 32.5 segundos, con narración generada por Qwen y un cierre automático que menciona la obra.

La versión con tu voz está en `output/Resident Evil - Noche Cero - Mi voz.mp4`: 53 segundos, 1080 × 1920. Reutiliza el audio de Qwen que aprobaste en `resultado/audioresultado.wav`, con subtítulos sincronizados y música.

## Usar tu voz con Qwen3-TTS

Abre la aplicación y selecciona **Resident Evil · Mi voz**. El selector **Voz del proyecto** permite elegir **Mi voz (234454)**. Activa **Usar guion actual** para conservar el texto y pulsa **Generar video completo**. Qwen genera la narración completa de una vez para conservar continuidad entre frases. También puedes escuchar una muestra por segmento.

Para reutilizar exactamente una narración ya generada, carga su WAV en la opción de narración del proyecto. El guion actual debe corresponder a lo que dice ese audio. Aquí se carga el resultado de Qwen, por ejemplo `audioresultado.wav`; la grabación de referencia ya está configurada en el perfil.

El perfil privado está en `assets/voices/mi_voz/`. Usa únicamente un fragmento claro de `234454.wav`, entre 25.55 y 30.60 segundos, con su transcripción. Los archivos originales permanecen intactos. Los perfiles y el entorno `.venv-qwen-tts` están excluidos de Git.

El inicio de la aplicación prepara Qwen3-TTS en http://127.0.0.1:7861 y reutiliza el servidor si ya está abierto. Para iniciarlo por separado, ejecuta `scripts/start-qwen-tts.ps1`. El modelo local es Qwen3-TTS-12Hz-0.6B-Base y funciona en CPU; la primera carga y la generación pueden tardar varios minutos. No hace falta descargarlo de nuevo en este equipo.

La carpeta `projects/resident-evil-noche-cero/` contiene las copias, el identificador del proyecto y los resultados de ambos renders. El título corresponde al solicitado por el usuario. El guion de la versión de 37.23 s fue preparado de forma asistida; la versión automática sí usa Qwen.

## Guiones automáticos locales

Ollama portátil está en `tools/ollama/`, con modelos en `models/ollama/`. Usa CPU para no ocupar la VRAM necesaria para otros procesos. El render utiliza NVENC y puede recurrir a CPU.

```powershell
.\scripts\install-ollama.ps1
```

Si la descarga integrada se estanca, utiliza la alternativa reanudable desde el registro oficial:

```powershell
.\backend\.venv\Scripts\python.exe scripts\download_qwen.py
```

Esta alternativa comprueba cada capa contra el SHA-256 del manifiesto antes de habilitar el modelo. Conserva los segmentos descargados para reanudar. El modelo configurado es `qwen2.5:3b-instruct-q4_K_M` (aproximadamente 1.93 GB). En este equipo ya está descargado, verificado y probado de principio a fin. Puedes comprobarlo con `scripts/status.ps1`.

## Administración

```powershell
.\scripts\start.ps1
.\scripts\status.ps1
.\scripts\test.ps1
.\scripts\stop.ps1
```

`stop.ps1` detiene el backend del proyecto; Ollama puede seguir disponible en localhost. Los logs están en `logs/`. Los trabajos terminados se conservan en SQLite; tras un reinicio, los interrumpidos muestran un error y pueden iniciarse otra vez.

Para preparar un equipo nuevo: instala uv y FFmpeg/FFprobe y ejecuta `scripts/setup.ps1`. Usa `-CpuOnly` cuando no haya un entorno CUDA compatible. La voz española y CLIP requieren sus pesos: consulta `scripts/install-ai.ps1` y `.env.example`. La configuración de este equipo usa Whisper tiny y PyTorch CPU.

## Estado y límites

Consulta `ROADMAP.md` para las verificaciones actuales. La interfaz React/TypeScript se compila con Vite y se sirve desde FastAPI. Para reconstruirla, ejecuta `scripts/build-ui.ps1`. Requiere Node compatible con Vite (este equipo usa Node 26). La compilación comprueba los tipos estrictamente. Si falta `frontend/dist`, se conserva la interfaz estática de respaldo. Las capas avanzadas de Remotion siguen como ampliación del render actual con FFmpeg.

Qwen trabaja en CPU y puede tardar varios minutos. Añade una sinopsis concreta para obtener una narración más específica. El sistema valida extensión, estructura, repeticiones y plataformas no respaldadas antes de guardar; los borradores rechazados quedan en la carpeta `script-drafts` del proyecto. Si el idioma de los diálogos no se detecta claramente, no se usan como hechos para el guion.

Con Qwen3-TTS o una narración importada, Whisper proporciona marcas de tiempo para alinear las palabras del guion, conservando su ortografía. La exportación avisa si no puede alinear suficientemente el audio con el texto. Con las voces anteriores, los tiempos se estiman dentro de cada segmento. Las elecciones visuales automáticas requieren revisión editorial.

Documentación de la API: http://127.0.0.1:8100/docs.
