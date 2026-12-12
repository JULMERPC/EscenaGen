# AI Recap Studio

Crea videos verticales u horizontales con tus clips, narración en español y subtítulos. Funciona localmente en Windows. Los originales se conservan: la importación por ruta solo los lee.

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

La interfaz usa un espacio de trabajo oscuro con biblioteca a la izquierda, visor central, inspector a la derecha y línea de tiempo inferior. Los bordes entre paneles ajustan su ancho; el separador sobre la línea de tiempo ajusta su altura. **Ampliar visor y línea de tiempo** amplía ambos dentro del espacio de trabajo. Las pestañas de la biblioteca permiten buscar videos, añadir escenas y editar audio, efectos y textos. Al cambiar de espacio se conserva el montaje sin guardar y su historial; la reproducción se pausa al salir del editor.

El botón completo detecta escenas, transcribe, busca material visual cuando hace falta, sintetiza la voz y renderiza. Los videos aparecen en el proyecto y en `output/`. La duración final depende de la voz; el objetivo de 30–90 segundos orienta el guion.

## Encuadre y elección visual de escenas

Las nuevas exportaciones detectan franjas negras persistentes dentro del archivo y recortan ese borde antes de construir el fondo desenfocado o el encuadre vertical. El visor de Montaje utiliza la misma geometría. La detección compara varios fotogramas e ignora los demasiado oscuros; si no hay evidencia suficiente conserva el cuadro completo. El archivo original no se modifica. Los MP4 exportados anteriormente requieren una nueva exportación para incorporar la corrección.

En **Guion y voz**, cada segmento muestra la escena asignada, su miniatura y si fue elegida manualmente o de forma automática. **Elegir o cambiar escena** abre una biblioteca visual con búsqueda y filtro por video. Pulsa una miniatura para reproducir hasta ocho segundos de esa escena y después **Usar esta escena en el segmento…**. Guarda los cambios y pulsa **Renderizar guion actual** para usar la nueva elección. La vista previa corresponde al corte detectado. La generación ahora combina cortes explícitos sin sobrepasar sus límites; si falta material, prolonga el último fotograma y lo indica. Una elección manual conserva esa escena. Revisa los planos individuales en Montaje.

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

Para pasar una generación nueva a un proyecto que ya tiene montaje:

1. En **Guion y voz**, termina el guion y pulsa **Generar video completo** o **Renderizar guion actual**. Espera a que finalice; el video debe generarse para disponer de voz y subtítulos alineados.
2. Pulsa **Llevar a Montaje**. Se abre Montaje con los clips, la voz, los subtítulos y la música en sus pistas, como un borrador editable.
3. Revisa y pulsa **Guardar montaje** para crear una versión nueva. **Deshacer** revierte la carga completa; el montaje anterior sigue en **Historial y borradores**. Si tenías cambios sin guardar, se respalda también esa edición antes de cargar la generación.

En **Exportaciones**, cada versión que conserva sus pistas tiene su propio botón **Llevar a Montaje**. Así puedes cargar deliberadamente una generación anterior. El botón de Guion y voz comprueba que el texto y las escenas elegidas todavía correspondan al video: si cambiaste el guion después, vuelve a generar. Algunas exportaciones antiguas no conservan la información necesaria y muestran el botón desactivado. Las nuevas generaciones y exportaciones del editor guardan una copia editable independiente. Un fotograma prolongado se conserva como un recurso de video con esa pausa, sin integrar la voz ni los subtítulos en su imagen.

1. Selecciona un plano. Arrástralo para cambiar su orden; usa los bordes o los campos de inicio y fin para recortarlo. **Dividir en el cursor** crea dos planos sin cortar la narración.
2. Ajusta **Audio original del plano** para conservar un diálogo o golpe sincronizado. **Extraer audio como efecto** reutiliza ese recorte sonoro por separado.
3. Abre **Efectos de sonido**. Añade un pitido, golpe o barrido local, o carga un WAV/MP3/M4A/OGG/FLAC. Arrastra el efecto o escribe su posición; ajusta recorte, duración, volumen y fundidos. Varios efectos pueden superponerse.
4. En **Voz y música**, ajusta las pistas o carga otro audio. Los subtítulos permiten editar texto y tiempos, tamaño y posición. Las guías son orientativas.
5. Pulsa **Guardar montaje** y **Exportar montaje**. El resultado se añade a **Videos generados** sin borrar exportaciones anteriores.

