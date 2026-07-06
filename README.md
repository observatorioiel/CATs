# Pipeline de extração e tratamento dos dados do CAT

Pipeline em Python que acessa o Portal de Dados Abertos do INSS, baixa o CSV mensal de Comunicações de Acidente de Trabalho (CAT), remove as duas últimas colunas, padroniza as datas e inclui a coluna `cod_munic_6` (6 primeiros dígitos do código IBGE do município). A saída é um **CSV tratado** — não há gravação em banco de dados.

---

## Sumário

- [Arquitetura geral](#arquitetura-geral)
- [Fluxo detalhado por script](#fluxo-detalhado-por-script)
- [Instalação](#instalação)
- [Tutorial de uso](#tutorial-de-uso)
- [Estrutura de diretórios](#estrutura-de-diretórios)
- [Configuração (`config.py`)](#configuração-configpy)
- [Segurança e boas práticas de versionamento](#segurança-e-boas-práticas-de-versionamento)
- [Troubleshooting](#troubleshooting)

---

## Arquitetura geral

```mermaid
flowchart TD
    U(["Usuário executa: python main.py"]) --> M

    subgraph M["main.py — orquestrador"]
        direction TB
        M1["executar(mes, arquivo)"]
    end

    M1 -->|"sem --arquivo"| DL
    M1 -->|"com --arquivo"| LOCAL["usa CSV local informado"]

    subgraph DL["download.py — Coleta"]
        direction TB
        D1["listar_recursos()<br/>GET /api/3/action/package_show"]
        D2["escolher_recurso()<br/>filtra por nome/mês ou pega o mais recente"]
        D3["baixar_recurso()<br/>download em streaming"]
        D1 --> D2 --> D3
    end

    DL --> T
    LOCAL --> T

    subgraph T["transform.py — Transformação"]
        direction TB
        T1["ler_csv_bruto()<br/>latin-1, separador ';', trata ZIP se houver"]
        T2["remover_ultimas_colunas()<br/>remove as 2 últimas colunas"]
        T3["padronizar_datas()<br/>detecta colunas 'data' e converte dd/mm/aaaa → ISO"]
        T4["incluir_cod_munic_6()<br/>extrai 6 primeiros dígitos do município<br/>e adiciona como última coluna"]
        T1 --> T2 --> T3 --> T4
    end

    T --> V

    subgraph V["validate.py — Validação"]
        direction TB
        V1["duplicatas → 'linha duplicada'"]
        V2["campos obrigatórios nulos → 'X nula'"]
        V3["cod_munic_6 fora do padrão 6 dígitos → 'cod_munic_6 inválido'"]
        V4["datas fora da janela plausível → 'X fora da janela'"]
        V1 --> V2 --> V3 --> V4
    end

    V -->|linhas válidas| OK["validos (DataFrame)"]
    V -->|linhas com problema| REJ["rejeitados (DataFrame)<br/>+ coluna motivo_rejeicao"]

    OK --> SAIDA["saida/&lt;nome&gt;_tratado.csv<br/>separador ';', UTF-8, datas aaaa-mm-dd"]
    REJ --> REJDIR["rejeitados/rejeitados_cat_&lt;timestamp&gt;.csv"]

    CFG["config.py<br/>(parâmetros centrais: URLs, encoding,<br/>separador, colunas, diretórios)"] -.->|configura| DL
    CFG -.->|configura| T
    CFG -.->|configura| V
```

**Resumo em uma frase por camada:**

| Camada | Script | Responsabilidade |
|---|---|---|
| 🟢 Coleta | `download.py` | Consulta a API CKAN do portal e baixa o CSV do mês desejado |
| 🟣 Transformação | `transform.py` | Lê o CSV bruto, remove colunas, padroniza datas, cria `cod_munic_6` |
| 🟣 Validação | `validate.py` | Separa linhas válidas de rejeitadas, com motivo explícito |
| 🟠 Saída | `main.py` | Orquestra tudo e grava o CSV final tratado |
| ⚙️ Configuração | `config.py` | Único lugar com URLs, encoding, separadores e caminhos |

---

## Fluxo detalhado por script

### 1. `download.py` (Coleta)

```mermaid
sequenceDiagram
    participant M as main.py
    participant D as download.py
    participant API as API CKAN (INSS)

    M->>D: download_cat(filtro_nome)
    D->>API: GET /api/3/action/package_show?id=...
    API-->>D: JSON com lista de recursos
    D->>D: escolher_recurso() — filtra por nome ou pega o último
    D->>API: GET <url_do_csv> (stream)
    API-->>D: bytes do arquivo (em blocos de 256KB)
    D->>D: salva em downloads/<nome_arquivo>
    D-->>M: Path do arquivo baixado
```

- `listar_recursos()`: consulta o dataset no CKAN e filtra apenas recursos em formato `CSV`.
- `escolher_recurso(recursos, filtro_nome)`: se `--mes` for informado, procura um recurso cujo nome contenha o texto (case-insensitive); senão, pega o último da lista (mais recente).
- `baixar_recurso(recurso, destino)`: baixa em streaming (não carrega tudo em memória) e salva em `downloads/`.

### 2. `transform.py` (Transformação)

- `ler_csv_bruto(caminho)`: detecta se o arquivo é um `.zip` e, se for, lê o primeiro CSV de dentro dele; senão lê o CSV diretamente. Sempre com `encoding="latin-1"` e `sep=";"` (vêm de `config.py`).
- `remover_ultimas_colunas(df, n=2)`: remove as últimas `N_COLUNAS_REMOVER_FINAL` colunas (configurável).
- `identificar_colunas_data(df)` + `padronizar_datas(df)`: detecta automaticamente qualquer coluna cujo nome normalizado contenha "data" e converte de `dd/mm/aaaa` para `datetime` (formato ISO na exportação). Valores que não convertem viram `NaT` e são logados como aviso.
- `_detectar_coluna_municipio(df)`: usa `COLUNA_MUNICIPIO` ("Munic Empr") se existir; caso o nome da coluna mude no portal, tenta detectar automaticamente qualquer coluna com "munic" no nome (excluindo "UF").
- `incluir_cod_munic_6(df)`: extrai os 6 primeiros dígitos numéricos do valor do município via regex (`\d{6,7}`) e adiciona como **última coluna** do DataFrame.

### 3. `validate.py` (Validação)

Cada linha passa por checagens em cascata (a primeira que falhar define o motivo, sem sobrepor):

1. **Duplicata** — linhas idênticas a outra anterior.
2. **Campo obrigatório nulo** — hoje configurado para `"Data Acidente"`.
3. **`cod_munic_6` inválido** — nulo ou que não tenha exatamente 6 dígitos.
4. **Data fora da janela plausível** — antes de 1990 (ou 1900 para colunas de nascimento) ou no futuro.

Linhas problemáticas vão para `rejeitados/` com a coluna `motivo_rejeicao`, nunca são descartadas silenciosamente.

### 4. `main.py` (Orquestração)

```mermaid
flowchart LR
    A["executar(mes, arquivo)"] --> B{"--arquivo foi passado?"}
    B -->|sim| C["usa o CSV local"]
    B -->|não| D["download_cat(filtro_nome=mes)"]
    C --> E["transformar(caminho)"]
    D --> E
    E --> F["validar(df)"]
    F --> G["salvar_rejeitados(rejeitados)"]
    F --> H{"validos está vazio?"}
    H -->|sim| I["loga erro e retorna None"]
    H -->|não| J["grava saida/&lt;nome&gt;_tratado.csv"]
```

---

## Instalação

```bash
git clone <url-do-repositorio>
cd <pasta-do-projeto>
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Requer Python 3.10+ (usa `from __future__ import annotations` e sintaxe `X | None`).

---

## Tutorial de uso

### 1. Baixar e tratar o mês mais recente disponível no portal

```bash
python main.py
```

Isso vai:
1. Consultar a API do portal e listar os CSVs disponíveis.
2. Baixar o **mais recente**.
3. Aplicar todas as transformações e validações.
4. Gerar `saida/<nome-do-arquivo>_tratado.csv`.

### 2. Baixar um mês específico

```bash
python main.py --mes "janeiro 2024"
```

O filtro busca (sem diferenciar maiúsculas/minúsculas) por esse texto no **nome** do recurso no portal. Se não encontrar, o erro lista os nomes disponíveis para você ajustar a busca.

### 3. Usar um CSV que você já tem localmente (pula o download)

```bash
python main.py --arquivo caminho/para/cat_janeiro_2024.csv
```

Útil para reprocessar um arquivo sem bater na API novamente, ou para testar com uma amostra.

### 4. Conferir o resultado

```bash
head -n 5 saida/*_tratado.csv
```

- Separador: `;`
- Encoding: `UTF-8`
- Datas: `aaaa-mm-dd`
- Última coluna: `cod_munic_6`

### 5. Auditar linhas rejeitadas

Toda execução que gerar rejeições cria um arquivo em `rejeitados/rejeitados_cat_<timestamp>.csv` com a coluna extra `motivo_rejeicao`. Abra esse arquivo para entender o que foi descartado e por quê — nada é excluído sem rastro.

### 6. Testar módulos isoladamente (útil em debug)

```bash
python transform.py downloads/algum_arquivo.csv   # mostra head() e dtypes
python download.py                                  # só baixa, sem transformar
```

---

## Estrutura de diretórios

```
projeto/
├── config.py          # parâmetros centrais (URLs, encoding, colunas, caminhos)
├── download.py         # coleta: acesso à API CKAN e download do CSV
├── transform.py         # transformação: limpeza, datas, cod_munic_6
├── validate.py          # validação: duplicatas, nulos, datas, código de município
├── main.py              # orquestra download → transform → validate → saída
├── requirements.txt
├── downloads/           # CSVs baixados do portal (gerado automaticamente)
├── rejeitados/           # linhas rejeitadas, com motivo (gerado automaticamente)
└── saida/               # CSVs tratados finais (gerado automaticamente)
```

As três pastas (`downloads/`, `rejeitados/`, `saida/`) são criadas automaticamente por `config.py` na primeira execução.

---

## Configuração (`config.py`)

Todos os ajustes ficam centralizados aqui — não é necessário tocar nos outros scripts para mudanças de parâmetro:

| Parâmetro | Para que serve |
|---|---|
| `CKAN_BASE_URL` / `CKAN_DATASET_ID` | Endereço do portal e slug do dataset. **Se o portal mudar o id, atualize aqui** (confira o slug na URL do dataset em dados.gov.br). |
| `CSV_ENCODING` / `CSV_SEPARADOR` | Encoding e separador do arquivo de origem. |
| `N_COLUNAS_REMOVER_FINAL` | Quantas colunas remover do final do CSV bruto. |
| `COLUNA_MUNICIPIO` | Nome da coluna de origem do município (com fallback automático se o nome mudar). |
| `NA_VALORES` | Valores tratados como nulo na leitura (ex.: `"Ignorado"`, `"000000"`). |
| `FORMATO_DATA_ORIGEM` | Formato de data do arquivo original. |
| `SAIDA_SEPARADOR` / `SAIDA_ENCODING` | Separador e encoding do CSV final. |

---

## Segurança e boas práticas de versionamento

Revisão feita antes de subir este projeto ao Git:

- ✅ **Nenhuma credencial, token ou senha hardcoded** em nenhum dos scripts — a API do portal é pública e não exige autenticação.
- ✅ **Nenhuma verificação SSL desabilitada** (`verify=False` não é usado nas chamadas `requests`).
- ✅ **Nenhum caminho absoluto atado a uma máquina específica** — tudo usa `Path(__file__).resolve().parent`.
- ⚠️ **Dados gerados localmente**: as pastas `downloads/`, `saida/` e `rejeitados/` acumulam CSVs reais a cada execução. Mesmo sendo dado aberto do governo, **não devem ser versionados** — geram diffs enormes e podem crescer descontroladamente no histórico do repositório.

Recomenda-se o seguinte `.gitignore`:

```gitignore
# ambientes virtuais
.venv/
venv/
__pycache__/
*.pyc

# dados gerados pelo pipeline
downloads/
rejeitados/
saida/

# variáveis de ambiente (caso adicione credenciais futuramente)
.env
```

Se no futuro o pipeline passar a gravar em banco de dados (a etapa "Inserir no banco" do fluxograma original ainda não está implementada no código), **nunca** coloque a string de conexão em `config.py` diretamente — use variáveis de ambiente (`os.environ["DATABASE_URL"]`) carregadas de um `.env` que fique no `.gitignore`, e adicione um `.env.example` sem valores reais para documentar as chaves esperadas.

---

## Troubleshooting

| Sintoma | Causa provável | Solução |
|---|---|---|
| `RuntimeError: API CKAN retornou erro` | Dataset id mudou ou API fora do ar | Verifique `CKAN_DATASET_ID` em `config.py` no portal dados.gov.br |
| `ValueError: Nenhum recurso contém '<mês>'` | Filtro de `--mes` não bate com o nome exato do recurso | Rode `python download.py` e veja os nomes listados no erro |
| `KeyError: Coluna de município não encontrada` | Portal renomeou a coluna e a detecção automática falhou | Ajuste `COLUNA_MUNICIPIO` em `config.py` |
| Muitas linhas em `rejeitados/` | Formato de data inesperado ou município fora do padrão | Abra o CSV de rejeitados e confira `motivo_rejeicao` |
| `validos.empty` / nada foi gerado | Todas as linhas caíram em alguma validação | Revise os motivos de rejeição antes de relaxar as regras em `validate.py` |
