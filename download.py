from __future__ import annotations

import logging
from pathlib import Path

import requests

import config

logger = logging.getLogger(__name__)

TIMEOUT = 120


def listar_recursos() -> list[dict]:
    url = f"{config.CKAN_BASE_URL}/api/3/action/package_show"
    resp = requests.get(url, params={"id": config.CKAN_DATASET_ID}, timeout=TIMEOUT)
    resp.raise_for_status()
    payload = resp.json()

    if not payload.get("success"):
        raise RuntimeError(f"API CKAN retornou erro: {payload}")

    recursos = payload["result"]["resources"]
    csvs = [r for r in recursos if (r.get("format") or "").upper() == "CSV"]
    logger.info("Dataset possui %d recursos CSV disponíveis.", len(csvs))
    return csvs


def escolher_recurso(recursos: list[dict], filtro_nome: str | None = None) -> dict:
    if filtro_nome:
        alvo = filtro_nome.casefold()
        for r in recursos:
            if alvo in (r.get("name") or "").casefold():
                return r
        nomes = [r.get("name") for r in recursos]
        raise ValueError(
            f"Nenhum recurso contém '{filtro_nome}'. Disponíveis: {nomes}"
        )
    return recursos[-1]


def baixar_recurso(recurso: dict, destino: Path | None = None) -> Path:
    url = recurso["url"]
    nome_arquivo = url.rsplit("/", 1)[-1] or "cat.csv"
    destino = destino or (config.DIR_DOWNLOADS / nome_arquivo)

    logger.info("Baixando %s ...", url)
    with requests.get(url, stream=True, timeout=TIMEOUT) as resp:
        resp.raise_for_status()
        with open(destino, "wb") as f:
            for bloco in resp.iter_content(chunk_size=1024 * 256):
                f.write(bloco)

    tamanho_mb = destino.stat().st_size / 1024 / 1024
    logger.info("Arquivo salvo em %s (%.1f MB).", destino, tamanho_mb)
    return destino


def download_cat(filtro_nome: str | None = None) -> Path:
    recursos = listar_recursos()
    recurso = escolher_recurso(recursos, filtro_nome)
    logger.info("Recurso selecionado: %s", recurso.get("name"))
    return baixar_recurso(recurso)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    caminho = download_cat()
    print(f"Download concluído: {caminho}")