Los planos se unen sin huecos; voz, música, efectos y subtítulos mantienen sus posiciones absolutas al mover la imagen. Si acortas el montaje, ajusta los subtítulos que queden fuera antes de exportar. La voz grabada no cambia al editar un subtítulo. Se admiten hasta diez minutos. Espacio reproduce; Ctrl+Z deshace; Ctrl+Mayús+Z rehace; Ctrl+S guarda. Guarda antes de cambiar de proyecto.

Para editar varios planos, usa **Ctrl + clic** para añadir o quitar clips, o **Mayús + clic** para seleccionar un rango. También puedes activar **Selección múltiple** y marcar los clips con clics normales. **Seleccionar todos** marca toda la pista; Ctrl+A funciona con el foco en la pista de video. Arrastrar desde el espacio vacío de esa pista dibuja una selección; Ctrl conserva los clips ya marcados. El botón × limpia la selección.

El inspector muestra cuántos planos estás editando. Encuadre, escala, posición, recortes y audio original se aplican a todos los seleccionados; **Valores distintos** evita mostrar como común un valor que no coincide. Confirma los campos numéricos con Intro o al salir del campo. **Duración de cada plano** conserva sus inicios y se limita al material disponible para todos. Arrastrar un borde recorta los seleccionados por la misma cantidad, respetando un mínimo de 0.1 s y los extremos de cada fuente.

Puedes mover la selección en bloque, usar **Antes/Después**, duplicarla, eliminarla o extraer sus audios como efectos en sus posiciones del montaje. Los clips conservan su orden relativo. Cada operación se puede deshacer completa con Ctrl+Z. Supr elimina la selección cuando el foco está en la pista; voz, música, efectos y subtítulos mantienen sus tiempos.

Consulta el [análisis de la referencia de TikTok](docs/analisis-referencia.html) para las siguientes mejoras propuestas.

## Borradores automáticos e historial

Para quitar bordes que la detección automática conserve, selecciona un plano y abre **Inspector → Escala y encuadre → Recortar franjas negras**. Ajusta los porcentajes de arriba, abajo, izquierda y derecha: se aplican después del recorte automático y antes de construir el fondo desenfocado. **Escala del plano (%)** admite 50–400 %; las posiciones horizontal y vertical desplazan la imagen. **Rellenar vertical** ajusta el plano al formato vertical. **Restablecer encuadre** devuelve los controles manuales a sus valores iniciales. **Aplicar a planos del mismo video** copia el encuadre a sus planos en el montaje actual.

El visor y la exportación comparten estos controles. Pulsa **Guardar montaje** y **Exportar montaje** para obtener un MP4 con los cambios. Los MP4 anteriores no se modifican. **Ampliar visor y línea de tiempo** libera el espacio de biblioteca e inspector conservando las pistas; Escape restaura el espacio de trabajo.

El editor protege cada cambio en el navegador y, tras una pausa breve, guarda un borrador en el servidor. Los borradores están separados por proyecto y ventana. **Guardar montaje** sigue publicando una nueva versión del montaje; el borrador automático no reemplaza esa versión.

Si cierras la pestaña o se interrumpe el servidor, vuelve a abrir el proyecto y utiliza **Recuperar borrador**. Se carga una copia editable para revisar. Pulsa **Guardar montaje** cuando quieras conservarla como nueva versión. El respaldo sin conexión pertenece al navegador donde editaste.

Pulsa **Historial y borradores** en la barra de Montaje para abrir ambas listas en una ventana. **Cargar versión…** permite revisar una versión anterior como borrador. Guardarla crea otra versión sin borrar las anteriores. El historial comienza con el montaje existente al activar esta función y registra los guardados posteriores, las exportaciones y los cambios aplicados por el asistente. La lista muestra las 50 versiones más recientes. Escape cierra la ventana.

Si otra ventana guarda primero, el editor rechaza un guardado atrasado y conserva el respaldo. Recarga el proyecto para revisar la versión actual y los borradores recuperables; no se fusionan ni sobrescriben automáticamente.

Las cargas con el mismo nombre conservan su nombre visible, pero cada archivo tiene una ruta interna única. Las cargas inválidas o interrumpidas se limpian sin borrar los originales importados por ruta.

La mezcla del editor conserva el estéreo y centra voces o efectos mono. El inspector admite **0–200 %** tanto en el visor como en la exportación. En Audio puedes activar la reducción de música durante la voz o el sonido original y elegir su intensidad. Los medidores continuos de sonoridad siguen pendientes.

## Asistente de edición con Qwen local

