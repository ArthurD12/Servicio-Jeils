# Spec 06 — Historial climático por locación

**Responsable:** <nombre> · **Rama:** `feat/historial-climatico` · **Archivos:** `jeils/historial.py`, `jeils/contracts.py`

> Los requisitos se numeran desde RF-9 para no reutilizar IDs de las specs 01–05.
> Las reglas globales (errores, caché, calidad, idioma) están en `docs/constitution.md`.

## Contexto y objetivo
Dado el punto de una evaluación, reutilizar el CSV histórico de SENAMHI (estación más cercana
que ya identifica el adaptador) para entregar un resumen climático mensual, los meses con más
lluvia, la temporada lluviosa y la probabilidad histórica de lluvia para el día del evento.

Los cálculos son funciones puras en `jeils/historial.py` para poder probarlos sin red y sin
descargar el CSV.

## Actores
Orquestador Core (invoca y adjunta el resultado), adaptador SENAMHI (CSV ya cargado), caché
(Redis o memoria) y dashboard (consume el campo `historial_climatico`).

## Historias de usuario
- H1: Como organizador quiero saber cómo se comporta la lluvia a lo largo del año en la zona
  para elegir mejor la fecha del evento.
- H2: Como organizador quiero una probabilidad histórica de lluvia para mi fecha, sabiendo si
  la muestra es suficiente.

## Requisitos funcionales
- RF-9: EL SISTEMA DEBE devolver exactamente 12 elementos en `mensual` (enero a diciembre) con
  temperatura media (°C), humedad media (%), precipitación total media mensual (mm) y porcentaje
  de días con lluvia.
- RF-10: EL SISTEMA DEBE agrupar los registros por día y considerar un día lluvioso cuando la
  suma diaria de PP sea mayor o igual a `UMBRAL_LLUVIA_MM`.
- RF-11: EL SISTEMA DEBE devolver los 3 meses con mayor porcentaje de días con lluvia en
  `meses_mayor_lluvia`.
- RF-12: EL SISTEMA DEBE detectar la temporada lluviosa como los meses consecutivos cuya
  frecuencia de lluvia supera el promedio anual; diciembre y enero son contiguos.
- RF-13: SI el porcentaje máximo mensual de días con lluvia es menor que 5 %, ENTONCES EL
  SISTEMA DEBE devolver `temporada_lluviosa = None` y un mensaje en `aviso` indicando que no hay
  lluvias significativas en el registro (por ejemplo, zonas desérticas).
- RF-14: EL SISTEMA DEBE calcular `probabilidad_lluvia_evento` como días lluviosos entre días con
  dato, usando todos los años disponibles y una ventana de ±`VENTANA_DIAS` alrededor del mismo
  día del año del evento; el 29 de febrero se compara con el 28 en años no bisiestos.
- RF-15: EL SISTEMA DEBE ignorar valores nulos o inválidos de TEMP, HR y PP; un día solo cuenta
  para lluvia si tiene al menos un valor válido de PP.
- RF-16: SI la muestra del día del evento tiene menos de 10 días, ENTONCES EL SISTEMA DEBE
  devolver la probabilidad con `bajo_muestra = true`.
- RF-17: EL SISTEMA DEBE reportar en `periodo` los años realmente cubiertos por los registros
  (`anio_inicio`, `anio_fin`, `anios_con_datos`), sin asumir un rango fijo.
- RF-18: EL SISTEMA DEBE reutilizar el CSV que el adaptador SENAMHI ya descargó y cachear el
  resumen por estación con TTL configurable (24 h por defecto); la probabilidad del día se
  calcula al momento con los totales diarios cacheados.
- RF-19: CUANDO la evaluación tenga una estación SENAMHI válida, EL SISTEMA DEBE incluir
  `historial_climatico` en `EvaluacionResponse` usando la `fecha_evento` de la solicitud.
- RF-20: SI el cálculo del historial falla o SENAMHI no responde, ENTONCES EL SISTEMA NO DEBE
  fallar la evaluación; debe devolver la respuesta actual sin el campo y agregar una advertencia.
- RF-21: CUALQUIER valor sin datos DEBE devolver `null` (nunca un 0 inventado); los 12 meses
  siempre deben estar presentes en la lista.
- RF-22: EL CAMPO `historial_climatico` DEBE ser opcional en `EvaluacionResponse` para no romper
  respuestas ni clientes existentes.
- RF-23: EL SISTEMA DEBE clasificar la representatividad de la estación como `alta`, `media`,
  `baja` o `no_disponible` usando `DISTANCIA_ALTA_KM`, `DISTANCIA_MEDIA_KM` y
  `DISTANCIA_MAXIMA_KM` (25, 50 y 100 km por defecto), con los bordes inclusivos.
