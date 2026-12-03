# AI Recap Studio — estado verificado

Actualizado el 3 de diciembre de 2026. El historial previo se conserva en `ROADMAP.history.md`.

## Entrega disponible

- Aplicación local: http://127.0.0.1:8100.
- Acceso con doble clic: `Abrir AI Recap Studio.cmd`.
- Promoción real: `output/Resident Evil - Noche Cero - Promo.mp4`.
- Resultado asistido: 37.233 s, 1080 × 1920, 30 fps, H.264 NVENC + AAC.
- Resultado automático: `output/Resident Evil - Noche Cero - Automatico.mp4`, 32.5 s, mismos códecs y resolución. Qwen escribió el cuerpo; la aplicación añadió el cierre con el título.
- Ambos archivos fueron comprobados con FFprobe y fotogramas revisados visualmente.
- Versión con voz personal: `output/Resident Evil - Noche Cero - Mi voz.mp4`, 53 s, 1080 × 1920, 30 fps, H.264 NVENC + AAC. Reutiliza la narración de Qwen aprobada por el usuario; se revisaron metadatos y un fotograma con subtítulos.
- Fuentes: diez grabaciones proporcionadas en `C:\Users\Puma\Videos\residenevil`.
- Copias recortadas en D: eliminan el navegador y los bordes; los originales permanecen intactos.
- Guion asistido, Kokoro `ef_dora`, subtítulos, título y ambiente sonoro sintetizado localmente.

## Funciones y evidencia

| Función | Estado | Verificación |
|---|---|---|
| Importación, metadatos y escenas | Funcional | Diez clips reales importados, detectados y transcritos |
| Whisper | Funcional en CPU | Transcripción real de los clips; modelo tiny configurado |
| CLIP | Funcional en CPU | Pesos locales y ejecución real en el pipeline |
| Guion asistido y edición | Funcional | Creación desde la interfaz sin depender de Ollama |
| Guion automático con Qwen | Funcional | 1.93 GB verificados con SHA-256; guion real y MP4 automático exportado |
| Selección automática y manual | Funcional | La elección manual se conserva al guardar y exportar |
| Voz española y escucha por segmento | Funcional | Kokoro local en promoción real |
| Qwen3-TTS con voz personal | Funcional en CPU | Referencia exclusiva de 234454.wav; muestra nueva sintetizada y selector de perfil |
| Narración WAV importada | Funcional | Audio aprobado integrado en el MP4 de 53 segundos |
| Subtítulos | Funcional | Qwen y WAV importado: alineación del guion con marcas de Whisper; otras voces: estimación por segmento |
| Render y encuadre | Funcional | Vertical centrado o plano completo con fondo desenfocado |
| Música y voz | Funcional | Compresión lateral para reducir la música durante la narración |
| Trabajos persistentes | Funcional | Resultados en SQLite; reinicios marcan los trabajos interrumpidos |
| Interfaz web local | Funcional | FastAPI sirve la interfaz; carga de archivos, edición, escenas, voz y videos |
| React/TypeScript + Vite | Funcional | Compilación estricta y build de producción; selección de proyecto, guardado y audio comprobados en navegador |
| Remotion | Ampliación pendiente | El render funcional actual usa FFmpeg |
| Animaciones avanzadas y editor de línea de tiempo | Pendiente | No incluidos en esta entrega |

## Verificación

`backend/.venv/Scripts/python.exe -m pytest backend/tests -q`: **28 pruebas superadas**, incluidas persistencia, selección manual, caché por idioma/modelo, guiones rechazados, cierre sin duplicados y voz personal. Tras los ajustes finales, las cinco pruebas de voz personal y pipeline volvieron a pasar.

`scripts/build-ui.ps1 -SkipInstall`: TypeScript estricto y build de producción correctos (React 19.3.1, TypeScript 7.0.2, Vite 8.4.1).

La interfaz React se comprobó en navegador: selección del proyecto, carga de su guion y videos, guardado y audio WAV reproducible.

Prueba real desde el navegador: crear proyecto, importar video, escribir guion y generar MP4 con voz. También se produjo la promoción de Resident Evil a través de la API y los servicios reales.

