# AI Recap Studio

Crea promociones verticales con tus clips, narración en español y subtítulos. Funciona localmente en Windows. Los originales se conservan: la importación por ruta solo los lee.

## Abrir y crear un video

Haz doble clic en **Abrir AI Recap Studio.cmd**, o ejecuta:

```powershell
.\scripts\open.ps1
```

La interfaz está en http://127.0.0.1:8100.

1. Pulsa **+ Nuevo** y crea un proyecto con título, estilo, sinopsis y duración. El selector superior permite cambiar entre proyectos.
2. En **Materiales**, importa un video por ruta o selección de archivo.
3. En **Guion y voz**, usa **Escribir mi propio guion**, con una frase por línea, o **Generar guion con IA** cuando Qwen esté disponible.
4. Puedes escuchar cada segmento y elegir una escena. Guarda los cambios; elige el encuadre y pulsa **Generar video completo**. Activa **Usar guion actual** para conservar tu texto y elecciones.
5. En **Montaje**, ajusta planos, sonidos y subtítulos. En **Exportaciones**, revisa las versiones terminadas.

La interfaz usa un espacio de trabajo oscuro con biblioteca a la izquierda, visor central, inspector a la derecha y línea de tiempo inferior. Los bordes entre paneles ajustan su ancho; el separador sobre la línea de tiempo ajusta su altura. **Ampliar visor** abre la previsualización a pantalla completa. Las pestañas de la biblioteca permiten buscar videos, añadir escenas y editar audio, efectos y textos. Al cambiar de espacio se conserva el montaje sin guardar y su historial; la reproducción se pausa al salir del editor.

El botón completo detecta escenas, transcribe, busca material visual cuando hace falta, sintetiza la voz y renderiza. Los videos aparecen en el proyecto y en `output/`. La duración final depende de la voz; el objetivo de 30–90 segundos orienta el guion.

## Encuadre y elección visual de escenas

Las nuevas exportaciones detectan franjas negras persistentes dentro del archivo y recortan ese borde antes de construir el fondo desenfocado o el encuadre vertical. El visor de Montaje utiliza la misma geometría. La detección compara varios fotogramas e ignora los demasiado oscuros; si no hay evidencia suficiente conserva el cuadro completo. El archivo original no se modifica. Los MP4 exportados anteriormente requieren una nueva exportación para incorporar la corrección.

En **Guion y voz**, cada segmento muestra la escena asignada, su miniatura y si fue elegida manualmente o de forma automática. **Elegir o cambiar escena** abre una biblioteca visual con búsqueda y filtro por video. Pulsa una miniatura para reproducir hasta ocho segundos de esa escena y después **Usar esta escena en el segmento…**. Guarda los cambios y pulsa **Renderizar guion actual** para usar la nueva elección. La vista previa es del corte detectado; si la narración dura más, el pipeline puede continuar por planos siguientes del mismo video. Puedes ajustar el resultado en Montaje.

La asignación automática intenta una comparación visual con CLIP y, si no hay resultados disponibles, una coincidencia de palabras de la transcripción. La interfaz muestra el método cuando está registrado y distingue la alternativa sin coincidencias suficientes. Una puntuación visual no es un porcentaje de certeza. Cambiar el texto de un segmento invalida su asignación automática mostrada; una elección manual se conserva. No es una garantía de correspondencia narrativa perfecta.

## Videos de Resident Evil

La promoción está en `output/Resident Evil - Noche Cero - Promo.mp4`: 37.23 segundos, 1080 × 1920, H.264 + AAC. Usa diez clips aportados por el usuario y copias recortadas para quitar la interfaz de la grabación de pantalla. Es una exportación histórica con voz Kokoro, subtítulos y ambiente sonoro sintetizado localmente. Kokoro se retiró del programa; este archivo se conserva.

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

## Editar el montaje en la línea de tiempo

Dentro de cada proyecto, baja hasta **Editor de línea de tiempo**. **Mi promoción con tráiler real** y **Resident Evil · Mi voz** ya tienen sus nueve planos, narración y subtítulos separados. Para otros videos antiguos puedes usar **Editar el último video generado**: sus subtítulos ya estarán integrados en la imagen. Los nuevos videos preparan el montaje con sus fuentes cuando no existe una edición anterior; tus ediciones guardadas nunca se reemplazan automáticamente.