- RF-24: EL SISTEMA DEBE devolver `aviso_distancia` con el nombre de la estación y la distancia:
  `null` para `alta`, aviso suave para `media`, aviso fuerte para `baja` y aviso de ausencia de
  estación representativa para `no_disponible`.
- RF-25: EL SISTEMA DEBE incluir `representatividad` y `aviso_distancia` dentro de
  `historial_climatico.estacion`, manteniendo la compatibilidad del contrato.
- RF-26: SI la representatividad es `no_disponible`, ENTONCES EL SISTEMA DEBE devolver
  `mensual`, `meses_mayor_lluvia`, `temporada_lluviosa` y `probabilidad_lluvia_evento` en `null`,
  conservar la estación con su aviso, no procesar el CSV y no tratar el caso como error de la
  evaluación.
- RF-27: SI la representatividad es `baja`, ENTONCES EL SISTEMA DEBE mantener todos los datos y
  agregar la advertencia de distancia también al campo general `aviso`.
- RF-28: EL SISTEMA DEBE leer los tres umbrales de distancia desde configuración (`.env`) y
  mantener los 12 meses del contrato cuando la representatividad no sea `no_disponible`.

### Niveles de representatividad

| Distancia `d` (km) | `representatividad` | `aviso_distancia` | Datos del historial |
|---|---|---|---|
| `d <= DISTANCIA_ALTA_KM` (25) | `alta` | `null` | completos |
| `DISTANCIA_ALTA_KM < d <= DISTANCIA_MEDIA_KM` (50) | `media` | aviso suave; resultado referencial | completos |
| `DISTANCIA_MEDIA_KM < d <= DISTANCIA_MAXIMA_KM` (100) | `baja` | aviso fuerte; clima posiblemente distinto | completos |
| `d > DISTANCIA_MAXIMA_KM` o distancia desconocida | `no_disponible` | aviso de estación no representativa | `mensual`, `meses_mayor_lluvia`, `temporada_lluviosa` y probabilidad en `null` |

Los textos son generados por `clasificar_representatividad()` y siempre incluyen el nombre de la
estación y la distancia cuando se conoce. Los bordes exactos 25, 50 y 100 km pertenecen al nivel
inmediatamente inferior de la tabla (`<=`).

## Reglas de cálculo
- **Agregación diaria:** se suman los valores válidos de PP por fecha. Si no hay ningún PP
  válido ese día, el día no existe para lluvia. Un valor de PP negativo se descarta.
- **Temperatura y humedad mensual:** promedio de todos los registros horarios válidos del mes
  (TEMP entre -90 y 60 °C; HR entre 0 y 100 %), ignorando nulos.
- **Precipitación total media mensual:** para cada año con datos se suma el PP diario del mes;
  luego se promedian esos totales anuales. Si no hay datos, `null`.
- **Días con lluvia mensual:** días lluviosos / días con dato de PP × 100, redondeado a 1 decimal.
- **Meses con mayor lluvia:** orden descendente por `dias_con_lluvia_pct`; empates por número de
  mes. Solo se incluyen meses con dato; si no hay datos, lista vacía.
- **Temporada lluviosa:** se compara cada mes con el promedio de los porcentajes mensuales
  disponibles. Se buscan tramos consecutivos por encima del promedio en una secuencia circular
  (diciembre–enero contiguos). Se elige el tramo más largo; en empate, el de mayor suma de
  porcentajes. Si todos los meses superan el promedio, la etiqueta es "Todo el año".
- **Probabilidad del evento:** se arma una muestra con los días con dato dentro de la ventana en
  cada año del registro. `porcentaje = lluviosos / muestra × 100` (2 decimales); sin muestra,
  `porcentaje = null` y `dias_muestra = 0`.

## Contrato
Se agrega como campo opcional de `EvaluacionResponse`:

```json
"historial_climatico": {
  "estacion": {
    "nombre": "Matucana",
    "distancia_km": 77.94,
    "representatividad": "baja",
    "aviso_distancia": "La estación Matucana está a 77.94 km y puede tener un clima distinto al de la locación (altitud, costa, sierra o selva). Interpreta estos datos solo como referencia."
  },
  "periodo": {"anio_inicio": 2019, "anio_fin": 2025, "anios_con_datos": 7},
  "mensual": [
    {
      "mes": 1,
      "nombre": "Enero",
      "temp_media_c": 15.4,
      "humedad_media_pct": 61.2,
      "precipitacion_total_media_mm": 98.3,
      "dias_con_lluvia_pct": 54.0
    }
  ],
  "meses_mayor_lluvia": [2, 3, 1],
  "temporada_lluviosa": {"meses": [12, 1, 2, 3], "etiqueta": "Diciembre – Marzo"},
  "probabilidad_lluvia_evento": {
    "fecha": "2026-10-05",
    "porcentaje": 12.5,
    "ventana_dias": 3,
    "dias_muestra": 49,
    "umbral_mm": 0.1,
    "bajo_muestra": false
  },
  "aviso": "Estimación basada en datos históricos; no constituye un pronóstico."
}
```

