from pathlib import Path
import pandas as pd
from loguru import logger

from desagregacion_dsg_upc import (
    DatabaseError,
    ReglaConsultaCantidadMenor,
    ReglaConsultaPsicologiaCantidadMayor15,
    ReglaConsultaPsicologiaCantidadMenor15,
    ReglaDescripcionCuraci,
    ReglaDescripcionDomicili,
    ReglaDescripcionTerapiaFiltroCodigos,
    ReglaTrasladosConCantidadMenor21,
    fetch_data_in_chunks,
    get_db_connection,
    settings,
    setup_logging,
)


def limpiar_y_convertir_datos(df: pd.DataFrame) -> pd.DataFrame:
    """
    Realiza la limpieza y conversión de tipos de datos en el DataFrame de entrada.
    Esto asegura la robustez en la ejecución de las reglas y operaciones matemáticas.
    """
    df = df.copy()

    # 1. Convertir desagregación a numérico (entero)
    cant_col = settings.processing.column_desagregacion
    if cant_col in df.columns:
        df[cant_col] = pd.to_numeric(df[cant_col], errors="coerce").fillna(0).astype(int)

    # 2. Convertir columnas de dinero a float
    for col in settings.processing.columns_dinero:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    val_liq_col = settings.processing.column_valor_liquidado
    if val_liq_col in df.columns:
        df[val_liq_col] = pd.to_numeric(df[val_liq_col], errors="coerce").fillna(0.0)

    # 3. Convertir columnas de fecha a datetime e informar fallas de conversión
    fecha_col = settings.processing.column_fecha
    rad_col = settings.processing.column_fecha_radicacion
    pres_col = settings.processing.column_fecha_prestacion

    for col_name, col_desc in [
        (fecha_col, "fecha principal"),
        (rad_col, "fecha de radicación"),
        (pres_col, "fecha de prestación"),
    ]:
        if col_name in df.columns:
            original_nans = df[col_name].isna().sum()
            df[col_name] = pd.to_datetime(df[col_name], errors="coerce")
            new_nans = df[col_name].isna().sum()
            failed_count = new_nans - original_nans
            if failed_count > 0:
                logger.warning(
                    f"Fórmula ETL: Falló la conversión a fecha en {failed_count} filas para '{col_name}' ({col_desc})."
                )

    return df


def aplicar_reglas_desagregacion(df: pd.DataFrame) -> pd.DataFrame:
    """
    Aplica las reglas de desagregación secuencialmente.
    Las filas coincidentes se desagregan y guardan, mientras que el resto
    continúa evaluándose en las siguientes reglas.
    Finalmente, los remanentes se filtran según criterios específicos.
    """
    reglas = [
        ReglaConsultaCantidadMenor(),
        ReglaConsultaPsicologiaCantidadMayor15(),
        ReglaConsultaPsicologiaCantidadMenor15(),
        ReglaDescripcionCuraci(),
        ReglaDescripcionDomicili(),
        ReglaDescripcionTerapiaFiltroCodigos(),
        ReglaTrasladosConCantidadMenor21(),
    ]

    df_restante = df.copy()
    procesados = []

    logger.info("Iniciando la aplicación secuencial de reglas de desagregación.")

    for regla in reglas:
        nombre_regla = regla.__class__.__name__
        mask = regla.identificar(df_restante)

        coincidentes = df_restante[mask]
        df_restante = df_restante[~mask]

        cant_coincide = len(coincidentes)
        if cant_coincide > 0:
            logger.info(f"Aplicando {nombre_regla}: {cant_coincide} registros identificados.")
            df_procesado = regla.ejecutar_desagregacion(coincidentes)
            procesados.append(df_procesado)
        else:
            logger.info(f"Aplicando {nombre_regla}: 0 registros identificados.")

    logger.info(f"Registros que no cayeron en ninguna regla (remanentes): {len(df_restante)}")

    # Filtro para remanentes
    # - Codigo_OSI IN ("911107", "911201")
    # OR (Contiene TRASLA AND Contiene KILOME|HORA|KMS)
    # OR (Contiene TRASLA AND NO contiene KILOME|HORA|KMS AND Cantidad > 20)
    cod_osi_col = settings.processing.column_codigo_osi
    desc_col = settings.processing.column_descripcion_cups
    cant_col = settings.processing.column_desagregacion

    # Aplicación de filtros
    mask_osi = df_restante[cod_osi_col].astype(str).isin(["911107", "911201"])
    
    desc_str = df_restante[desc_col].astype(str).str.upper()
    desc_osi_str = df_restante[settings.processing.column_descripcion_osi].astype(str).str.upper()
    
    mask_trasla = desc_osi_str.str.contains("TRASLA", na=False)
    mask_palabras = desc_str.str.contains("KILOME|HORA|KMS", na=False)
    
    # Condición 2: TRASLA y (KILOME o HORA o KMS)
    mask_cond2 = mask_trasla & mask_palabras
    
    # Condición 3: TRASLA y NO (KILOME o HORA o KMS) y Cantidad > 20
    mask_cant = df_restante[cant_col] > 20
    mask_cond3 = mask_trasla & (~mask_palabras) & mask_cant

    # Condición 4 (Nueva): CONSULTA con cantidad > 6 y Descripcion OSI sin PSICOLOGIA
    mask_no_psicologia_osi = ~desc_osi_str.str.contains("PSICOLOGIA", na=False)
    mask_consulta = desc_str.str.contains("CONSULTA", na=False)
    mask_cant_gt_6 = df_restante[cant_col] > 6
    mask_cond4 = mask_consulta & mask_cant_gt_6 & mask_no_psicologia_osi

    mask_remanentes_guardar = mask_osi | mask_cond2 | mask_cond3 | mask_cond4

    df_remanentes_filtrados = df_restante[mask_remanentes_guardar]
    logger.info(
        f"Registros remanentes a guardar en el df final: {len(df_remanentes_filtrados)} "
        f"(descartados: {len(df_restante) - len(df_remanentes_filtrados)})"
    )

    # Combinación de partes procesadas y remanentes válidos
    todos_dfs = procesados + [df_remanentes_filtrados]
    df_final = pd.concat(todos_dfs, ignore_index=True)

    return df_final


