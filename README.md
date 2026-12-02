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

## Historial climático (frontend)

El dashboard muestra un apartado opcional **“Historial climático de la zona”** debajo de las condiciones meteorológicas cuando la respuesta de `POST /api/v1/evaluacion` incluye el campo `historial_climatico` (ver [`specs/07-historial-frontend.md`](specs/07-historial-frontend.md)). El apartado incluye:

- Encabezado con la estación, su distancia, la cantidad de años y el periodo de datos.
- Aviso de representatividad definido por el backend: `alta` sin advertencia; `media` con nota discreta; `baja` con banner de alerta; `no_disponible` sin tablas, gráfico ni probabilidad, mostrando solo `aviso_distancia`.
- Tabla `Indicador | Resultado` para el día del evento (temperatura, humedad, precipitación, estación y distancia).
- Vista mensual de enero a diciembre con pestañas **Tabla / Gráfico**. El gráfico usa Chart.js 4.4.1 por CDN y resalta los meses de mayor lluvia.
- Etiquetas de meses con mayor lluvia y temporada lluviosa; si no hay temporada definida se muestra “Sin lluvias significativas en el registro histórico”.
- Tarjeta de probabilidad histórica de lluvia con ventana de días, tamaño de muestra y advertencia si la muestra es pequeña.
- El `aviso` enviado por el backend, además de la leyenda existente “Datos históricos; no constituyen un pronóstico.”

Si el campo no viene o es `null`, el apartado permanece oculto y el resto de la evaluación sigue funcionando igual.

### Probar sin esperar al backend

1. Ejecutar `uvicorn jeils.main:app --reload`.
2. Abrir uno de los escenarios de representatividad (todos conservan la fecha del evento elegida en el formulario):
   - `http://localhost:8000/?mock=1&representatividad=alta`: datos completos, sin nota ni banner.
   - `http://localhost:8000/?mock=1&representatividad=media`: datos completos y nota discreta con `aviso_distancia`.
   - `http://localhost:8000/?mock=1&representatividad=baja`: datos completos y banner de alerta con ícono encima de las tablas y la probabilidad.
   - `http://localhost:8000/?mock=1&representatividad=no_disponible`: solo el mensaje `aviso_distancia`; sin tablas, gráfico ni probabilidad.
3. Verificar en todos los casos la etiqueta visible **“Modo de prueba — Datos simulados”**.
4. Alternar **Tabla / Gráfico**. Para probar el fallback, bloquear en DevTools la carga de Chart.js: la tabla mensual debe seguir visible.
5. Cambiar la fecha del evento y volver a evaluar: la probabilidad simulada debe usar la fecha seleccionada.
6. Abrir `http://localhost:8000/` sin `?mock=1` para usar únicamente la respuesta real del backend. `?mock=1` sin `representatividad` usa `alta`.

El ejemplo está en `MOCK_HISTORIAL` dentro de `frontend/index.html`, en un bloque delimitado con comentarios para poder quitarlo fácilmente. Solo se activa con `?mock=1` y no altera los demás datos de la evaluación.

### Estados de la UI

- **Cargando:** se usa el indicador global existente; el historial previo se limpia y permanece oculto.
- **Sin datos:** si falta `historial_climatico`, el apartado no se muestra y la evaluación/SENACE siguen intactos.
- **Con datos:** se muestran encabezado, tablas, etiquetas, probabilidad y aviso.
- **Representatividad:** `alta` sin advertencia, `media` con nota discreta, `baja` con banner de alerta y `no_disponible` solo con el mensaje `aviso_distancia`.
- **Representatividad ausente:** se muestran los datos disponibles sin asumir ni indicar que es `alta`.
- **Valores null:** si `mensual` o `probabilidad_lluvia_evento` son `null`, el resto de la página sigue funcionando.
- **Error del apartado:** un mensaje breve dentro del historial; la evaluación y SENACE no se rompen.
- **Chart.js no disponible:** la pestaña de gráfico se desactiva y la tabla mensual sigue siendo la vista principal.
- **Modo de prueba:** banner de datos simulados y uso exclusivo del historial embebido.

## Equipo
CANAZA HUAYTA Harold Jhampier · LLOCLLA CASTILLO Bella Maria Adelaida · MENÉNDEZ REINOSO Oscar Sebastian · BRAÑEZ REYNOSO Delvis Damian · CARHUATANTA VÉLEZ Luis Joaquín
