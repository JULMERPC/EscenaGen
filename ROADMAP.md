# AI Recap Studio — estado verificado

Actualizado el 4 de diciembre de 2026. El historial previo se conserva en `ROADMAP.history.md`.

## Entrega disponible

- Aplicación local: http://127.0.0.1:8100.
- Acceso con doble clic: `Abrir AI Recap Studio.cmd`.
- Promoción real: `output/Resident Evil - Noche Cero - Promo.mp4`.
- Resultado asistido: 37.233 s, 1080 × 1920, 30 fps, H.264 NVENC + AAC.
- Resultado automático: `output/Resident Evil - Noche Cero - Automatico.mp4`, 32.5 s, mismos códecs y resolución. Qwen escribió el cuerpo; la aplicación añadió el cierre con el título.
- Ambos archivos fueron comprobados con FFprobe y fotogramas revisados visualmente.
- Versión con voz personal: `output/Resident Evil - Noche Cero - Mi voz.mp4`, 53 s, 1080 × 1920, 30 fps, H.264 NVENC + AAC. Reutiliza la narración de Qwen aprobada por el usuario; se revisaron metadatos y un fotograma con subtítulos.
- Exportación desde el editor: `output/6b69c11e15974271b36a28df48c0532f_timeline_0141e931.mp4`, 55.367 s, 1080 × 1920, H.264 NVENC + AAC; trabajo `6ee84f5c910d` terminado y resultado visible en la interfaz. Se conservó el montaje original tras probar y deshacer la adición de un pitido.
- Fuentes: diez grabaciones proporcionadas en `C:\Users\Puma\Videos\residenevil`.
- Copias recortadas en D: eliminan el navegador y los bordes; los originales permanecen intactos.
- Las primeras exportaciones utilizaron Kokoro; el motor actual es Qwen3-TTS con la voz personal. Los archivos históricos se conservan.

## Revisión del 4 de diciembre: propuestas por prioridad

Se revisaron importación, guiones, selección de escenas, síntesis y alineación de voz, render, línea de tiempo, asistente, trabajos, arranque/apagado y dependencias. La única mejora implementada en esta revisión es la retirada de Kokoro. Las propuestas siguientes requieren una unidad de implementación propia.

| Prioridad | Hallazgo actual | Propuesta y prueba de aceptación |
|---|---|---|
| Urgente | Al cargar tres archivos con el mismo nombre, la segunda y tercera importación reutilizan la misma ruta. Reproducido con archivos sintéticos: quedaron dos rutas y el contenido del segundo pasó a ser el tercero. | Crear nombres internos únicos en cada carga, conservar el nombre visible y limpiar cargas inválidas. Tres importaciones homónimas deben producir tres archivos independientes y mantener los clips anteriores intactos. |
| Alta | El editor mantiene cambios y deshacer en memoria, avisa al cerrar y exige guardar explícitamente. | Autoguardado de borradores por proyecto y un historial persistente. Recuperar tras cierre inesperado y restaurar versiones sin sobrescribir cambios de otra ventana. |
| Alta | La mezcla de la línea de tiempo sale en mono. La previsualización limita el volumen a 100 %, aunque los controles y la exportación admiten 200 %. El editor mezcla sin reducción automática de música durante voz o diálogos. | Conservar estéreo, igualar la ganancia del visor y la exportación, añadir medidor y reducción automática de música. Validar un tráiler estéreo y volúmenes superiores al 100 % en ambos recorridos. |
| Alta | CLIP indexa una miniatura por escena; Qwen solo ve hasta tres imágenes del montaje. El asistente no identifica diálogos por audio. La alternativa textual puede devolver escenas sin coincidencia. | Indexar varias muestras por escena junto con la transcripción, guardar descripciones y usar CLIP para buscar y Qwen para revisar candidatos. Señalar selecciones débiles y pedir revisión; comprobar relevancia con frases y escenas etiquetadas por el usuario. |
| Alta | Cuando una narración supera la escena elegida, el pipeline continúa por el mismo archivo, atravesando cortes posteriores. | Construir cada segmento con varios planos explícitos y respetar sus límites. La duración de voz debe cubrirse con cortes elegidos; cualquier prolongación o congelado debe ser visible y editable. |
| Alta | Los tres modos existen en el asistente, mientras el generador de guiones mantiene una plantilla promocional común. | Llevar el modo a todo el flujo: tráiler narrado con voz, montaje original sin sintetizar narración y curiosidades con hechos/fuentes e hipótesis separadas. Probar los tres desde la importación hasta el MP4. |
| Media | Los efectos disponibles se colocan manualmente; el audio original puede extraerse como efecto, pero no hay un diseño automático de tensión. | Biblioteca de efectos etiquetada, acentos propuestos en cortes, pausas antes de impactos y conservación de sonidos reconocibles del tráiler. Mostrar cada colocación y permitir escuchar la mezcla antes de aplicarla. |
| Media | Los trabajos pesados tienen cola y progreso, pero no cancelación ni continuación por etapas. Los modelos de CLIP y Whisper se conservan en variables globales. | Panel de tareas con cancelación controlada, reintento desde la etapa fallida, estado de servicios y gestión de memoria por demanda. Cancelar un render sin apagar la aplicación ni terminar procesos ajenos. |
| Media | El encuadre ofrece centrado o fondo desenfocado, sin posición personalizada por plano. | Posición y zoom editables por plano, fotogramas clave básicos y proxies para previsualizar con fluidez. Comprobar que el encuadre elegido coincida con la exportación. |
| Media | La narración personal funciona, pero el perfil y las correcciones de pronunciación se administran fuera del editor. | Administrador de referencias Qwen, comparación de muestras, diccionario de nombres y pausas editables. Conservar la referencia aprobada y reutilizar audio sin regenerar lo que no cambió. |