1. Selecciona un plano. Arrástralo para cambiar su orden; usa los bordes o los campos de inicio y fin para recortarlo. **Dividir en el cursor** crea dos planos sin cortar la narración.
2. Ajusta **Audio original del plano** para conservar un diálogo o golpe sincronizado. **Extraer audio como efecto** reutiliza ese recorte sonoro por separado.
3. Abre **Efectos de sonido**. Añade un pitido, golpe o barrido local, o carga un WAV/MP3/M4A/OGG/FLAC. Arrastra el efecto o escribe su posición; ajusta recorte, duración, volumen y fundidos. Varios efectos pueden superponerse.
4. En **Voz y música**, ajusta las pistas o carga otro audio. Los subtítulos permiten editar texto y tiempos, tamaño y posición. Las guías son orientativas.
5. Pulsa **Guardar montaje** y **Exportar montaje**. El resultado se añade a **Videos generados** sin borrar exportaciones anteriores.

Los planos se unen sin huecos; voz, música, efectos y subtítulos mantienen sus posiciones absolutas al mover la imagen. Si acortas el montaje, ajusta los subtítulos que queden fuera antes de exportar. La voz grabada no cambia al editar un subtítulo. Se admiten hasta diez minutos. Espacio reproduce; Ctrl+Z deshace; Ctrl+Mayús+Z rehace; Ctrl+S guarda. Guarda antes de cambiar de proyecto.

Consulta el [análisis de la referencia de TikTok](docs/analisis-referencia.html) para las siguientes mejoras propuestas.

## Asistente de edición con Qwen local

La síntesis de voz utiliza exclusivamente **Qwen3-TTS** con el perfil personal configurado. `TTS_VOICE=qwen:mi_voz` y `TTS_SPEED=1.0` son sus valores predeterminados. Los proyectos antiguos con Dora se migran a ese perfil al iniciar. Si Qwen no responde, se informa del fallo sin cambiar a una voz de Windows. Las narraciones WAV importadas y las exportaciones existentes se conservan. Qwen3.5 sigue siendo el asistente de edición; Whisper y CLIP mantienen sus tareas de transcripción y búsqueda visual.

En **Montaje**, pulsa **✦ Asistente**. El panel permite escribir un encargo, elegir duración e intención y seleccionar uno de tres modos:

- **Tráiler narrado:** voz propia con escenas y sonido de apoyo.
- **Montaje con audio original:** diálogo, pausas y sonidos del tráiler, como la primera referencia.
- **Curiosidades y preguntas:** pregunta inicial, contexto, explicación y una hipótesis identificada, como la segunda referencia. El formulario incluye hechos y fuentes; las afirmaciones de una referencia no se toman automáticamente como hechos.

El asistente detecta **Qwen3.5-4B** en Ollama y permite elegir **Qwen · interpretar mis instrucciones** o **Base guiada · ajustes por controles**. Qwen propone recortes, orden, volúmenes, efectos disponibles y subtítulos mediante operaciones validadas. La base guiada ajusta duración y música según los controles. El modo original activa el sonido de los planos y retira la narración y sus subtítulos incompatibles.

El programa incorpora siempre los controles elegidos a la propuesta, aunque Qwen los omita: ajusta la duración al final, activa audio original global en ese modo y conserva sonido en los planos protegidos. Si faltan planos para alcanzar la duración, lo indica sin repetirlos automáticamente. Estas operaciones aparecen en la revisión y solo cambian el montaje cuando pulsas **Aplicar propuesta**. Recortar o retirar un plano protegido sigue siendo un error que bloquea la propuesta. Las referencias de planos y recursos están restringidas en el esquema enviado al modelo.

1. Escribe la instrucción y configura el tipo de video.
2. Marca los planos de diálogo que ya identificaste si deben quedar protegidos.
3. Elige Qwen y, si lo necesitas, **Analizar hasta 3 fotogramas de muestra**. Pulsa **Preparar propuesta con Qwen** y espera el progreso. El montaje no cambia; se muestran diferencias, recortes propuestos y tareas pendientes.
4. **Aplicar propuesta** guarda los cambios como una unidad. **Deshacer propuesta completa** restaura la versión anterior si no hubo cambios posteriores. También puedes **Descartar** una propuesta pendiente.
5. El historial conserva las propuestas del proyecto. Si editas el montaje después de preparar una propuesta, prepara otra; no se sobrescriben cambios recientes.

