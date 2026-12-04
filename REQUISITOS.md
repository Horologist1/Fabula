# Requisitos

archivo: REQUISITOS.md

# Fábula: Auto-revisión de arquitectura y calidad

## Objetivo
Afinar el proyecto para ser robusto, mantenible, escalable y sin sorpresas ocultas en su lógica.

## Usuarios
- Escritores y jugadores de rol que crean y resuelven historias épicas o íntimas.
- Administradores y colaboradores que mantienen el código.

## Requisitos funcionales
- Fichas de personajes (`models/characters.py`): parseo inteligente que no rompe si cambia el formato de .md o se mete texto inesperado.
- Gestión de consecuencias (`models/consequences.py`): reglas explícitas en vez de lógica dispersa; gestionar tipos y tiempos de curación.
- Persistencia: guardar partidas en la nube (sin depender de ejecución local de Ollama ni acceso directo a disco del usuario).
- Interfaz accesible: contraste adecuado, argumentos pre-definidos para el tamaño de texto y temas.
- API pública: REST completa y bien documentada para apps web/móvil.
- Control de permisos: mensajes y fichas solo visibles a los usuarios invitados de la partida.
- Reanudar partida: carga automática del estado por ID único.

## Requisitos no funcionales
- Tiempo de carga < 3 segundos en 3G para partida nueva.
- Seguridad: HTTPS obligatorio, tokens rotativos, validación backend completa, no exponer errores internos del servidor.
- Código limpio: mover lógica de parseado `.md` a un módulo propio; evitar mutables globales accidentales dentro de modelos.
- Documentación interna: cada función pública debe tener docstring o texto mínimo explicando límites y excepciones.

## Seguridad
- Cifrado en tránsito.
- Tokens cortos, no almacenar clave de API en base de datos sin cifrar.
- Validar y sanitizar datos de usuario antes de uso en UI.

## Casos de uso prioritarios
1. “Crear partida privada y guardar automáticamente en la nube”.
2. “Cambiar tamaño y tema del texto, y que persista para futuras sesiones”.
3. “Volver a una partida guardada con un enlace único (id)”.

## Fuera de alcance (por ahora)
- Sistema de torneos públicos.
- Interoperabilidad entre cuentas de diferentes proveedores de IA.

## Mejora de prioridad alta (lista de asuntos)
Parte por detalle para revisar ida y vuelta:

### Modelo — `models/consequences.py`
- Definir types claros y reglas explícitas (enum o clases por tipo de consecuencia).
- Pasar contexto explícito, no depender de listas globales inmutables accidentales.

### Modelo — `models/characters.py`
- Validar mejor entrada en `add_memory`: longitudes, formato numérico, evitar XSS directo al guardar leyenda de memoria.
- Levantar `FileError` cuando no se pueda leer el archivo Markdown.

### Persistencia
- Mover lectura y parseo estructurado de `historia.md` a un módulo de I/O independiente (`io/reader.py`), para desacoplar `story.py`.
- En `conversation.py` y `conversation_store.py`, modelar `Message` con metadatos en vez de solo texto plano.

### Global accidental (globals)
- En `models/consequences.py`, mover `KIND`, `SLOTS` a un objeto de configuración o constantes. No exponer los arrays a mutabilidad externa.

### API pública
- En `controllers/` y `views/`, exponer excepciones limpias (p. ej. `CustomError` con código y mensaje), nunca imprimir tracebacks al cliente.
- Documentar cada endpoint con parámetros esperados, respuestas y códigos HTTP.

### Misc
- En `world.py`, encapsular la generación de trama y personajes dentro de clases por tipo (Trama, Personaje, Lugar), esto facilita testear por separado.
- Crear `constants.py` para nombres de secciones en fichas (Pensamientos, Recuerdos, etc.) lo que evita rupturas por cambios de encabezados en el Markdown.

## Plan de acción (tabla de seguimiento)

| # | Qué | Parámetro/archivo | Justificación breve | Estado |
|---|-----|--------------------|---------------------|-------|
| 1 | Reorganizar parseado Markdown a módulo `io/reader.py` | `io/reader.py + `módulos de modelo` a usar | No mezclar dominio con I/O; evita efecto secundario si cambia el formato | Pendiente |
| 2 | Refactorizar `Consequences` en `models/consequences.py` a clases/structs con reglas definidas | `models/consequences.py` | Lógica dispersa es difícil de testear y de mantener | Pendiente |
| 3 | Implementar validación en `Character.parse` + excepciones claras | `models/characters.py` | Evita silencio ante errores reales del usuario | Pendiente |
| 4 | Mover constantes a `constants.py` y actualizar uso en varios módulos | `constants.py` | Elimina globals accidentales y mejora legibilidad | Pendiente |
| 5 | Modelar `Message` con metadatos | `models/conversation.py` | Preparar para futuro: etiquetas, temas y respuestas de bot | Pendiente |
| 6 | Documentar API pública y levantar excepciones de negocio en controladores | `controllers/*` | Mejora UX y seguridad | Pendiente |

¿Qué te parece esta lista? ¿Hay algún punto que quieras tratar hoy en particular y que explique por qué te urge?, yo te guiaré paso a paso o te doy el trozo de código para ese punto concreto.
