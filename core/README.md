# core — código compartilhado pelos crawlers

Cada pasta de marketplace cuida só do que é específico do site (navegação,
seletores, extração e, quando existem, critérios próprios de conferência).
O que é igual para todos fica aqui.

| Módulo            | Conteúdo                                                                                 |
|-------------------|------------------------------------------------------------------------------------------|
| `texto.py`        | `normalizar_texto`, `normalizar_chave`, `juntar_textos`                                  |
| `logs.py`         | `log`, `secao`, `bloco`                                                                  |
| `anatel.py`       | código de homologação, leitura do CSV, `BaseAnatel`, peças de conferência e a regra padrão |
| `saida.py`        | pasta da execução, `gerar_id`, `metadados_captura`, gravação em Parquet                  |
| `mini_celular.py` | análise de dimensões e classificação de mini celulares (antigo `classificacao_ml.py`)    |
| `chrome.py`       | conexão com o Chrome aberto com `--remote-debugging-port`                                |
| `relatorio.py`    | linha do produto, prints de evidência e logs de auditoria                                |

## Como os sites usam

Os scripts continuam sendo executados como antes, por exemplo:

```text
python Mercado_livre/main.py --txt Mercado_livre/buscar_mercadolivre.txt --base Produtos_Homologados_Anatel.csv
python -m Amazon.main ...
```

O `main` de cada site coloca a raiz do projeto no `sys.path`, e por isso
`from core... import ...` funciona.

## Regra de conferência Anatel por site

A carga da base e a leitura da linha encontrada são sempre as do core. A
decisão (REGULAR, IRREGULAR, REVISAR, NAO_CLASSIFICADO) muda de site para site:

| Site                              | Onde está a regra                         |
|-----------------------------------|-------------------------------------------|
| Mercado Livre, Temu, Aliexpress   | `core/anatel.py` (regra padrão)            |
| Americanas                        | regra padrão; carga própria em `base_anatel.py` |
| Magalu, Shopee, Carrefour         | `base_anatel.py` do site                   |
| Alibaba                           | `base_anatel_alibaba.py`                   |
| Amazon                            | `extracao.py`                              |

Cada `base_anatel.py` de site traz no topo, em comentário, o que difere da
regra padrão. Para unificar critérios entre sites, basta trocar a regra do
site pela padrão.

Para adicionar um site novo, comece por `core.anatel.carregar_base_anatel`
e `core.anatel.analisar_situacao_anatel`. Só crie uma regra própria se o
site precisar de critérios diferentes.
