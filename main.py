from __future__ import annotations

import argparse
import logging
from pathlib import Path

import config
from download import download_cat
from transform import transformar
from validate import salvar_rejeitados, validar

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("pipeline")


def executar(mes: str | None = None, arquivo: str | None = None) -> Path | None:
    caminho = Path(arquivo) if arquivo else download_cat(filtro_nome=mes)

    df = transformar(caminho)

    validos, rejeitados = validar(df)
    salvar_rejeitados(rejeitados)

    if validos.empty:
        logger.error("Nenhuma linha válida — nada foi gerado.")
        return None

    saida = config.DIR_SAIDA / f"{caminho.stem}_tratado.csv"
    validos.to_csv(
        saida,
        index=False,
        sep=config.SAIDA_SEPARADOR,
        encoding=config.SAIDA_ENCODING,
        date_format="%Y-%m-%d",
    )
    logger.info("CSV tratado salvo em %s (%d linhas).", saida, len(validos))
    return saida


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pipeline de dados do CAT")
    parser.add_argument("--mes", help="filtro do arquivo, ex.: 'janeiro 2024'")
    parser.add_argument("--arquivo", help="CSV local (pula o download)")
    args = parser.parse_args()
    executar(mes=args.mes, arquivo=args.arquivo)
