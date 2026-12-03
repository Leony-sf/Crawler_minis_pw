from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from core import saida as _saida
from core.logs import bloco, log, secao
from core.saida import arquivo_seguro, gerar_id, metadados_captura
from core.texto import normalizar_chave, normalizar_texto, remover_acentos

# Reexportados para os demais módulos deste site.
__all__ = [
    "PRODUCT_COLUMNS",
    "COMMENT_COLUMNS",
    "SELLER_COLUMNS",
    "arquivo_seguro",
    "bloco",
    "criar_pastas_saida",
    "gerar_id",
    "log",
    "metadados_captura",
    "normalizar_chave",
    "normalizar_texto",
    "preparar_dataframe",
    "remover_acentos",
    "salvar_parquet_incremental",
    "secao",
]


PRODUCT_COLUMNS = [
    "pid",
    "marketplace_id",
    "marketplace",
    "titulo",
    "link",
    "codigo_anatel",
    "codigo_anatel_principal",
    "marca",
    "preco",
    "status",
    "motivo_validacao",
    "motivo_irregularidade",
    "warning",
    "modelo",
    "modelo_alfanumerico",
    "modelo_decisivo",
    "classificacao",
    "evidencia_mini",
    "dimensoes_encontradas",
    "codigo_confere_base",
    "marca_confere_base",
    "modelo_confere_base",
    "motivo_anatel",
    "data_hora_captura",
    "data_hora_captura_iso",
    "referencia_captura",
    "pasta_saida_execucao",
    "caminho_saida_execucao",
    "seller_count",
    "seller_cpf_count",
    "seller_cnpj_count",
    "seller_sem_doc_count",
    "seller_has_cpf",
    "seller_error",
    "print_path"
]

COMMENT_COLUMNS = [
    "pid",
    "marketplace_id",
    "url",
    "comentario_ordem",
    "comment",
    "comentario",
    "created_at",
]

SELLER_COLUMNS = [
    "pid",
    "marketplace_id",
    "url",
    "seller_index",
    "seller_name",
    "seller_profile_url",
    "seller_doc",
    "seller_doc_type",
    "seller_doc_source",
    "seller_profile_text_sample",
    "seller_cpf_print_path",
    "created_at"
]

def salvar_parquet_incremental(pasta_saida: Path, produtos: list[dict[str, Any]], comentarios: list[dict[str, Any]], vendedores: list[dict[str, Any]]) -> None:
    preparar_dataframe(produtos, PRODUCT_COLUMNS).to_parquet(pasta_saida / "products.parquet", index=False)
    preparar_dataframe(comentarios, COMMENT_COLUMNS).to_parquet(pasta_saida / "comments.parquet", index=False)
    preparar_dataframe(vendedores, SELLER_COLUMNS).to_parquet(pasta_saida / "sellers.parquet", index=False)

COLUNAS_NUMERICAS = {
    "seller_count", "seller_cpf_count", "seller_cnpj_count",
    "seller_sem_doc_count", "comentario_ordem", "seller_index",
}


def criar_pastas_saida(base: str | Path | None = None) -> Path:
    return _saida.criar_pastas_saida(
        Path(__file__).resolve().parent,
        base,
        nome_padrao="Saidas_amazon_%d-%m_%H-%M",
        subpastas_prints=("irregulares", "irregulares/cpf", "suspeitos", "nao_classificados"),
    )


def preparar_dataframe(linhas: list[dict[str, Any]], colunas_base: list[str]) -> pd.DataFrame:
    return _saida.preparar_dataframe(linhas, colunas_base, COLUNAS_NUMERICAS)
