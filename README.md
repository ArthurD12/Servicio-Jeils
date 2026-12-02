# Servicio-Jeils

Integración de servicios web (SENAMHI + SENACE) para la validación logística y ambiental de locaciones en la planificación de eventos. Curso: Arquitectura Orientada al Servicio.

> Los datos de SENAMHI son **históricos, no un pronóstico**. Los de SENACE son **referenciales**, no una autorización de uso del terreno.

## Cómo trabajamos (SDD: Spec-Driven Development)
1. Las reglas globales están en [`docs/constitution.md`](docs/constitution.md) y los contratos de datos en [`jeils/contracts.py`](jeils/contracts.py).
2. Cada módulo tiene su spec en [`specs/`](specs/) con requisitos EARS. La IA implementa **a partir de la spec**.
3. Cada requisito (RF) debe tener un test. Se trabaja en una rama por módulo y se integra con Pull Request revisado por otro integrante.
4. Cada integrante registra sus prompts en [`docs/prompts.md`](docs/prompts.md).

Cualquier IA (OpenCode, Claude Code, Cursor, Copilot...) debe seguir [`AGENTS.md`](AGENTS.md).

## Reparto de módulos
| # | Módulo | Spec | Archivos | Responsable |
|---|---|---|---|---|
| 1 | Adaptador SENAMHI | [01](specs/01-adaptador-senamhi.md) | `jeils/adapters/senamhi.py` | CARHUATANTA VÉLEZ Luis Joaquín |
| 2 | Adaptador SENACE | [02](specs/02-adaptador-senace.md) | `jeils/adapters/senace.py` | MENÉNDEZ REINOSO Oscar Sebastian |
| 3 | Normalizador + Orquestador | [03](specs/03-normalizador-orquestador.md) | `jeils/normalizer.py`, `jeils/orchestrator.py` | CANAZA HUAYTA Harold Jhampier |
| 4 | Gateway + Caché | [04](specs/04-gateway-cache.md) | `jeils/gateway.py`, `jeils/cache.py` | LLOCLLA CASTILLO Bella Maria Adelaida |
| 5 | Frontend | [05](specs/05-frontend.md) | `frontend/` | BRAÑEZ REYNOSO Delvis Damian |

## Arquitectura
```
Dashboard -> API Gateway -> Orquestador -> [Adaptador SENAMHI | Adaptador SENACE] -> Normalizador -> respuesta
                                                   |  caché (Redis / memoria)  |
                                           CKAN SENAMHI (JSON+CSV)     API SENACE (JSON, API Key)
```

## Puesta en marcha
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env             # Windows: copy .env.example .env  (y completar SENACE_API_KEY)
pytest
uvicorn jeils.main:app --reload  # http://localhost:8000  ·  docs: /docs
```
Con Docker (incluye Redis): `docker compose up --build`.

## Historial climático

El backend calcula un resumen histórico por locación reutilizando el CSV de SENAMHI que el
adaptador ya descargó (no se descarga dos veces). Se expone como campo opcional
`historial_climatico` dentro de `POST /api/v1/evaluacion`:

- **Resumen mensual (12 meses):** temperatura media (°C), humedad media (%), precipitación total
  media mensual (mm) y porcentaje de días con lluvia.
- **Meses con mayor lluvia:** top 3 por frecuencia de días lluviosos.
- **Temporada lluviosa:** meses consecutivos con frecuencia superior al promedio anual
  (diciembre y enero son contiguos). Si ningún mes supera el 5 % de días con lluvia, se devuelve
  `null` y un aviso (posible zona desértica).
- **Probabilidad del día del evento:** días lluviosos / días con dato en una ventana de
  ±`VENTANA_DIAS` alrededor del mismo día del año, usando todos los años del registro. Si la
  muestra tiene menos de 10 días, se marca `bajo_muestra: true`.
- **Periodo real:** años cubiertos por el CSV (`anio_inicio`, `anio_fin`, `anios_con_datos`).
- **Representatividad de la estación:** clasifica qué tan lejos está la estación y agrega un aviso
  cuando el clima puede no representar la locación.

### Niveles de representatividad

| Distancia a la estación | Nivel | Efecto |
|---|---|---|
| `<= DISTANCIA_ALTA_KM` (25 km) | `alta` | Datos completos, sin aviso de distancia |
| `> 25` y `<= DISTANCIA_MEDIA_KM` (50 km) | `media` | Datos completos; resultado referencial |
| `> 50` y `<= DISTANCIA_MAXIMA_KM` (100 km) | `baja` | Datos completos; aviso fuerte por posible clima distinto |
| `> 100 km` o distancia desconocida | `no_disponible` | Sin datos climáticos; solo estación y aviso explicativo |

La clasificación siempre incluye `estacion.representatividad` y `estacion.aviso_distancia`. Si es
`no_disponible`, `mensual`, `meses_mayor_lluvia`, `temporada_lluviosa` y
`probabilidad_lluvia_evento` vienen en `null` y la evaluación no se considera fallida.

Fragmento de la respuesta (`mensual` trae los 12 meses; aquí se muestra uno):

```json
{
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
}
```

Parámetros de configuración (ver `.env.example`):

| Variable | Por defecto | Descripción |
|---|---|---|
| `UMBRAL_LLUVIA_MM` | `0.1` | Suma diaria de PP para considerar un día lluvioso |
| `VENTANA_DIAS` | `3` | Días antes y después del día del evento |
| `HISTORIAL_CACHE_TTL_SECONDS` | `86400` | TTL del resumen por estación (24 h) |
| `DISTANCIA_ALTA_KM` | `25` | Distancia máxima para representatividad `alta` |
| `DISTANCIA_MEDIA_KM` | `50` | Distancia máxima para representatividad `media` |
| `DISTANCIA_MAXIMA_KM` | `100` | Distancia máxima para usar datos (`baja`); por encima es `no_disponible` |

El resumen mensual se cachea por estación (incluye el umbral en la clave); la probabilidad se
calcula al momento con los totales diarios cacheados. La representatividad se recalcula con la
distancia y los umbrales vigentes. Si el cálculo falla o SENAMHI no responde, la evaluación sigue
funcionando sin el campo y agrega una advertencia.

Ejemplos completos para el frontend:

- [`docs/ejemplo-historial-climatico.json`](docs/ejemplo-historial-climatico.json): evaluación real
  de Lima con estación lejana (`baja`).
- [`docs/ejemplo-historial-climatico-no-disponible.json`](docs/ejemplo-historial-climatico-no-disponible.json):
  caso `no_disponible` **ilustrativo**, construido a mano según el contrato.

**Limitaciones:** son datos **históricos**, no un pronóstico. El CSV corresponde a estaciones
automáticas de intercambio internacional y cubre un conjunto reducido de estaciones (en la copia
actual, solo 5), por lo que puede no haber una estación cercana a cualquier punto; revisa
`estacion.distancia_km` y `estacion.representatividad`. La precipitación mensual es el promedio de
los totales mensuales de cada año, no una serie continua diaria.

## Equipo
CANAZA HUAYTA Harold Jhampier · LLOCLLA CASTILLO Bella Maria Adelaida · MENÉNDEZ REINOSO Oscar Sebastian · BRAÑEZ REYNOSO Delvis Damian · CARHUATANTA VÉLEZ Luis Joaquín
