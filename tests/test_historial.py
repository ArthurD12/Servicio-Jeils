"""Pruebas del historial climático. Spec 06; sin llamadas reales a la red."""

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from jeils import historial
from jeils.adapters.senamhi import procesar_csv_senamhi
from jeils.contracts import (
    Estacion,
    EvaluacionRequest,
    EvaluacionResponse,
    Locacion,
    ResultadoSenace,
    ResultadoSenamhi,
)
from jeils.historial import (
    agregar_diario,
    calcular_historial_climatico,
    calcular_meses_mayor_lluvia,
    calcular_periodo,
    clasificar_representatividad,
    construir_historial,
    detectar_temporada,
    probabilidad_dia,
    resumen_mensual,
)
from jeils.normalizer import normalizar
from jeils.orchestrator import evaluar_locacion

FIXTURE = Path(__file__).parent / "fixtures" / "historial_senamhi.csv"
ESTACION = Estacion(
    nombre="Estacion Prueba",
    latitud=-12.05,
    longitud=-77.04,
    altitud=100,
    distancia_km=0.5,
)
LOCACION = Locacion(latitud=-12.05, longitud=-77.04)


def _config_historial(**cambios):
    valores = {
        "umbral_lluvia_mm": 0.1,
        "ventana_dias": 3,
        "historial_cache_ttl_seconds": 86400,
        "distancia_alta_km": 25.0,
        "distancia_media_km": 50.0,
        "distancia_maxima_km": 100.0,
    }
    valores.update(cambios)
    return SimpleNamespace(**valores)


@pytest.fixture
def datos_historial():
    """CSV pequeño de SENAMHI con dos años y los 12 meses."""

    return procesar_csv_senamhi(FIXTURE.read_bytes())


def test_resumen_mensual_agrega_los_12_meses(datos_historial):  # RF-9
    mensual = resumen_mensual(datos_historial)

    assert len(mensual) == 12
    assert [fila["mes"] for fila in mensual] == list(range(1, 13))
    assert mensual[0]["nombre"] == "Enero"

    enero = mensual[0]
    assert enero["temp_media_c"] == 25.0
    assert enero["humedad_media_pct"] == 65.0
    assert enero["precipitacion_total_media_mm"] == 3.0
    assert enero["dias_con_lluvia_pct"] == 75.0

    diciembre = mensual[11]
    assert diciembre["precipitacion_total_media_mm"] == 4.0
    assert diciembre["dias_con_lluvia_pct"] == 100.0


def test_dia_lluvioso_respeta_el_umbral():  # RF-10
    datos = pd.DataFrame(
        {
            "FECHA": pd.to_datetime(["2020-01-01", "2020-01-02"]),
            "TEMP": [20, 20],
            "HR": [60, 60],
            "PP": [0.09, 0.1],
        }
    )

    diario = agregar_diario(datos, umbral_lluvia_mm=0.1)

    assert bool(diario.loc["2020-01-01", "lluvioso"]) is False
    assert bool(diario.loc["2020-01-02", "lluvioso"]) is True


def test_temporada_cruza_diciembre_enero(datos_historial):  # RF-11, RF-12
    mensual = resumen_mensual(datos_historial)
    temporada = detectar_temporada(mensual)

    assert calcular_meses_mayor_lluvia(mensual) == [12, 1, 2]
    assert temporada is not None
    assert temporada.meses == [12, 1, 2]
    assert temporada.etiqueta == "Diciembre – Febrero"


def test_zona_sin_lluvias_no_inventa_temporada(datos_historial):  # RF-13
    seco = datos_historial.copy()
    seco["PP"] = 0

    resultado = construir_historial(
        ESTACION, seco, date(2026, 6, 15)
    )

    assert resultado.temporada_lluviosa is None
    assert "lluvias significativas" in resultado.aviso.lower()


def test_probabilidad_evento_muestra_pequena(datos_historial):  # RF-14, RF-16
    diario = agregar_diario(datos_historial)

    probabilidad = probabilidad_dia(
        diario,
        date(2026, 1, 20),
        ventana_dias=3,
    )

    assert probabilidad.dias_muestra < 10
    assert probabilidad.bajo_muestra is True


def test_probabilidad_evento_con_muestra_suficiente():  # RF-14, RF-16
    anios = range(2015, 2025)
    datos = pd.DataFrame(
        {
            "FECHA": [date(anio, 1, 15) for anio in anios],
            "TEMP": [20] * 10,
            "HR": [60] * 10,
            "PP": [1 if anio % 2 == 0 else 0 for anio in anios],
        }
    )

    probabilidad = probabilidad_dia(
        agregar_diario(datos),
        date(2026, 1, 15),
        ventana_dias=0,
    )

    assert probabilidad.dias_muestra == 10
    assert probabilidad.porcentaje == 50.0
    assert probabilidad.bajo_muestra is False


