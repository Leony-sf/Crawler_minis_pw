"""Base de produtos homologados da Anatel e a regra padrão de conferência.

O que está aqui é comum a todos os sites:

- normalização do código de homologação;
- leitura do CSV e localização das colunas;
- a classe BaseAnatel e a leitura de uma linha da base (RegistroBase);
- comparadores de texto reutilizáveis;
- a regra padrão de conferência (usada por Mercado Livre, Temu e Americanas).

Sites com critérios próprios (aliases de marca, modelo estrito, outros
status) mantêm a sua `analisar_situacao_anatel` no próprio base_anatel.py,
montada com as peças deste módulo.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pandas as pd

from core.logs import log
from core.texto import normalizar_chave, normalizar_texto

COLUNA_CODIGO_NORMALIZADO = "codigo_anatel_normalizado"


# ---------------------------------------------------------------------------
# Código de homologação
# ---------------------------------------------------------------------------

def normalizar_codigo_anatel(valor: Any) -> str:
    """Devolve o código com 12 dígitos (ou vazio).

    Aceita notação científica vinda do Excel (1.2345E+11) e o sufixo ".0".
    """
    texto = str(valor or "").strip().replace("\xa0", " ")
    if not texto:
        return ""

    decimal = texto.replace(",", ".")
    if "e+" in decimal.lower() or "e-" in decimal.lower():
        try:
            texto = format(Decimal(decimal), "f")
        except InvalidOperation:
            pass

    if re.fullmatch(r"\d+\.0+", texto):
        texto = texto.split(".", 1)[0]

    digitos = re.sub(r"\D", "", texto)
    if not digitos:
        return ""
    if len(digitos) < 12:
        return digitos.zfill(12)
    return digitos[-12:]


# ---------------------------------------------------------------------------
# Leitura do CSV e localização de colunas
# ---------------------------------------------------------------------------

def ler_csv_anatel(caminho: str | Path) -> pd.DataFrame:
    """Lê o CSV testando separador e codificação.

    Uma leitura que resulta em uma única coluna é tratada como separador
    errado e a próxima combinação é tentada.
    """
    path = Path(caminho).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Base Anatel não encontrada: {path}")

    tentativas = [
        {"sep": ";", "encoding": "utf-8-sig"},
        {"sep": ";", "encoding": "latin1"},
        {"sep": ",", "encoding": "utf-8-sig"},
        {"sep": ",", "encoding": "latin1"},
    ]

    ultimo_erro: Exception | None = None
    uma_coluna: pd.DataFrame | None = None

    for kwargs in tentativas:
        try:
            df = pd.read_csv(
                path,
                dtype=str,
                keep_default_na=False,
                on_bad_lines="skip",
                **kwargs,
            )
        except Exception as exc:
            ultimo_erro = exc
            continue
        if len(df.columns) > 1:
            return df
        if uma_coluna is None:
            uma_coluna = df

    if uma_coluna is not None:
        return uma_coluna
    raise RuntimeError(f"Falha ao ler a base Anatel: {ultimo_erro}")


def achar_coluna_exata(df: pd.DataFrame, nome_esperado: str) -> str:
    """Procura um cabeçalho pelo nome normalizado exato."""
    esperado = normalizar_chave(nome_esperado)
    for coluna in df.columns:
        if normalizar_chave(coluna) == esperado:
            return coluna
    return ""


def achar_coluna(df: pd.DataFrame, alternativas: list[list[str]] | tuple) -> str:
    """Primeira coluna cujo nome contém todos os termos de uma alternativa."""
    normalizadas = {coluna: normalizar_chave(coluna) for coluna in df.columns}
    for termos in alternativas:
        termos_norm = [normalizar_chave(termo) for termo in termos]
        for coluna, chave in normalizadas.items():
            if all(termo in chave for termo in termos_norm):
                return coluna
    return ""


@dataclass(frozen=True)
class RegraColuna:
    """Como encontrar uma coluna: primeiro pelo nome exato, depois por termos."""

    exata: str = ""
    aproximadas: tuple[tuple[str, ...], ...] = ()

    def localizar(self, df: pd.DataFrame) -> str:
        coluna = achar_coluna_exata(df, self.exata) if self.exata else ""
        if not coluna and self.aproximadas:
            coluna = achar_coluna(df, self.aproximadas)
        return coluna


COLUNA_CODIGO = RegraColuna(aproximadas=(
    ("numero", "homolog"),
    ("codigo", "anatel"),
    ("homologacao",),
    ("homolog",),
))
COLUNA_FABRICANTE = RegraColuna(aproximadas=(
    ("nome", "fabricante"),
    ("fabricante",),
    ("marca",),
))
COLUNA_MODELO = RegraColuna(exata="Modelo")
COLUNA_NOME_COMERCIAL = RegraColuna(exata="Nome Comercial")
COLUNA_SITUACAO = RegraColuna(exata="Situação do Requerimento")


# ---------------------------------------------------------------------------
# Base carregada
# ---------------------------------------------------------------------------

@dataclass
class BaseAnatel:
    dataframe: pd.DataFrame
    coluna_codigo: str
    coluna_fabricante: str = ""
    coluna_modelo: str = ""
    coluna_nome_comercial: str = ""
    coluna_situacao_requerimento: str = ""

    def buscar_codigo_exato(self, codigo: str) -> pd.DataFrame:
        codigo_norm = normalizar_codigo_anatel(codigo)
        if not codigo_norm or self.dataframe.empty:
            return self.dataframe.iloc[0:0]
        return self.dataframe[
            self.dataframe[COLUNA_CODIGO_NORMALIZADO] == codigo_norm
        ]

    def buscar_prefixo(self, codigo: str, tamanho: int = 5) -> pd.DataFrame:
        codigo_norm = normalizar_codigo_anatel(codigo)
        if not codigo_norm or self.dataframe.empty:
            return self.dataframe.iloc[0:0]
        return self.dataframe[
            self.dataframe[COLUNA_CODIGO_NORMALIZADO].str.startswith(
                codigo_norm[:tamanho]
            )
        ]


def montar_base_anatel(
    df: pd.DataFrame,
    *,
    codigo: RegraColuna = COLUNA_CODIGO,
    fabricante: RegraColuna = COLUNA_FABRICANTE,
    modelo: RegraColuna = COLUNA_MODELO,
    nome_comercial: RegraColuna = COLUNA_NOME_COMERCIAL,
    situacao: RegraColuna = COLUNA_SITUACAO,
    exigir_situacao: bool = True,
) -> BaseAnatel:
    """Localiza as colunas, normaliza os códigos e remove duplicados."""
    if df.empty:
        raise ValueError("A base Anatel está vazia.")

    coluna_codigo = codigo.localizar(df)
    if not coluna_codigo:
        raise ValueError(
            "Não foi encontrada coluna de homologação. "
            f"Colunas disponíveis: {list(df.columns)}"
        )

    coluna_situacao = situacao.localizar(df)
    if exigir_situacao and not coluna_situacao:
        raise ValueError(
            "A coluna EXATA 'Situação do Requerimento' não foi encontrada. "
            "A coluna 'Código de Situação do Requerimento' não será usada."
        )

    base = df.copy()
    base[COLUNA_CODIGO_NORMALIZADO] = base[coluna_codigo].map(
        normalizar_codigo_anatel
    )
    base = base[base[COLUNA_CODIGO_NORMALIZADO].astype(str).str.len() == 12].copy()
    base = base.drop_duplicates(subset=[COLUNA_CODIGO_NORMALIZADO], keep="first")

    log("base anatel", f"Registros válidos carregados: {len(base)}")
    return BaseAnatel(
        dataframe=base,
        coluna_codigo=coluna_codigo,
        coluna_fabricante=fabricante.localizar(df),
        coluna_modelo=modelo.localizar(df),
        coluna_nome_comercial=nome_comercial.localizar(df),
        coluna_situacao_requerimento=coluna_situacao,
    )


def carregar_base_anatel(
    caminho: str | Path | None,
    **regras: Any,
) -> BaseAnatel | None:
    """Lê o CSV e monta a base. Sem caminho, devolve None com um aviso.

    `regras` são repassadas a montar_base_anatel (colunas e exigir_situacao).
    """
    if not caminho:
        log(
            "base anatel",
            "Base não informada; a conformidade Anatel não poderá ser confirmada.",
            nivel="AVISO",
        )
        return None
    return montar_base_anatel(ler_csv_anatel(caminho), **regras)


# ---------------------------------------------------------------------------
# Peças para montar uma regra de conferência
# ---------------------------------------------------------------------------

def normalizar_situacao_requerimento(valor: Any) -> str:
    texto = normalizar_texto(valor)
    if "cancelad" in texto:
        return "CANCELADA"
    if "suspens" in texto:
        return "SUSPENSA"
    if "emitid" in texto:
        return "EMITIDA"
    if not texto:
        return "NAO_INFORMADA"
    return "OUTRA"


@dataclass
class RegistroBase:
    """Os campos de uma linha da base que entram na conferência."""

    codigo: str
    fabricante: str
    modelo: str
    nome_comercial: str
    situacao: str
    situacao_normalizada: str

    @classmethod
    def da_linha(cls, base: BaseAnatel, linha: pd.Series) -> "RegistroBase":
        def campo(coluna: str) -> str:
            return str(linha.get(coluna) or "") if coluna else ""

        situacao = str(linha.get(base.coluna_situacao_requerimento) or "")
        return cls(
            codigo=str(linha.get(COLUNA_CODIGO_NORMALIZADO) or ""),
            fabricante=campo(base.coluna_fabricante),
            modelo=campo(base.coluna_modelo),
            nome_comercial=campo(base.coluna_nome_comercial),
            situacao=situacao,
            situacao_normalizada=normalizar_situacao_requerimento(situacao),
        )

    def campos_resultado(self) -> dict[str, str]:
        """Campos do resultado que vêm da base quando o código foi localizado."""
        return {
            "codigo_base": self.codigo,
            "codigo_confere_base": "SIM",
            "fabricante_base": self.fabricante,
            "modelo_base": self.modelo,
            "nome_comercial_base": self.nome_comercial,
            "situacao_requerimento_base": self.situacao,
            "situacao_requerimento_normalizada": self.situacao_normalizada,
            "requerimento_emitido": sim_nao(self.situacao_normalizada == "EMITIDA"),
        }


def resultado_inicial(
    codigo: Any,
    motivo_sem_codigo: str = "Código Anatel não localizado no anúncio.",
) -> dict[str, str]:
    """Resultado de partida: nada conferido."""
    return {
        "codigo_anatel": str(codigo or ""),
        "codigo_anatel_normalizado": normalizar_codigo_anatel(codigo),
        "codigo_base": "",
        "codigo_confere_base": "NAO",
        "marca_confere_base": "NAO",
        "modelo_confere_base": "NAO",
        "nome_comercial_confere_base": "NAO",
        "situacao_requerimento_base": "",
        "situacao_requerimento_normalizada": "NAO_INFORMADA",
        "requerimento_emitido": "NAO",
        "anatel_em_ordem": "NAO",
        "situacao_anatel": "NAO_INFORMADO",
        "motivo_anatel": motivo_sem_codigo,
        "fabricante_base": "",
        "modelo_base": "",
        "nome_comercial_base": "",
    }


def sim_nao(valor: bool) -> str:
    return "SIM" if valor else "NAO"


def texto_compativel(anuncio: str, base: str) -> bool:
    """Iguais, ou um contido no outro, após normalizar."""
    a = normalizar_texto(anuncio)
    b = normalizar_texto(base)
    if not a or not b:
        return False
    return a == b or a in b or b in a


def texto_igual(anuncio: str, base: str) -> bool:
    """Iguais após normalizar (e ambos preenchidos)."""
    a = normalizar_texto(anuncio)
    b = normalizar_texto(base)
    return bool(a) and bool(b) and a == b


def normalizar_nome_comercial(texto: str) -> str:
    """Equivalências controladas: 'pro plus' = 'pro+', '5 g' = '5g', '4 g' = '4g'."""
    t = normalizar_texto(texto)
    if not t:
        return ""
    return t.replace("pro plus", "pro+").replace("5 g", "5g").replace("4 g", "4g")


# ---------------------------------------------------------------------------
# Regra padrão (Mercado Livre, Temu, Americanas)
# ---------------------------------------------------------------------------

def analisar_situacao_anatel(
    codigo: str,
    marca: str,
    modelo_tecnico: str,
    nome_comercial: str,
    base: BaseAnatel | None,
) -> dict[str, str]:
    """Confere o anúncio com a base.

    REGULAR   requerimento Emitido e código, marca, modelo e nome comercial conferem;
    IRREGULAR código ausente da base, ou homologação suspensa/cancelada;
    REVISAR   situação não reconhecida ou alguma divergência de dados.
    """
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

    marca_confere = texto_compativel(marca, registro.fabricante)
    modelo_confere = texto_compativel(modelo_tecnico, registro.modelo)

    nc_anuncio = normalizar_nome_comercial(nome_comercial)
    nc_base = normalizar_nome_comercial(registro.nome_comercial)
    if nc_anuncio and nc_base:
        nome_comercial_confere = nc_anuncio in nc_base or nc_base in nc_anuncio
    else:
        nome_comercial_confere = not nc_base

    resultado.update({
        "marca_confere_base": sim_nao(marca_confere),
        "modelo_confere_base": sim_nao(modelo_confere),
        "nome_comercial_confere_base": sim_nao(nome_comercial_confere),
    })

    divergencias: list[str] = []

    if not marca:
        divergencias.append("marca não capturada no anúncio")
    elif not registro.fabricante:
        divergencias.append("marca/fabricante ausente na base")
    elif not marca_confere:
        divergencias.append("marca do anúncio diferente da base")

    if not modelo_tecnico:
        divergencias.append("modelo técnico não capturado no anúncio")
    elif not registro.modelo:
        divergencias.append("modelo técnico ausente na base")
    elif not modelo_confere:
        divergencias.append("modelo técnico do anúncio diferente da base")

    if nome_comercial and registro.nome_comercial and not nome_comercial_confere:
        divergencias.append("nome comercial do anúncio diferente da base")

    if registro.situacao_normalizada in {"CANCELADA", "SUSPENSA"}:
        resultado.update({
            "situacao_anatel": "IRREGULAR",
            "motivo_anatel": (
                "Código exato localizado. Situação do Requerimento: "
                f"'{registro.situacao}'. "
                "Homologação suspensa ou cancelada não é válida."
            ),
        })
        return resultado

    if registro.situacao_normalizada != "EMITIDA":
        resultado.update({
            "situacao_anatel": "REVISAR",
            "motivo_anatel": (
                "Código exato localizado, mas a coluna "
                "'Situação do Requerimento' contém um valor não reconhecido: "
                f"'{registro.situacao or 'não informado'}'."
            ),
        })
        return resultado

    if divergencias:
        resultado.update({
            "situacao_anatel": "REVISAR",
            "motivo_anatel": (
                "Homologação Emitida e código exato localizado, porém "
                + "; ".join(divergencias)
                + "."
            ),
        })
        return resultado

    resultado.update({
        "anatel_em_ordem": "SIM",
        "situacao_anatel": "REGULAR",
        "motivo_anatel": (
            "Homologação Emitida; código, marca/fabricante, modelo técnico "
            "e nome comercial do anúncio conferem com a base."
        ),
    })
    return resultado
