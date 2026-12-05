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

Se revisaron importación, guiones, selección de escenas, síntesis y alineación de voz, render, línea de tiempo, asistente, trabajos, arranque/apagado y dependencias. Tras retirar Kokoro, se implementó el primer bloque: importaciones seguras, borradores recuperables, historial y correcciones de estéreo/ganancia. Los elementos pendientes se indican en la tabla.

| Estado / prioridad | Hallazgo | Solución o propuesta y prueba de aceptación |
|---|---|---|
| Resuelto | La tercera importación homónima sobrescribía la segunda copia. | Reserva atómica de rutas únicas y nombre visible original. Verificadas doce cargas simultáneas y tres cargas válidas por API; limpieza de cargas inválidas sin borrar originales. |
| Resuelto | El editor dependía de cambios en memoria y guardado manual. | Borradores locales y en servidor por proyecto/ventana, protección contra respuestas atrasadas e historial transaccional. Recuperación comprobada tras apagar el backend y cerrar la pestaña; restauración como borrador y conflicto entre dos ventanas comprobados. |
| Parcial · alta | La mezcla salía en mono y el visor limitaba al 100 %. Faltaba reducción automática de música. | Estéreo y ganancia 0–200 % corregidos. Exportación real de 2.5 s con canales distintos, voz mono centrada y reproducción del visor sin errores. Siguen pendientes medidores y reducción automática de música durante voz/diálogos. |
| Parcial · alta | CLIP ya indexa tres muestras por escena; Qwen solo ve hasta tres imágenes del montaje. El asistente no identifica diálogos por audio. La alternativa textual puede devolver escenas sin coincidencia. | Indexar varias muestras por escena junto con la transcripción, guardar descripciones y usar CLIP para buscar y Qwen para revisar candidatos. Señalar selecciones débiles y pedir revisión; comprobar relevancia con frases y escenas etiquetadas por el usuario. |
| Resuelto | Una narración larga podía atravesar cortes no seleccionados. Ahora usa un plan de cortes explícitos, limitado a las escenas; cualquier fotograma prolongado queda identificado. | Construir cada segmento con varios planos explícitos y respetar sus límites. La duración de voz debe cubrirse con cortes elegidos; cualquier prolongación o congelado debe ser visible y editable. |
| Resuelto | Los objetivos estaban en el asistente y el generador usaba una plantilla promocional común. | Objetivo persistente en Guion y voz, prompts separados y montaje original sin TTS ni subtítulos de las notas. Comprobados guiones reales de audio original y curiosidades con Qwen; MP4 original de 4 s con sonido del material y sin voz sintetizada. El flujo narrado existente se conserva. |
| Parcial · media | Hay escucha y sugerencias de acentos por pregunta/corte; el audio original puede extraerse como efecto. Falta diseñar tensión según el contenido audiovisual. | Biblioteca de efectos etiquetada, acentos propuestos en cortes, pausas antes de impactos y conservación de sonidos reconocibles del tráiler. Mostrar cada colocación y permitir escuchar la mezcla antes de aplicarla. |
| Parcial · media | Panel de tareas, cancelación por puntos de control, reintento persistente y conservación del guion alcanzado. Falta reanudar exactamente cada etapa y liberar CLIP/Whisper por demanda. | Panel de tareas con cancelación controlada, reintento desde la etapa fallida, estado de servicios y gestión de memoria por demanda. Cancelar un render sin apagar la aplicación ni terminar procesos ajenos. |
| Parcial · media | Faltaba corregir manualmente franjas y posición por plano. | Escala, posición y recorte de cuatro bordes implementados, con la misma geometría en visor y exportación; prueba real con franjas variables. Siguen pendientes fotogramas clave y proxies. |
| Media | La narración personal funciona, pero el perfil y las correcciones de pronunciación se administran fuera del editor. | Administrador de referencias Qwen, comparación de muestras, diccionario de nombres y pausas editables. Conservar la referencia aprobada y reutilizar audio sin regenerar lo que no cambió. |

