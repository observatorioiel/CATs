from pathlib import Path

CKAN_BASE_URL = "https://dadosabertos.inss.gov.br"
CKAN_DATASET_ID = (
    "comunicacoes-de-acidente-de-trabalho-cat-plano-de-dados-abertos-jun-2023-a-jun-2025"
)

CSV_ENCODING = "latin-1"
CSV_SEPARATOR = ";"

N_COLUNAS_REMOVER_FINAL = 2
COLUNA_MUNICIPIO = "Munic Empr"
COLUNA_COD_MUNIC_6 = "cod_munic_6"
NA_VALUES = ["{ñ class}", "{ñ Class}", "Ignorado", "IGNORADO", "000000", "Zerado", ""]
FORMATO_DATA_ORIGEM = "%d/%m/%Y"

SAIDA_SEPARADOR = ";"
SAIDA_ENCODING = "utf-8"

DIR_BASE = Path(__file__).resolve().parent
DIR_DOWNLOADS = DIR_BASE / "downloads"
DIR_REJEITADOS = DIR_BASE / "rejeitados"
DIR_SAIDA = DIR_BASE / "saida"

DIR_DOWNLOADS.mkdir(exist_ok=True)
DIR_REJEITADOS.mkdir(exist_ok=True)
DIR_SAIDA.mkdir(exist_ok=True)
