from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

import config

logger = logging.getLogger(__name__)

DATA_MINIMA = pd.Timestamp("1990-01-01")
DATA_MINIMA_NASCIMENTO = pd.Timestamp("1900-01-01")

COLUNAS_OBRIGATORIAS = ["Data Acidente"]


def validar(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    hoje = pd.Timestamp(datetime.now().date())
    motivo = pd.Series(pd.NA, index=df.index, dtype="string")

    duplicada = df.duplicated(keep="first")
    motivo = motivo.mask(motivo.isna() & duplicada, "linha duplicada")

    for col in COLUNAS_OBRIGATORIAS:
        if col in df.columns:
            motivo = motivo.mask(
                motivo.isna() & df[col].isna(), f"{col} nula"
            )
        else:
            logger.warning("Coluna obrigatória '%s' não existe no arquivo.", col)

    cod = df.get(config.COLUNA_COD_MUNIC_6)
    if cod is not None:
        invalido = cod.isna() | ~cod.astype("string").str.fullmatch(r"\d{6}")
        motivo = motivo.mask(motivo.isna() & invalido, "cod_munic_6 inválido")

    colunas_data = df.select_dtypes(include=["datetime"]).columns
    for col in colunas_data:
        minima = (
            DATA_MINIMA_NASCIMENTO if "nascimento" in col.casefold() else DATA_MINIMA
        )
        fora = df[col].notna() & ((df[col] < minima) | (df[col] > hoje))
        motivo = motivo.mask(motivo.isna() & fora, f"{col} fora da janela")

    rejeitados = df[motivo.notna()].copy()
    rejeitados["motivo_rejeicao"] = motivo[motivo.notna()]
    validos = df[motivo.isna()].copy()

    logger.info(
        "Validação: %d linhas válidas | %d rejeitadas.", len(validos), len(rejeitados)
    )
    if not rejeitados.empty:
        logger.info(
            "Motivos de rejeição:\n%s",
            rejeitados["motivo_rejeicao"].value_counts().to_string(),
        )
    return validos, rejeitados


def salvar_rejeitados(rejeitados: pd.DataFrame, origem: str = "cat") -> Path | None:
    if rejeitados.empty:
        return None
    carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
    caminho = config.DIR_REJEITADOS / f"rejeitados_{origem}_{carimbo}.csv"
    rejeitados.to_csv(caminho, index=False, sep=";", encoding="utf-8")
    logger.info("Rejeitados salvos em %s", caminho)
    return caminho
