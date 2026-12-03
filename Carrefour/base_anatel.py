"""Regra de conferência Anatel do Carrefour.

A leitura da base e as peças comuns ficam em core/anatel.py. Aqui ficam só
os critérios próprios deste site:

- marca: contida, ou mesma marca conhecida dos dois lados;
- modelo: exatamente igual (após normalizar);
- nome comercial: contido, com 'pro+' = 'pro plus' e '5 g' = '5g';
- sem base, código não verificado vira NAO_CLASSIFICADO;
- divergência ou situação diferente de Emitida resulta em NAO_CLASSIFICADO.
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
    texto_igual,
)
from core.texto import normalizar_texto

__all__ = [
    "BaseAnatel",
    "analisar_situacao_anatel",
    "carregar_base_anatel",
    "normalizar_codigo_anatel",
]

MARCAS_CONHECIDAS = ["apple", "samsung", "xiaomi", "motorola", "lg", "asus"]

COLUNA_MODELO = RegraColuna(exata="Modelo", aproximadas=(("modelo",),))
COLUNA_NOME_COMERCIAL = RegraColuna(aproximadas=(("nome", "comercial"),))


def carregar_base_anatel(caminho: str | Path | None) -> BaseAnatel | None:
    return _carregar_base(
        caminho,
        modelo=COLUNA_MODELO,
        nome_comercial=COLUNA_NOME_COMERCIAL,
        exigir_situacao=False,
    )


def _marca_compativel(anuncio: str, base: str) -> bool:
    a = normalizar_texto(anuncio)
    b = normalizar_texto(base)
    if not a or not b:
        return False
    if any(marca in a and marca in b for marca in MARCAS_CONHECIDAS):
        return True
    return a in b or b in a


def _nome_comercial_compativel(anuncio: str, base: str) -> bool:
    a = normalizar_texto(anuncio).replace("pro+", "pro plus").replace("5 g", "5g")
    b = normalizar_texto(base).replace("pro+", "pro plus").replace("5 g", "5g")
    if not a or not b:
        return False
    return a in b or b in a


def analisar_situacao_anatel(
    codigo: str,
    marca: str,
    modelo: str,
    nome_comercial: str,
    base: BaseAnatel | None,
) -> dict[str, str]:
    resultado = resultado_inicial(codigo, "Código Anatel não localizado.")
    codigo_norm = resultado["codigo_anatel_normalizado"]

    if not codigo_norm:
        return resultado
    if base is None:
        resultado.update({
            "situacao_anatel": "NAO_CLASSIFICADO",
            "motivo_anatel": "Base Anatel não fornecida.",
        })
        return resultado

    encontrados = base.buscar_codigo_exato(codigo_norm)
    if encontrados.empty:
        resultado.update({
            "situacao_anatel": "IRREGULAR",
            "motivo_anatel": "Código sem correspondência exata na base.",
        })
        return resultado

    registro = RegistroBase.da_linha(base, encontrados.iloc[0])
    marca_confere = _marca_compativel(marca, registro.fabricante)
    modelo_confere = texto_igual(modelo, registro.modelo)
    nome_comercial_confere = _nome_comercial_compativel(nome_comercial, registro.nome_comercial)

    resultado.update(registro.campos_resultado())
    resultado.update({
        "marca_confere_base": sim_nao(marca_confere),
        "modelo_confere_base": sim_nao(modelo_confere),
        "nome_comercial_confere_base": sim_nao(nome_comercial_confere),
    })

    if registro.situacao_normalizada in {"CANCELADA", "SUSPENSA"}:
        resultado.update({
            "situacao_anatel": "IRREGULAR",
            "motivo_anatel": "Homologação suspensa ou cancelada.",
        })
        return resultado

    divergencias = []
    if not marca_confere and marca:
        divergencias.append("marca divergente")
    if not modelo_confere and modelo:
        divergencias.append("modelo técnico divergente")
    if not nome_comercial_confere and nome_comercial:
        divergencias.append("nome comercial divergente")

    if divergencias or registro.situacao_normalizada != "EMITIDA":
        resultado.update({
            "situacao_anatel": "NAO_CLASSIFICADO",
            "motivo_anatel": (
                "Informações insuficientes ou divergentes para garantir "
                "regularidade (" + ", ".join(divergencias) + ")."
            ),
        })
        return resultado

    resultado.update({
        "anatel_em_ordem": "SIM",
        "situacao_anatel": "REGULAR",
        "motivo_anatel": "Tudo confere com a base Anatel.",
    })
    return resultado
