from datetime import datetime

import pandas as pd
import pytest

from desagregacion_dsg_upc.rules.traslados_cantidad_menor_21 import (
    ReglaTrasladosConCantidadMenor21,
)


@pytest.fixture
def sample_df() -> pd.DataFrame:
    """DataFrame de ejemplo para probar la regla de traslados."""
    data = {
        "DESCRIPCION_CUP": [
            "TRASLADO RED COMPUTADORES",  # Cumple: TRASLA + <= 20
            "TRASLADO KILOMETRO ADICIONAL",  # No Cumple: contiene KILOME
            "TRASLADO HORA COMPLETA",  # No Cumple: contiene HORA
            "TRASLADO 20 KMS",  # No Cumple: contiene KMS
            "OTRO SERVICIO TRASLADO MASIVO",  # No Cumple: cantidad > 20
            "CONSULTA GENERAL",  # No Cumple: no contiene TRASLA
            "TRASLADO PACIENTES AMBULANCIA",  # Cumple: TRASLA + <= 20
        ],
        "DESCRIPCION_OSI": [
            "TRASLADO RED COMPUTADORES",  # Cumple: TRASLA + <= 20
            "TRASLADO KILOMETRO ADICIONAL",  # No Cumple: contiene KILOME
            "TRASLADO HORA COMPLETA",  # No Cumple: contiene HORA
            "TRASLADO 20 KMS",  # No Cumple: contiene KMS
            "OTRO SERVICIO TRASLADO MASIVO",  # No Cumple: cantidad > 20
            "CONSULTA GENERAL",  # No Cumple: no contiene TRASLA
            "TRASLADO PACIENTES AMBULANCIA",  # Cumple: TRASLA + <= 20
        ],

        "CANTIDAD_PROCEDIMIENTO": [
            5,
            3,
            2,
            4,
            25,
            1,
            3,
        ],
        "VALOR_NETO": [
            5000.0,
            3000.0,
            2000.0,
            4000.0,
            25000.0,
            1000.0,
            3000.0,
        ],
        "VALOR_LIQUIDADO": [
            5000.0,
            3000.0,
            2000.0,
            4000.0,
            25000.0,
            1000.0,
            3000.0,
        ],
        "FECHA_RADICACION": [
            datetime(2025, 1, 4),  # DIAS_DIF = 3 (4 - 1). Cantidad 5 > 3. Divisor = 3
            datetime(2025, 2, 5),
            datetime(2025, 3, 5),
            datetime(2025, 4, 5),
            datetime(2025, 5, 5),
            datetime(2025, 6, 5),
            datetime(2025, 7, 10),  # DIAS_DIF = 9 (10 - 1). Cantidad 3 <= 9. Divisor = 3
        ],
        "FECHA_PRESTACION": [
            datetime(2025, 1, 1),
            datetime(2025, 2, 1),
            datetime(2025, 3, 1),
            datetime(2025, 4, 1),
            datetime(2025, 5, 1),
            datetime(2025, 6, 1),
            datetime(2025, 7, 1),
        ],
        "OTRA_COLUMNA": ["A", "B", "C", "D", "E", "F", "G"],
    }
    return pd.DataFrame(data)


def test_identificar_registros_traslados(settings_mock, sample_df):
    """Verifica que identifique solo los traslados correctos con cantidad <= 20."""
    rule = ReglaTrasladosConCantidadMenor21()
    mask = rule.identificar(sample_df)

    # Solo el registro 0 (A) y 6 (G) cumplen todos los criterios.
    expected_mask = pd.Series(
        [True, False, False, False, False, False, True],
        name=settings_mock.processing.column_desagregacion,
    )

    pd.testing.assert_series_equal(mask, expected_mask, check_names=False)
    assert mask.sum() == 2


def test_calcular_parametros_dias_dif(settings_mock, sample_df):
    """Prueba que el cálculo de DIAS_DIF y divisor de costos sea el correcto."""
    rule = ReglaTrasladosConCantidadMenor21()
    
    # Tomamos solo la fila 0 (Cantidad 5, DIAS_DIF = 3) y la fila 6 (Cantidad 3, DIAS_DIF = 9)
    df_a_probar = sample_df.iloc[[0, 6]].copy()
    df_params = rule._calcular_parametros(df_a_probar)
    
    # Fila 0: 2025-01-04 - 2025-01-01 = 3 días. Cantidad 5 > DIAS_DIF 3 -> divisor = 3
    assert df_params.iloc[0]["DIAS_DIF"] == 3
    assert df_params.iloc[0]["divisor_costo"] == 3
    
    # Fila 6: 2025-07-10 - 2025-07-01 = 9 días. Cantidad 3 <= DIAS_DIF 9 -> divisor = 3
    assert df_params.iloc[1]["DIAS_DIF"] == 9
    assert df_params.iloc[1]["divisor_costo"] == 3


