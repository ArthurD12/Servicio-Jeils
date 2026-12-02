# Registro de prompts (evidencia de trabajo con IA)

Cada integrante anota aquí los prompts clave que usó, qué herramienta usó y qué corrigió a mano.

| Fecha | Integrante | Herramienta | Módulo | Prompt resumido | Qué se corrigió/revisó |
|---|---|---|---|---|---|
| 12/11/2026 | Menéndez Reinoso Oscar Sebastian | Claude | Adaptador SENACE | Pedí que implementara el adaptador SENACE según la spec 02 | Revisé que las 15 pruebas pasaran en mi computadora |
| 02/12/2026 | Equipo (backend) | OpenCode | Historial climático (spec 06) | Implementar la PARTE A del historial climático por locación: spec 06, módulo `jeils/historial.py` con funciones puras, contrato opcional, integración en normalizador/orquestador, caché del resumen por estación, degradación grácil, tests con CSV fixture y documentación; sin tocar `frontend/`. | Revisé los cálculos (umbral, temporada dic–ene, 29 de febrero), que el CSV se reutilice sin segunda descarga y que la suite pase sin red. |
| 02/12/2026 | Equipo (backend) | OpenCode | Historial climático — representatividad | Clasificar la estación por distancia (`alta`, `media`, `baja`, `no_disponible`), avisos en español, umbrales configurables, contrato sin romper compatibilidad, tests de bordes y caso `no_disponible`, documentación y ejemplos JSON. | Revisé que Lima quede en `baja`, que `no_disponible` no procese el CSV y que la evaluación siga respondiendo 200. |