Siguiente bloque recomendado: evaluar las asignaciones con escenas etiquetadas, ampliar el diseño sonoro según contenido y añadir fotogramas clave y proxies. Mantener Qwen3-TTS, Whisper y CLIP durante estas mejoras y medir su rendimiento antes de cambiar modelos.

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
| Render y encuadre | Funcional | Vertical o fondo desenfocado, recorte manual, escala y posición por plano |
| Música y voz | Funcional | Compresión lateral para reducir la música durante la narración |
| Trabajos persistentes | Funcional | Resultados en SQLite; reinicios marcan los trabajos interrumpidos |
| Interfaz web local | Funcional | FastAPI sirve la interfaz; carga de archivos, edición, escenas, voz y videos |
| React/TypeScript + Vite | Funcional | Compilación estricta y build de producción; selección de proyecto, guardado y audio comprobados en navegador |
| Remotion | Ampliación pendiente | El render funcional actual usa FFmpeg |
| Editor visual de línea de tiempo | Funcional | Orden, recorte, división, audio original, voz, música, efectos, subtítulos y exportación |
| Interfaz de estudio | Funcional | Biblioteca con búsqueda y pestañas, visor ampliable, inspector contextual, separadores ajustables y pistas identificadas; espacios Montaje, Materiales, Guion y voz y Exportaciones |
| Asistente de edición, base guiada | Funcional | Encargo con el objetivo de Guion y voz, ajustes deterministas, propuesta con diferencias, aplicar, descartar, historial y deshacer completo |
| Interpretación libre con Qwen3.5-4B | Funcional | Ollama local, cola con progreso, respuesta estructurada validada y un intento de corrección; revisión, aplicar y deshacer |
| Análisis visual con Qwen3.5 | Parcial | Hasta tres fotogramas de muestra del montaje; no escucha audio ni identifica diálogos automáticamente |
| Animaciones avanzadas y tarjetas gráficas | Pendiente | No incluidas en esta entrega |

## Verificación

`backend/.venv/Scripts/python.exe -m pytest backend/tests -q`: **115 pruebas superadas**, incluidas las verificaciones de transferencia de generaciones como borradores, curiosidades ligadas a la pregunta y sus hechos, importación segura, borradores/historial, mezcla estéreo, retirada de Kokoro, migración de voces, encuadre, escenas, asistente, integración Qwen, pipeline, voz y render.

`npm test` en frontend: **17 pruebas superadas** de selección y edición de grupos, geometría y compatibilidad de planos antiguos, recuperación local, respuestas fuera de orden, limpieza segura, corrupción/cuota de almacenamiento, contrato de borradores y ganancia del visor.

`scripts/build-ui.ps1 -SkipInstall`: TypeScript estricto y build de producción correctos (React 19.3.1, TypeScript 7.0.2, Vite 8.4.1).

La interfaz React se comprobó en navegador: selección del proyecto, guion, videos, división de un plano, deshacer, guardado, adición de un pitido y reproducción sincronizada de imagen, narración, música y efecto.

Prueba real desde el navegador: crear proyecto, importar video, escribir guion y generar MP4 con voz. También se produjo la promoción de Resident Evil a través de la API y los servicios reales.

Los fotogramas iniciales y finales se revisaron visualmente. FFprobe confirmó los códecs, la resolución y la duración de la salida.

## Correcciones de esta continuación

- Llevar a Montaje: botón en Guion y voz para la generación del guion actual y en cada exportación con pistas disponibles. Las generaciones narradas, curiosidades, audio original y nuevas exportaciones del editor conservan su documento editable en `generated_montages`, separado de la edición guardada. Se validan propiedad de recursos, revisión del montaje y correspondencia del guion, incluyendo cambios de texto o escenas y ediciones simultáneas mientras se exporta. La carga entra como borrador, se puede deshacer completa y solo Guardar montaje publica otra versión; una edición local sin guardar recibe un respaldo separado antes de cargar. Los fotogramas prolongados se preservan como fuentes de video sin voz ni subtítulos integrados. Se recuperó la copia editable de la prueba anterior y se preparó la generación actual de PEQUEÑO GERRERO con su voz existente en caché. Seis pruebas nuevas y comprobación en navegador de pistas separadas, deshacer/rehacer, respaldo previo y guardado. Reversión: retirar `generation_montage.py`, `test_generation_montage.py`, la tabla añadida, el modelo/rutas de carga y las llamadas de captura en pipeline, original y exportación; restaurar los controles y el intercambio entre App y TimelineEditor. Las versiones de montaje, audios y MP4 existentes no requieren reversión.