def test_probabilidad_maneja_29_de_febrero():  # RF-14
    datos = pd.DataFrame(
        {
            "FECHA": pd.to_datetime(
                [
                    "2020-02-29",
                    "2021-02-28",
                    "2022-02-28",
                    "2023-02-28",
                    "2024-02-29",
                ]
            ),
            "TEMP": [20] * 5,
            "HR": [60] * 5,
            "PP": [5, 0, 5, 0, 5],
        }
    )

    probabilidad = probabilidad_dia(
        agregar_diario(datos),
        date(2028, 2, 29),
        ventana_dias=0,
    )

    # En años no bisiestos el 29 de febrero se compara con el 28.
    assert probabilidad.dias_muestra == 5
    assert probabilidad.porcentaje == 60.0


def test_valores_nulos_se_ignoran(datos_historial):  # RF-15
    mensual = resumen_mensual(datos_historial)
    abril = mensual[3]

    # El día sin PP no cuenta; la temperatura y humedad nulas no ensucian
    # el promedio mensual.
    assert abril["temp_media_c"] == 20.0
    assert abril["humedad_media_pct"] == 60.0
    assert abril["dias_con_lluvia_pct"] == 0.0

    datos = pd.DataFrame(
        {
            "FECHA": pd.to_datetime(["2020-01-01", "2020-01-02"]),
            "TEMP": [10, None],
            "HR": [50, None],
            "PP": [None, 0],
        }
    )

    diario = agregar_diario(datos)

    assert len(diario) == 1
    assert diario.index[0] == pd.Timestamp("2020-01-02")


def test_meses_sin_datos_van_en_null():  # RF-21
    datos = pd.DataFrame(
        {
            "FECHA": pd.to_datetime(["2020-01-10"]),
            "TEMP": [20],
            "HR": [60],
            "PP": [1],
        }
    )

    mensual = resumen_mensual(datos)

    assert len(mensual) == 12
    assert mensual[0]["temp_media_c"] == 20.0
    assert mensual[1]["temp_media_c"] is None
    assert mensual[1]["precipitacion_total_media_mm"] is None
    assert mensual[1]["dias_con_lluvia_pct"] is None


def test_periodo_refleja_los_anios_reales(datos_historial):  # RF-17
    assert calcular_periodo(datos_historial) == {
        "anio_inicio": 2019,
        "anio_fin": 2020,
        "anios_con_datos": 2,
    }


def test_representatividad_bordes_exactos():  # RF-23
    casos = [
        (0.0, "alta"),
        (25.0, "alta"),
        (25.01, "media"),
        (50.0, "media"),
        (50.01, "baja"),
        (100.0, "baja"),
        (100.01, "no_disponible"),
    ]

    for distancia, esperado in casos:
        nivel, aviso = clasificar_representatividad(
            distancia, "MATUCANA"
        )
        assert nivel == esperado, distancia
        if esperado == "alta":
            assert aviso is None
        else:
            assert aviso


def test_aviso_media_incluye_estacion_y_distancia():  # RF-24
    nivel, aviso = clasificar_representatividad(35.0, "MATUCANA")

    assert nivel == "media"
    assert aviso is not None
    assert "MATUCANA" in aviso
    assert "35.00 km" in aviso
    assert "referencial" in aviso


def test_aviso_baja_advierte_clima_distinto():  # RF-24
    nivel, aviso = clasificar_representatividad(75.91, "MATUCANA")

    assert nivel == "baja"
    assert aviso is not None
    assert "MATUCANA" in aviso
    assert "75.91 km" in aviso
    assert "clima distinto" in aviso
    assert "referencia" in aviso


def test_aviso_no_disponible_indica_distancia():  # RF-24
    nivel, aviso = clasificar_representatividad(273.68, "IMATA")

    assert nivel == "no_disponible"
    assert aviso is not None
    assert "No hay una estación meteorológica representativa" in aviso
    assert "273.68 km" in aviso


def test_sin_distancia_es_no_disponible():  # RF-23
    nivel, aviso = clasificar_representatividad(None, "MATUCANA")

    assert nivel == "no_disponible"
    assert aviso is not None
    assert "no se pudo calcular la distancia" in aviso.lower()


def test_contrato_incluye_representatividad_y_aviso(datos_historial):  # RF-25
    resultado = construir_historial(
        ESTACION,
        datos_historial,
        date(2026, 10, 5),
    )

    assert resultado.estacion.representatividad == "alta"
    assert resultado.estacion.aviso_distancia is None