Qwen trabaja localmente y no descarga modelos. Configuración independiente: `ASSISTANT_MODEL=qwen3.5:4b-q4_K_M`, `ASSISTANT_TIMEOUT=600`; el generador de guiones conserva `OLLAMA_MODEL`. El asistente usa CPU, procesa una tarea pesada a la vez y solicita liberar el modelo al terminar cada respuesta. Puede tardar varios minutos. Si Ollama no responde, puedes elegir la base guiada; no se sustituye silenciosamente una respuesta fallida por ajustes automáticos.

Límites actuales: hasta 40 planos por encargo; catálogo de hasta 40 recursos, 24 escenas de muestra y 40 subtítulos como contexto. El documento completo se conserva y valida. El análisis visual usa hasta tres imágenes del montaje, sin escuchar audio ni identificar diálogos automáticamente. Marca tú los diálogos protegidos. No genera voz nueva, no investiga fuentes ni aplica cambios sin revisión. En curiosidades debes aportar y comprobar fuentes y distinguir hipótesis. El recorte por tiempo puede cortar una frase; revisa el resultado antes de exportar. Las pausas de narración y el ducking automático en el editor siguen pendientes.

## Administración del programa

```powershell
.\scripts\start.ps1
.\scripts\status.ps1
.\scripts\test.ps1
.\scripts\stop.ps1
.\scripts\stop-all.ps1
```

Para apagar todo, guarda el montaje, espera a que terminen las exportaciones y haz doble clic en **Apagar AI Recap Studio.cmd**, o ejecuta `scripts/stop-all.ps1`. Cierra el backend, Qwen de voz y Ollama de este proyecto, incluidos sus procesos hijos. El inicio los ejecuta en segundo plano: no necesitas buscar consolas. `stop.ps1` sigue disponible para detener solo el backend. El apagado completo verifica el origen de los procesos y no confía únicamente en los PID guardados.

Los logs están en `logs/`. Los trabajos terminados se conservan en SQLite; tras un reinicio, los interrumpidos muestran un error y pueden iniciarse otra vez. Los modelos, proyectos y videos permanecen en disco al apagar.

El cierre comprueba también la fecha de creación y la identidad actual de cada proceso para evitar confusiones por PID reutilizados por Windows. Las pruebas de esa selección se ejecutan con `scripts/test-service-processes.ps1`, sin detener procesos reales.

Para preparar un equipo nuevo: instala uv y FFmpeg/FFprobe y ejecuta `scripts/setup.ps1`. Usa `-CpuOnly` cuando no haya un entorno CUDA compatible. La voz española y CLIP requieren sus pesos: consulta `scripts/install-ai.ps1` y `.env.example`. La configuración de este equipo usa Whisper tiny y PyTorch CPU.

## Estado y límites

Consulta `ROADMAP.md` para las verificaciones actuales. La interfaz React/TypeScript se compila con Vite y se sirve desde FastAPI. Para reconstruirla, ejecuta `scripts/build-ui.ps1`. Requiere Node compatible con Vite (este equipo usa Node 26). La compilación comprueba los tipos estrictamente. Si falta `frontend/dist`, se conserva la interfaz estática de respaldo. Las capas avanzadas de Remotion siguen como ampliación del render actual con FFmpeg.

Qwen trabaja en CPU y puede tardar varios minutos. Añade una sinopsis concreta para obtener una narración más específica. El sistema valida extensión, estructura, repeticiones y plataformas no respaldadas antes de guardar; los borradores rechazados quedan en la carpeta `script-drafts` del proyecto. Si el idioma de los diálogos no se detecta claramente, no se usan como hechos para el guion.

Con Qwen3-TTS o una narración importada, Whisper proporciona marcas de tiempo para alinear las palabras del guion, conservando su ortografía. La exportación avisa si no puede alinear suficientemente el audio con el texto. Con las voces anteriores, los tiempos se estiman dentro de cada segmento. Las elecciones visuales automáticas requieren revisión editorial.

Documentación de la API: http://127.0.0.1:8100/docs.