La síntesis de voz utiliza exclusivamente **Qwen3-TTS** con el perfil personal configurado. `TTS_VOICE=qwen:mi_voz` y `TTS_SPEED=1.0` son sus valores predeterminados. Los proyectos antiguos con Dora se migran a ese perfil al iniciar. Si Qwen no responde, se informa del fallo sin cambiar a una voz de Windows. Las narraciones WAV importadas y las exportaciones existentes se conservan. Qwen3.5 se utiliza para el asistente de edición y para escribir curiosidades; Whisper y CLIP mantienen sus tareas de transcripción y búsqueda visual.

En **Guion y voz → Objetivo del video**, selecciona uno de los tres modos. La elección se conserva por proyecto y dirige la generación del guion y del video:

- **Tráiler narrado:** voz propia con escenas y sonido de apoyo.
- **Montaje con audio original:** diálogo, pausas y sonidos del tráiler, como la primera referencia.
- **Curiosidades y preguntas:** pregunta inicial, contexto, explicación y una hipótesis identificada, como la segunda referencia. El formulario incluye hechos y fuentes; las afirmaciones de una referencia no se toman automáticamente como hechos.

En curiosidades, completa **Hechos, fuentes y pregunta que quieres responder** y pulsa **Guardar objetivo y fuentes**. Escribe primero tu pregunta con signos de interrogación, seguida de hechos, fuentes y, si corresponde, una hipótesis. El programa conserva esa pregunta como primera narración y genera el desarrollo y la respuesta con Qwen3.5 a partir de ese campo. `CURIOSITY_MODEL=qwen3.5:4b-q4_K_M` configura este modo; `OLLAMA_MODEL` conserva el modelo de los otros objetivos. Ambos modelos ya están instalados en este equipo. Los diálogos de la transcripción y el tono publicitario de la sinopsis no se usan para escribir este modo. Se comprueba que la narración aborde el tema y que la hipótesis quede identificada; estas comprobaciones no verifican las fuentes ni garantizan la exactitud factual. Revisa el texto antes de producirlo.

**Escuchar voz**, el guardado y la generación del video comprueban el guion de curiosidades. Una pregunta guardada solamente en `hook` no se escucha: debe estar en el primer segmento. Si tienes un guion antiguo que copió diálogos del tráiler, pulsa **Generar guion con IA** para sustituirlo por una versión nueva. Tus exportaciones anteriores se conservan.

En montaje original se generan notas de edición: no se sintetizan como voz ni se convierten en subtítulos. Se utilizan los sonidos de los clips y sus límites; si el material no alcanza la duración solicitada, el resultado lo indica. Al cambiar el objetivo se desmarca la narración WAV importada; su archivo se conserva. Genera un guion nuevo si el anterior pertenece a otro objetivo.

En **Montaje**, pulsa **✦ Asistente** para escribir un encargo y elegir duración e intención. El panel utiliza el objetivo de Guion y voz; **Cambiar objetivo en Guion y voz** te lleva al formulario correspondiente. Una generación automática no sustituye un montaje que ya habías guardado en el editor.

El asistente detecta **Qwen3.5-4B** en Ollama y permite elegir **Qwen · interpretar mis instrucciones** o **Base guiada · ajustes por controles**. Qwen propone recortes, orden, volúmenes, efectos disponibles y subtítulos mediante operaciones validadas. La base guiada ajusta duración y música según los controles. El modo original activa el sonido de los planos y retira la narración y sus subtítulos incompatibles.

El programa incorpora siempre los controles elegidos a la propuesta, aunque Qwen los omita: ajusta la duración al final, activa audio original global en ese modo y conserva sonido en los planos protegidos. Si faltan planos para alcanzar la duración, lo indica sin repetirlos automáticamente. Estas operaciones aparecen en la revisión y solo cambian el montaje cuando pulsas **Aplicar propuesta**. Recortar o retirar un plano protegido sigue siendo un error que bloquea la propuesta. Las referencias de planos y recursos están restringidas en el esquema enviado al modelo.

1. Elige el objetivo en Guion y voz y escribe la instrucción en el asistente.
2. Marca los planos de diálogo que ya identificaste si deben quedar protegidos.
3. Elige Qwen y, si lo necesitas, **Analizar hasta 3 fotogramas de muestra**. Pulsa **Preparar propuesta con Qwen** y espera el progreso. El montaje no cambia; se muestran diferencias, recortes propuestos y tareas pendientes.
4. **Aplicar propuesta** guarda los cambios como una unidad. **Deshacer propuesta completa** restaura la versión anterior si no hubo cambios posteriores. También puedes **Descartar** una propuesta pendiente.
5. El historial conserva las propuestas del proyecto. Si editas el montaje después de preparar una propuesta, prepara otra; no se sobrescriben cambios recientes.

