"""Saída padronizada no terminal."""
from __future__ import annotations

from datetime import datetime


def secao(titulo: str) -> None:
    print("\n" + "=" * 72)
    print(str(titulo).upper())
    print("=" * 72)


def bloco(titulo: str) -> None:
    print("\n" + "-" * 72)
    print(str(titulo).upper())
    print("-" * 72)


def log(categoria: str, mensagem: str, nivel: str = "INFO") -> None:
    horario = datetime.now().strftime("%H:%M:%S")
    categoria_formatada = str(categoria or "geral").upper()[:16].ljust(16)
    nivel_formatado = str(nivel or "INFO").upper()[:7].ljust(7)
    print(f"[{horario}] [{nivel_formatado}] {categoria_formatada} {mensagem}")