Orden recomendado: corregir importaciones y recuperar borradores; después unificar audio y límites de escenas; a continuación ampliar el análisis de IA y conectar los tres modos al flujo completo. Mantener Qwen3-TTS, Whisper y CLIP durante estas mejoras y medir su rendimiento antes de cambiar modelos.

## Retirada de Kokoro

Se eliminaron su servicio, selector, configuración activa, instalación y requisitos; se desinstalaron `kokoro`, `misaki` y `espeakng-loader` del backend y se retiraron **327.737.997 bytes** de pesos locales. PyTorch y las bibliotecas de CLIP/Whisper se conservan. La síntesis usa exclusivamente Qwen3-TTS y no cae automáticamente a una voz de Windows.

Los proyectos con Dora se migran al perfil Qwen configurado al iniciar. La base de datos anterior y el estado de montajes/exportaciones se respaldaron en la caché. Los audios generados, las grabaciones de referencia, las exportaciones y el entorno independiente de Qwen3-TTS se conservan. Para revertir esta unidad, restaurar el servicio/requisitos/configuración y la selección de voz anterior; no es necesario revertir el editor ni los renders.

Verificación de la retirada: **68 pruebas superadas**, TypeScript y Vite correctos, importaciones reales de PyTorch/CLIP/Whisper correctas, servicio Qwen de voz conectado y catálogo con un único perfil: **Mi voz (234454)**. Los siete proyectos usan `qwen:mi_voz`; los contenidos guardados de las dos líneas de tiempo y los doce registros de exportación coinciden con el respaldo anterior. El paquete y la carpeta de pesos de Kokoro ya no existen.

## Funciones y evidencia