def test_no_disponible_devuelve_campos_null(datos_historial):  # RF-26
    estacion = Estacion(
        nombre="IMATA",
        latitud=-15.8427,
        longitud=-71.0906,
        altitud=4475,
        distancia_km=273.68,
    )

    resultado = construir_historial(
        estacion,
        datos_historial,
        date(2026, 10, 5),
    )

    assert resultado.estacion is not None
    assert resultado.estacion.representatividad == "no_disponible"
    assert resultado.estacion.aviso_distancia
    assert resultado.periodo.anio_inicio is None
    assert resultado.periodo.anios_con_datos == 0
    assert resultado.mensual is None
    assert resultado.meses_mayor_lluvia is None
    assert resultado.temporada_lluviosa is None
    assert resultado.probabilidad_lluvia_evento is None
    assert resultado.aviso == resultado.estacion.aviso_distancia


def test_baja_mantiene_datos_y_aviso_general(datos_historial):  # RF-27
    estacion = Estacion(
        nombre="MATUCANA",
        latitud=-11.8391,
        longitud=-76.378,
        altitud=2421,
        distancia_km=75.91,
    )

    resultado = construir_historial(
        estacion,
        datos_historial,
        date(2026, 10, 5),
    )

    assert resultado.estacion.representatividad == "baja"
    assert resultado.mensual is not None
    assert len(resultado.mensual) == 12
    assert resultado.meses_mayor_lluvia is not None
    assert resultado.estacion.aviso_distancia in resultado.aviso
    assert "clima distinto" in resultado.aviso


def test_contrato_mantiene_12_meses_si_hay_datos(datos_historial):  # RF-28
    for distancia in (0.0, 35.0, 75.0):
        estacion = Estacion(
            nombre="MATUCANA",
            latitud=-11.8391,
            longitud=-76.378,
            distancia_km=distancia,
        )
        resultado = construir_historial(
            estacion,
            datos_historial,
            date(2026, 10, 5),
        )

        assert resultado.mensual is not None
        assert len(resultado.mensual) == 12


class CacheFalsa:
    def __init__(self):
        self.datos = {}
        self.ttl = None

    async def get(self, clave):
        return self.datos.get(clave)

    async def set(self, clave, valor, ttl=None):
        self.datos[clave] = valor
        self.ttl = ttl


async def test_resumen_se_cachea_por_estacion(
    datos_historial, monkeypatch
):  # RF-18
    monkeypatch.setattr(
        historial,
        "get_settings",
        lambda: _config_historial(),
    )

    cache = CacheFalsa()
    llamadas = {"cargar": 0}

    async def cargar_datos():
        llamadas["cargar"] += 1
        return datos_historial

    primero = await calcular_historial_climatico(
        LOCACION,
        date(2026, 1, 20),
        ESTACION,
        cargar_datos=cargar_datos,
        cache=cache,
    )

    assert primero is not None
    assert primero.estacion.nombre == "Estacion Prueba"
    assert cache.ttl == 86400
    assert llamadas["cargar"] == 1

    async def carga_prohibida():
        raise AssertionError("El resumen debía venir de la caché")

    segundo = await calcular_historial_climatico(
        LOCACION,
        date(2026, 2, 20),
        ESTACION,
        cargar_datos=carga_prohibida,
        cache=cache,
    )

    assert segundo is not None
    assert segundo.probabilidad_lluvia_evento.fecha == date(2026, 2, 20)
    assert llamadas["cargar"] == 1


async def test_historial_reutiliza_el_csv_del_adaptador(
    datos_historial, monkeypatch
):  # RF-18
    monkeypatch.setattr(
        historial,
        "get_settings",
        lambda: _config_historial(),
    )
    monkeypatch.setattr(
        historial.senamhi,
        "datos_cargados",
        lambda: datos_historial,
    )

    async def descarga_prohibida():
        raise AssertionError("No debía descargar el CSV otra vez")

    monkeypatch.setattr(
        historial.senamhi,
        "cargar_datos_senamhi",
        descarga_prohibida,
    )

    resultado = await calcular_historial_climatico(
        LOCACION,
        date(2026, 1, 20),
        ESTACION,
        cache=CacheFalsa(),
    )

    assert resultado is not None
    assert resultado.periodo.anio_inicio == 2019


async def test_no_disponible_no_carga_el_csv(monkeypatch):  # RF-26
    monkeypatch.setattr(
        historial,
        "get_settings",
        lambda: _config_historial(),
    )

    async def carga_prohibida():
        raise AssertionError("No debía cargar el CSV para no_disponible")

    estacion = Estacion(
        nombre="IMATA",
        latitud=-15.8427,
        longitud=-71.0906,
        altitud=4475,
        distancia_km=273.68,
    )

    resultado = await calcular_historial_climatico(
        LOCACION,
        date(2026, 10, 5),
        estacion,
        cargar_datos=carga_prohibida,
        cache=CacheFalsa(),
    )

    assert resultado is not None
    assert resultado.estacion.representatividad == "no_disponible"
    assert resultado.mensual is None