Los fotogramas iniciales y finales se revisaron visualmente. FFprobe confirmó los códecs, la resolución y la duración de la salida.

## Correcciones de esta continuación

- Qwen3-TTS usa un entorno separado y reutiliza el servidor local, sin cargar un segundo modelo en RAM. El inicio detecta el servidor y evita procesos duplicados.
- La voz personal se guarda por proyecto. Una falla de Qwen se informa sin sustituir silenciosamente la voz.
- La narración personal se sintetiza completa una sola vez; también se puede importar un WAV terminado. La alineación conserva las palabras del guion y rechaza audios que no coinciden suficientemente.
- La caché de voz distingue texto, referencia, transcripción y velocidad. Los perfiles privados quedan fuera de Git.
- El pipeline detecta escenas antes de transcribir o buscar coincidencias.
- La creación de guiones manuales funciona sin un guion previo generado por IA.
- Las selecciones manuales usan identificadores de escena y se respetan al renderizar, incluso con varios archivos.
- Los tiempos de los segmentos se basan en la duración real de Kokoro.
- La reproducción continúa desde el plano elegido durante la frase; solo se prolonga el último fotograma si se agota el archivo.
- El SRT conserva todo el texto y los subtítulos se separan en frases cortas.
- Los guiones generados se limitan por palabras por segmento mediante esquema JSON; se rechazan repeticiones y plataformas no respaldadas. Se prioriza la sinopsis y se añade el título al cierre si falta.
- La caché de Whisper ahora distingue modelo e idioma; se actualizaron las transcripciones existentes con detección automática. Varios clips tienen idioma incierto, por lo que se excluyen esos diálogos del contexto narrativo.
- Los resultados de trabajos se guardan en SQLite; las tareas interrumpidas no quedan cargando para siempre tras reiniciar.
- `stop.ps1` reconoce el intérprete hijo del lanzador de uv sin confundir otros proyectos.
- Ollama se prepara dentro del proyecto con el runtime oficial de CPU y logs independientes, sin instalar software administrativo ni cambiar variables globales.

## Descargas y reproducción

`scripts/prepare_ollama.py` extrae el runtime portátil oficial de CPU mediante rangos HTTP, comprueba tamaños y CRC32 y deja la procedencia en `tools/ollama/source.json`.

`scripts/download_qwen.py` descarga el modelo configurado desde el registro oficial por segmentos reanudables. Verifica SHA-256 de todas las capas y publica el manifiesto local solo cuando están completas. Progreso en `logs/qwen-download.log`; errores en `logs/qwen-download.err.log`. Ajuste opcional: `RECAP_DOWNLOAD_WORKERS`, de 1 a 64.

La reproducción de la aplicación y del video generado ya funciona. El modo automático fue probado con los clips reales: Qwen generó el guion, CLIP seleccionó las escenas y Kokoro/FFmpeg produjeron el MP4. La salida de validación se conserva en `auto-result.json`; la exportación con cierre está en `auto-final-result.json`.

## Límites

El material de origen está grabado a 1280 × 720 con la película dentro del navegador. El recorte recupera una imagen de aproximadamente 832 × 384; exportar a 1080 × 1920 no recupera detalle ausente. La selección visual y la fidelidad narrativa requieren revisión editorial. La configuración CPU conserva compatibilidad con el equipo; CUDA de PyTorch no está habilitado.

## Unidades de trabajo y reversión

- Flujo y persistencia: servicios, rutas, modelos, `core/jobs.py`, `core/db.py`, `core/repo.py` y pruebas de continuidad. La migración añade `jobs.result`; las filas anteriores se conservan.
- Interfaz y render: `backend/static/`, pipeline, renderizador y generador de subtítulos; incluye encuadre, voz y selección manual.
- Inicio y descargas: scripts de Ollama, `start.ps1`, `stop.ps1`, `status.ps1`, acceso de apertura y exclusión de `tools/` en Git.
- Los documentos de uso acompañan estas unidades. Revertir código no exige borrar modelos, clips, proyectos ni videos generados.
