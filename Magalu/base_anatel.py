"""Regra de conferência Anatel do Magalu.

A leitura da base e as peças comuns ficam em core/anatel.py. Aqui ficam só
os critérios próprios deste site:

- marca: contida, ou equivalente por MARCAS_ALIASES;
- modelo: igual, ou o modelo da base contido no do anúncio;
- nome comercial: equivalências controladas, só exigido se a base tiver;
- divergência ou situação não reconhecida resultam em NAO_CLASSIFICADO.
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

MARCAS_ALIASES = {
    "xiaomi": ["xiaomi", "redmi", "poco", "pocophone"],
    "motorola": ["motorola", "lenovo"],
    "apple": ["apple"],
    "samsung": ["samsung"],
    "lg": ["lg"],
    "asus": ["asus", "rog"],
    "realme": ["realme"],
    "oppo": ["oppo"],
    "vivo": ["vivo"],
    "huawei": ["huawei"],
    "infinix": ["infinix", "positivo"],
    "multilaser": ["multilaser", "multi"],
}

COLUNA_MODELO = RegraColuna(aproximadas=(("modelo",), ("nome", "modelo")))
COLUNA_NOME_COMERCIAL = RegraColuna(aproximadas=(("nome", "comercial"), ("comercial",)))


def carregar_base_anatel(caminho: str | Path | None) -> BaseAnatel | None:
    return _carregar_base(
        caminho,
        modelo=COLUNA_MODELO,
        nome_comercial=COLUNA_NOME_COMERCIAL,
    )


def _marca_equivalente(marca_anuncio: str, marca_base: str) -> bool:
    ma = normalizar_texto(marca_anuncio)
    mb = normalizar_texto(marca_base)
    if not ma or not mb:
        return False
    if ma in mb or mb in ma:
        return True
    return any(
        any(al in ma for al in aliases) and any(al in mb for al in aliases)
        for aliases in MARCAS_ALIASES.values()
    )


def _modelo_estrito(modelo_anuncio: str, modelo_base: str) -> bool:
    ma = normalizar_texto(modelo_anuncio)
    mb = normalizar_texto(modelo_base)
    if not ma or not mb:
        return False
    return ma == mb or mb in ma


def _nome_comercial_equivalente(nome_anuncio: str, nome_base: str) -> bool:
    na = normalizar_texto(nome_anuncio)
    nb = normalizar_texto(nome_base)
    if not na or not nb:
        return False
    for de, para in [("pro plus", "pro+"), ("5g", "5 g"), ("4g", "4 g")]:
        na = na.replace(de, para)
        nb = nb.replace(de, para)
    return nb in na or na in nb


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
            "motivo_anatel": (
                "Código encontrado no anúncio, mas nenhuma base Anatel "
                "foi fornecida para a conferência."
            ),
        })
        return resultado

    encontrados = base.buscar_codigo_exato(codigo_norm)
    if encontrados.empty:
        resultado.update({
            "situacao_anatel": "IRREGULAR",
            "motivo_anatel": (
                "Código do anúncio não possui correspondência exata "
                "na base Anatel."
            ),
        })
        return resultado

    registro = RegistroBase.da_linha(base, encontrados.iloc[0])
    resultado.update(registro.campos_resultado())

    marca_confere = _marca_equivalente(marca, registro.fabricante)
    modelo_confere = _modelo_estrito(modelo, registro.modelo)
    nome_comercial_confere = (
        _nome_comercial_equivalente(nome_comercial, registro.nome_comercial)
        if registro.nome_comercial
        else True
    )

    resultado.update({
        "marca_confere_base": sim_nao(marca_confere),
        "modelo_confere_base": sim_nao(modelo_confere),
        "nome_comercial_confere_base": sim_nao(nome_comercial_confere),
    })

    divergencias: list[str] = []
    if not marca_confere:
        divergencias.append("marca do anúncio incompatível com a base")
    if not modelo_confere:
        divergencias.append("modelo técnico do anúncio incompatível com a base")
    if registro.nome_comercial and not nome_comercial_confere:
        divergencias.append("nome comercial do anúncio incompatível com a base")

    if registro.situacao_normalizada in {"CANCELADA", "SUSPENSA"}:
        resultado.update({
            "situacao_anatel": "IRREGULAR",
            "motivo_anatel": (
                f"Situação do Requerimento: '{registro.situacao}'. "
                "Homologação suspensa ou cancelada não é válida."
            ),
        })
        return resultado

    if registro.situacao_normalizada != "EMITIDA":
        resultado.update({
            "situacao_anatel": "NAO_CLASSIFICADO",
            "motivo_anatel": (
                "Situação do Requerimento não reconhecida ou pendente: "
                f"'{registro.situacao or 'não informado'}'."
            ),
        })
        return resultado

    if divergencias:
        resultado.update({
            "situacao_anatel": "NAO_CLASSIFICADO",
            "motivo_anatel": "Homologação Emitida, porém: " + "; ".join(divergencias) + ".",
        })
        return resultado

    resultado.update({
        "anatel_em_ordem": "SIM",
        "situacao_anatel": "REGULAR",
        "motivo_anatel": (
            "Homologação Emitida; código, marca, modelo e nome comercial "
            "do anúncio conferem com a base."
        ),
    })
    return resultado