- Curiosidades y preguntas: el resultado real de PEQUEÑO GERRERO copiaba fragmentos defectuosos de Whisper mientras dejaba la pregunta únicamente en `hook`, que no se sintetiza. El modo ahora excluye diálogos y el tono promocional de la sinopsis del contexto narrativo. Conserva la primera pregunta aportada como segmento 1 y solicita a Qwen3.5 los segmentos restantes con un presupuesto de palabras ajustado a la duración. Comprueba relación temática básica, desarrollo de los hechos, identificación expresa de hipótesis y nombres inventados introducidos como tales, preguntas repetidas, cierre provisional y mezcla accidental de alfabetos. Los intentos inválidos no se guardan y se reintentan mostrando progreso. Guardado, escucha y render comprueban el texto; el render rechaza un guion inválido antes de encolar trabajo. Al cargar un proyecto no se activa reutilización para un guion de otro objetivo, y un cambio de objetivo solo aparece aplicado después de guardarse correctamente. Las comprobaciones son estructurales y léxicas, no una verificación factual ni una garantía de calidad semántica. Trece pruebas de regresión nuevas y 102 pruebas de backend superadas. Reversión independiente: retirar `script_generation/curiosity.py` y su prueba, restaurar el prompt, generación, validaciones de rutas/pipeline y los controles de Guion y voz; no hay migración de datos ni modificación de MP4 previos.

  Prueba real con la pregunta y los hechos del usuario: Qwen3.5 generó ocho segmentos y 130 palabras; Qwen3-TTS utilizó `qwen:mi_voz`, y Whisper reconoció la pregunta inicial y alineó el texto por palabras. MP4 de 39.333 s, 1080 × 1920, H.264 y AAC. Se dejó un guion nuevo y una exportación nueva en PEQUEÑO GERRERO (`output/Pequeno Guerrero - Curiosidades - c4fdc817.mp4`). Las tres líneas de tiempo y las catorce exportaciones anteriores se conservaron; la copia temporal de pruebas se retiró. Evidencia en `cache/curiosity-fix-validation/verification.json`. La selección de modelo usa `CURIOSITY_MODEL`; el indicador de disponibilidad distingue este modelo de `OLLAMA_MODEL`, y las solicitudes Qwen3 desactivan pensamiento extendido. Esos cambios de configuración y cliente pertenecen a la misma unidad de reversión.

- Selección múltiple: Ctrl+clic, rangos con Mayús, modo de clics aditivos, seleccionar todos y selección rectangular desde el espacio vacío de la pista. El inspector aplica encuadre, recorte, duración y volumen a la selección, identifica valores distintos y confirma entradas numéricas al salir o con Intro. Movimiento de bloques, duplicación con IDs nuevos, eliminación, recorte relativo limitado por las fuentes y extracción de audios en sus posiciones; una operación de grupo admite deshacer completo. Se conserva el esquema del montaje. Pruebas: seis casos nuevos de lógica de selección/orden/límites y comprobación en navegador con un proyecto temporal de seis planos; guardado por API de cambios exclusivos a dos seleccionados, rango de cuatro, selección de seis, duplicación/eliminación y sus deshacer, y recorte por igual de dos planos. Movimiento probado mediante eventos de arrastre en la interfaz; el arrastre nativo del navegador automatizado no completó la interacción. Reversión independiente: retirar `clipSelection.ts`, `clip-selection.css` y `tests/clip-selection.test.mjs`, restaurar selección y acciones individuales en `TimelineEditor.tsx` y estas instrucciones; los proyectos y el backend no requieren migración.

