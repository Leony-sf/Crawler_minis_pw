"""Normalização de texto usada em comparações e chaves."""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable


def normalizar_texto(valor: Any) -> str:
    """Minúsculas, sem acentos e com espaços simples."""
    if valor is None:
        return ""
    texto = str(valor).replace("\xa0", " ").strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip()


def normalizar_chave(valor: Any) -> str:
    """Texto normalizado contendo apenas letras e dígitos."""
    return re.sub(r"[^a-z0-9]+", "", normalizar_texto(valor))


def remover_acentos(valor: Any) -> str:
    return normalizar_texto(valor)


def apenas_alnum(valor: Any) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "", str(valor or ""))


def juntar_textos(valores: Iterable[Any], separador: str = " | ") -> str:
    """Junta valores não vazios, sem repetir, preservando a ordem."""
    resultado: list[str] = []
    for valor in valores:
        texto = str(valor or "").strip()
        if texto and texto not in resultado:
            resultado.append(texto)
    return separador.join(resultado)
