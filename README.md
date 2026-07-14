# Desagregación DSG UPC

Este proyecto es una refactorización y automatización en Python del flujo original de Alteryx para el proceso de **Desagregación DSG UPC** (Keralty). El objetivo es tomar los registros agrupados desde la base de datos (Oracle) y expandirlos (desagregarlos) en múltiples filas basándose en reglas de negocio médicas (Consultas, Psicología, Terapias, Domicilios, Traslados, etc.).

Este pipeline logra una **equivalencia matemática del 100%** con el flujo original, garantizando la misma cantidad de filas y los mismos cálculos de costos, pero con un rendimiento superior y mantenibilidad robusta.

## 🛠️ Stack Tecnológico
- **Lenguaje:** Python 3.10+
- **Gestión de dependencias y entornos:** `uv`
- **Manipulación de Datos:** `pandas`
- **Configuraciones:** `pydantic-settings`, `PyYAML`
- **Base de Datos:** `SQLAlchemy`, `oracledb`
- **Logging:** `loguru`
- **Testing:** `pytest`
- **Calidad de código:** `ruff`, `pyright`

## 📂 Estructura del Proyecto

```text
.
├── config/             # Configuración Pydantic (settings.py)
├── config.yaml         # Mapeo de columnas y configuraciones constantes
├── config.yaml.example # Plantilla de configuración base
├── .env                # Credenciales (no versionado)
├── .env.example        # Plantilla de credenciales base
├── src/
│   └── desagregacion_dsg_upc/
│       ├── rules/      # Módulos con cada una de las reglas de desagregación
│       ├── config/     # Settings
│       ├── exceptions.py
│       ├── utils.py    # Funciones de soporte (ej. logging)
│       └── utils_db.py # Conexión a la base de datos y fetch por chunks
├── tests/              # Suite de pruebas automatizadas (pytest)
└── main.py             # Punto de entrada principal
```

## 🚀 Instalación y Configuración

1. **Instalar dependencias y crear entorno virtual** usando `uv`:
   ```bash
   uv sync
   ```

2. **Instalar el proyecto en modo editable** (obligatorio para la estructura `src`):
   ```bash
   uv pip install -e .
   ```

3. **Configurar las variables de entorno:**
   - Copia `.env.example` a `.env` y llena tus credenciales de Oracle.
   - Copia `config.yaml.example` a `config.yaml` (este archivo ya está preconfigurado por defecto, no necesitas tocarlo a menos que cambien las columnas).

## 🏃 Ejecución

Para correr el pipeline de desagregación completo (que conecta a BD, aplica las reglas y genera los archivos de salida):

```bash
uv run python main.py
```

Al finalizar, se generarán dos archivos en la carpeta `outputs/`:
- `MarcaPaquete.csv`
- `Desagregacion.csv`

## 🧪 Pruebas Unitarias

El proyecto cuenta con una cobertura robusta de pruebas que verifican tanto las reglas individuales como el flujo principal. Para ejecutarlas:

```bash
uv run pytest
```
