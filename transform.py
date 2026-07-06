from __future__ import annotations

import logging
import re
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd

import config

logger = logging.getLogger(__name__)


def _read_csv(fonte) -> pd.DataFrame:
    return pd.read_csv(
        fonte,
        sep=config.CSV_SEPARATOR,
        encoding=config.CSV_ENCODING,
        dtype=str,
        na_values=config.NA_VALUES,
        keep_default_na=True,
    )


def ler_csv_bruto(caminho: Path | str) -> pd.DataFrame:
    caminho = Path(caminho)

    if zipfile.is_zipfile(caminho):
        with zipfile.ZipFile(caminho) as z:
            membros = [m for m in z.namelist() if m.lower().endswith(".csv")]
            if not membros:
                raise FileNotFoundError(
                    f"Nenhum CSV dentro de '{caminho.name}'. Conteúdo: {z.namelist()}"
                )
            logger.info("ZIP detectado; lendo apenas '%s'.", membros[0])
            with z.open(membros[0]) as f:
                df = _read_csv(f)
    else:
        df = _read_csv(caminho)

    df.columns = [c.strip() for c in df.columns]
    logger.info("Arquivo lido: %d linhas x %d colunas.", *df.shape)
    return df


def remover_ultimas_colunas(
    df: pd.DataFrame, n: int = config.N_COLUNAS_REMOVER_FINAL
) -> pd.DataFrame:
    removidas = list(df.columns[-n:])
    df = df.iloc[:, :-n]
    logger.info("Colunas removidas do final: %s", removidas)
    return df


def _normalizar(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).casefold()


def identificar_colunas_data(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if "data" in _normalizar(c)]


def padronizar_datas(df: pd.DataFrame) -> pd.DataFrame:
    colunas = identificar_colunas_data(df)
    logger.info("Colunas de data detectadas: %s", colunas)

    for col in colunas:
        antes_validos = df[col].notna().sum()
        df[col] = pd.to_datetime(
            df[col], format=config.FORMATO_DATA_ORIGEM, errors="coerce"
        )
        coercoes = antes_validos - df[col].notna().sum()
        if coercoes:
            logger.warning(
                "Coluna '%s': %d valores não convertidos viraram NaT.", col, coercoes
            )
    return df


def _detectar_coluna_municipio(df: pd.DataFrame) -> str:
    if config.COLUNA_MUNICIPIO in df.columns:
        return config.COLUNA_MUNICIPIO
    candidatas = [
        c for c in df.columns
        if "munic" in _normalizar(c) and "uf" not in _normalizar(c)
    ]
    if not candidatas:
        raise KeyError(
            f"Coluna de município não encontrada. Colunas: {list(df.columns)}"
        )
    logger.warning(
        "Coluna '%s' não existe; usando '%s' detectada automaticamente.",
        config.COLUNA_MUNICIPIO,
        candidatas[0],
    )
    return candidatas[0]


def _extrair_cod_6(valor: str | float) -> str | None:
    if pd.isna(valor):
        return None
    digitos = re.match(r"\s*(\d{6,7})", str(valor))
    if not digitos:
        return None
    return digitos.group(1)[:6]


def incluir_cod_munic_6(df: pd.DataFrame) -> pd.DataFrame:
    origem = _detectar_coluna_municipio(df)
    df[config.COLUNA_COD_MUNIC_6] = df[origem].map(_extrair_cod_6)

    demais = [c for c in df.columns if c != config.COLUNA_COD_MUNIC_6]
    df = df[demais + [config.COLUNA_COD_MUNIC_6]]

    preenchidos = df[config.COLUNA_COD_MUNIC_6].notna().sum()
    logger.info(
        "cod_munic_6 criada a partir de '%s' (última coluna): %d/%d linhas com código.",
        origem,
        preenchidos,
        len(df),
    )
    return df


def transformar(caminho_csv: Path | str) -> pd.DataFrame:
    df = ler_csv_bruto(caminho_csv)
    df = remover_ultimas_colunas(df)
    df = padronizar_datas(df)
    df = incluir_cod_munic_6(df)
    return df


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    df = transformar(sys.argv[1])
    print(df.head())
    print(df.dtypes)
