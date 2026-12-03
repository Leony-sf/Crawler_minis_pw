"""Montagem da linha do produto, prints de evidência e logs de auditoria.

Antes ficava dentro de Mercado_livre/crawler_playwright_ml.py, e o Temu
importava esse arquivo inteiro (de uma cópia) para usar estas funções.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

from core.logs import log
from core.saida import arquivo_seguro, gerar_id, metadados_captura


def salvar_print(
    page: Page,
    pasta_saida: Path,
    linha: dict[str, Any],
) -> str:
    classificacao = str(linha.get("classificacao") or "").upper()
    if classificacao not in {"IRREGULAR", "SUSPEITO", "NAO_CLASSIFICADO"}:
        return ""

    if classificacao == "IRREGULAR":
        subpasta = "irregulares"
    elif classificacao == "SUSPEITO":
        subpasta = "suspeitos"
    else:
        subpasta = "nao_classificados"

    pasta = pasta_saida / "prints" / subpasta
    pasta.mkdir(parents=True, exist_ok=True)

    identificador = linha.get("id_produto") or gerar_id(
        linha.get("titulo"),
        linha.get("url"),
    )
    nome = arquivo_seguro(
        f"{identificador}_{linha.get('titulo') or 'produto'}"
    )
    caminho = pasta / f"{nome}.png"

    try:
        page.screenshot(path=str(caminho), full_page=True)
        return str(caminho.resolve())
    except Exception as exc:
        log("print", f"Falha ao salvar evidência: {exc}", nivel="AVISO")
        return ""


def modelos_capturados(
    dados: dict[str, Any],
) -> list[str]:
    modelos: list[str] = []

    for campo in [
        "modelo",
        "modelo_detalhado",
        "modelo_alfanumerico",
        "numero_modelo",
    ]:
        valor = str(
            dados.get(campo) or ""
        ).strip()

        if valor and valor not in modelos:
            modelos.append(valor)

    return modelos


def modelo_decisivo(
    dados: dict[str, Any],
) -> tuple[str, str]:
    prioridades = [
        (
            "modelo_alfanumerico",
            "Modelo alfanumérico",
        ),
        ("modelo_detalhado", "Modelo detalhado"),
        ("numero_modelo", "Número do modelo"),
        ("modelo", "Modelo"),
    ]

    for campo, rotulo in prioridades:
        valor = str(
            dados.get(campo) or ""
        ).strip()

        if valor:
            return rotulo, valor

    return "", ""


def _valor_terminal(valor: Any, vazio: str = "NÃO LOCALIZADO") -> str:
    texto = str(valor or "").strip()
    return texto if texto else vazio


def _sim_nao_terminal(valor: Any) -> str:
    texto = str(valor or "").strip().upper()
    if texto == "SIM":
        return "SIM"
    if texto == "NAO_VERIFICADO":
        return "NÃO VERIFICADO"
    return "NÃO"


def _formatar_numero_cm(valor: Any) -> str:
    if valor in (None, ""):
        return ""
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return str(valor)
    texto = f"{numero:.2f}".rstrip("0").rstrip(".")
    return texto.replace(".", ",")


def _dimensoes_terminal(analise: dict[str, Any]) -> str:
    if analise.get("dimensoes_confiaveis") != "SIM":
        return "NÃO LOCALIZADAS"

    valores = [
        _formatar_numero_cm(analise.get("altura_cm")),
        _formatar_numero_cm(analise.get("largura_cm")),
        _formatar_numero_cm(analise.get("espessura_cm")),
    ]
    valores = [valor for valor in valores if valor]
    return " x ".join(valores) + " cm" if valores else "NÃO LOCALIZADAS"


def log_auditoria_dimensoes(analise: dict[str, Any]) -> None:
    produto = _dimensoes_terminal(analise)
    resultado = str(
        analise.get("dentro_limite_dimensional") or "NAO_VERIFICADO"
    ).upper()

    if resultado == "SIM":
        situacao = "DENTRO DO LIMITE"
    elif resultado == "NAO":
        situacao = "ACIMA DO LIMITE"
    else:
        situacao = "NÃO FOI POSSÍVEL VERIFICAR"

    log("dimensões", "Limite adotado : 12,0 x 5,5 cm")
    log("dimensões", f"Produto        : {produto}")
    log(
        "dimensões",
        "Origem         : "
        + _valor_terminal(
            analise.get("origem_dimensoes"),
            "não localizada",
        ),
    )
    log("dimensões", f"Resultado      : {situacao}")


def log_auditoria_anatel(
    dados: dict[str, Any],
    anatel: dict[str, Any],
    modelo_label: str,
    modelo_anuncio: str,
    nome_comercial_anuncio: str,
) -> None:
    log(
        "anatel",
        "Código         : anúncio="
        + _valor_terminal(dados.get("codigo_anatel_principal"))
        + " | base="
        + _valor_terminal(anatel.get("codigo_base"))
        + " | confere="
        + _sim_nao_terminal(anatel.get("codigo_confere_base")),
    )
    log(
        "anatel",
        "Situação Req.  : "
        + _valor_terminal(
            anatel.get("situacao_requerimento_base"),
            "NÃO LOCALIZADA",
        )
        + " | emitida="
        + _sim_nao_terminal(anatel.get("requerimento_emitido")),
    )
    log(
        "anatel",
        "Marca          : anúncio="
        + _valor_terminal(dados.get("marca"))
        + " | base="
        + _valor_terminal(anatel.get("fabricante_base"))
        + " | confere="
        + _sim_nao_terminal(anatel.get("marca_confere_base")),
    )
    log(
        "anatel",
        "Modelo         : anúncio="
        + _valor_terminal(modelo_anuncio)
        + f" ({modelo_label or 'campo não identificado'})"
        + " | base="
        + _valor_terminal(anatel.get("modelo_base"))
        + " | confere="
        + _sim_nao_terminal(anatel.get("modelo_confere_base")),
    )
    log(
        "anatel",
        "Nome Com.      : anúncio="
        + _valor_terminal(nome_comercial_anuncio)
        + " | base="
        + _valor_terminal(anatel.get("nome_comercial_base"))
        + " | confere="
        + _sim_nao_terminal(anatel.get("nome_comercial_confere_base")),
    )
    log(
        "anatel",
        "Resultado      : "
        + _valor_terminal(anatel.get("situacao_anatel"), "NÃO VERIFICADO")
        + " — "
        + _valor_terminal(anatel.get("motivo_anatel"), "sem motivo"),
    )


def log_auditoria_classificacao(linha: dict[str, Any]) -> None:
    log(
        "classificação",
        "Destino        : "
        + _valor_terminal(linha.get("classificacao"), "NÃO DEFINIDO"),
    )
    log(
        "classificação",
        "Motivo         : "
        + _valor_terminal(
            linha.get("motivo_classificacao"),
            "sem motivo registrado",
        ),
    )


def formatar_dimensoes_encontradas(
    classificacao: dict[str, Any],
) -> str:
    if classificacao.get("dimensoes_confiaveis") != "SIM":
        return "NAO ENCONTRADAS"

    valores: list[str] = []

    for campo in [
        "altura_cm",
        "largura_cm",
        "espessura_cm",
    ]:
        valor = classificacao.get(campo)
        if valor in (None, ""):
            continue

        try:
            numero = float(valor)
        except (TypeError, ValueError):
            continue

        texto = f"{numero:.2f}".rstrip("0").rstrip(".")
        valores.append(texto.replace(".", ","))

    if len(valores) < 2:
        return "ENCONTRADAS, MAS INCOMPLETAS"

    return " x ".join(valores) + " cm"


def linha_produto(
    dados: dict[str, Any],
    classificacao: dict[str, Any],
    anatel: dict[str, str],
    pasta_saida: Path,
    consulta: str,
    momento: datetime,
    marketplace_id: str = "2",
) -> dict[str, Any]:
    pid = gerar_id(
        dados.get("titulo"),
        dados.get("marca"),
        anatel.get(
            "codigo_anatel_normalizado"
        ),
        dados.get("url"),
    )

    modelos = modelos_capturados(dados)
    modelo_label, modelo_valor = modelo_decisivo(
        dados
    )

    classificacao_final = str(
        classificacao.get("classificacao") or ""
    ).upper()

    motivo_final = str(
        classificacao.get(
            "motivo_classificacao"
        ) or ""
    )

    if classificacao_final == "IRREGULAR":
        status_legado = "Irregular"
    elif classificacao_final == "SUSPEITO":
        status_legado = "Suspeito"
    elif classificacao_final == "NAO_CLASSIFICADO":
        status_legado = "Não Classificado"
    else:
        status_legado = "Descartado"

    linha: dict[str, Any] = {
        "pid": pid,
        "marketplace_id": marketplace_id,
        "name": dados.get("titulo", ""),
        "titulo": dados.get("titulo", ""),
        "link": dados.get("url", ""),
        "url": dados.get("url", ""),
        "anatel_number": anatel.get(
            "codigo_anatel_normalizado",
            "",
        ),
        "codigo_anatel_principal": dados.get(
            "codigo_anatel_principal",
            "",
        ),
        "brand": dados.get("marca", ""),
        "marca": dados.get("marca", ""),
        "price": dados.get("preco", ""),
        "preco": dados.get("preco", ""),
        "reviewers": "",
        "status": status_legado,
        "status_validacao": classificacao_final,
        "irregularity_reasons": (
            motivo_final
            if classificacao_final == "IRREGULAR"
            else ""
        ),
        "motivo_validacao": motivo_final,
        "warnings": (
            motivo_final
            if classificacao_final == "SUSPEITO"
            else anatel.get("motivo_anatel", "")
        ),
        "created_at": momento.strftime("%Y-%m-%d"),
        "modelo": dados.get("modelo", ""),
        "modelo_detalhado": dados.get(
            "modelo_detalhado",
            "",
        ),
        "modelo_alfanumerico": dados.get(
            "modelo_alfanumerico",
            "",
        ),
        "numero_modelo": dados.get(
            "numero_modelo",
            "",
        ),
        "modelo_decisivo_label": modelo_label,
        "modelo_decisivo": modelo_valor,
        "modelo_decisivo_partes_json": json.dumps(
            [
                parte
                for parte in re.split(
                    r"[\s/|,;:_-]+",
                    modelo_valor,
                )
                if parte
            ],
            ensure_ascii=False,
        ),
        "modelos_capturados_json": json.dumps(
            modelos,
            ensure_ascii=False,
        ),
        "fabricante": dados.get(
            "fabricante",
            "",
        ),
        "modo_match_base": anatel.get(
            "situacao_anatel",
            "",
        ),
        "query_busca": consulta,
        "descricao": dados.get("descricao", ""),
        "texto_pagina": dados.get(
            "texto_pagina",
            "",
        ),
        "atributos_json": json.dumps(
            dados.get("atributos") or {},
            ensure_ascii=False,
            sort_keys=True,
        ),
        "total_comentarios": len(
            dados.get("comentarios") or []
        ),
        "print_path": "",
    }

    linha.update(classificacao)
    linha.update(anatel)
    linha.update(
        metadados_captura(
            pasta_saida,
            momento,
        )
    )

    linha["codigo_anatel"] = (
        anatel.get("codigo_anatel_normalizado")
        or dados.get("codigo_anatel_principal")
        or ""
    )
    linha["motivo_irregularidade"] = (
        motivo_final
        if classificacao_final == "IRREGULAR"
        else ""
    )
    linha["warning"] = (
        motivo_final
        if classificacao_final == "SUSPEITO"
        else ""
    )
    linha["dimensoes_encontradas"] = (
        formatar_dimensoes_encontradas(classificacao)
    )

    return linha


def comentarios_para_linhas(
    produto: dict[str, Any],
    comentarios: list[str],
    marketplace_id: str = "2",
) -> list[dict[str, Any]]:
    linhas: list[dict[str, Any]] = []

    for ordem, comentario in enumerate(
        comentarios,
        start=1,
    ):
        linhas.append({
            "pid": produto.get("pid", ""),
            "marketplace_id": marketplace_id,
            "url": produto.get("url", ""),
            "link": produto.get("link", ""),
            "titulo": produto.get(
                "titulo",
                "",
            ),
            "name": produto.get("name", ""),
            "comentario_ordem": ordem,
            "comment": comentario,
            "comentario": comentario,
            "created_at": produto.get(
                "created_at",
                "",
            ),
            "query_busca": produto.get(
                "query_busca",
                "",
            ),
            "classificacao": produto.get(
                "classificacao",
                "",
            ),
            "status": produto.get("status", ""),
            "status_validacao": produto.get(
                "status_validacao",
                "",
            ),
            "codigo_anatel_principal": produto.get(
                "codigo_anatel_principal",
                "",
            ),
            "anatel_number": produto.get(
                "anatel_number",
                "",
            ),
            "marca": produto.get("marca", ""),
            "brand": produto.get("brand", ""),
            "modelo": produto.get("modelo", ""),
            "data_hora_captura": produto.get(
                "data_hora_captura",
                "",
            ),
            "data_hora_captura_iso": produto.get(
                "data_hora_captura_iso",
                "",
            ),
            "referencia_captura": produto.get(
                "referencia_captura",
                "",
            ),
            "pasta_saida_execucao": produto.get(
                "pasta_saida_execucao",
                "",
            ),
            "caminho_saida_execucao": produto.get(
                "caminho_saida_execucao",
                "",
            ),
        })

    return linhas
