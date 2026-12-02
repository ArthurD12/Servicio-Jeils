# Registro de prompts (evidencia de trabajo con IA)

Cada integrante anota aquí los prompts clave que usó, qué herramienta usó y qué corrigió a mano.

| Fecha | Integrante | Herramienta | Módulo | Prompt resumido | Qué se corrigió/revisó |
|---|---|---|---|---|---|
| 12/11/2026 | Menéndez Reinoso Oscar Sebastian | Claude | Adaptador SENACE | Pedí que implementara el adaptador SENACE según la spec 02 | Revisé que las 15 pruebas pasaran en mi computadora |
| 02/12/2026 | Brañez Reynoso Delvis Damian | OpenCode | Frontend / Historial climático | Implementar la spec 07: apartado opcional de historial climático con tablas mensuales, gráfico Chart.js, etiquetas de lluvia, probabilidad, modo `?mock=1` y fallback si Chart.js no carga | Revisé el contrato opcional, los estados sin datos/error, el renderizado con `textContent`, la accesibilidad y que la evaluación y SENACE existentes sigan funcionando |
| 02/12/2026 | Brañez Reynoso Delvis Damian | OpenCode | Frontend / Historial climático | Actualizar el contrato del historial para usar `representatividad` y `aviso_distancia`: escenarios alta/media/baja/no_disponible, mock con `?representatividad=`, robustez ante `mensual`/`probabilidad_lluvia_evento` en null y eliminación del umbral de 50 km | Revisé los cuatro escenarios mock, la limpieza de resultados anteriores, el renderizado con `textContent` y la ausencia de regresiones en pytest |