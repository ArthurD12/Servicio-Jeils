"""Orquestador Core. Spec: specs/03-normalizador-orquestador.md (Integrante 3)."""

import asyncio
import logging

from jeils import historial
from jeils.adapters import senace, senamhi
from jeils.config import get_settings
from jeils.contracts import EvaluacionRequest, EvaluacionResponse, FuenteNoDisponible
from jeils.normalizer import normalizar

log = logging.getLogger(__name__)

# La primera consulta de SENAMHI descarga y procesa ~48 MB (~17 s). Después queda en caché.
_FACTOR_ESPERA = 10

AVISO_HISTORIAL = "Historial climático no disponible temporalmente"


async def _con_limite(nombre: str, coro, limite: float):
    """Ejecuta la consulta de una fuente con un tiempo máximo total."""
    try:
        return await asyncio.wait_for(coro, timeout=limite)
    except asyncio.TimeoutError as exc:
        raise FuenteNoDisponible(nombre, "tiempo de espera agotado") from exc


async def evaluar_locacion(
    req: EvaluacionRequest,
    consultar_senamhi=None,
    consultar_senace=None,
    limite_segundos: float | None = None,
    calcular_historial=None,
) -> EvaluacionResponse:
    """Llama a ambos adaptadores en paralelo; una fuente caída no cancela la otra (RF-1, RF-3, RF-4)."""
    # Se resuelven al momento de la llamada (no al importar) para poder simularlos en pruebas.
    consultar_senamhi = consultar_senamhi or senamhi.consultar
    consultar_senace = consultar_senace or senace.consultar
    calcular_historial = (
        calcular_historial or historial.calcular_historial_climatico
    )
    limite = limite_segundos or get_settings().http_timeout_seconds * _FACTOR_ESPERA
    r_senamhi, r_senace = await asyncio.gather(
        _con_limite(
            "SENAMHI", consultar_senamhi(req.locacion, req.fecha_evento), limite
        ),
        _con_limite("SENACE", consultar_senace(req.locacion), limite),
        return_exceptions=True,
    )
    for nombre, r in (("SENAMHI", r_senamhi), ("SENACE", r_senace)):
        if isinstance(r, BaseException):
            log.warning("Fuente %s falló: %r", nombre, r)

    historial_climatico = None
    aviso_historial = None

    # El historial se calcula después de SENAMHI para reutilizar el CSV ya
    # cargado. Nunca invalida la evaluación si falla (spec 06, RF-20).
    if not isinstance(r_senamhi, BaseException) and r_senamhi.estacion is not None:
        try:
            historial_climatico = await asyncio.wait_for(
                calcular_historial(
                    req.locacion,
                    req.fecha_evento,
                    r_senamhi.estacion,
                ),
                timeout=limite,
            )
        except Exception:
            log.exception("No se pudo calcular el historial climático")
            aviso_historial = AVISO_HISTORIAL

    respuesta = normalizar(
        r_senamhi,
        r_senace,
        historial_climatico=historial_climatico,
    )

    if aviso_historial and aviso_historial not in respuesta.advertencias:
        respuesta.advertencias.append(aviso_historial)

    return respuesta
