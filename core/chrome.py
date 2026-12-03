"""Conexão com um Chrome já aberto com --remote-debugging-port."""
from __future__ import annotations

from playwright.sync_api import BrowserContext

from core.logs import log


def conectar_chrome_existente(
    playwright,
    porta: int = 9225,
) -> BrowserContext:
    endereco = f"http://127.0.0.1:{porta}"

    log("chrome", f"Conectando ao Chrome já aberto em {endereco}...")

    try:
        navegador = playwright.chromium.connect_over_cdp(
            endereco,
            timeout=20000,
        )
    except Exception as exc:
        raise RuntimeError(
            "Não foi possível conectar ao Chrome. Abra o Chrome antes "
            f"com --remote-debugging-port={porta} e tente novamente. "
            f"Detalhe: {exc}"
        ) from exc

    if not navegador.contexts:
        raise RuntimeError(
            "O Chrome respondeu na porta de depuração, mas nenhum contexto "
            "de navegador foi encontrado."
        )

    contexto = navegador.contexts[0]

    log("chrome", "Chrome conectado via CDP: OK")
    log("chrome", "Navegador será mantido aberto ao final da execução.")
    return contexto
