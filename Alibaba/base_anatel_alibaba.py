# -*- coding: utf-8 -*-
"""Regra de conferência Anatel do Alibaba.

A leitura da base e as peças comuns ficam em core/anatel.py. Aqui ficam só
os critérios próprios deste site:

- marca: contida, ou equivalente por ALIASES_MARCA;
- modelo técnico: exatamente igual (após normalizar);
- nome comercial: equivalências 'plus' = '+';
- código fora da base, situação não reconhecida ou qualquer divergência
  resultam em "NÃO CLASSIFICADO" (revisão humana).
"""
from __future__ import annotations

from pathlib import Path

from core.anatel import (
    BaseAnatel,
    RegistroBase,
    RegraColuna,
    carregar_base_anatel as _carregar_base,
    normalizar_codigo_anatel,
    resultado_inicial,
    sim_nao,
)
from core.texto import normalizar_texto

__all__ = [
    "BaseAnatel",
    "analisar_situacao_anatel",
    "carregar_base_anatel",
    "normalizar_codigo_anatel",
]

ALIASES_MARCA = {
    "xiaomi": ["poco", "redmi", "xiaomi"],
    "apple": ["iphone", "apple"],
    "samsung": ["samsung", "galaxy"],
    "motorola": ["motorola", "moto"],
}

COLUNA_CODIGO = RegraColuna(aproximadas=(
    ("numero", "homolog"),
    ("codigo", "anatel"),
    ("homologacao",),
))
COLUNA_MODELO = RegraColuna(aproximadas=(("modelo", "tecnico"), ("modelo",)))
COLUNA_NOME_COMERCIAL = RegraColuna(aproximadas=(("nome", "comercial"),))


def carregar_base_anatel(caminho: str | Path | None) -> BaseAnatel | None:
    return _carregar_base(
        caminho,
        codigo=COLUNA_CODIGO,
        modelo=COLUNA_MODELO,
        nome_comercial=COLUNA_NOME_COMERCIAL,
        exigir_situacao=False,
    )


def _marca_equivalente(marca_anuncio: str, marca_base: str) -> bool:
    ma = normalizar_texto(marca_anuncio)
    mb = normalizar_texto(marca_base)
    if not ma or not mb:
        return False
    if ma == mb or ma in mb or mb in ma:
        return True
    return any(
        any(k in ma for k in chaves) and any(k in mb for k in chaves)
        for chaves in ALIASES_MARCA.values()
    )


def _nome_comercial_equivalente(nome_anuncio: str, nome_base: str) -> bool:
    na = normalizar_texto(nome_anuncio).replace("plus", "+").replace(" pro ", "pro")
    nb = normalizar_texto(nome_base).replace("plus", "+").replace(" pro ", "pro")
    if not na or not nb:
        return False
    return na == nb or na in nb or nb in na


def analisar_situacao_anatel(
    codigo: str,
    marca: str,
    modelo: str,
    nome_comercial: str,
    base: BaseAnatel | None,
) -> dict[str, str]:
    resultado = resultado_inicial(codigo)
    codigo_norm = resultado["codigo_anatel_normalizado"]

    if not codigo_norm:
        return resultado
    if base is None:
        resultado.update({
            "situacao_anatel": "NAO_VERIFICADO",
            "motivo_anatel": "Base Anatel não foi fornecida.",
        })
        return resultado

    encontrados = base.buscar_codigo_exato(codigo_norm)
    if encontrados.empty:
        resultado.update({
            "situacao_anatel": "NÃO CLASSIFICADO",
            "motivo_anatel": "Código sem correspondência na base. Requer revisão manual.",
        })
        return resultado

    registro = RegistroBase.da_linha(base, encontrados.iloc[0])

    marca_confere = _marca_equivalente(marca, registro.fabricante)
    modelo_confere = (
        normalizar_texto(modelo) == normalizar_texto(registro.modelo)
        if modelo and registro.modelo
        else False
    )
    nome_comercial_confere = _nome_comercial_equivalente(nome_comercial, registro.nome_comercial)

    resultado.update(registro.campos_resultado())
    resultado.update({
        "marca_confere_base": sim_nao(marca_confere),
        "modelo_confere_base": sim_nao(modelo_confere),
        "nome_comercial_confere_base": sim_nao(nome_comercial_confere),
    })

    divergencias = []
    if not marca:
        divergencias.append("marca não capturada")
    elif not registro.fabricante:
        divergencias.append("marca ausente na base")
    elif not marca_confere:
        divergencias.append("marca divergente")

    if not modelo:
        divergencias.append("modelo não capturado")
    elif not registro.modelo:
        divergencias.append("modelo técnico ausente na base")
    elif not modelo_confere:
        divergencias.append("modelo técnico divergente")

    if not nome_comercial:
        divergencias.append("nome comercial não capturado")
    elif not registro.nome_comercial:
        divergencias.append("nome comercial ausente na base")
    elif not nome_comercial_confere:
        divergencias.append("nome comercial divergente")

    if registro.situacao_normalizada in {"CANCELADA", "SUSPENSA"}:
        resultado.update({
            "situacao_anatel": "IRREGULAR",
            "motivo_anatel": f"Homologação {registro.situacao} não é válida.",
        })
        return resultado

    if registro.situacao_normalizada != "EMITIDA":
        resultado.update({
            "situacao_anatel": "NÃO CLASSIFICADO",
            "motivo_anatel": (
                f"Situação desconhecida: {registro.situacao}. "
                "Encaminhado para revisão."
            ),
        })
        return resultado

    if divergencias:
        resultado.update({
            "situacao_anatel": "NÃO CLASSIFICADO",
            "motivo_anatel": (
                "Homologação Emitida, porém: " + "; ".join(divergencias)
                + ". Necessária revisão humana."
            ),
        })
        return resultado

    resultado.update({
        "anatel_em_ordem": "SIM",
        "situacao_anatel": "REGULAR",
        "motivo_anatel": "Tudo confere com a base.",
    })
    return resultado
