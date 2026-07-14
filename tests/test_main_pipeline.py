from datetime import datetime

import pandas as pd
import pytest

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import aplicar_reglas_desagregacion, limpiar_y_convertir_datos


@pytest.fixture
def test_pipeline_df() -> pd.DataFrame:
    """DataFrame para probar el pipeline completo de main.py."""
    data = {
        # DESCRIPCION_CUP mapping to settings.processing.column_descripcion_cups
        "DESCRIPCION_CUP": [
            "CONSULTA MEDICA GENERAL",  # ReglaConsultaCantidadMenor (CANTIDAD <= 6)
            "OTRA COSA",  # No importa, la regla buscará TRASLA en OSI
            "OTRO REMANENTE QUE SE QUEDA (CODIGO OSI)",  # Remanente (OSI 911107)
            "OTRO REMANENTE QUE SE QUEDA (CANTIDAD ALTA)",  # Remanente (CANTIDAD = 25)
            "REMANENTE PARA DESCARTAR",  # Remanente (OSI 111111, cant 5, sin palabras clave)
        ],
        "DESCRIPCION_OSI": [
            "CONSULTA MEDICA GENERAL",
            "TRASLADO RED COMPUTADORES",  # ReglaTrasladosConCantidadMenor21 (CANTIDAD <= 20)
            "OTRO REMANENTE QUE SE QUEDA (CODIGO OSI)",
            "OTRO REMANENTE QUE SE QUEDA (CANTIDAD ALTA)",
            "REMANENTE PARA DESCARTAR",
        ],
        "CANTIDAD_PROCEDIMIENTO": [
            "3",  # En string para probar la conversión
            "5",
            "5",
            "25",
            "5",
        ],
        "VALOR_NETO": [
            "3000.0",
            "5000.0",
            "5000.0",
            "25000.0",
            "5000.0",
        ],
        "VALOR_LIQUIDADO": [
            "3000.0",
            "5000.0",
            "5000.0",
            "25000.0",
            "5000.0",
        ],
        "FECHA_INICIO_TRATAMIENTO": [
            "2025-01-01",
            "2025-01-01",
            "2025-01-01",
            "2025-01-01",
            "2025-01-01",
        ],
        "FECHA_RADICACION": [
            "2025-01-04",
            "2025-01-04",
            "2025-01-04",
            "2025-01-04",
            "2025-01-04",
        ],
        "FECHA_PRESTACION": [
            "2025-01-01",
            "2025-01-01",
            "2025-01-01",
            "2025-01-01",
            "2025-01-01",
        ],
        "CODIGO_OSI": [
            "123456",
            "123456",
            "911107",  # OSI a conservar
            "123456",
            "999999",  # OSI a descartar
        ],
        "ID": ["1", "2", "3", "4", "5"],
    }
    return pd.DataFrame(data)


def test_limpiar_y_convertir_datos(settings_mock, test_pipeline_df):
    """Verifica que la función de ETL convierta tipos de datos correctamente."""
    df_limpio = limpiar_y_convertir_datos(test_pipeline_df)

    # Verificar que las columnas de cantidad y dinero ahora sean numéricas
    assert pd.api.types.is_integer_dtype(df_limpio["CANTIDAD_PROCEDIMIENTO"])
    assert pd.api.types.is_float_dtype(df_limpio["VALOR_NETO"])
    assert pd.api.types.is_float_dtype(df_limpio["VALOR_LIQUIDADO"])

    # Verificar fechas
    assert pd.api.types.is_datetime64_any_dtype(df_limpio["FECHA_INICIO_TRATAMIENTO"])
    assert pd.api.types.is_datetime64_any_dtype(df_limpio["FECHA_RADICACION"])
    assert pd.api.types.is_datetime64_any_dtype(df_limpio["FECHA_PRESTACION"])

    # Comprobar valores específicos convertidos
    assert df_limpio.loc[0, "CANTIDAD_PROCEDIMIENTO"] == 3
    assert df_limpio.loc[0, "VALOR_NETO"] == 3000.0


