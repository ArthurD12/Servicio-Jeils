from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    senace_api_key: str = ""
    senace_url: str = "https://datosabiertos.senace.gob.pe/Api/datastreams/CarteraProyectos"
    senamhi_package_url: str = (
        "https://www.datosabiertos.gob.pe/api/3/action/package_show"
        "?id=b884a001-f444-4c87-91b2-bee1891e6eb7"
    )
    redis_url: str = ""
    http_timeout_seconds: float = 3.5
    http_max_retries: int = 2
    cache_ttl_seconds: int = 3600
    max_station_distance_km: float = 100.0
    cors_origins: list[str] = ["*"]  # TODO(equipo): restringir en producción

    # Historial climático
    umbral_lluvia_mm: float = 0.1
    ventana_dias: int = 3
    historial_cache_ttl_seconds: int = 86400  # 24 h para el resumen por estación
    distancia_alta_km: float = 25.0
    distancia_media_km: float = 50.0
    distancia_maxima_km: float = 100.0

    # Configuración del Gateway
    rate_limit_requests: int = 30
    rate_limit_window_seconds: int = 60

    # JWT opcional durante el desarrollo
    jwt_required: bool = False
    jwt_secret: str = ""



@lru_cache
def get_settings() -> Settings:
    return Settings()
