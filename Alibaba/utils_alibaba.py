# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urljoin, urlsplit, urlunsplit

from core.logs import bloco, log, secao
from core.saida import criar_pastas_saida, gerar_id, metadados_captura, preparar_dataframe
from core.texto import normalizar_chave, normalizar_texto

# Reexportados para os demais módulos deste site.
__all__ = [
    "BASE_URL_ALIBABA",
    "PRODUCT_COLUMNS",
    "COMMENT_COLUMNS",
    "arquivo_seguro",
    "bloco",
    "criar_pastas_saida_alibaba",
    "gerar_id",
    "ler_termos_txt",
    "limpar_url",
    "log",
    "metadados_captura",
    "montar_url_busca",
    "normalizar_chave",
    "normalizar_texto",
    "salvar_parquet_incremental",
    "secao",
]


BASE_URL_ALIBABA = "https://www.alibaba.com"

# Adicionado colunas de nome_comercial conforme solicitado no PDF
PRODUCT_COLUMNS = [
    "pid", "marketplace_id", "titulo", "link", "codigo_anatel", "marca", "preco",
    "status", "motivo_validacao", "motivo_irregularidade", "warning", "modelo",
    "nome_comercial", "modelo_alfanumerico", "modelo_decisivo", "classificacao", "evidencia_mini",
    "dimensoes_encontradas", "codigo_confere_base", "marca_confere_base",
    "modelo_confere_base", "nome_comercial_confere_base", "motivo_anatel", "data_hora_captura"
]

COMMENT_COLUMNS = [
    "pid", "marketplace_id", "url", "link", "titulo", "name", "comentario_ordem",
    "comment", "comentario", "created_at", "query_busca", "classificacao", "status",
    "status_validacao", "codigo_anatel_principal", "anatel_number", "marca", "brand",
    "modelo", "nome_comercial", "data_hora_captura", "data_hora_captura_iso", "referencia_captura",
    "pasta_saida_execucao", "caminho_saida_execucao"
]

def limpar_url(url: str) -> str:
    if not url: return ""
    url = url.strip()
    if url.startswith("//"): url = "https:" + url
    if url.startswith("/"): url = urljoin(BASE_URL_ALIBABA, url)
    partes = urlsplit(url)
    return urlunsplit((partes.scheme or "https", partes.netloc, partes.path, "", ""))

def montar_url_busca(termo: str, pagina: int = 1) -> str:
    termo_q = quote_plus(termo)
    return f"{BASE_URL_ALIBABA}/trade/search?fsb=y&IndexArea=product_en&SearchText={termo_q}&page={pagina}"

def arquivo_seguro(valor: Any, limite: int = 110) -> str:
    texto = unicodedata.normalize("NFKD", str(valor or "arquivo"))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", texto)
    return re.sub(r"\s+", "_", texto).strip("._ ")[:limite] or "arquivo"

def ler_termos_txt(caminho: str | Path) -> list[str]:
    arquivo = Path(caminho).expanduser().resolve()
    if not arquivo.is_file(): raise FileNotFoundError(f"TXT não encontrado: {arquivo}")
    termos, vistos = [], set()
    for linha in arquivo.read_text(encoding="utf-8-sig").splitlines():
        termo = linha.strip()
        if not termo or termo.startswith("#"): continue
        chave = normalizar_texto(termo)
        if chave not in vistos:
            vistos.add(chave)
            termos.append(termo)
    if not termos: raise ValueError(f"Nenhum termo válido em: {arquivo}")
    return termos

def criar_pastas_saida_alibaba(base: str | Path | None = None) -> Path:
    return criar_pastas_saida(
        Path(__file__).resolve().parent,
        base,
        nome_padrao="Saidas_alibaba_%d-%m_%H-%M",
        subpastas_prints=("irregulares", "suspeitos", "nao_classificados"),
    )

def salvar_parquet_incremental(pasta_saida: Path, produtos: list[dict[str, Any]], comentarios: list[dict[str, Any]]) -> None:
    preparar_dataframe(produtos, PRODUCT_COLUMNS).to_parquet(pasta_saida / "products.parquet", index=False)
    preparar_dataframe(comentarios, COMMENT_COLUMNS).to_parquet(pasta_saida / "comments.parquet", index=False)