def test_aplicar_reglas_desagregacion_pipeline(settings_mock, test_pipeline_df):
    """Verifica el flujo secuencial y filtrado final del pipeline de reglas."""
    # Primero limpiamos
    df_limpio = limpiar_y_convertir_datos(test_pipeline_df)

    # Aplicamos reglas
    df_resultado = aplicar_reglas_desagregacion(df_limpio)

    # Analizar qué registros deberían estar en df_resultado:
    # 1. ReglaConsultaCantidadMenor:
    #    - Fila 0 (CONSULTA..., Cantidad 3) -> Coincide. Se repite 3 veces.
    # 2. ReglaTrasladosConCantidadMenor21:
    #    - Fila 1 (TRASLADO..., Cantidad 5, DIAS_DIF = 3) -> Coincide. Divisor = 3. Se repite 3 veces.
    # 3. Remanentes que quedan en df final:
    #    - Fila 2 (CODIGO OSI 911107) -> Queda por filtro OSI. (1 fila)
    #    - Fila 3 (Cantidad 25) -> DESCARTADA (ya no se salva solo por cantidad, no tiene TRASLA).
    #    - Fila 4 (REMANENTE PARA DESCARTAR, OSI 999999, Cantidad 5) -> DESCARTADA.
    # Total esperado de filas en df_resultado = 3 (de Fila 0) + 3 (de Fila 1) + 1 (de Fila 2) = 7 filas.
    assert len(df_resultado) == 7

    # Verificar que los registros descartados (ID "4" e ID "5") ya no existan en el df_resultado
    assert "4" not in df_resultado["ID"].values
    assert "5" not in df_resultado["ID"].values

    # Verificar que el registro a conservar por OSI (ID "3") exista tal cual
    assert "3" in df_resultado["ID"].values

    # Comprobar que Fila 0 (ID "1") se repite 3 veces
    df_id1 = df_resultado[df_resultado["ID"] == "1"]
    assert len(df_id1) == 3
    assert all(df_id1["VALOR_NETO"] == 1000.0)
    assert all(df_id1["CANTIDAD_PROCEDIMIENTO"] == 1)

    # Comprobar que Fila 1 (ID "2") se repite 3 veces (por el divisor de costo)
    df_id2 = df_resultado[df_resultado["ID"] == "2"]
    assert len(df_id2) == 3
    # DIAS_DIF = 3. Cantidad 5 > 3. Divisor = 3.
    # VALOR_NETO = 5000 / 3 = 1666.7
    assert all(df_id2["VALOR_NETO"] == 1666.7)
    assert all(df_id2["CANTIDAD_PROCEDIMIENTO"] == 1)

def test_marca_paquete_desagregacion_split(settings_mock, test_pipeline_df, tmp_path):
    """Verifica que el split de Marca Paquete y Desagregacion funcione correctamente"""
    # Sobreescribimos las rutas de salida para no afectar el repo
    settings_mock.processing.output_marca_paquete = str(tmp_path / "MarcaPaquete.csv")
    settings_mock.processing.output_desagregacion = str(tmp_path / "Desagregacion.csv")

    # Modificamos fechas para simular el caso de Marca Paquete:
    # Fila 0: Fecha Prestacion > Fecha Radicacion (Cae en Marca Paquete)
    test_pipeline_df.loc[0, "FECHA_PRESTACION"] = "2025-01-05" 
    # Fila 1: Fecha Prestacion > 2026-12-31 (Cae en Marca Paquete)
    test_pipeline_df.loc[1, "FECHA_PRESTACION"] = "2027-01-01"
    
    # Añadir identificadores faltantes para la seleccion de columnas
    test_pipeline_df["NUMERO_RADICACION"] = ["RAD1", "RAD2", "RAD3", "RAD4", "RAD5"]
    test_pipeline_df["NUMERO_IDENTIFICACION_USUARIO"] = ["USR1", "USR2", "USR3", "USR4", "USR5"]

    df_limpio = limpiar_y_convertir_datos(test_pipeline_df)
    df_resultado = aplicar_reglas_desagregacion(df_limpio)
    
    # Quitar valores decimales y split (esta lógica está en main, la probaremos recreándola brevemente o probando su efecto)
    # Recreando la mascara para validarla unitariamente:
    fecha_pres_col = "FECHA_PRESTACION"
    rad_col = "FECHA_RADICACION"
    mask_mp = (
        (df_resultado[fecha_pres_col] > df_resultado[rad_col]) | 
        (df_resultado[fecha_pres_col] > pd.to_datetime("2026-12-31"))
    )
    df_mp = df_resultado[mask_mp].copy()
    
    cols_mp = ["NUMERO_RADICACION", "CODIGO_OSI", "NUMERO_IDENTIFICACION_USUARIO"]
    df_mp = df_mp[cols_mp].drop_duplicates()
    
    df_desag = df_resultado[~mask_mp].copy()

    # Validaciones
    # Fila 0 se repite 3 veces pero se desduplica en Marca Paquete, queda 1
    assert "RAD1" in df_mp["NUMERO_RADICACION"].values
    assert len(df_mp[df_mp["NUMERO_RADICACION"] == "RAD1"]) == 1
    
    # Fila 1 se repite 5 veces, desduplicada queda 1
    assert "RAD2" in df_mp["NUMERO_RADICACION"].values
    
    # Fila 2 y 3 (RAD3, RAD4) no cumplen la mascara
    assert "RAD3" not in df_mp["NUMERO_RADICACION"].values
    assert "RAD3" in df_desag["NUMERO_RADICACION"].values
