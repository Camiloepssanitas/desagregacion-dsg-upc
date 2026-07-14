import pandas as pd

from desagregacion_dsg_upc import settings

from .base import ReglaDesagregacion


class ReglaTrasladosConCantidadMenor21(ReglaDesagregacion):
    """
    Aplica a:
    - Descripción CUPS contenga la palabra "TRASLA"
    - Descripción CUPS NO contenga las palabras ("KILOME", "HORA", "KMS")
    - Cantidad Procedimiento (desagregacion) <= 20
    """

    def identificar(self, df: pd.DataFrame) -> pd.Series:
        desc_col = settings.processing.column_descripcion_cups
        cant_col = settings.processing.column_desagregacion

        mask_trasla = (
            df[settings.processing.column_descripcion_osi].astype(str).str.contains("TRASLA", case=False, na=False)
        )

        mask_exclude = (
            df[desc_col]
            .astype(str)
            .str.contains("KILOME|HORA|KMS", case=False, na=False)
        )

        # Usar pd.to_numeric para asegurar robustez en la comparación
        cantidades_raw = pd.to_numeric(df[cant_col], errors="coerce")
        cantidades = pd.Series(cantidades_raw).fillna(0)
        mask_cantidad = cantidades <= 20

        return mask_trasla & ~mask_exclude & mask_cantidad

    def _calcular_parametros(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()

        rad_col = settings.processing.column_fecha_radicacion
        pres_col = settings.processing.column_fecha_prestacion
        cant_col = settings.processing.column_desagregacion

        # Convertir fechas a datetime de forma robusta
        fecha_rad = pd.to_datetime(df[rad_col], errors="coerce")
        fecha_pres = pd.to_datetime(df[pres_col], errors="coerce")

        # Calcular DIAS_DIF
        dias_dif = (fecha_rad - fecha_pres).dt.days

        # Manejar nulos o valores <= 0 poniéndolos en 1
        dias_dif = dias_dif.fillna(1).astype(int)
        dias_dif = dias_dif.clip(lower=1)
        df["DIAS_DIF"] = dias_dif

        # Convertir cantidad de procedimiento a entero para comparación
        cant_raw = pd.to_numeric(df[cant_col], errors="coerce")
        cant_proc = pd.Series(cant_raw).fillna(1).astype(int)

        # Divisor de costo: si Cantidad > DIAS_DIF es DIAS_DIF, sino es Cantidad
        df["divisor_costo"] = cant_proc.where(cant_proc <= df["DIAS_DIF"], df["DIAS_DIF"])

        # EXTREMADAMENTE IMPORTANTE: Sobreescribimos la columna de desagregación temporalmente
        # para que la función base expanda exactamente este número de filas y no la cantidad original.
        df[cant_col] = df["divisor_costo"]

        df["intervalo_dias"] = 1
        df["cantidad"] = 1

        return df

    def _desagregar(
        self,
        df: pd.DataFrame,
        column_desagregar: str,
        columns_dinero: list[str],
        column_fecha: str,
    ) -> pd.DataFrame:
        # La fecha que se debe incrementar es Fecha_prestacion
        columna_fecha_actual = settings.processing.column_fecha_prestacion

        columna_valor_liquidado = settings.processing.column_valor_liquidado

        # Unir todas las columnas de dinero a ajustar
        all_money_cols = list(
            set(columns_dinero + [columna_valor_liquidado])
        )
        all_money_cols = [c for c in all_money_cols if c in df.columns]

        # Llamar al método base con las columnas consolidadas y la fecha de prestación
        df_resultado = super()._desagregar(
            df,
            column_desagregar,
            all_money_cols,
            columna_fecha_actual,
        )

        return df_resultado