Qwen trabaja localmente y no descarga modelos. Configuración independiente: `ASSISTANT_MODEL=qwen3.5:4b-q4_K_M`, `ASSISTANT_TIMEOUT=600`; el generador de guiones conserva `OLLAMA_MODEL`. El asistente usa CPU, procesa una tarea pesada a la vez y solicita liberar el modelo al terminar cada respuesta. Puede tardar varios minutos. Si Ollama no responde, puedes elegir la base guiada; no se sustituye silenciosamente una respuesta fallida por ajustes automáticos.

Límites actuales: hasta 40 planos por encargo; catálogo de hasta 40 recursos, 24 escenas de muestra y 40 subtítulos como contexto. El documento completo se conserva y valida. El análisis visual usa hasta tres imágenes del montaje, sin escuchar audio ni identificar diálogos automáticamente. Marca tú los diálogos protegidos. No genera voz nueva, no investiga fuentes ni aplica cambios sin revisión. En curiosidades debes aportar y comprobar fuentes y distinguir hipótesis. El recorte por tiempo puede cortar una frase; revisa el resultado antes de exportar. Las pausas editables de narración siguen pendientes. La reducción de música del editor se configura en Audio.

## Administración del programa

```powershell
.\scripts\start.ps1
.\scripts\status.ps1
.\scripts\test.ps1
.\scripts\stop.ps1
.\scripts\stop-all.ps1
```

Para apagar todo, guarda el montaje, espera a que terminen las exportaciones y haz doble clic en **Apagar AI Recap Studio.cmd**, o ejecuta `scripts/stop-all.ps1`. Cierra el backend, Qwen de voz y Ollama de este proyecto, incluidos sus procesos hijos. El inicio los ejecuta en segundo plano: no necesitas buscar consolas. `stop.ps1` sigue disponible para detener solo el backend. El apagado completo verifica el origen de los procesos y no confía únicamente en los PID guardados.

Los logs están en `logs/`. Los trabajos terminados se conservan en SQLite; tras un reinicio, los interrumpidos muestran un error. Las nuevas tareas conservan parámetros para reintentarlas desde Tareas; las antiguas deben iniciarse desde su pantalla. Los modelos, proyectos y videos permanecen en disco al apagar.

El cierre comprueba también la fecha de creación y la identidad actual de cada proceso para evitar confusiones por PID reutilizados por Windows. Las pruebas de esa selección se ejecutan con `scripts/test-service-processes.ps1`, sin detener procesos reales.

Para preparar un equipo nuevo: instala uv y FFmpeg/FFprobe y ejecuta `scripts/setup.ps1`. Usa `-CpuOnly` cuando no haya un entorno CUDA compatible. La voz española y CLIP requieren sus pesos: consulta `scripts/install-ai.ps1` y `.env.example`. La configuración de este equipo usa Whisper tiny y PyTorch CPU.

## Estado y límites

Consulta `ROADMAP.md` para las verificaciones actuales. La interfaz React/TypeScript se compila con Vite y se sirve desde FastAPI. Para reconstruirla, ejecuta `scripts/build-ui.ps1`. Requiere Node compatible con Vite (este equipo usa Node 26). La compilación comprueba los tipos estrictamente. Si falta `frontend/dist`, se conserva la interfaz estática de respaldo. Las capas avanzadas de Remotion siguen como ampliación del render actual con FFmpeg.

Qwen trabaja en CPU y puede tardar varios minutos. Añade una sinopsis concreta para obtener una narración más específica. El sistema valida extensión, estructura, repeticiones y plataformas no respaldadas antes de guardar; los borradores rechazados quedan en la carpeta `script-drafts` del proyecto. Si el idioma de los diálogos no se detecta claramente, no se usan como hechos para el guion.

Con Qwen3-TTS o una narración importada, Whisper proporciona marcas de tiempo para alinear las palabras del guion, conservando su ortografía. La exportación avisa si no puede alinear suficientemente el audio con el texto. Con las voces anteriores, los tiempos se estiman dentro de cada segmento. Las elecciones visuales automáticas requieren revisión editorial.

Documentación de la API: http://127.0.0.1:8100/docs.

### Selección y duración de escenas

