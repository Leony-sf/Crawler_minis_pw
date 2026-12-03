"""Utilitários do Carrefour: esquema de saída, pastas e termos de busca.

Texto, log, ids e metadados vêm do core e são reexportados aqui para os
demais módulos do Carrefour.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from core import saida as _saida
from core.logs import bloco, log, secao
from core.saida import gerar_id, metadados_captura
from core.texto import normalizar_chave, normalizar_texto, remover_acentos

__all__ = [
    "PRODUCT_COLUMNS", "COMMENT_COLUMNS",
    "bloco", "log", "secao", "gerar_id", "metadados_captura",
    "normalizar_chave", "normalizar_texto", "remover_acentos",
    "criar_pastas_saida", "preparar_dataframe", "salvar_parquet_incremental",
    "carregar_termos_busca",
]

PASTA_SITE = Path(__file__).resolve().parent

PRODUCT_COLUMNS = [
    "pid", "marketplace_id", "marketplace", "titulo", "link",
    "codigo_anatel", "codigo_anatel_principal", "marca", "preco",
    "status", "motivo_validacao", "motivo_irregularidade", "warning",
    "modelo", "modelo_alfanumerico", "modelo_decisivo", "nome_comercial",
    "nome_comercial_base", "nome_comercial_confere_base", "classificacao",
    "evidencia_mini", "dimensoes_encontradas", "codigo_confere_base",
    "marca_confere_base", "modelo_confere_base", "motivo_anatel",
    "data_hora_captura", "data_hora_captura_iso", "referencia_captura",
    "pasta_saida_execucao", "caminho_saida_execucao", "print_path"
]

COMMENT_COLUMNS = _saida.COMMENT_COLUMNS

COLUNAS_NUMERICAS = {"comentario_ordem"}


def criar_pastas_saida(base: str | Path | None = None) -> Path:
    return _saida.criar_pastas_saida(
        PASTA_SITE,
        base,
        nome_padrao="Saidas_carrefour-%d_%m-%H_%M",
        subpastas_prints=("irregulares", "suspeitos", "nao_classificados"),
    )


def preparar_dataframe(linhas: list[dict[str, Any]], colunas_base: list[str]):
    return _saida.preparar_dataframe(linhas, colunas_base, COLUNAS_NUMERICAS)


def salvar_parquet_incremental(
    pasta_saida: Path,
    produtos: list[dict[str, Any]],
    comentarios: list[dict[str, Any]],
) -> None:
    preparar_dataframe(produtos, PRODUCT_COLUMNS).to_parquet(
        pasta_saida / "products.parquet", index=False
    )
    preparar_dataframe(comentarios, COMMENT_COLUMNS).to_parquet(
        pasta_saida / "comentarios.parquet", index=False
    )


def carregar_termos_busca(caminho_txt: str) -> list[str]:
    caminho = Path(caminho_txt)
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo TXT não encontrado: {caminho_txt}")
    termos = [
        linha.strip()
        for linha in caminho.read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.startswith("#")
    ]
    if not termos:
        raise ValueError("O arquivo TXT não possui termos de busca válidos.")
    return termos