def test_calcular_parametros_dias_dif_negativo(settings_mock):
    """Prueba que DIAS_DIF <= 0 se asigne como 1."""
    rule = ReglaTrasladosConCantidadMenor21()
    df = pd.DataFrame(
        {
            "DESCRIPCION_CUP": ["TRASLADO PACIENTES AMBULANCIA"],
        "DESCRIPCION_OSI": ["TRASLADO PACIENTES AMBULANCIA"],

            "CANTIDAD_PROCEDIMIENTO": [3],
            "VALOR_NETO": [3000.0],
            "VALOR_LIQUIDADO": [3000.0],
            "FECHA_RADICACION": [datetime(2025, 1, 1)],  # Fecha Radicación igual a Prestación (0 días)
            "FECHA_PRESTACION": [datetime(2025, 1, 1)],
            "OTRA_COLUMNA": ["A"],
        }
    )
    df_params = rule._calcular_parametros(df)
    assert df_params.iloc[0]["DIAS_DIF"] == 1
    # Cantidad 3 > DIAS_DIF 1 -> divisor_costo = 1
    assert df_params.iloc[0]["divisor_costo"] == 1


def test_desagregacion_completa_traslados(settings_mock, sample_df):
    """Test de punta a punta que ejecuta la desagregación y valida los resultados finales."""
    rule = ReglaTrasladosConCantidadMenor21()

    mask_a_procesar = rule.identificar(sample_df)
    df_a_procesar = sample_df[mask_a_procesar].copy()
    df_resto = sample_df[~mask_a_procesar].copy()

    df_procesado = rule.ejecutar_desagregacion(df_a_procesar)

    df_final = pd.concat([df_resto, df_procesado]).sort_index()

    # Fila A (Cantidad 5, DIAS_DIF 3) -> divisor_costo 3 -> se repite 3 veces.
    # Fila G (Cantidad 3, DIAS_DIF 9) -> divisor_costo 3 -> se repite 3 veces.
    # Resto -> 5 filas.
    # Total = 3 + 3 + 5 = 11
    assert len(df_final) == 11

    # Analizar Fila A desagregada:
    # Cantidad = 5, DIAS_DIF = 3 -> divisor = 3
    # VALOR_NETO = 5000 / 3 = 1666.7
    # VALOR_LIQUIDADO = 5000 / 3 = 1666.7
    df_desagregado_a = df_procesado[df_procesado["OTRA_COLUMNA"] == "A"]
    assert len(df_desagregado_a) == 3
    assert all(df_desagregado_a["VALOR_NETO"] == 1666.7)
    assert all(df_desagregado_a["VALOR_LIQUIDADO"] == 1666.7)
    assert all(df_desagregado_a["CANTIDAD_PROCEDIMIENTO"] == 1)

    # Las fechas incrementan día a día para FECHA_PRESTACION
    expected_dates_a = [
        pd.Timestamp("2025-01-01") + pd.Timedelta(days=i) for i in range(3)
    ]
    assert df_desagregado_a["FECHA_PRESTACION"].tolist() == expected_dates_a

    # Analizar Fila G desagregada:
    # Cantidad = 3, DIAS_DIF = 9 -> divisor = 3
    # VALOR_NETO = 3000 / 3 = 1000.0
    # VALOR_LIQUIDADO = 3000 / 3 = 1000.0
    df_desagregado_g = df_procesado[df_procesado["OTRA_COLUMNA"] == "G"]
    assert len(df_desagregado_g) == 3
    assert all(df_desagregado_g["VALOR_NETO"] == 1000.0)
    assert all(df_desagregado_g["VALOR_LIQUIDADO"] == 1000.0)
    assert all(df_desagregado_g["CANTIDAD_PROCEDIMIENTO"] == 1)

    # Las fechas de prestación incrementan en 1 día
    expected_dates_g = [
        pd.Timestamp("2025-07-01") + pd.Timedelta(days=i) for i in range(3)
    ]
    assert df_desagregado_g["FECHA_PRESTACION"].tolist() == expected_dates_g