| Función | Estado | Verificación |
|---|---|---|
| Importación, metadatos y escenas | Funcional | Diez clips reales importados, detectados y transcritos |
| Whisper | Funcional en CPU | Transcripción real de los clips; modelo tiny configurado |
| CLIP | Funcional en CPU | Pesos locales y ejecución real en el pipeline |
| Guion asistido y edición | Funcional | Creación desde la interfaz sin depender de Ollama |
| Guion automático con Qwen | Funcional | 1.93 GB verificados con SHA-256; guion real y MP4 automático exportado |
| Selección automática y manual | Funcional | La elección manual se conserva al guardar y exportar |
| Voz española y escucha por segmento | Funcional | Qwen3-TTS con el perfil personal; Kokoro retirado |
| Qwen3-TTS con voz personal | Funcional en CPU | Referencia exclusiva de 234454.wav; muestra nueva sintetizada y selector de perfil |
| Narración WAV importada | Funcional | Audio aprobado integrado en el MP4 de 53 segundos |
| Subtítulos | Funcional | Qwen y WAV importado: alineación del guion con marcas de Whisper; otras voces: estimación por segmento |
| Render y encuadre | Funcional | Vertical centrado o plano completo con fondo desenfocado |
| Música y voz | Funcional | Compresión lateral para reducir la música durante la narración |
| Trabajos persistentes | Funcional | Resultados en SQLite; reinicios marcan los trabajos interrumpidos |
| Interfaz web local | Funcional | FastAPI sirve la interfaz; carga de archivos, edición, escenas, voz y videos |
| React/TypeScript + Vite | Funcional | Compilación estricta y build de producción; selección de proyecto, guardado y audio comprobados en navegador |
| Remotion | Ampliación pendiente | El render funcional actual usa FFmpeg |
| Editor visual de línea de tiempo | Funcional | Orden, recorte, división, audio original, voz, música, efectos, subtítulos y exportación |
| Interfaz de estudio | Funcional | Biblioteca con búsqueda y pestañas, visor ampliable, inspector contextual, separadores ajustables y pistas identificadas; espacios Montaje, Materiales, Guion y voz y Exportaciones |
| Asistente de edición, base guiada | Funcional | Encargo, tres modos, ajustes deterministas, propuesta con diferencias, aplicar, descartar, historial y deshacer completo |
| Interpretación libre con Qwen3.5-4B | Funcional | Ollama local, cola con progreso, respuesta estructurada validada y un intento de corrección; revisión, aplicar y deshacer |
| Análisis visual con Qwen3.5 | Parcial | Hasta tres fotogramas de muestra del montaje; no escucha audio ni identifica diálogos automáticamente |
| Animaciones avanzadas y tarjetas gráficas | Pendiente | No incluidas en esta entrega |

## Verificación

`backend/.venv/Scripts/python.exe -m pytest backend/tests -q`: **68 pruebas superadas**, incluidas las verificaciones de retirada de Kokoro, migración de voces, encuadre, vistas previas de escenas, asistente, integración Qwen, pipeline, voz, render y línea de tiempo.

`scripts/build-ui.ps1 -SkipInstall`: TypeScript estricto y build de producción correctos (React 19.3.1, TypeScript 7.0.2, Vite 8.4.1).

La interfaz React se comprobó en navegador: selección del proyecto, guion, videos, división de un plano, deshacer, guardado, adición de un pitido y reproducción sincronizada de imagen, narración, música y efecto.

Prueba real desde el navegador: crear proyecto, importar video, escribir guion y generar MP4 con voz. También se produjo la promoción de Resident Evil a través de la API y los servicios reales.

Los fotogramas iniciales y finales se revisaron visualmente. FFprobe confirmó los códecs, la resolución y la duración de la salida.

## Correcciones de esta continuación