- Encuadre manual: controles por plano de escala 50–400 %, posición y recorte porcentual de cuatro bordes después de la detección automática. Se guardan con el montaje, admiten deshacer y pueden copiarse a planos del mismo video. Visor y FFmpeg comparten geometría y redondeo. Una exportación real de material con franjas variables eliminó los bordes recortados.
- Espacio de trabajo: historial y borradores pasan a un botón y una ventana con cierre por Escape. El visor se adapta al espacio disponible y su ampliación conserva la línea de tiempo. Comprobado en navegador con ventanas de 1707 × 817 y 1518 × 853, sin desbordamiento horizontal y con las pistas dentro de la ventana.
- Objetivos: Guion y voz conserva el modo y las fuentes por proyecto. Se migra una elección previa aplicada por el asistente sin cambiar el montaje. Curiosidades exige contexto y separa hipótesis; audio original genera notas técnicas y usa el sonido del material sin sintetizarlas. Se probaron ambos con el Qwen real y el flujo original hasta MP4; la generación no sustituye un montaje existente. Las fuentes siguen requiriendo revisión humana.
- Reversión de este bloque: restaurar controles, prompts, rutas y servicios anteriores junto con sus pruebas. Las columnas nuevas tienen valores predeterminados; los montajes antiguos reciben transformaciones neutras al leerlos. Los archivos originales y los MP4 históricos no se reescriben.

- Importaciones: reserva atómica mediante archivos temporales únicos, nombre visible conservado y limpieza ante errores de copia, validación o registro. La importación por ruta no borra el original. Pruebas con nombres repetidos, concurrencia y datos válidos/incorrectos.
- Recuperación: borradores por instancia del editor con secuencias crecientes, respaldo local inmediato y envío al servidor tras una pausa de 900 ms. Los guardados obsoletos se rechazan conservando la copia local. Historial de versiones capturado mediante disparadores SQLite dentro de cada transacción, incluidas las del asistente. Las versiones anteriores se cargan como borrador y requieren un guardado explícito. Antes de la migración se respaldó la base de datos.
- Audio: mezcla estéreo con conservación de canales y duplicación centrada de fuentes mono. El visor usa Web Audio para ganancias hasta el 200 % y protección de picos. Se verificó la mezcla con señales independientes y el MP4 exportado desde la interfaz: dos canales, 2.5 s y RMS diferentes por canal. La compresión automática de música y los medidores aún no están implementados.
- Prueba de aplicación: edición sin servidor, cierre de pestaña, recuperación exacta de un corte a 3.4 s sin reemplazar el guardado a 2 s, carga de una versión previa y guardado como nueva versión. En dos ventanas: una guardó 2.5 s y la otra conservó su borrador de 3.5 s ante el conflicto. El proyecto temporal se retiró; las dos líneas de tiempo y las doce exportaciones del usuario coinciden con el respaldo anterior. Evidencia sintética conservada en la caché de validación.
- Reversión de este bloque: retirar rutas y controles de recuperación manteniendo sus tablas como respaldo; el editor y las exportaciones existentes siguen siendo utilizables. Las rutas únicas ya registradas siguen siendo válidas aunque se cambie el importador. La mezcla estéreo y el bus del visor son una unidad independiente del autoguardado y no requieren modificar los archivos de origen.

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

## Selección visual y límites de escenas

Tres muestras por escena, vectores almacenados de forma atómica y compatibilidad de lectura con índices de una imagen. La generación actualiza esos índices cuando hace falta. El ranking conserva la afinidad visual original como señal separada, combina texto de transcripción con fiabilidad de idioma y avisa de señales débiles. Se retiró la preferencia automática por asignaciones anteriores guardadas como `scene_ids`; las elecciones manuales siguen en `selections`.

La narración se cubre con candidatos ordenados y cortes explícitos. Ningún recorte atraviesa el fin detectado de una escena. Una falta de material prolonga un último fotograma, con segundos identificados en el plan y en el aviso. Guion y voz enumera los planos y permite previsualizarlos; Montaje recibe los cortes y las prolongaciones como recursos separados.

Verificación: siete pruebas nuevas de límites, elecciones manuales, relleno explícito, combinación de muestras y uso condicionado de diálogo. Un MP4 real de prueba salta una escena verde intermedia y muestra la azul elegida, con duración exacta de 1.5 s. CLIP local real procesó dos escenas con tres muestras cada una y marcó una consulta ajena a ese material para revisión. Suite completa: 115 pruebas superadas; interfaz compilada con TypeScript estricto. Evidencia en `cache/scene-improvements-validation/` y `cache/scene-improvements-tests.log`.

