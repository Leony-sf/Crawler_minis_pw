"""Análise de dimensões e classificação de mini celulares (limite 12,0 x 5,5 cm).

Antes ficava em Mercado_livre/classificacao_ml.py (com uma cópia no Temu).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from core.texto import normalizar_texto


LIMITE_ALTURA_CM = 12.0
LIMITE_LARGURA_CM = 5.5

TERMOS_TELEFONIA = {
    "telefone celular",
    "celular",
    "mini celular",
    "mini phone",
    "micro celular",
    "phone",
    "dual sim",
    "dois chips",
    "2 chips",
    "sim card",
    "cartao sim",
    "chip gsm",
    "gsm",
    "imei",
    "sms",
    "faz chamadas",
    "realiza chamadas",
    "chamada de voz",
    "rede 2g",
    "rede 3g",
    "rede 4g",
    "lte",
    "bluetooth dialer",
    "discador bluetooth",
}

TERMOS_MINI_FORTES = {
    "mini celular",
    "mini phone",
    "micro celular",
    "smallest phone",
    "tiny phone",
    "telefone gsm pequeno",
    "telefone cartao",
    "card phone",
    "ponto eletronico celular",
    "celular caneta",
    "celular batom",
    "celular isqueiro",
    "celular chaveiro",
    "celular chave de carro",
}

MODELOS_CONHECIDOS = {
    "bm10",
    "bm20",
    "bm30",
    "bm50",
    "bm70",
    "bm90",
    "bm100",
    "bm200",
    "bm310",
    "bt11",
    "bt22",
    "b25",
    "b30",
    "b68",
    "cat b68",
    "j8",
    "j9",
    "j10",
    "k10",
    "k33",
    "k66",
    "soyes",
    "melrose",
    "long cz",
    "zanco",
    "l8star",
    "anica",
    "i17 pro",
    "i17 pro max",
}

# A detecção de acessórios é feita somente no título do anúncio.
# Isso impede que textos de recomendações, kits ou seções da página façam
# um telefone real ser descartado como "fone bluetooth".
# A detecção de acessórios é feita somente no título do anúncio.
PADROES_FORA_ESCOPO_TITULO = [
    # Acessórios no início do título (agora aceita "Kit", "Lote", numerais, etc.)
    r"^\s*(?:(?:kit|lote|pacote)\s+)?(?:de\s+)?(?:\d+\s+)?(capa|capinha|case|pelicula|vidro|protetor de tela)\b",
    r"^\s*(?:(?:kit|lote|pacote)\s+)?(?:de\s+)?(?:\d+\s+)?(carregador|cabo|fonte|adaptador|suporte|tripe)\b",
    r"^\s*(?:(?:kit|lote|pacote)\s+)?(?:de\s+)?(?:\d+\s+)?(bateria|display|tela|placa|conector|flex|gaveta|carcaca|tampa)\b",
    r"^\s*(?:(?:kit|lote|pacote)\s+)?(?:de\s+)?(?:\d+\s+)?(fone|headset|earbud|auricular|caixa de som|microfone)\b",
    r"^\s*(?:(?:kit|lote|pacote)\s+)?(?:de\s+)?(?:\d+\s+)?(miniatura|maquete|boneco|brinquedo)\b",
    r"^\s*(?:(?:kit|lote|pacote)\s+)?(?:de\s+)?(?:\d+\s+)?tablet\b",
    
    # Brinquedos, jogos e maquetes em qualquer lugar do título
    r"\b(brinquedo|aquaplay|mini game|jogo infantil|dummy|mockup|joguinho|prendas|de plastico|fake|falso)\b",
    
    # Acessórios genéricos explicitados por "para"
    r"\b(capa|capinha|pelicula|carregador|bateria|display|tela)\s+para\s+"
    r"(iphone|celular|smartphone|telefone)\b",
    
    # Termos gerais (smartwatches e áudio bluetooth) em qualquer lugar
    r"\b(smartwatch|relogio inteligente|pulseira inteligente|fone de ouvido|caixa de som)\b",
]

ROTULOS_DIMENSAO = {
    "dimensoes",
    "dimensao",
    "tamanho do produto",
    "medidas do produto",
    "medida do produto",
    "altura",
    "largura",
    "comprimento",
    "profundidade",
    "espessura",
}

ROTULOS_EXCLUIR = {
    "embalagem",
    "pacote",
    "caixa",
    "display",
    "tela",
    "screen",
    "diagonal",
    "monitor",
    "volume",
    "frete",
    "produto embalado",
}


@dataclass
class AnaliseDimensional:
    dimensoes_encontradas: str = "NAO"
    dimensoes_confiaveis: str = "NAO"
    dentro_limite_dimensional: str = "NAO_VERIFICADO"
    altura_cm: float | None = None
    largura_cm: float | None = None
    espessura_cm: float | None = None
    maior_dimensao_cm: float | None = None
    segunda_dimensao_cm: float | None = None
    evidencia_dimensoes: str = ""
    origem_dimensoes: str = ""
    motivo_dimensoes: str = "Dimensões corporais não localizadas."
    limite_altura_cm: float = LIMITE_ALTURA_CM
    limite_largura_cm: float = LIMITE_LARGURA_CM

    def para_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResultadoClassificacao:
    classificacao: str
    motivo_classificacao: str
    evidencia_telefonia: str = ""
    evidencia_mini: str = ""
    indicio_produto_telefonia: str = "NAO"
    fora_escopo_titulo: str = "NAO"
    motivo_fora_escopo: str = ""

    def para_dict(self) -> dict[str, Any]:
        return asdict(self)


def _primeiro_termo(texto: str, termos: set[str]) -> str:
    for termo in sorted(termos, key=len, reverse=True):
        if termo in texto:
            return termo
    return ""


def _numero(valor: str) -> float | None:
    texto = str(valor or "").strip().replace(" ", "")
    if not texto:
        return None

    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    else:
        texto = texto.replace(",", ".")

    try:
        return float(texto)
    except ValueError:
        return None


def _para_cm(valor: str, unidade: str | None) -> float | None:
    numero = _numero(valor)
    if numero is None:
        return None

    unidade_norm = normalizar_texto(unidade or "")
    if unidade_norm in {"mm", "milimetro", "milimetros"}:
        return numero / 10.0
    if unidade_norm in {"m", "metro", "metros"}:
        return numero * 100.0
    if unidade_norm in {
        "pol",
        "polegada",
        "polegadas",
        "in",
        "inch",
        "inches",
    }:
        return numero * 2.54
    return numero


def _contexto_valido(contexto: str) -> bool:
    texto = normalizar_texto(contexto)
    return not any(termo in texto for termo in ROTULOS_EXCLUIR)


def _inferir_unidade_sem_rotulo(valores: list[float]) -> str:
    if valores and max(valores) > 30 and max(valores) <= 300:
        return "mm"
    return "cm"


def _corrigir_escala_dimensional_suspeita(
    valores_convertidos: list[float],
    valores_brutos: list[float],
    unidades: list[str | None],
) -> tuple[list[float], bool]:
    if len(valores_convertidos) < 2 or len(valores_brutos) < 2:
        return valores_convertidos, False

    maior_convertida = max(valores_convertidos)
    brutos_ordenados = sorted(
        valores_brutos,
        reverse=True,
    )

    unidades_norm = [
        normalizar_texto(unidade or "")
        for unidade in unidades
        if unidade
    ]
    tem_mm = "mm" in unidades_norm

    escala_cm_plausivel = (
        4.0 <= brutos_ordenados[0] <= 30.0
        and brutos_ordenados[1] <= 15.0
    )

    if (
        tem_mm
        and maior_convertida < 4.0
        and escala_cm_plausivel
    ):
        return list(valores_brutos), True

    return valores_convertidos, False


def _extrair_multiplicacoes(
    texto: str,
    origem: str,
    prioridade: int,
) -> list[dict[str, Any]]:
    padrao = re.compile(
        r"(?P<a>\d{1,3}(?:[.,]\d+)?)\s*"
        r"(?P<ua>mm|cm|m|pol|polegadas?|in|inch(?:es)?)?"
        r"\s*(?:x|×|por)\s*"
        r"(?P<b>\d{1,3}(?:[.,]\d+)?)\s*"
        r"(?P<ub>mm|cm|m|pol|polegadas?|in|inch(?:es)?)?"
        r"(?:\s*(?:x|×|por)\s*"
        r"(?P<c>\d{1,3}(?:[.,]\d+)?)\s*"
        r"(?P<uc>mm|cm|m|pol|polegadas?|in|inch(?:es)?)?)?",
        flags=re.IGNORECASE,
    )

    candidatos: list[dict[str, Any]] = []

    for match in padrao.finditer(texto):
        contexto = texto[
            max(0, match.start() - 100):
            min(len(texto), match.end() + 100)
        ]
        contexto_norm = normalizar_texto(contexto)

        if not _contexto_valido(contexto):
            continue

        brutos = [
            match.group("a"),
            match.group("b"),
            match.group("c"),
        ]
        unidades = [
            match.group("ua"),
            match.group("ub"),
            match.group("uc"),
        ]
        numeros_brutos = [
            _numero(item)
            for item in brutos
            if item is not None
        ]
        numeros_brutos = [
            item for item in numeros_brutos
            if item is not None
        ]

        unidade_padrao = (
            match.group("uc")
            or match.group("ub")
            or match.group("ua")
            or _inferir_unidade_sem_rotulo(numeros_brutos)
        )

        valores: list[float] = []
        for bruto, unidade in zip(brutos, unidades):
            if bruto is None:
                continue
            convertido = _para_cm(bruto, unidade or unidade_padrao)
            if convertido is not None:
                valores.append(convertido)

        if len(valores) < 2:
            continue

        valores, escala_corrigida = (
            _corrigir_escala_dimensional_suspeita(
                valores,
                numeros_brutos,
                unidades,
            )
        )

        if any(valor <= 0 or valor > 80 for valor in valores):
            continue

        tem_rotulo = any(
            rotulo in contexto_norm
            for rotulo in ROTULOS_DIMENSAO
        )

        if origem == "descricao" and not tem_rotulo:
            continue

        ordenados = sorted(valores, reverse=True)
        candidatos.append({
            "valores": ordenados,
            "evidencia": " ".join(contexto.split()),
            "origem": (
                origem + " [escala reavaliada]"
                if escala_corrigida
                else origem
            ),
            "prioridade": prioridade - (1 if tem_rotulo else 0),
        })

    return candidatos


def _extrair_atributos_separados(
    atributos: dict[str, str],
) -> list[dict[str, Any]]:
    brutos: dict[str, dict[str, Any]] = {}

    for chave, valor in atributos.items():
        chave_norm = normalizar_texto(chave)
        if not _contexto_valido(chave_norm):
            continue

        tipo = ""
        if "altura" in chave_norm or "comprimento" in chave_norm:
            tipo = "altura"
        elif "largura" in chave_norm:
            tipo = "largura"
        elif "espessura" in chave_norm or "profundidade" in chave_norm:
            tipo = "espessura"

        if not tipo:
            continue

        match = re.search(
            r"(\d{1,3}(?:[.,]\d+)?)\s*"
            r"(mm|cm|m|pol|polegadas?|in|inch(?:es)?)?",
            str(valor),
            flags=re.IGNORECASE,
        )
        if not match:
            continue

        numero = _numero(match.group(1))
        if numero is None:
            continue

        brutos[tipo] = {
            "numero_texto": match.group(1),
            "numero": numero,
            "unidade": match.group(2),
            "evidencia": f"{chave}: {valor}",
        }

    if "altura" not in brutos or "largura" not in brutos:
        return []

    numeros_sem_unidade = [
        item["numero"]
        for item in brutos.values()
        if not item["unidade"]
    ]

    unidade_inferida = (
        _inferir_unidade_sem_rotulo(
            numeros_sem_unidade
        )
        if numeros_sem_unidade
        else ""
    )

    encontrados: dict[str, tuple[float, str]] = {}

    for tipo, item in brutos.items():
        unidade = (
            item["unidade"]
            or unidade_inferida
            or "cm"
        )

        convertido = _para_cm(
            item["numero_texto"],
            unidade,
        )

        if (
            convertido is None
            or convertido <= 0
            or convertido > 80
        ):
            continue

        encontrados[tipo] = (
            convertido,
            item["evidencia"],
        )

    if "altura" not in encontrados or "largura" not in encontrados:
        return []

    valores = [
        encontrados["altura"][0],
        encontrados["largura"][0],
    ]
    evidencias = [
        encontrados["altura"][1],
        encontrados["largura"][1],
    ]

    if "espessura" in encontrados:
        valores.append(
            encontrados["espessura"][0]
        )
        evidencias.append(
            encontrados["espessura"][1]
        )

    return [{
        "valores": sorted(
            valores,
            reverse=True,
        ),
        "evidencia": " | ".join(evidencias),
        "origem": "atributos_separados",
        "prioridade": -2,
    }]



def analisar_dimensoes_produto(
    dados: dict[str, Any],
) -> dict[str, Any]:
    atributos = dados.get("atributos") or {}
    if not isinstance(atributos, dict):
        atributos = {}

    candidatos: list[dict[str, Any]] = []
    candidatos.extend(_extrair_atributos_separados(atributos))

    for chave, valor in atributos.items():
        contexto = f"{chave}: {valor}"
        if not _contexto_valido(contexto):
            continue
        candidatos.extend(
            _extrair_multiplicacoes(
                contexto,
                origem=f"atributo:{chave}",
                prioridade=0,
            )
        )

    descricao = str(dados.get("descricao") or "")
    candidatos.extend(
        _extrair_multiplicacoes(
            descricao,
            origem="descricao",
            prioridade=3,
        )
    )

    if not candidatos:
        return AnaliseDimensional().para_dict()

    candidatos.sort(
        key=lambda item: (
            item["prioridade"],
            item["valores"][0],
            item["valores"][1],
        )
    )
    escolhido = candidatos[0]
    valores = escolhido["valores"]

    maior = valores[0]
    segunda = valores[1]
    espessura = valores[2] if len(valores) >= 3 else None
    dentro = (
        maior <= LIMITE_ALTURA_CM
        and segunda <= LIMITE_LARGURA_CM
    )

    return AnaliseDimensional(
        dimensoes_encontradas="SIM",
        dimensoes_confiaveis="SIM",
        dentro_limite_dimensional="SIM" if dentro else "NAO",
        altura_cm=maior,
        largura_cm=segunda,
        espessura_cm=espessura,
        maior_dimensao_cm=maior,
        segunda_dimensao_cm=segunda,
        evidencia_dimensoes=escolhido["evidencia"],
        origem_dimensoes=escolhido["origem"],
        motivo_dimensoes=(
            "Dimensões corporais dentro do limite de 12 × 5,5 cm."
            if dentro
            else "Dimensões corporais acima do limite de 12 × 5,5 cm."
        ),
    ).para_dict()


def _analisar_indicios(
    dados: dict[str, Any],
) -> dict[str, str]:
    titulo = normalizar_texto(dados.get("titulo") or "")
    descricao = normalizar_texto(dados.get("descricao") or "")
    atributos = dados.get("atributos") or {}
    if not isinstance(atributos, dict):
        atributos = {}

    atributos_texto = normalizar_texto(
        " | ".join(f"{chave}: {valor}" for chave, valor in atributos.items())
    )
    texto_produto = " | ".join([
        titulo,
        descricao,
        atributos_texto,
    ])

    fora_escopo = ""
    for padrao in PADROES_FORA_ESCOPO_TITULO:
        match = re.search(padrao, titulo, flags=re.IGNORECASE)
        if match:
            fora_escopo = match.group(0).strip()
            break

    evidencia_mini = (
        _primeiro_termo(texto_produto, TERMOS_MINI_FORTES)
        or _primeiro_termo(texto_produto, MODELOS_CONHECIDOS)
    )
    evidencia_telefonia = _primeiro_termo(
        texto_produto,
        TERMOS_TELEFONIA,
    )

    if evidencia_mini and not evidencia_telefonia:
        evidencia_telefonia = (
            "modelo/formato conhecido com histórico de telefonia"
        )

    return {
        "fora_escopo": "SIM" if fora_escopo else "NAO",
        "motivo_fora_escopo": fora_escopo,
        "evidencia_mini": evidencia_mini,
        "evidencia_telefonia": evidencia_telefonia,
        "tem_indicios": (
            "SIM"
            if evidencia_mini or evidencia_telefonia
            else "NAO"
        ),
    }


def classificar_produto(
    dados: dict[str, Any],
    analise_dimensional: dict[str, Any],
    analise_anatel: dict[str, Any],
) -> dict[str, Any]:
    """Classifica somente depois das dimensões e da conferência Anatel."""

    indicios = _analisar_indicios(dados)
    dimensoes_confiaveis = (
        analise_dimensional.get("dimensoes_confiaveis") == "SIM"
    )
    dentro_limite = (
        analise_dimensional.get("dentro_limite_dimensional") == "SIM"
    )
    anatel_em_ordem = (
        analise_anatel.get("anatel_em_ordem") == "SIM"
    )
    codigo_anatel = str(
        analise_anatel.get("codigo_anatel_normalizado") or ""
    ).strip()

    resultado = ResultadoClassificacao(
        classificacao="DESCARTADO",
        motivo_classificacao="",
        evidencia_telefonia=indicios["evidencia_telefonia"],
        evidencia_mini=indicios["evidencia_mini"],
        indicio_produto_telefonia=indicios["tem_indicios"],
        fora_escopo_titulo=indicios["fora_escopo"],
        motivo_fora_escopo=indicios["motivo_fora_escopo"],
    )

    if indicios["fora_escopo"] == "SIM":
        resultado.motivo_classificacao = (
            "Produto fora do escopo identificado pelo título: "
            f"{indicios['motivo_fora_escopo']}."
        )
        return resultado.para_dict()

    if not dimensoes_confiaveis:
        # Só classifica como suspeito se houver indício FORTE de mini celular
        if indicios["evidencia_mini"]:
            resultado.classificacao = "SUSPEITO"
            status_req = analise_anatel.get(
                "situacao_requerimento_normalizada"
            )
            complemento_anatel = ""
            if status_req in {"CANCELADA", "SUSPENSA"}:
                complemento_anatel = (
                    " Além disso, o código capturado aponta "
                    f"Homologação {status_req.lower()} na base Anatel."
                )
            resultado.motivo_classificacao = (
                "Há fortes indícios de mini celular (evidência mini), "
                "mas não foram localizadas dimensões corporais confiáveis."
                + complemento_anatel
            )
        else:
            resultado.classificacao = "DESCARTADO"
            resultado.motivo_classificacao = (
                "Sem dimensões confiáveis e sem evidências fortes de mini celular. "
                "Aparelho descartado por ser considerado um celular regular."
            )
        return resultado.para_dict()

    if not dentro_limite:
        resultado.classificacao = "DESCARTADO"
        resultado.motivo_classificacao = (
            "Dimensões corporais maiores que o limite de 12 × 5,5 cm; "
            "produto descartado do escopo de mini celulares."
        )
        return resultado.para_dict()

    if indicios["tem_indicios"] != "SIM":
        resultado.classificacao = "DESCARTADO"
        resultado.motivo_classificacao = (
            "Dimensões reduzidas encontradas, mas o anúncio não apresenta "
            "indícios suficientes de telefone celular."
        )
        return resultado.para_dict()

    status_requerimento = analise_anatel.get(
        "situacao_requerimento_normalizada"
    )
    if status_requerimento in {"CANCELADA", "SUSPENSA"}:
        resultado.classificacao = "IRREGULAR"
        situacao_original = (
            analise_anatel.get("situacao_requerimento_base")
            or f"Homologação {status_requerimento.lower()}"
        )
        resultado.motivo_classificacao = (
            "Dimensões dentro do limite de 12 × 5,5 cm e o código "
            f"capturado corresponde a '{situacao_original}' na base Anatel. "
            "Homologação cancelada ou suspensa torna o produto irregular."
        )
        return resultado.para_dict()

    if anatel_em_ordem:
        resultado.classificacao = "DESCARTADO"
        resultado.motivo_classificacao = (
            "Dimensões dentro do limite, porém o código Anatel, a marca, "
            "o modelo técnico e o nome comercial estão em conformidade com a base."
        )
        return resultado.para_dict()

    if not codigo_anatel:
        resultado.classificacao = "IRREGULAR"
        resultado.motivo_classificacao = (
            "Dimensões dentro do limite de 12 × 5,5 cm e código Anatel "
            "não localizado no anúncio."
        )
    else:
        resultado.classificacao = "NAO_CLASSIFICADO"
        resultado.motivo_classificacao = (
            "Dimensões dentro do limite de 12 × 5,5 cm, mas há divergências "
            "com a base Anatel (marca, modelo ou nome comercial) "
            "que não permitem concluir a regularidade com segurança."
        )

    return resultado.para_dict()