- Qwen local: `qwen_edit_planner.py` interpreta instrucciones con `qwen3.5:4b-q4_K_M`, separado del modelo de guiones. Envía un esquema estricto a Ollama, valida recursos/tiempos/diálogos y permite un intento de corrección antes de rechazar una respuesta. Usa referencias breves para reducir el contexto y preserva el encargo completo en el segundo intento. Los controles de audio original y sonido de planos protegidos se incorporan como operaciones deterministas visibles, aunque el modelo los omita. La API prepara propuestas en una cola con progreso; la interfaz conserva revisión, historial, aplicación y deshacer. El análisis visual opcional toma tres fotogramas de recursos registrados en el proyecto. No escucha audio, no identifica diálogos automáticamente y no investiga fuentes.
- Verificación Qwen: **64 pruebas de backend superadas**, trece nuevas para petición estructurada, corrección de errores, referencias breves reversibles, controles de audio/duración, rechazo de cambios en diálogos protegidos, revisiones guardadas durante una inferencia, muestras visuales, modelo ausente, cola/aplicar/deshacer y Ollama desconectado. TypeScript y Vite correctos. Prueba real inicial con tres imágenes: propuesta válida tras corrección en 327.6 s. Prueba final desde la interfaz, con IDs restringidos y controles deterministas: propuesta válida al primer intento en **89.9 s**, de 55.36 a 45 s, último plano al inicio, audio original y dos planos protegidos intactos. Botón Aplicar habilitado y línea de tiempo original sin cambios. Las observaciones textuales del modelo pueden contener errores de cálculo; el resumen se calcula a partir del montaje validado. La reversión consiste en seleccionar la base guiada o retirar el adaptador, campos y controles de Qwen; no requiere borrar modelos, proyectos ni voces.