**Analizar imagen** estudia tres muestras distribuidas por escena con CLIP. Al generar un video se actualizan los índices antiguos de una sola imagen; esa primera actualización puede tardar más. La clasificación combina afinidad visual y coincidencia del texto con diálogos de idioma fiable, y marca sugerencias débiles para revisión. Los valores de afinidad no son porcentajes de certeza ni garantizan que la imagen explique la narración.

Si una frase necesita varios planos, la generación guarda cada corte por separado dentro de sus límites detectados. Guion y voz muestra los planos de la última generación y permite previsualizarlos; **Llevar a Montaje** conserva esos clips individuales. Cuando el material elegido no alcanza, el aviso identifica la prolongación del último fotograma. Una selección manual corta mantiene ese plano y su prolongación; no se sustituye silenciosamente por otro. Los cambios requieren generar un video nuevo y no modifican exportaciones anteriores.


### Audio, formatos y tareas

- **Montaje → Audio:** activa **Bajar música durante voz o audio original** y ajusta **Música durante la voz (%)**. El porcentaje multiplica el volumen de música elegido; 30 % deja un 30 % de ese nivel. La voz usa los intervalos de sus subtítulos, o la duración de su pista si no hay subtítulos. El audio original activado reduce la música durante todo ese plano. Los cambios tienen entradas y salidas suaves y se oyen tanto en el visor como en la exportación. No se detectan diálogos dentro del audio original.
- Selecciona **Narración → Equilibrar volumen de voz** para medirla y ajustar su ganancia, con límite de pico y hasta 200 %. Se puede deshacer; no reescribe tu WAV ni cambia el timbre de Qwen. Es una medición de la pista, no un medidor continuo ni una corrección palabra por palabra.
- **Montaje → Efectos → Escuchar sonidos y sugerir acentos:** prepara pitido, golpe y barrido para escucharlos antes de añadirlos. Las posiciones se proponen según la primera pregunta y los cambios de plano; no analizan la emoción de la escena. **Añadir…** coloca un efecto editable y reversible. Puedes seguir extrayendo audio del tráiler como efecto.
- **Guion y voz → Formato del video:** elige **Vertical 9:16** o **Horizontal 16:9** antes de generar. En **Montaje → Formato del montaje** puedes cambiar el documento que estás editando. El formato del proyecto orienta las nuevas generaciones; cada montaje conserva su formato independiente. Con la configuración normal se exporta a 1080×1920 o 1920×1080. El visor, las copias editables y los subtítulos respetan esa elección. Una exportación anterior conserva su formato.
- Los subtítulos nuevos separan preguntas, finales de oración, pausas largas y segmentos del guion. Whisper puede proporcionar tiempos incompletos; esos casos conservan el texto con tiempos estimados dentro del segmento medido. No se regeneran automáticamente los subtítulos de montajes guardados.
- **Guion y voz → escena de un segmento → Descripción visual de la escena:** Qwen3.5 examina tres fotogramas. Revisa y corrige su sugerencia, luego pulsa **Guardar descripción revisada** para incorporarla a las próximas asignaciones. También puedes escribir una descripción sin llamar a la IA. **Recargar descripción** trae la versión actual si otra tarea la cambió. Una nueva descripción de IA conserva las ya revisadas; volver a detectar las escenas crea un catálogo nuevo.
- El botón superior **Tareas** muestra progreso, cola, mensajes y conexión de Ollama/Qwen de voz. **Cancelar tarea** solicita terminar al siguiente punto de control, después de la fase en curso; una inferencia o render ya iniciado puede seguir consumiendo recursos hasta acabar esa fase. Los resultados terminados se conservan. **Reintentar tarea** crea un trabajo nuevo con sus parámetros y las cachés existentes. La generación completa conserva además el guion alcanzado antes de un fallo posterior. No es una continuación exacta de cada operación de FFmpeg. Las propuestas del asistente se reintentan durante la misma sesión; tras reiniciar se preparan otra vez desde el asistente.

## Alcance del estudio

Este proyecto se dedica a editar videos y tráileres. Materiales importa videos y Guion y voz ofrece tres objetivos: Tráiler narrado, Montaje con audio original y Curiosidades y preguntas. Se mantienen la selección de escenas, Qwen3-TTS, Whisper, CLIP, el asistente y la línea de tiempo.

El estudio independiente está en `D:\CasGitHup\Resumenes Kdenlive`. Sus archivos y proyectos no se modifican al mantener este editor. Los datos de flujos retirados que aún existan en la base local se conservan, pero no aparecen en el selector de proyectos de este estudio.