Reversión: retirar `scene_plan.py` y su prueba, restaurar el bucle de composición, matcher, encoder y mensajes de ScenePicker, y el auxiliar `set_scene_frames`. Los archivos de vectores anteriores se conservan: para usar el encoder anterior, restaurar sus rutas de índices o reindexar con una sola miniatura. No es necesario restaurar ni borrar montajes, guiones o MP4 existentes. Las descripciones revisadas se incorporaron en el bloque siguiente; sigue pendiente una evaluación de relevancia con escenas etiquetadas por el usuario.


## Audio, formatos, subtítulos, descripciones y tareas

- Mezcla: envolvente determinista de música compartida entre visor y exportación, ataque de 80 ms y salida de 280 ms, combinando voz/subtítulos y planos con audio original. Medición de voz con FFmpeg, objetivo de -16 LUFS sujeto a pico -1.5 dBTP y límite de ganancia 200 %. Los montajes antiguos conservan mezcla y formato hasta editarlos.
- Efectos: escucha previa de los tres sonidos existentes y sugerencias según preguntas/cortes. Cada adición necesita un clic y puede deshacerse. Sigue pendiente analizar sonidos del tráiler y diseñar tensión según su contenido.
- Formato: proyecto y montaje admiten vertical u horizontal; generación narrada, original, render directo, visor, exportación y copia editable conservan dimensiones. ASS utiliza la resolución elegida y escala el texto proporcionalmente.
- Subtítulos: separación por oración, pregunta, pausas y segmentos; respaldo de tiempos estimados dentro del segmento cuando Whisper devuelve palabras instantáneas.
- Descripciones: tres muestras con Qwen3.5 local, sin identificar nombres ni inferir motivos en el prompt. Las sugerencias necesitan revisión antes de influir en el ranking. Los cambios usan revisión optimista, protegen el texto frente a escrituras concurrentes e incorporan escenas revisadas aunque no aparezcan entre los primeros candidatos CLIP. No sustituyen una comprobación editorial o factual.
- Tareas: cancelación cooperativa sin terminar procesos, reintento con parámetros guardados y lista permitida de funciones, conservación del guion generado al reintentar el pipeline. Las tareas históricas sin parámetros requieren reiniciarse desde su pantalla. Una fase costosa en curso termina antes de cancelar; no hay reanudación exacta de cada suboperación.

Verificación: **123 pruebas de backend y 21 de interfaz superadas**, TypeScript estricto y Vite correctos. Incluye medición de atenuación por frecuencia en WAV real, render horizontal y ASS, cancelación en cola/en curso, reintento tras reinicio conservando guion, revisión de descripciones, concurrencia y asociación de escenas. En navegador se comprobó el ajuste de voz 100→200 %, escucha/adición explícita de un pitido, exportación horizontal real de 4 s a 1920×1080 con voz/música/efecto, y descripción real de un clip con Qwen3.5 en 37.1 s. Se verificó el rechazo de una revisión obsoleta sin sobrescribirla, la recarga y el guardado de una descripción revisada, la cancelación de una inferencia al finalizar su fase y su reintento desde el panel sin cambiar la descripción revisada. El proyecto temporal se retiró y se conservaron intactos los 3 montajes, 22 renders, 6 copias editables y 14 guiones previos. Evidencia y respaldo anterior en `cache/studio-quality-validation/`; pruebas en `cache/studio-quality-tests-final.log`.

Unidades de reversión: mezcla (`audio_mix.py`, `audio_levels.py`, `audioEnvelope.ts`, controles/ruta y conexiones de timeline); formatos (`output_format.py`, campos de proyecto/documento y conexiones de generación/render/visor); subtítulos (`generator.py`, `alignment.py`); descripciones (`scene_description.py`, `SceneDescription.tsx`, rutas, ranking y columnas de escenas); tareas (`core/jobs.py`, rutas, `TaskPanel.tsx` y columnas request/cancel_requested); sugerencias (`SoundSuggestions.tsx`, `soundPlacement.ts` y conexión del editor). Las migraciones son aditivas y sus columnas pueden permanecer. Los documentos con opciones nuevas requieren retirar esos campos antes de usar un esquema antiguo estricto; conservar primero su JSON como respaldo. No hace falta borrar modelos, grabaciones o MP4, ni restaurar una base anterior sobre trabajo posterior del usuario.