- Encuadre: `video_framing.py` detecta bordes negros persistentes en muestras distribuidas, omite cuadros oscuros y rechaza recortes asimétricos. Se aplica antes de desenfocar y reencuadrar; `VideoSurface.tsx` refleja la geometría en el visor. En RENCero.mp4 se detectó la zona x=0, y=88, 1280×540 dentro del original 1280×720. Se produjo `cache/framing-fix/corrected-preview.mp4` como comprobación; el original permanece intacto.
- Selección visual: `ScenePicker.tsx` añade miniaturas, biblioteca filtrable, reproducción de hasta ocho segundos con audio y elección manual por segmento. Las previsualizaciones del servidor comprueban que la escena pertenece al proyecto y se cachean como MP4 compatibles con navegador. Las asignaciones automáticas registran método, puntuación y candidatos, se conservan al guardar y se invalidan al cambiar la narración. El texto alternativo ignora palabras comunes para evitar coincidencias falsas.
- Verificación: **51 pruebas superadas**, cinco nuevas de franjas, oscuridad, render con fondo desenfocado, corte exacto de previsualización, aislamiento por proyecto y persistencia de coincidencias. TypeScript y Vite correctos. En navegador: 63 miniaturas del tráiler, escena 44 reproducible a 640×270 durante 1.708 s y cambio de previsualización a la escena 2. Esta unidad se revierte retirando `video_framing.py`, `ScenePicker.tsx`, `scene-picker.css`, `VideoSurface.tsx` y las conexiones de render/rutas/componentes; no requiere modificar modelos ni archivos originales.
- Asistente: `backend/models/assistant.py`, `backend/services/edit_assistant.py`, `backend/api/routes/assistant.py`, `backend/tests/test_edit_assistant.py`, `frontend/src/EditAssistant.tsx` y `assistant.css`, con conexiones en `db.py`, `main.py` y `TimelineEditor.tsx`. Se analizaron las dos referencias: tráiler original vertical de 116.02 s y explicación narrada en español de 94.74 s con una pregunta contrafactual. Las afirmaciones de la segunda referencia no se verificaron como hechos.
- Verificación del asistente: **46 pruebas de backend superadas**, incluidas **13 del asistente** con respuestas simuladas válidas e inválidas, protección de diálogos, rechazo de recursos externos al proyecto, revisiones obsoletas, doble aplicación y restauración del documento. TypeScript y Vite correctos. En navegador: propuesta 55.36 → 45 s sin modificar la línea de tiempo, aplicación de 9 a 8 planos y deshacer a los 9 originales. La descarga de Ollama no se detuvo; solo se reinició el backend para activar las rutas.
- Reversión del asistente: retirar los archivos anteriores y sus conexiones; las tablas `edit_proposals` y las versiones guardadas pueden permanecer en SQLite. No exige borrar modelos ni videos y no modifica el renderizador.
- Rediseño de la interfaz: `frontend/src/main.tsx`, `TimelineEditor.tsx` y `studio.css`. Compilación TypeScript estricta y Vite correctas. Comprobado en navegador: búsqueda, inspector de audio, división de 9 a 10 planos, cambio a Guion y voz y regreso conservando la edición, deshacer a 9 y guardar; sin desbordamiento horizontal a 1536, 1024 y 390 píxeles. El cambio conserva los servicios de generación y render. Reversión: retirar `studio.css` y restaurar la organización anterior de los dos componentes, sin modificar datos ni videos.
- Apagado completo: `stop-all.ps1` usa `service-processes.ps1` para seleccionar servicios y trabajadores conocidos, comprobar la cronología padre/hijo y volver a verificar la identidad antes de detener cada proceso. La prueba `test-service-processes.ps1` reproduce el PID reutilizado que incluía Task Manager y verifica que otros Python y procesos antiguos se excluyen. Validado con Windows PowerShell: cierre real correcto, puertos 8100/7861/11434 libres y Task Manager (PID 19792) permaneció abierto. Esta corrección se revierte retirando los dos archivos auxiliares y restaurando `stop-all.ps1`; no modifica proyectos ni videos.
- El editor guarda una línea de tiempo versionada por proyecto y exporta una copia del montaje sin regenerar la voz. Los recursos solo pueden usarse desde el proyecto al que pertenecen.
- Los nuevos renders preparan planos, narración y subtítulos editables sin reemplazar ediciones existentes. Los dos proyectos personales de Resident Evil fueron preparados con sus fuentes separadas.
- La mezcla del editor mantiene volúmenes independientes, audio original sincronizado por plano, efectos con recortes/posiciones y fundidos. La duración del audio se completa con silencio; la exportación no se corta si termina antes una pista.
- Los límites acumulados de los planos se redondean a fotogramas para evitar que cada recorte añada desfase. La mezcla del editor evita una segunda normalización que alteraría los volúmenes elegidos.
- `.gitignore` limita la exclusión de pesos a `/models/`, permitiendo incluir los esquemas Python de `backend/models/` en Git.
- Qwen3-TTS usa un entorno separado y reutiliza el servidor local, sin cargar un segundo modelo en RAM. El inicio detecta el servidor y evita procesos duplicados.
- La voz personal se guarda por proyecto. Una falla de Qwen se informa sin sustituir silenciosamente la voz.
- La narración personal se sintetiza completa una sola vez; también se puede importar un WAV terminado. La alineación conserva las palabras del guion y rechaza audios que no coinciden suficientemente.
- La caché de voz distingue texto, referencia, transcripción y velocidad. Los perfiles privados quedan fuera de Git.
- El pipeline detecta escenas antes de transcribir o buscar coincidencias.
- La creación de guiones manuales funciona sin un guion previo generado por IA.
- Las selecciones manuales usan identificadores de escena y se respetan al renderizar, incluso con varios archivos.
- Los tiempos actuales se obtienen de la narración continua Qwen o del WAV importado, alineados con Whisper. La síntesis por segmentos con Kokoro pertenece a las pruebas históricas.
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

- Editor y mezcla: `backend/models/timeline.py`, `backend/services/timeline_service.py`, `backend/api/routes/timeline.py`, `backend/tests/test_timeline.py`, `frontend/src/TimelineEditor.tsx`, `frontend/src/timeline.css`; conexiones en `db.py`, `main.py`, `pipeline.py`, `ffmpeg_renderer.py` y `frontend/src/main.tsx`. Retirar esta unidad y sus conexiones restaura el generador anterior; no requiere borrar la base de datos, las tablas nuevas, los modelos ni los MP4.
- Flujo y persistencia: servicios, rutas, modelos, `core/jobs.py`, `core/db.py`, `core/repo.py` y pruebas de continuidad. La migración añade `jobs.result`; las filas anteriores se conservan.
- Interfaz y render: `backend/static/`, pipeline, renderizador y generador de subtítulos; incluye encuadre, voz y selección manual.
- Inicio y descargas: scripts de Ollama, `start.ps1`, `stop.ps1`, `status.ps1`, acceso de apertura y exclusión de `tools/` en Git.
- Los documentos de uso acompañan estas unidades. Revertir código no exige borrar modelos, clips, proyectos ni videos generados.
