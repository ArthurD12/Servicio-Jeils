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
- RF-11: EL SISTEMA DEBE basar el aviso de representatividad únicamente en `estacion.representatividad` enviado por el backend: CUANDO sea `alta`, NO DEBE mostrar nota ni banner; CUANDO sea `media`, DEBE mostrar una nota discreta con `estacion.aviso_distancia`; CUANDO sea `baja`, DEBE mostrar un banner visible con color de alerta, ícono y el texto de `estacion.aviso_distancia`, ubicado encima de las tablas y de la probabilidad.
- RF-12: EL SISTEMA DEBE mostrar una tabla `Indicador | Resultado` para el día del evento con temperatura, humedad, precipitación, estación meteorológica y distancia de la estación, reutilizando los datos ya presentes en `j.senamhi`.
- RF-13: EL SISTEMA DEBE mostrar una vista mensual de enero a diciembre con una tabla de mes, temperatura media, humedad media, precipitación total media y porcentaje de días con lluvia.
- RF-14: EL SISTEMA DEBE permitir alternar entre la tabla mensual y un gráfico de barras de precipitación con línea de temperatura, resaltando los meses de mayor lluvia; SI Chart.js no está disponible o falla su carga, ENTONCES EL SISTEMA DEBE conservar la tabla mensual sin afectar el resto de la aplicación.
- RF-15: EL SISTEMA DEBE mostrar `Meses con mayor lluvia: ...` y `Temporada lluviosa: ...`; SI `temporada_lluviosa` es `null`, ENTONCES DEBE mostrar `Sin lluvias significativas en el registro histórico`.
- RF-16: EL SISTEMA DEBE mostrar una tarjeta `Probabilidad de lluvia el {fecha}: {porcentaje}%` con contexto de ventana de días y días de muestra; SI `bajo_muestra` es `true`, ENTONCES DEBE mostrar una advertencia de muestra pequeña.
- RF-17: EL SISTEMA DEBE mostrar el texto de `aviso` del backend dentro del apartado y DEBE mantener visible la leyenda `Datos históricos; no constituyen un pronóstico.`
- RF-18: CUANDO la URL contenga `?mock=1`, EL SISTEMA DEBE usar un `historial_climatico` de ejemplo embebido y mostrar de forma visible la etiqueta `Modo de prueba — Datos simulados`; el parámetro opcional `representatividad` DEBE permitir elegir `alta`, `media`, `baja` o `no_disponible` (con `alta` como valor predeterminado), y en `no_disponible` el ejemplo DEBE traer `mensual` y `probabilidad_lluvia_evento` en `null`; SIN `?mock=1` EL SISTEMA DEBE usar únicamente la respuesta real.
- RF-19: EL SISTEMA DEBE tener estados de cargando (indicador global existente), sin datos (apartado oculto) y error (mensaje breve dentro del apartado sin romper la evaluación ni SENACE).
- RF-20: EL SISTEMA DEBE insertar los datos de la API con `textContent` o escapado (nunca `innerHTML` con datos de la API), formatear números con 1 o 2 decimales usando el separador actual de la app y mostrar `—` para `null`.
- RF-21: CUANDO `estacion.representatividad` sea `no_disponible`, EL SISTEMA DEBE ocultar la tabla del día del evento, la tabla mensual, las pestañas y el gráfico, las etiquetas y la probabilidad, y DEBE mostrar únicamente el mensaje de `estacion.aviso_distancia`.
- RF-22: SI `mensual` o `probabilidad_lluvia_evento` son `null`, ENTONCES EL SISTEMA DEBE conservar el resto de la página y mostrar `—` o el estado sin datos correspondiente sin lanzar errores de JavaScript.
- RF-23: EL SISTEMA NO DEBE duplicar visualmente el mismo aviso de distancia; si `aviso_distancia` ya se muestra como nota o banner, NO DEBE repetirse dentro del aviso general del apartado.

## Requisitos no funcionales
Constitución §2, §5 y §7 (no se repiten aquí). HTML + JavaScript sin framework; Chart.js desde cdnjs con versión fija 4.4.1; interfaz responsive y accesible; textos en español; sin credenciales en el frontend.

## Estados de la UI
| Estado | Comportamiento |
|---|---|
| Inicial | Apartado oculto; sin historial previo |
| Cargando | Indicador global existente; el apartado permanece oculto |
| Sin datos | `historial_climatico` ausente o `null`: apartado oculto, resto intacto |
| Con datos | Encabezado, tablas, etiquetas, probabilidad y aviso visibles |
| Representatividad alta | Datos visibles, sin nota ni banner |
| Representatividad media | Datos visibles y nota discreta con `aviso_distancia` |
| Representatividad baja | Datos visibles y banner de alerta con `aviso_distancia` encima de tablas y probabilidad |
| Representatividad no disponible | Sin tablas, gráfico ni probabilidad; solo el mensaje `aviso_distancia` |
| Representatividad ausente | Datos disponibles visibles, sin asumir ni indicar que es `alta` |
| Valores null | `mensual` o `probabilidad_lluvia_evento` en `null`: resto de la página intacto |
| Error del apartado | Mensaje breve dentro del apartado; evaluación y SENACE intactos |
| Chart.js no disponible | Pestaña de gráfico inactiva o con mensaje; tabla mensual usable |
| Modo de prueba | Banner `Modo de prueba — Datos simulados` y datos embebidos |

## Criterios de aceptación
- Con `?mock=1` se ven los 12 meses, la tabla del día del evento, las etiquetas de lluvia, la tarjeta de probabilidad y el aviso.
- Con los escenarios `?mock=1&representatividad=alta|media|baja|no_disponible` se comprueba el comportamiento descrito en RF-11 y RF-21.
- En `?mock=1&representatividad=no_disponible` no quedan tablas, gráfico ni probabilidad de consultas anteriores; solo se muestra `aviso_distancia`.
- Sin el campo `historial_climatico`, el apartado no aparece y la evaluación, el mapa y SENACE siguen funcionando.
- Una respuesta con `representatividad` ausente muestra los datos disponibles sin nota ni banner y sin asumir que es `alta`.
- La pestaña Tabla/Gráfico alterna vistas; al bloquear el CDN de Chart.js la tabla sigue visible.
- Los meses con mayor lluvia se identifican con texto, no solo color; tablas y gráfico tienen encabezados/texto alternativo accesible.
- Los valores `null` se muestran como `—` y no generan errores de JavaScript.
- El mismo aviso de distancia no se repite visualmente entre la nota/banner y el aviso general.
- En móvil no hay desbordamiento horizontal de la página.
- Verificación manual: este cambio no agrega ni modifica pruebas en `tests/`.

## Fuera de alcance
Backend, API Gateway, orquestador, adaptadores, caché, `jeils/contracts.py`, autenticación, pronósticos y cambios en el mapa Leaflet.

## Contratos y dependencias
Consume el campo opcional `historial_climatico` de la respuesta de evaluación, con la estructura acordada: `estacion` (incluye `nombre`, `distancia_km`, `representatividad` y `aviso_distancia`), `periodo`, `mensual`, `meses_mayor_lluvia`, `temporada_lluviosa`, `probabilidad_lluvia_evento` y `aviso`. El nivel de representatividad lo determina el backend; el frontend no calcula distancias ni usa umbrales fijos como 50 km. Reutiliza `j.senamhi` para la tabla del día del evento. Usa Leaflet (ya presente) y Chart.js 4.4.1 por CDN.