async def test_umbrales_de_distancia_se_leen_de_config(
    datos_historial, monkeypatch
):  # RF-23, RF-28
    monkeypatch.setattr(
        historial,
        "get_settings",
        lambda: _config_historial(
            distancia_alta_km=1.0,
            distancia_media_km=2.0,
            distancia_maxima_km=3.0,
        ),
    )

    estacion = Estacion(
        nombre="Estacion Prueba",
        latitud=-12.05,
        longitud=-77.04,
        altitud=100,
        distancia_km=1.5,
    )

    resultado = await calcular_historial_climatico(
        LOCACION,
        date(2026, 1, 20),
        estacion,
        cargar_datos=lambda: _datos_async(datos_historial),
        cache=CacheFalsa(),
    )

    assert resultado is not None
    assert resultado.estacion.representatividad == "media"


async def _datos_async(datos):
    return datos


async def test_evaluacion_no_disponible_sigue_respondiendo():  # RF-26
    request = EvaluacionRequest(
        locacion=LOCACION,
        fecha_evento=date(2026, 10, 5),
    )
    estacion = Estacion(
        nombre="IMATA",
        latitud=-15.8427,
        longitud=-71.0906,
        altitud=4475,
        distancia_km=273.68,
    )

    async def senamhi_ok(locacion, fecha_evento):
        return ResultadoSenamhi(estacion=estacion)

    async def senace_ok(locacion):
        return ResultadoSenace()

    respuesta = await evaluar_locacion(
        request,
        senamhi_ok,
        senace_ok,
        calcular_historial=historial.calcular_historial_climatico,
    )

    assert respuesta.senamhi is not None
    assert respuesta.senace is not None
    assert respuesta.historial_climatico is not None
    assert respuesta.historial_climatico.estacion.representatividad == (
        "no_disponible"
    )
    assert respuesta.historial_climatico.mensual is None
    assert respuesta.historial_climatico.meses_mayor_lluvia is None
    assert respuesta.historial_climatico.temporada_lluviosa is None
    assert respuesta.historial_climatico.probabilidad_lluvia_evento is None
    assert respuesta.advertencias == []


async def test_orquestador_incluye_historial(datos_historial):  # RF-19
    request = EvaluacionRequest(
        locacion=LOCACION,
        fecha_evento=date(2026, 1, 20),
    )

    async def senamhi_ok(locacion, fecha_evento):
        return ResultadoSenamhi(estacion=ESTACION)

    async def senace_ok(locacion):
        return ResultadoSenace()

    async def historial_ok(locacion, fecha_evento, estacion):
        return construir_historial(estacion, datos_historial, fecha_evento)

    respuesta = await evaluar_locacion(
        request,
        senamhi_ok,
        senace_ok,
        calcular_historial=historial_ok,
    )

    assert respuesta.historial_climatico is not None
    assert respuesta.historial_climatico.periodo.anio_inicio == 2019
    assert respuesta.es_pronostico is False


async def test_evaluacion_sigue_si_falla_el_historial():  # RF-20
    request = EvaluacionRequest(
        locacion=LOCACION,
        fecha_evento=date(2026, 1, 20),
    )

    async def senamhi_ok(locacion, fecha_evento):
        return ResultadoSenamhi(estacion=ESTACION)

    async def senace_ok(locacion):
        return ResultadoSenace()

    async def historial_con_error(locacion, fecha_evento, estacion):
        raise RuntimeError("fallo simulado")

    respuesta = await evaluar_locacion(
        request,
        senamhi_ok,
        senace_ok,
        calcular_historial=historial_con_error,
    )

    assert respuesta.senamhi is not None
    assert respuesta.senace is not None
    assert respuesta.historial_climatico is None
    assert any(
        "historial climático" in aviso.lower()
        for aviso in respuesta.advertencias
    )


def test_normalizador_incluye_historial(datos_historial):  # RF-19
    resultado = construir_historial(
        ESTACION,
        datos_historial,
        date(2026, 1, 20),
    )

    respuesta = normalizar(
        ResultadoSenamhi(),
        ResultadoSenace(),
        historial_climatico=resultado,
    )

    assert respuesta.historial_climatico is resultado


def test_contrato_sigue_siendo_opcional():  # RF-22
    assert EvaluacionResponse().historial_climatico is None
