"""Historial climático por locación. Spec: specs/06-historial-climatico.md.

Calcula el resumen mensual, la temporada lluviosa y la probabilidad histórica
de lluvia del día del evento a partir del CSV que ya procesó el adaptador
SENAMHI. Las funciones de cálculo son puras para poder probarlas sin red.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import date, timedelta

import pandas as pd

from jeils.adapters import senamhi
from jeils.cache import get_cache
from jeils.config import get_settings
from jeils.contracts import (
    Estacion,
    HistorialClimatico,
    HistorialEstacion,
    HistorialMes,
    HistorialPeriodo,
    Locacion,
    ProbabilidadLluviaEvento,
    Representatividad,
    TemporadaLluviosa,
)

log = logging.getLogger(__name__)

MESES = [
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
]

AVISO_HISTORICO = (
    "Estimación basada en datos históricos; no constituye un pronóstico."
)
AVISO_SIN_LLUVIAS = (
    "No se detectan lluvias significativas en el registro histórico "
    "(posible zona desértica)."
)

UMBRAL_SIN_LLUVIAS_PCT = 5.0
MUESTRA_MINIMA_DIAS = 10


def clasificar_representatividad(
    distancia_km: float | None,
    nombre_estacion: str,
    distancia_alta_km: float = 25.0,
    distancia_media_km: float = 50.0,
    distancia_maxima_km: float = 100.0,
) -> tuple[Representatividad, str | None]:
    """Clasifica la estación según su distancia a la locación.

    Devuelve ``(nivel, aviso_distancia)``. Los bordes son inclusivos:
    25 km es "alta", 50 km es "media" y 100 km es "baja".
    """

    if distancia_km is None:
        mensaje = (
            f"No se pudo calcular la distancia a la estación "
            f"{nombre_estacion}; no se puede confirmar que sea "
            "representativa."
        )
        return "no_disponible", mensaje

    distancia = round(float(distancia_km), 2)

    if distancia <= distancia_alta_km:
        return "alta", None

    if distancia <= distancia_media_km:
        mensaje = (
            f"La estación {nombre_estacion} está a {distancia:.2f} km; "
            "el resultado es referencial."
        )
        return "media", mensaje

    if distancia <= distancia_maxima_km:
        mensaje = (
            f"La estación {nombre_estacion} está a {distancia:.2f} km y "
            "puede tener un clima distinto al de la locación (altitud, "
            "costa, sierra o selva). Interpreta estos datos solo como "
            "referencia."
        )
        return "baja", mensaje

    mensaje = (
        "No hay una estación meteorológica representativa cerca de esta "
        f"locación (la más cercana está a {distancia:.2f} km)."
    )
    return "no_disponible", mensaje


def _limpiar_datos(datos: pd.DataFrame | None) -> pd.DataFrame:
    """Normaliza fechas y descarta valores nulos o fuera de rango."""

    columnas = ["FECHA", "TEMP", "HR", "PP"]

    if datos is None or datos.empty or "FECHA" not in datos.columns:
        return pd.DataFrame(columns=columnas)

    limpios = datos.copy()
    limpios["FECHA"] = pd.to_datetime(limpios["FECHA"], errors="coerce")
    limpios = limpios[limpios["FECHA"].notna()].copy()

    for columna in ("TEMP", "HR", "PP"):
        if columna in limpios.columns:
            limpios[columna] = pd.to_numeric(
                limpios[columna], errors="coerce"
            )
            limpios[columna] = limpios[columna].replace(
                [float("inf"), float("-inf")], float("nan")
            )
        else:
            limpios[columna] = float("nan")

    # Rangos físicamente razonables; lo demás se trata como dato faltante.
    limpios.loc[~limpios["TEMP"].between(-90, 60), "TEMP"] = float("nan")
    limpios.loc[~limpios["HR"].between(0, 100), "HR"] = float("nan")
    limpios.loc[limpios["PP"] < 0, "PP"] = float("nan")

    return limpios


def _agregar_diario_limpio(
    limpios: pd.DataFrame,
    umbral_lluvia_mm: float,
) -> pd.DataFrame:
    """Agrupa por día un DataFrame ya normalizado."""

    columnas = ["pp_total", "lluvioso"]
    indice_vacio = pd.DatetimeIndex([], name="dia")

    if limpios.empty:
        return pd.DataFrame(columns=columnas, index=indice_vacio)

    con_pp = limpios[limpios["PP"].notna()].copy()

    if con_pp.empty:
        return pd.DataFrame(columns=columnas, index=indice_vacio)

    con_pp["dia"] = con_pp["FECHA"].dt.normalize()
    totales = con_pp.groupby("dia")["PP"].sum().sort_index()

    diario = pd.DataFrame({"pp_total": totales.astype(float)})
    diario["lluvioso"] = diario["pp_total"] >= float(umbral_lluvia_mm)

    return diario


def agregar_diario(
    datos: pd.DataFrame | None,
    umbral_lluvia_mm: float = 0.1,
) -> pd.DataFrame:
    """Agrupa los registros por día y marca los días lluviosos.

    Un día solo existe si tiene al menos un valor válido de PP. Es lluvioso
    cuando la suma diaria de PP alcanza el umbral configurado.
    """

    return _agregar_diario_limpio(
        _limpiar_datos(datos),
        umbral_lluvia_mm,
    )


def _promedio(valores: pd.Series) -> float | None:
    """Promedio redondeado, o None si no hay datos válidos."""

    if valores is None or len(valores) == 0:
        return None

    valor = valores.mean()

    if pd.isna(valor):
        return None

    return round(float(valor), 2)


def _resumen_mensual_limpio(
    limpios: pd.DataFrame,
    diario: pd.DataFrame,
) -> list[dict]:
    """Calcula los 12 meses a partir de datos ya normalizados."""

    if diario.empty:
        return [
            {
                "mes": mes,
                "nombre": MESES[mes - 1],
                "temp_media_c": None,
                "humedad_media_pct": None,
                "precipitacion_total_media_mm": None,
                "dias_con_lluvia_pct": None,
            }
            for mes in range(1, 13)
        ]

    diario = diario.copy()
    diario["anio"] = diario.index.year
    diario["mes"] = diario.index.month

    totales = diario.groupby(["anio", "mes"])["pp_total"].sum()
    dias_con_dato = diario.groupby("mes").size()
    dias_lluviosos = diario[diario["lluvioso"]].groupby("mes").size()

    resultado: list[dict] = []

    for mes in range(1, 13):
        registros_mes = limpios[limpios["FECHA"].dt.month == mes]

        totales_mes = totales[
            totales.index.get_level_values("mes") == mes
        ]
        precipitacion = (
            round(float(totales_mes.mean()), 2)
            if not totales_mes.empty
            else None
        )

        dias_mes = int(dias_con_dato.get(mes, 0))
        if dias_mes:
            porcentaje = round(
                int(dias_lluviosos.get(mes, 0)) / dias_mes * 100,
                1,
            )
        else:
            porcentaje = None

        resultado.append(
            {
                "mes": mes,
                "nombre": MESES[mes - 1],
                "temp_media_c": _promedio(registros_mes["TEMP"]),
                "humedad_media_pct": _promedio(registros_mes["HR"]),
                "precipitacion_total_media_mm": precipitacion,
                "dias_con_lluvia_pct": porcentaje,
            }
        )

    return resultado


def resumen_mensual(
    datos: pd.DataFrame | None,
    umbral_lluvia_mm: float = 0.1,
) -> list[dict]:
    """Devuelve los 12 meses con temperatura, humedad y lluvia.

    - Temperatura y humedad: promedio de los registros válidos del mes.
    - Precipitación: promedio de los totales mensuales de cada año.
    - Días con lluvia: porcentaje sobre los días con dato de PP.
    """

    limpios = _limpiar_datos(datos)
    diario = _agregar_diario_limpio(limpios, umbral_lluvia_mm)

    return _resumen_mensual_limpio(
        limpios,
        diario,
    )


def _periodo_limpio(limpios: pd.DataFrame) -> dict:
    """Reporta el rango de años de datos ya normalizados."""

    if limpios.empty:
        return {
            "anio_inicio": None,
            "anio_fin": None,
            "anios_con_datos": 0,
        }

    anios = limpios["FECHA"].dt.year.dropna().astype(int)

    if anios.empty:
        return {
            "anio_inicio": None,
            "anio_fin": None,
            "anios_con_datos": 0,
        }

    return {
        "anio_inicio": int(anios.min()),
        "anio_fin": int(anios.max()),
        "anios_con_datos": int(anios.nunique()),
    }


def calcular_periodo(datos: pd.DataFrame | None) -> dict:
    """Reporta el rango real de años cubierto por los registros."""

    return _periodo_limpio(_limpiar_datos(datos))


def calcular_meses_mayor_lluvia(
    mensual: list[dict],
    limite: int = 3,
) -> list[int]:
    """Devuelve los meses con mayor porcentaje de días con lluvia."""

    candidatos = [
        (fila["mes"], fila["dias_con_lluvia_pct"])
        for fila in mensual
        if fila.get("dias_con_lluvia_pct") is not None
    ]

    candidatos.sort(key=lambda par: (-par[1], par[0]))

    return [mes for mes, _ in candidatos[:limite]]


def _etiqueta_temporada(meses: list[int]) -> str:
    """Arma una etiqueta legible para los meses de la temporada."""

    if len(meses) == 12:
        return "Todo el año"

    if len(meses) == 1:
        return MESES[meses[0] - 1]

    return f"{MESES[meses[0] - 1]} – {MESES[meses[-1] - 1]}"


def detectar_temporada(
    mensual: list[dict],
) -> TemporadaLluviosa | None:
    """Encuentra la temporada lluviosa como meses consecutivos sobre el promedio.

    Diciembre y enero se consideran contiguos. Si ningún mes supera el 5 % de
    días con lluvia, se considera que no hay lluvias significativas.
    """

    porcentajes = [fila.get("dias_con_lluvia_pct") for fila in mensual]
    disponibles = [p for p in porcentajes if p is not None]

    if not disponibles:
        return None

    if max(disponibles) < UMBRAL_SIN_LLUVIAS_PCT:
        return None

    promedio_anual = sum(disponibles) / len(disponibles)
    sobre_promedio = [
        p is not None and p > promedio_anual for p in porcentajes
    ]

    if all(sobre_promedio):
        return TemporadaLluviosa(
            meses=list(range(1, 13)),
            etiqueta="Todo el año",
        )

    tramos: list[list[int]] = []

    for inicio in range(12):
        anterior = (inicio - 1) % 12

        if not sobre_promedio[inicio] or sobre_promedio[anterior]:
            continue

        meses: list[int] = []
        indice = inicio

        while sobre_promedio[indice] and len(meses) < 12:
            meses.append(indice + 1)
            indice = (indice + 1) % 12

        tramos.append(meses)

    if not tramos:
        return None

    mejor = max(
        tramos,
        key=lambda tramo: (
            len(tramo),
            sum(porcentajes[mes - 1] for mes in tramo),
        ),
    )

    return TemporadaLluviosa(
        meses=mejor,
        etiqueta=_etiqueta_temporada(mejor),
    )


def _fecha_en_anio(anio: int, fecha_evento: date) -> date:
    """Replica la fecha del evento en otro año, manejando el 29 de febrero."""

    try:
        return fecha_evento.replace(year=anio)
    except ValueError:
        # El 29 de febrero se compara con el 28 en años no bisiestos.
        if fecha_evento.month == 2 and fecha_evento.day == 29:
            return date(anio, 2, 28)
        raise


def probabilidad_dia(
    dias: pd.DataFrame | None,
    fecha_evento: date,
    ventana_dias: int = 3,
    umbral_lluvia_mm: float = 0.1,
) -> ProbabilidadLluviaEvento:
    """Calcula la probabilidad histórica de lluvia para el día del evento.

    Usa una ventana de ±ventana_dias alrededor del mismo día del año en todos
    los años disponibles en el registro.
    """

    ventana = max(0, int(ventana_dias))

    if dias is None or dias.empty or "pp_total" not in dias.columns:
        return ProbabilidadLluviaEvento(
            fecha=fecha_evento,
            porcentaje=None,
            ventana_dias=ventana,
            dias_muestra=0,
            umbral_mm=float(umbral_lluvia_mm),
            bajo_muestra=True,
        )

    indice = pd.to_datetime(dias.index, errors="coerce")
    serie = pd.Series(
        dias["pp_total"].to_numpy(dtype=float),
        index=indice,
    ).dropna()
    serie = serie[serie.index.notna()]

    anios = sorted({int(anio) for anio in serie.index.year})
    muestras: list[pd.Series] = []

    for anio in anios:
        base = _fecha_en_anio(anio, fecha_evento)
        inicio = pd.Timestamp(base - timedelta(days=ventana))
        fin = pd.Timestamp(base + timedelta(days=ventana))

        muestra = serie[(serie.index >= inicio) & (serie.index <= fin)]

        if not muestra.empty:
            muestras.append(muestra)

    if muestras:
        combinada = pd.concat(muestras)
        dias_muestra = len(combinada)
        dias_lluviosos = int(
            (combinada >= float(umbral_lluvia_mm)).sum()
        )
        porcentaje = round(dias_lluviosos / dias_muestra * 100, 2)
    else:
        dias_muestra = 0
        porcentaje = None

    return ProbabilidadLluviaEvento(
        fecha=fecha_evento,
        porcentaje=porcentaje,
        ventana_dias=ventana,
        dias_muestra=dias_muestra,
        umbral_mm=float(umbral_lluvia_mm),
        bajo_muestra=dias_muestra < MUESTRA_MINIMA_DIAS,
    )


def construir_historial(
    estacion: Estacion,
    datos: pd.DataFrame | None,
    fecha_evento: date,
    umbral_lluvia_mm: float = 0.1,
    ventana_dias: int = 3,
    distancia_alta_km: float = 25.0,
    distancia_media_km: float = 50.0,
    distancia_maxima_km: float = 100.0,
) -> HistorialClimatico:
    """Construye el contrato completo a partir de los registros de una estación."""

    representatividad, aviso_distancia = clasificar_representatividad(
        estacion.distancia_km,
        estacion.nombre,
        distancia_alta_km,
        distancia_media_km,
        distancia_maxima_km,
    )

    if representatividad == "no_disponible":
        return _historial_no_disponible(
            estacion,
            representatividad,
            aviso_distancia,
        )

    resumen = _resumen_cacheable(datos, umbral_lluvia_mm)

    return _historial_desde_resumen(
        estacion,
        resumen,
        fecha_evento,
        umbral_lluvia_mm,
        ventana_dias,
        distancia_alta_km,
        distancia_media_km,
        distancia_maxima_km,
    )


def _identidad_estacion(estacion: Estacion) -> str:
    """Clave estable para reconocer una estación."""

    return (
        f"{estacion.nombre}|"
        f"{estacion.latitud:.6f}|"
        f"{estacion.longitud:.6f}"
    )


def _clave_resumen(estacion: Estacion, umbral_lluvia_mm: float) -> str:
    """Clave de caché del resumen mensual por estación y umbral."""

    identificador = (
        f"{_identidad_estacion(estacion)}|{umbral_lluvia_mm:.4f}"
    )

    return "historial:resumen:" + hashlib.sha256(
        identificador.encode("utf-8")
    ).hexdigest()


def _resumen_cacheable(
    datos: pd.DataFrame | None,
    umbral_lluvia_mm: float,
) -> dict:
    """Resumen serializable que se guarda en caché."""

    limpios = _limpiar_datos(datos)
    diario = _agregar_diario_limpio(limpios, umbral_lluvia_mm)

    mensual = _resumen_mensual_limpio(
        limpios,
        diario,
    )
    periodo = _periodo_limpio(limpios)

    dias = {
        indice.date().isoformat(): float(valor)
        for indice, valor in diario["pp_total"].items()
    }

    return {
        "mensual": mensual,
        "periodo": periodo,
        "dias": dias,
    }


def _historial_no_disponible(
    estacion: Estacion,
    representatividad: Representatividad,
    aviso_distancia: str,
) -> HistorialClimatico:
    """Contrato mínimo cuando la estación no es representativa.

    No incluye datos climáticos para no gastar tiempo procesando el CSV.
    """

    return HistorialClimatico(
        estacion=HistorialEstacion(
            nombre=estacion.nombre,
            distancia_km=estacion.distancia_km,
            representatividad=representatividad,
            aviso_distancia=aviso_distancia,
        ),
        periodo=HistorialPeriodo(),
        mensual=None,
        meses_mayor_lluvia=None,
        temporada_lluviosa=None,
        probabilidad_lluvia_evento=None,
        aviso=aviso_distancia,
    )


def _historial_desde_resumen(
    estacion: Estacion,
    resumen: dict,
    fecha_evento: date,
    umbral_lluvia_mm: float,
    ventana_dias: int,
    distancia_alta_km: float = 25.0,
    distancia_media_km: float = 50.0,
    distancia_maxima_km: float = 100.0,
) -> HistorialClimatico:
    """Reconstruye el contrato desde un resumen cacheado."""

    representatividad, aviso_distancia = clasificar_representatividad(
        estacion.distancia_km,
        estacion.nombre,
        distancia_alta_km,
        distancia_media_km,
        distancia_maxima_km,
    )

    if representatividad == "no_disponible":
        return _historial_no_disponible(
            estacion,
            representatividad,
            aviso_distancia,
        )

    mensual = [HistorialMes(**fila) for fila in resumen["mensual"]]
    periodo = HistorialPeriodo(**resumen["periodo"])

    dias = resumen.get("dias", {})

    if dias:
        diario = pd.DataFrame(
            {"pp_total": list(dias.values())},
            index=pd.to_datetime(list(dias.keys())),
        )
    else:
        diario = pd.DataFrame(columns=["pp_total"])

    filas_mensuales = [fila.model_dump() for fila in mensual]
    temporada = detectar_temporada(filas_mensuales)

    aviso = AVISO_HISTORICO

    if representatividad == "baja" and aviso_distancia:
        aviso = f"{aviso} {aviso_distancia}"

    porcentajes = [
        fila.dias_con_lluvia_pct
        for fila in mensual
        if fila.dias_con_lluvia_pct is not None
    ]

    if (
        temporada is None
        and porcentajes
        and max(porcentajes) < UMBRAL_SIN_LLUVIAS_PCT
    ):
        aviso = f"{aviso} {AVISO_SIN_LLUVIAS}"

    return HistorialClimatico(
        estacion=HistorialEstacion(
            nombre=estacion.nombre,
            distancia_km=estacion.distancia_km,
            representatividad=representatividad,
            aviso_distancia=aviso_distancia,
        ),
        periodo=periodo,
        mensual=mensual,
        meses_mayor_lluvia=calcular_meses_mayor_lluvia(
            filas_mensuales
        ),
        temporada_lluviosa=temporada,
        probabilidad_lluvia_evento=probabilidad_dia(
            diario,
            fecha_evento,
            ventana_dias,
            umbral_lluvia_mm,
        ),
        aviso=aviso,
    )


async def _cargar_datos() -> pd.DataFrame | None:
    """Reutiliza el CSV del adaptador; solo lo descarga si no está en memoria."""

    datos = senamhi.datos_cargados()

    if datos is None:
        datos, _ = await senamhi.cargar_datos_senamhi()

    return datos


async def calcular_historial_climatico(
    locacion: Locacion,
    fecha_evento: date,
    estacion: Estacion | None = None,
    cargar_datos=None,
    cache=None,
) -> HistorialClimatico | None:
    """Obtiene el historial climático de la estación más cercana.

    El resumen mensual se cachea por estación (TTL configurable). La
    probabilidad del día se calcula al momento con los totales diarios
    cacheados, por lo que no depende de la fecha del evento en la clave.
    """

    configuracion = get_settings()
    umbral = configuracion.umbral_lluvia_mm
    ventana = configuracion.ventana_dias
    distancia_alta = configuracion.distancia_alta_km
    distancia_media = configuracion.distancia_media_km
    distancia_maxima = configuracion.distancia_maxima_km
    cache = cache or get_cache()
    cargar_datos = cargar_datos or _cargar_datos

    clave = None

    if estacion is not None:
        representatividad, aviso_distancia = clasificar_representatividad(
            estacion.distancia_km,
            estacion.nombre,
            distancia_alta,
            distancia_media,
            distancia_maxima,
        )

        if representatividad == "no_disponible":
            return _historial_no_disponible(
                estacion,
                representatividad,
                aviso_distancia,
            )

        clave = _clave_resumen(estacion, umbral)
        guardado = await cache.get(clave)

        if guardado is not None:
            return _historial_desde_resumen(
                estacion,
                guardado,
                fecha_evento,
                umbral,
                ventana,
                distancia_alta,
                distancia_media,
                distancia_maxima,
            )

    datos = await cargar_datos()

    if datos is None or datos.empty:
        return None

    estacion_elegida, registros = senamhi.seleccionar_estacion(
        datos, locacion
    )

    if estacion_elegida is None or registros.empty:
        return None

    if (
        estacion is None
        or _identidad_estacion(estacion_elegida)
        != _identidad_estacion(estacion)
    ):
        estacion = estacion_elegida
        representatividad, aviso_distancia = clasificar_representatividad(
            estacion.distancia_km,
            estacion.nombre,
            distancia_alta,
            distancia_media,
            distancia_maxima,
        )

        if representatividad == "no_disponible":
            return _historial_no_disponible(
                estacion,
                representatividad,
                aviso_distancia,
            )

        clave = _clave_resumen(estacion, umbral)
        guardado = await cache.get(clave)

        if guardado is not None:
            return _historial_desde_resumen(
                estacion,
                guardado,
                fecha_evento,
                umbral,
                ventana,
                distancia_alta,
                distancia_media,
                distancia_maxima,
            )

    resumen = _resumen_cacheable(registros, umbral)

    await cache.set(
        clave,
        resumen,
        ttl=configuracion.historial_cache_ttl_seconds,
    )

    return _historial_desde_resumen(
        estacion,
        resumen,
        fecha_evento,
        umbral,
        ventana,
        distancia_alta,
        distancia_media,
        distancia_maxima,
    )
