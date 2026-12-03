"""Pastas de saída, identificadores, metadados de captura e gravação em Parquet."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from core.texto import normalizar_texto

# Esquema padrão de products.parquet (Mercado Livre, Temu, Magalu).
PRODUCT_COLUMNS = [
    "pid",
    "marketplace_id",
    "titulo",
    "link",
    "codigo_anatel",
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
]

# Esquema padrão de comments.parquet.
COMMENT_COLUMNS = [
    "pid",
    "marketplace_id",
    "url",
    "link",
    "titulo",
    "name",
    "comentario_ordem",
    "comment",
    "comentario",
    "created_at",
    "query_busca",
    "classificacao",
    "status",
    "status_validacao",
    "codigo_anatel_principal",
    "anatel_number",
    "marca",
    "brand",
    "modelo",
    "data_hora_captura",
    "data_hora_captura_iso",
    "referencia_captura",
    "pasta_saida_execucao",
    "caminho_saida_execucao",
]

COLUNAS_NUMERICAS_PADRAO = frozenset({
    "altura_cm",
    "largura_cm",
    "espessura_cm",
    "maior_dimensao_cm",
    "segunda_dimensao_cm",
    "limite_altura_cm",
    "limite_largura_cm",
    "total_comentarios",
    "comentario_ordem",
})


# ---------------------------------------------------------------------------
# Nomes e identificadores
# ---------------------------------------------------------------------------

def arquivo_seguro(valor: Any, limite: int = 110) -> str:
    """Texto utilizável como nome de arquivo no Windows."""
    texto = unicodedata.normalize("NFKD", str(valor or "arquivo"))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", texto)
    texto = re.sub(r"\s+", "_", texto).strip("._ ")
    return (texto or "arquivo")[:limite]


def gerar_id(*valores: Any) -> str:
    """Hash estável (16 caracteres) dos valores informados."""
    base = "||".join(str(valor or "") for valor in valores)
    return hashlib.sha1(base.encode("utf-8", errors="ignore")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Entrada e pastas
# ---------------------------------------------------------------------------

def ler_termos_txt(caminho: str | Path) -> list[str]:
    """Um termo por linha; ignora linhas vazias, comentários (#) e repetidos."""
    arquivo = Path(caminho).expanduser().resolve()
    if not arquivo.is_file():
        raise FileNotFoundError(f"Arquivo TXT não encontrado: {arquivo}")

    termos: list[str] = []
    vistos: set[str] = set()

    for linha in arquivo.read_text(encoding="utf-8-sig").splitlines():
        termo = linha.strip()
        if not termo or termo.startswith("#"):
            continue
        chave = normalizar_texto(termo)
        if chave in vistos:
            continue
        vistos.add(chave)
        termos.append(termo)

    if not termos:
        raise ValueError(f"Nenhum termo válido encontrado em: {arquivo}")
    return termos


def criar_pastas_saida(
    raiz: str | Path,
    base: str | Path | None = None,
    nome_padrao: str = "Saidas_%d-%m_%H-%M",
    subpastas_prints: Iterable[str] = ("irregulares", "suspeitos"),
) -> Path:
    """Cria a pasta da execução e as subpastas de prints.

    raiz     pasta do site; caminhos relativos em `base` partem daqui.
    base         pasta escolhida pelo usuário; sem ela, usa nome_padrao.
    nome_padrao  nome com códigos de data do strftime; se a pasta já
                 existir, ganha o sufixo _02, _03...
    """
    raiz = Path(raiz).resolve()

    if base:
        saida = Path(base).expanduser()
        if not saida.is_absolute():
            saida = raiz / saida
    else:
        nome_base = datetime.now().strftime(nome_padrao)
        saida = raiz / nome_base
        contador = 2
        while saida.exists():
            saida = raiz / f"{nome_base}_{contador:02d}"
            contador += 1

    saida = saida.resolve()
    for subpasta in subpastas_prints:
        (saida / "prints" / subpasta).mkdir(parents=True, exist_ok=True)
    return saida


def metadados_captura(
    pasta_saida: Path,
    momento: datetime | None = None,
) -> dict[str, str]:
    momento = momento or datetime.now().astimezone()
    return {
        "data_hora_captura": momento.strftime("%d/%m/%Y %H:%M:%S"),
        "data_hora_captura_iso": momento.isoformat(timespec="seconds"),
        "referencia_captura": (
            f"Produto capturado em {momento.strftime('%d/%m/%Y às %H:%M:%S')}"
        ),
        "pasta_saida_execucao": pasta_saida.name,
        "caminho_saida_execucao": str(pasta_saida.resolve()),
    }


# ---------------------------------------------------------------------------
# Parquet
# ---------------------------------------------------------------------------

def valor_para_parquet(valor: Any) -> Any:
    """Estruturas viram JSON; o resto passa direto."""
    if isinstance(valor, (dict, list, tuple, set)):
        return json.dumps(valor, ensure_ascii=False, sort_keys=True)
    return valor


def preparar_dataframe(
    linhas: list[dict[str, Any]],
    colunas_base: list[str],
    colunas_numericas: Iterable[str] = COLUNAS_NUMERICAS_PADRAO,
) -> pd.DataFrame:
    """Descarta linhas sem pid, fixa as colunas e os tipos (float64 ou string)."""
    numericas = set(colunas_numericas)
    linhas_validas = [
        {chave: valor_para_parquet(valor) for chave, valor in linha.items()}
        for linha in linhas
        if str(linha.get("pid") or "").strip()
    ]

    dataframe = pd.DataFrame(linhas_validas).reindex(columns=colunas_base)

    for coluna in dataframe.columns:
        if coluna in numericas:
            dataframe[coluna] = pd.to_numeric(
                dataframe[coluna], errors="coerce"
            ).astype("float64")
        else:
            dataframe[coluna] = (
                dataframe[coluna]
                .where(pd.notna(dataframe[coluna]), "")
                .astype("string")
            )
    return dataframe


def salvar_parquet_incremental(
    pasta_saida: Path,
    produtos: list[dict[str, Any]],
    comentarios: list[dict[str, Any]],
    colunas_produtos: list[str] = PRODUCT_COLUMNS,
    colunas_comentarios: list[str] = COMMENT_COLUMNS,
    colunas_numericas: Iterable[str] = COLUNAS_NUMERICAS_PADRAO,
) -> None:
    """Reescreve products.parquet e comments.parquet com tudo coletado até agora."""
    preparar_dataframe(produtos, colunas_produtos, colunas_numericas).to_parquet(
        pasta_saida / "products.parquet", index=False
    )
    preparar_dataframe(comentarios, colunas_comentarios, colunas_numericas).to_parquet(
        pasta_saida / "comments.parquet", index=False
    )