def main():
    """
    Punto de entrada principal de la aplicación.
    """
    setup_logging()

    logger.info("Iniciando la aplicación de desagregación DSG UPC.")
    dfs_chunk = []

    try:
        # Intentar conectar a la base de datos
        with get_db_connection() as connection:
            logger.success("Conexión a la base de datos exitosa!")
            for chunk in fetch_data_in_chunks(
                connection, settings.processing.query_input
            ):
                dfs_chunk.append(chunk)

        if not dfs_chunk:
            logger.error("No se recuperaron registros de la base de datos. Finalizando.")
            return

        df_original = pd.concat(dfs_chunk, ignore_index=True)
        logger.info(f"Registros leídos de base de datos: {len(df_original)}")

        # 1. Limpieza y tipado robusto de datos (ETL)
        df_limpio = limpiar_y_convertir_datos(df_original)

        # 2. Aplicar el pipeline de reglas y filtro final
        df_resultado = aplicar_reglas_desagregacion(df_limpio)

        # 3. Quitar valores decimales a las columnas de dinero
        for col in settings.processing.columns_dinero:
            if col in df_resultado.columns:
                df_resultado[col] = df_resultado[col].round(0).astype(int)
        
        val_liq_col = settings.processing.column_valor_liquidado
        if val_liq_col in df_resultado.columns:
            df_resultado[val_liq_col] = df_resultado[val_liq_col].round(0).astype(int)

        # 4. Entregables: Marca Paquete y Desagregacion
        fecha_pres_col = settings.processing.column_fecha_prestacion
        rad_col = settings.processing.column_fecha_radicacion
        
        # Filtro Marca Paquete:
        # Fecha_prestacion > Fecha de Radicacion OR Fecha_prestacion > 2026-12-31
        condicion_base = (
            (df_resultado[fecha_pres_col] > df_resultado[rad_col]) | 
            (df_resultado[fecha_pres_col] > pd.to_datetime("2026-12-31"))
        )

        # Para excluir TODOS los registros duplicados si al menos uno falla
        id_col = "ID" if "ID" in df_resultado.columns else ("id" if "id" in df_resultado.columns else None)
        
        if id_col:
            mask_marca_paquete = df_resultado.groupby(id_col)[fecha_pres_col].transform(
                lambda x: condicion_base.loc[x.index].any()
            )
        else:
            # Fallback a las llaves compuestas si no hay ID (para pruebas)
            cols_mp = [
                settings.processing.column_numero_radicacion, 
                settings.processing.column_codigo_osi, 
                settings.processing.column_numero_identificacion_usuario
            ]
            cols_mp_exist = [c for c in cols_mp if c in df_resultado.columns]
            if len(cols_mp_exist) == 3:
                mask_marca_paquete = df_resultado.groupby(cols_mp_exist)[fecha_pres_col].transform(
                    lambda x: condicion_base.loc[x.index].any()
                )
            else:
                mask_marca_paquete = condicion_base

        df_marca_paquete = df_resultado[mask_marca_paquete].copy()
        
        # Seleccionar y desduplicar columnas para Marca Paquete
        cols_mp = [
            settings.processing.column_numero_radicacion, 
            settings.processing.column_codigo_osi, 
            settings.processing.column_numero_identificacion_usuario
        ]
        
        # Validar que existan (para evitar KeyError en datos de prueba sin estas cols)
        cols_mp_exist = [c for c in cols_mp if c in df_marca_paquete.columns]
        df_marca_paquete = df_marca_paquete[cols_mp_exist].drop_duplicates()

        # Filtro Desagregacion: los indices que no tengan la condicion de Marca Paquete
        df_desagregacion = df_resultado[~mask_marca_paquete].copy()

        # 5. Guardar los archivos de salida
        output_mp_path = Path(settings.processing.output_marca_paquete)
        output_mp_path.parent.mkdir(parents=True, exist_ok=True)
        df_marca_paquete.to_csv(output_mp_path, index=False, encoding="utf-8")
        logger.success(f"Archivo 'Marca Paquete' guardado exitosamente en: {output_mp_path} con {len(df_marca_paquete)} registros únicos.")

        output_desagregacion_path = Path(settings.processing.output_desagregacion)
        output_desagregacion_path.parent.mkdir(parents=True, exist_ok=True)
        df_desagregacion.to_csv(output_desagregacion_path, index=False, encoding="utf-8")
        logger.success(f"Archivo 'Desagregación' guardado exitosamente en: {output_desagregacion_path} con {len(df_desagregacion)} registros.")

    except DatabaseError as e:
        logger.error(f"Error de base de datos: {e}")
    except Exception as e:
        logger.exception(f"Ocurrió un error inesperado en la aplicación: {e}")

    logger.info("La aplicación ha finalizado.")


if __name__ == "__main__":
    main()
