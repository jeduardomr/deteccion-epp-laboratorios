# Componentes de terceros

El código de este repositorio se distribuye bajo **AGPL-3.0** (ver `LICENSE`).
Los principales componentes conservan sus propias licencias.

| Componente | Uso | Licencia |
|------------|-----|----------|
| [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) | Inferencia y entrenamiento | AGPL-3.0 |
| [Flask](https://flask.palletsprojects.com/) | API y panel web | BSD-3-Clause |
| [WeasyPrint](https://weasyprint.org/) | Generación de PDF | BSD-3-Clause |
| [MariaDB](https://mariadb.org/) | Base de datos | GPL-2.0 |
| [OpenCV](https://opencv.org/) | Procesamiento de video | Apache-2.0 |
| [Streamlit](https://streamlit.io/) | Herramienta de captura | Apache-2.0 |
| [Chart.js](https://www.chartjs.org/) | Gráficas del panel | MIT |
| [Bootstrap Icons](https://icons.getbootstrap.com/) | Iconografía | MIT |
| [Google Fonts](https://fonts.google.com/) (Syne, DM Sans, JetBrains Mono, Space Mono) | Tipografía | OFL-1.1 |

## Pesos entrenados

Los pesos `yolo26m.pt` y `modeloepp_v1.pt` **no se incluyen** en el repositorio.
`yolo26m.pt` es un modelo de Ultralytics (AGPL-3.0); `modeloepp_v1.pt` es un
entrenamiento propio y no se distribuye. El resto de los datasets y resultados
de entrenamiento tampoco se versionan.
