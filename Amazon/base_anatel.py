"""Base Anatel da Amazon.

A leitura da base fica em core/anatel.py; aqui ficam só as regras de
localização de colunas deste site. A regra de conferência da Amazon está
em extracao.py (analisar_situacao_anatel).
"""
from __future__ import annotations

from pathlib import Path

from core.anatel import (
    BaseAnatel,
    RegraColuna,
    carregar_base_anatel as _carregar_base,
    normalizar_codigo_anatel,
)

__all__ = ["BaseAnatel", "carregar_base_anatel", "normalizar_codigo_anatel"]

COLUNA_MODELO = RegraColuna(exata="Modelo", aproximadas=(("modelo",),))
COLUNA_NOME_COMERCIAL = RegraColuna(
    exata="Nome Comercial",
    aproximadas=(("nome", "comercial"),),
)


def carregar_base_anatel(caminho: str | Path | None, prefix_len: int = 5) -> BaseAnatel | None:
    # prefix_len é mantido por compatibilidade com quem já chama assim.
    return _carregar_base(
        caminho,
        modelo=COLUNA_MODELO,
        nome_comercial=COLUNA_NOME_COMERCIAL,
    )
