# 0002 — Licencia AGPL-3.0

- Fecha: 2026-12-07
- Estado: aceptada

## Contexto

El sistema usa Ultralytics YOLO para la inferencia. Ultralytics distribuye su
código bajo AGPL-3.0. El repositorio se publica como estudio congelado, sin
mantenimiento y sin los pesos entrenados.

## Decisión

El código propio se distribuye bajo **AGPL-3.0** (`LICENSE`), en lugar de una
licencia no comercial o de una licencia permisiva.

## Motivos

- Coherencia con la licencia de Ultralytics, de la que depende el runtime.
- AGPL permite usar, estudiar, modificar y redistribuir el código, incluido el
  uso como servicio en red, con la obligación de compartir las modificaciones.
- Evita mezclar licencias que compliquen la reutilización del proyecto.

## Consecuencias

- Quien despliegue una versión modificada como servicio debe publicar su código.
- Los pesos entrenados no se distribuyen; quien quiera usarlos debe entrenar los
  suyos.
- El documento de investigación (`docs/investigacion/`) sí se publica en este
  repositorio, pero bajo su propia licencia CC BY-NC-ND 4.0, no la AGPL del código.
