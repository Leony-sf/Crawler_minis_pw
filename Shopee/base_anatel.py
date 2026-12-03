"""Regra de conferência Anatel da Shopee.

A leitura da base e as peças comuns ficam em core/anatel.py. Aqui ficam só
os critérios próprios deste site:

- marca com aliases (xiaomi/redmi/poco, razões sociais de Samsung, Motorola, Apple);
- nome comercial com equivalências controladas;
- situação diferente de Emitida resulta em REVISAR;
- marca divergente, ou modelo divergente, resulta em NAO_CLASSIFICADO.
"""
from __future__ import annotations

import re
from pathlib import Path

from core.anatel import (
    BaseAnatel,
    RegistroBase,
    RegraColuna,
    carregar_base_anatel as _carregar_base,
    normalizar_codigo_anatel,
    normalizar_nome_comercial,
    resultado_inicial,
    sim_nao,
    texto_compativel,
)
from core.texto import normalizar_texto

__all__ = [
    "BaseAnatel",
    "analisar_situacao_anatel",
    "carregar_base_anatel",
    "normalizar_codigo_anatel",
]

COLUNA_CODIGO = RegraColuna(aproximadas=(
    ("numero", "homolog"),
    ("codigo", "anatel"),
    ("homologacao",),
))
COLUNA_MODELO = RegraColuna(exata="Modelo", aproximadas=(("modelo",),))
COLUNA_NOME_COMERCIAL = RegraColuna(aproximadas=(("nome", "comercial"),))


def carregar_base_anatel(caminho: str | Path | None) -> BaseAnatel | None:
    return _carregar_base(
        caminho,
        codigo=COLUNA_CODIGO,
        modelo=COLUNA_MODELO,
        nome_comercial=COLUNA_NOME_COMERCIAL,
        exigir_situacao=False,
    )


def _tratar_aliases_marca(texto: str) -> str:
    t = normalizar_texto(texto)
    t = re.sub(r"\b(xiaomi|redmi|poco)\b", "mi", t)
    t = t.replace("samsung eletronica da amazonia ltda", "samsung")
    t = t.replace("samsung eletronica", "samsung")
    t = t.replace("motorola mobility", "motorola")
    t = t.replace("apple computer brasil", "apple")
    t = t.replace("apple computer", "apple")
    return t


def _compativel(a: str, b: str) -> bool:
    if not a or not b:
        return False
    return a == b or a in b or b in a


def _marca_compativel(anuncio: str, base: str) -> bool:
    return _compativel(_tratar_aliases_marca(anuncio), _tratar_aliases_marca(base))


def _nome_comercial_compativel(anuncio: str, base: str) -> bool:
    return _compativel(normalizar_nome_comercial(anuncio), normalizar_nome_comercial(base))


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
            "motivo_anatel": "Nenhuma base fornecida.",
        })
        return resultado

    encontrados = base.buscar_codigo_exato(codigo_norm)
    if encontrados.empty:
        resultado.update({
            "situacao_anatel": "IRREGULAR",
            "motivo_anatel": "Código não possui correspondência exata na base.",
        })
        return resultado

    registro = RegistroBase.da_linha(base, encontrados.iloc[0])
    resultado.update(registro.campos_resultado())

    marca_conf = _marca_compativel(marca, registro.fabricante)
    mod_conf = texto_compativel(modelo, registro.modelo)
    nc_conf = _nome_comercial_compativel(nome_comercial, registro.nome_comercial)

    resultado.update({
        "marca_confere_base": sim_nao(marca_conf),
        "modelo_confere_base": sim_nao(mod_conf),
        "nome_comercial_confere_base": sim_nao(nc_conf),
    })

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
            "situacao_anatel": "REVISAR",
            "motivo_anatel": "Homologação necessita revisão (status diferente de Emitida).",
        })
        return resultado

    if not marca_conf or (not mod_conf and not nc_conf):
        resultado.update({
            "situacao_anatel": "NAO_CLASSIFICADO",
            "motivo_anatel": (
                "Informações insuficientes ou divergentes "
                "(Marca, Modelo ou Nome Comercial não conferem)."
            ),
        })
        return resultado

    if not mod_conf:
        resultado.update({
            "situacao_anatel": "NAO_CLASSIFICADO",
            "motivo_anatel": (
                "Modelo estritamente técnico não confere com segurança na base, "
                "requer análise manual."
            ),
        })
        return resultado

    resultado.update({
        "anatel_em_ordem": "SIM",
        "situacao_anatel": "REGULAR",
        "motivo_anatel": "Homologação Emitida; dados do anúncio conferem estritamente com a base.",
    })
    return resultado
