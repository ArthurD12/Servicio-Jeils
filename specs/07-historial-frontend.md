# Spec 07 — Historial climático (frontend)

**Responsable:** BRAÑEZ REYNOSO Delvis Damian · **Rama:** `feat/clima-mensual` · **Archivo:** `frontend/index.html`

## Contexto y objetivo
Mostrar, debajo de las condiciones meteorológicas ya evaluadas, un apartado de historial climático de la zona cuando la respuesta del backend incluya el campo opcional `historial_climatico`. El apartado es complementario: si el campo no viene, permanece oculto y la evaluación actual sigue funcionando. Según la constitución §1, estos datos son históricos y nunca se presentan como pronóstico.

## Actores
Organizador de eventos de Jeils; dashboard que consume la respuesta de `POST /api/v1/evaluacion`.

## Historias de usuario
- H1: Como organizador quiero ver el comportamiento mensual de temperatura, humedad y lluvia de la zona para compararlo con la fecha de mi evento.
- H2: Como organizador quiero saber qué meses concentran la lluvia y si la estación usada es representativa.
- H3: Como organizador quiero entender que la probabilidad mostrada es histórica, no un pronóstico.

## Requisitos funcionales (criterios EARS)
- RF-9: CUANDO la respuesta incluya `historial_climatico`, EL SISTEMA DEBE mostrar el apartado “Historial climático de la zona” debajo de los resultados meteorológicos; SI el campo no existe o es `null`, EL SISTEMA NO DEBE mostrar el apartado y DEBE conservar el resto de la página.
- RF-10: EL SISTEMA DEBE mostrar como encabezado `Historial climático de la estación {nombre} (a {distancia} km), {anios_con_datos} años de datos ({anio_inicio}-{anio_fin})`, usando `—` para cualquier valor `null`.
- RF-11: SI `estacion.distancia_km` es mayor que `DISTANCIA_ESTACION_LEJANA_KM` (50, constante configurable en el JS), ENTONCES EL SISTEMA DEBE agregar una nota discreta de que la estación puede no representar exactamente el clima de la locación.
- RF-12: EL SISTEMA DEBE mostrar una tabla `Indicador | Resultado` para el día del evento con temperatura, humedad, precipitación, estación meteorológica y distancia de la estación, reutilizando los datos ya presentes en `j.senamhi`.
- RF-13: EL SISTEMA DEBE mostrar una vista mensual de enero a diciembre con una tabla de mes, temperatura media, humedad media, precipitación total media y porcentaje de días con lluvia.
- RF-14: EL SISTEMA DEBE permitir alternar entre la tabla mensual y un gráfico de barras de precipitación con línea de temperatura, resaltando los meses de mayor lluvia; SI Chart.js no está disponible o falla su carga, ENTONCES EL SISTEMA DEBE conservar la tabla mensual sin afectar el resto de la aplicación.
- RF-15: EL SISTEMA DEBE mostrar `Meses con mayor lluvia: ...` y `Temporada lluviosa: ...`; SI `temporada_lluviosa` es `null`, ENTONCES DEBE mostrar `Sin lluvias significativas en el registro histórico`.
- RF-16: EL SISTEMA DEBE mostrar una tarjeta `Probabilidad de lluvia el {fecha}: {porcentaje}%` con contexto de ventana de días y días de muestra; SI `bajo_muestra` es `true`, ENTONCES DEBE mostrar una advertencia de muestra pequeña.
- RF-17: EL SISTEMA DEBE mostrar el texto de `aviso` del backend dentro del apartado y DEBE mantener visible la leyenda `Datos históricos; no constituyen un pronóstico.`
- RF-18: CUANDO la URL contenga `?mock=1`, EL SISTEMA DEBE usar un `historial_climatico` de ejemplo embebido con los 12 meses completos y mostrar de forma visible la etiqueta `Modo de prueba — Datos simulados`; SIN ese parámetro EL SISTEMA DEBE usar únicamente la respuesta real.
- RF-19: EL SISTEMA DEBE tener estados de cargando (indicador global existente), sin datos (apartado oculto) y error (mensaje breve dentro del apartado sin romper la evaluación ni SENACE).
- RF-20: EL SISTEMA DEBE insertar los datos de la API con `textContent` o escapado (nunca `innerHTML` con datos de la API), formatear números con 1 o 2 decimales usando el separador actual de la app y mostrar `—` para `null`.

## Requisitos no funcionales
Constitución §2, §5 y §7 (no se repiten aquí). HTML + JavaScript sin framework; Chart.js desde cdnjs con versión fija 4.4.1; interfaz responsive y accesible; textos en español; sin credenciales en el frontend.

## Estados de la UI
| Estado | Comportamiento |
|---|---|
| Inicial | Apartado oculto; sin historial previo |
| Cargando | Indicador global existente; el apartado permanece oculto |
| Sin datos | `historial_climatico` ausente o `null`: apartado oculto, resto intacto |
| Con datos | Encabezado, tablas, etiquetas, probabilidad y aviso visibles |
| Error del apartado | Mensaje breve dentro del apartado; evaluación y SENACE intactos |
| Chart.js no disponible | Pestaña de gráfico inactiva o con mensaje; tabla mensual usable |
| Modo de prueba | Banner `Modo de prueba — Datos simulados` y datos embebidos |

## Criterios de aceptación
- Con `?mock=1` se ven los 12 meses, la tabla del día del evento, las etiquetas de lluvia, la tarjeta de probabilidad y el aviso.
- Sin el campo `historial_climatico`, el apartado no aparece y la evaluación, el mapa y SENACE siguen funcionando.
- La pestaña Tabla/Gráfico alterna vistas; al bloquear el CDN de Chart.js la tabla sigue visible.
- Los meses con mayor lluvia se identifican con texto, no solo color; tablas y gráfico tienen encabezados/texto alternativo accesible.
- Los valores `null` se muestran como `—` y no generan errores de JavaScript.
- En móvil no hay desbordamiento horizontal de la página.
- Verificación manual: este cambio no agrega ni modifica pruebas en `tests/`.

## Fuera de alcance
Backend, API Gateway, orquestador, adaptadores, caché, `jeils/contracts.py`, autenticación, pronósticos y cambios en el mapa Leaflet.

## Contratos y dependencias
Consume el campo opcional `historial_climatico` de la respuesta de evaluación, con la estructura acordada: `estacion`, `periodo`, `mensual`, `meses_mayor_lluvia`, `temporada_lluviosa`, `probabilidad_lluvia_evento` y `aviso`. Reutiliza `j.senamhi` para la tabla del día del evento. Usa Leaflet (ya presente) y Chart.js 4.4.1 por CDN.