`mensual` siempre trae los 12 meses cuando hay datos y la representatividad no es
`no_disponible`. En `no_disponible`, `mensual` y `meses_mayor_lluvia` son `null`,
`temporada_lluviosa` y `probabilidad_lluvia_evento` también, pero `estacion` conserva
`representatividad` y `aviso_distancia` para que el frontend explique el motivo. `aviso` incluye
la leyenda histórica, la advertencia de distancia cuando el nivel es `baja` y, cuando corresponde,
el mensaje de "sin lluvias significativas".

## Caché
- Clave: `historial:resumen:<sha256(estación + umbral)>`. El umbral forma parte de la clave para
  que un cambio de configuración no reutilice porcentajes calculados con otro umbral.
- Contenido: resumen mensual, periodo y totales diarios de PP. No se guarda la probabilidad.
- TTL: `HISTORIAL_CACHE_TTL_SECONDS` (86400 s por defecto).
- La probabilidad se calcula al momento desde los totales diarios cacheados; así la misma
  entrada sirve para cualquier fecha de evento sin multiplicar claves.
- La representatividad no se cachea: se recalcula con la distancia de la estación y los umbrales
  vigentes. El resumen mensual cacheado no cambia si solo cambian `DISTANCIA_*`.
- Si Redis no está disponible, `cache.py` degrada a memoria (spec 04).

## Casos borde
- Sin registros o sin PP: los 12 meses vienen con `null`, la probabilidad también y la evaluación
  no falla.
- Estación no encontrada: no se agrega el campo y no se inventan datos.
- Muestra menor a 10 días: se entrega el porcentaje calculado con `bajo_muestra = true`.
- 29 de febrero: en años no bisiestos se usa el 28 de febrero para la ventana.
- Temporada que cruza diciembre–enero: se devuelve en orden `[12, 1, ...]`.
- Todos los meses por encima del promedio: etiqueta "Todo el año".
- Varios tramos sobre el promedio: se elige el más largo y, en empate, el de mayor frecuencia.
- Umbral exacto: `PP = 0.1` con umbral `0.1` cuenta como lluvioso (comparación `>=`).
- Valores inválidos: PP negativo, HR fuera de 0–100 o TEMP fuera de -90–60 se ignoran.
- Bordes de distancia: 25 km es `alta`, 50 km es `media` y 100 km es `baja`; un valor apenas
  superior pasa al siguiente nivel.
- Distancia desconocida (`distancia_km = null`): se clasifica como `no_disponible` y no se
  procesa el CSV.
- `no_disponible`: la evaluación responde normalmente, con los campos pesados en `null` y sin
  agregar una advertencia de error; el motivo queda en `estacion.aviso_distancia` y en `aviso`.
- `baja`: se conservan los datos y la advertencia de distancia se agrega al `aviso` general.
- Cambio de `DISTANCIA_*` en `.env`: se reclasifica la estación; el resumen cacheado no se
  invalida porque no depende de esos umbrales.
- Cambio de `UMBRAL_LLUVIA_MM`: nueva clave de caché, no se mezclan resultados.
- Fallo de SENAMHI o del cálculo: la respuesta conserva las demás fuentes y agrega una
  advertencia; `historial_climatico` queda en `null`.

## Requisitos no funcionales
- Sin llamadas a internet en los tests: CSV de fixture y funciones inyectables.
- Procesar el CSV una sola vez por cálculo (limpieza y agrupación diaria compartidas).
- Reutilizar la copia en memoria del adaptador; no descargar el CSV dos veces.
- Redondeos: temperatura, humedad y precipitación a 2 decimales; porcentajes mensuales a 1
  decimal; probabilidad y distancia a 2 decimales.

## Fuera de alcance
Pronóstico meteorológico, modelos climáticos, interpolación espacial entre estaciones y cambios
en el frontend (spec 05, otra persona).

## Contratos y dependencias
`EvaluacionRequest`, `EvaluacionResponse`, `HistorialClimatico`, `Estacion`, `Locacion`;
`cache.py`, `config.py`, `adapters/senamhi.py`; `orchestrator.py` y `normalizer.py` para la
integración.

## Criterios de aceptación
- [ ] Todos los RF-9 a RF-28 tienen al menos un test en `tests/test_historial.py`.
- [ ] La suite completa (`pytest`) queda en verde y sin llamadas reales a la red.
- [ ] El campo es opcional y las respuestas anteriores siguen siendo válidas.
- [ ] La evaluación responde 200 aunque falle el historial, SENAMHI o la estación no sea
  representativa.
- [ ] README, `.env.example` y `docs/prompts.md` actualizados.
- [ ] No se modificó la carpeta `frontend/`.
