# -*- coding: utf-8 -*-
"""Base Anatel da Americanas.

A regra de conferência é a padrão (core/anatel.py). Aqui fica só a carga
da base, que limpa a coluna de código antes de normalizar e mostra
informações de depuração.
"""
from __future__ import annotations

from core.anatel import (
    COLUNA_CODIGO,
    BaseAnatel,
    RegraColuna,
    analisar_situacao_anatel,
    ler_csv_anatel,
    montar_base_anatel,
    normalizar_codigo_anatel,
)

__all__ = [
    "BaseAnatel",
    "analisar_situacao_anatel",
    "carregar_base_anatel",
    "normalizar_codigo_anatel",
]

COLUNA_CODIGO_AMERICANAS = RegraColuna(
    exata="Número de Homologação",
    aproximadas=COLUNA_CODIGO.aproximadas,
)


def carregar_base_anatel(caminho_csv: str) -> BaseAnatel | None:
    if not caminho_csv:
        return None

    df = ler_csv_anatel(caminho_csv)
    print(f"[DEBUG ANATEL] CSV carregado com {len(df)} linhas.")

    coluna_codigo = COLUNA_CODIGO_AMERICANAS.localizar(df)
    print(f"[DEBUG ANATEL] Coluna de código detectada: '{coluna_codigo}'")
    if coluna_codigo:
        codigos = df[coluna_codigo].astype(str)
        codigos = codigos.str.replace(r"\.0$", "", regex=True)
        df[coluna_codigo] = codigos.str.replace(r"\D", "", regex=True)

    base = montar_base_anatel(df, codigo=COLUNA_CODIGO_AMERICANAS)
    print(
        "[DEBUG ANATEL] Coluna situação requerimento: "
        f"'{base.coluna_situacao_requerimento}'"
    )
    print(f"[DEBUG ANATEL] Registros válidos finais na base: {len(base.dataframe)}")
    return base
