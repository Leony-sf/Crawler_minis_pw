from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

from playwright.sync_api import Page, sync_playwright

from core.anatel import BaseAnatel, analisar_situacao_anatel
from core.chrome import conectar_chrome_existente
from core.logs import bloco, log, secao
from core.mini_celular import analisar_dimensoes_produto, classificar_produto
from core.relatorio import (
    comentarios_para_linhas,
    linha_produto,
    log_auditoria_anatel,
    log_auditoria_classificacao,
    log_auditoria_dimensoes,
    modelo_decisivo,
    salvar_print,
)
from core.saida import criar_pastas_saida, salvar_parquet_incremental
from extracao import extrair_produto, fechar_modais_leves

PASTA_SITE = Path(__file__).resolve().parent


def _url_busca(query: str, somente_internacional: bool = False) -> str:
    termo = quote_plus(query or "celular").replace("+", "-")
    url = f"https://lista.mercadolivre.com.br/{termo}"
    if somente_internacional:
        url += "_Filters_OMNI*COMPRA*INTERNACIONAL_NoIndex_True"
    return url


def _fechar_cookies(page: Page) -> None:
    for texto in ["Aceitar cookies", "Aceitar todos", "Entendi", "Concordo"]:
        try:
            botao = page.get_by_role(
                "button",
                name=texto,
                exact=False,
            ).first
            if botao.count() and botao.is_visible(timeout=700):
                botao.click(timeout=1500)
                page.wait_for_timeout(500)
                return
        except Exception:
            continue


def _abrir_busca(page: Page, url: str) -> None:
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2500)
    fechar_modais_leves(page)
    _fechar_cookies(page)

    try:
        page.wait_for_load_state("networkidle", timeout=12000)
    except Exception:
        pass


def _coletar_links_produtos(
    page: Page,
    max_scrolls: int = 16,
) -> list[str]:
    script = r"""
    () => {
      const saida = new Set();

      for (const ancora of document.querySelectorAll('a[href]')) {
        const href = (ancora.href || '').split('#')[0].trim();
        if (!href || !href.includes('mercadolivre.com.br')) continue;
        if (href.includes('/questions') || href.includes('/reviews')) continue;

        const pareceProduto =
          href.includes('/p/') ||
          href.includes('/up/') ||
          /\/MLB-?\d+/i.test(href) ||
          /\bMLBU?\d+\b/i.test(href);

        const parecePaginacao =
          href.includes('_Desde_') ||
          /seguinte|proxima|próxima|siguiente|next/i.test(
            ancora.innerText || ancora.textContent || ''
          );

        if (pareceProduto && !parecePaginacao) saida.add(href);
      }

      return Array.from(saida);
    }
    """

    links: list[str] = []
    vistos: set[str] = set()
    repeticoes = 0
    quantidade_anterior = -1

    try:
        page.evaluate("() => window.scrollTo(0, 0)")
    except Exception:
        pass

    for tentativa in range(1, max_scrolls + 1):
        try:
            encontrados = page.evaluate(script) or []
        except Exception:
            encontrados = []

        for href in encontrados:
            href = str(href or "").strip()
            if href and href not in vistos:
                vistos.add(href)
                links.append(href)

        log(
            "listagem",
            f"Rolagem {tentativa}/{max_scrolls}: {len(links)} anúncios.",
        )

        if len(links) == quantidade_anterior:
            repeticoes += 1
        else:
            repeticoes = 0
            quantidade_anterior = len(links)

        if repeticoes >= 4:
            break

        try:
            page.mouse.wheel(0, 950)
            page.wait_for_timeout(650)
        except Exception:
            break

    return links


def _ir_proxima_pagina(page: Page) -> bool:
    seletores = [
        "li.andes-pagination__button--next a",
        "li.andes-pagination__button--next button",
        "a.andes-pagination__link:has-text('Seguinte')",
        "a:has-text('Seguinte')",
        "button:has-text('Seguinte')",
        "a:has-text('Próxima')",
        "a:has-text('Proxima')",
        "a:has-text('Siguiente')",
    ]

    for _ in range(12):
        for seletor in seletores:
            try:
                item = page.locator(seletor).first
                if not item.count() or not item.is_visible(timeout=600):
                    continue

                classe = (item.get_attribute("class") or "").lower()
                desabilitado = (
                    item.get_attribute("aria-disabled") or ""
                ).lower() == "true"

                if "disabled" in classe or desabilitado:
                    return False

                url_antes = page.url
                href = item.get_attribute("href") or ""
                item.scroll_into_view_if_needed(timeout=2500)

                try:
                    item.click(timeout=3500)
                except Exception:
                    if href:
                        page.goto(
                            href,
                            wait_until="domcontentloaded",
                            timeout=45000,
                        )
                    else:
                        continue

                try:
                    page.wait_for_url(
                        lambda atual: str(atual) != str(url_antes),
                        timeout=18000,
                    )
                except Exception:
                    if href and page.url == url_antes:
                        page.goto(
                            href,
                            wait_until="domcontentloaded",
                            timeout=45000,
                        )

                page.wait_for_timeout(2200)
                fechar_modais_leves(page)
                _fechar_cookies(page)
                return page.url != url_antes

            except Exception:
                continue

        try:
            page.mouse.wheel(0, 850)
            page.wait_for_timeout(650)
        except Exception:
            break

    return False


def rodar_playwright_mercadolivre(
    query: str = "celular",
    queries: list[str] | None = None,
    limite: int = 0,
    limite_por_query: int = 0,
    base_anatel: BaseAnatel | None = None,
    url: str | None = None,
    saida: str | Path | None = None,
    max_paginas: int = 0,
    somente_internacional: bool = False,
    capturar_comentarios: bool = True,
    pausar_inicio: bool = True,
    porta_chrome: int = 9225,
) -> dict[str, Any]:
    pasta_saida = criar_pastas_saida(
        PASTA_SITE, saida, nome_padrao="Saidas_mercadolivre_%d-%m_%H-%M"
    )
    log("arquivos", f"Pasta desta execução: {pasta_saida}")

    produtos: list[dict[str, Any]] = []
    comentarios: list[dict[str, Any]] = []

    salvar_parquet_incremental(
        pasta_saida,
        produtos,
        comentarios,
    )

    consultas_raw = queries or [query]
    consultas: list[tuple[str, str]] = []
    vistos_consultas: set[str] = set()

    if url:
        consultas = [(query or "URL direta", url)]
    else:
        for termo in consultas_raw:
            termo = str(termo or "").strip()
            chave = termo.lower()
            if not termo or chave in vistos_consultas:
                continue
            vistos_consultas.add(chave)
            consultas.append((
                termo,
                _url_busca(termo, somente_internacional),
            ))

    if not consultas:
        consultas = [("celular", _url_busca("celular", somente_internacional))]

    total_visitados = 0
    total_descartados = 0
    urls_processadas: set[str] = set()

    def limite_atingido() -> bool:
        return limite > 0 and total_visitados >= limite

    secao("Mercado Livre — crawler de referência")

    with sync_playwright() as playwright:
        contexto = conectar_chrome_existente(
            playwright,
            porta=porta_chrome,
        )
        pagina_busca = (
            contexto.pages[0] if contexto.pages else contexto.new_page()
        )
        pagina_busca.set_default_timeout(12000)
        pagina_busca.set_default_navigation_timeout(45000)

        try:
            _abrir_busca(pagina_busca, consultas[0][1])

            if pausar_inicio:
                secao("Pausa manual")
                print(
                    "Resolva login ou captcha no Chrome e deixe a listagem "
                    "aberta."
                )
                input("Pressione ENTER para iniciar a coleta... ")

            for indice_consulta, (consulta, url_consulta) in enumerate(
                consultas,
                start=1,
            ):
                if limite_atingido():
                    break

                secao(f"Busca {indice_consulta}/{len(consultas)} — {consulta}")
                if indice_consulta > 1:
                    _abrir_busca(pagina_busca, url_consulta)

                pagina_atual = 1
                processados_consulta = 0

                while True:
                    if limite_atingido():
                        break
                    if max_paginas > 0 and pagina_atual > max_paginas:
                        break
                    if (
                        limite_por_query > 0 and
                        processados_consulta >= limite_por_query
                    ):
                        break

                    bloco(f"Página {pagina_atual}")
                    links = _coletar_links_produtos(pagina_busca)
                    links_novos = [
                        link for link in links
                        if link not in urls_processadas
                    ]

                    if not links_novos:
                        log("listagem", "Nenhum anúncio novo nesta página.")
                        if not _ir_proxima_pagina(pagina_busca):
                            break
                        pagina_atual += 1
                        continue

                    for indice_produto, link in enumerate(links_novos, start=1):
                        if limite_atingido():
                            break
                        if (
                            limite_por_query > 0 and
                            processados_consulta >= limite_por_query
                        ):
                            break

                        urls_processadas.add(link)
                        total_visitados += 1
                        processados_consulta += 1

                        bloco(
                            f"Produto {indice_produto}/{len(links_novos)}"
                        )
                        log("produto", link)

                        pagina_produto = contexto.new_page()
                        pagina_produto.set_default_timeout(12000)
                        pagina_produto.set_default_navigation_timeout(45000)

                        try:
                            pagina_produto.goto(
                                link,
                                wait_until="domcontentloaded",
                                timeout=45000,
                            )
                            pagina_produto.wait_for_timeout(1800)
                            try:
                                pagina_produto.wait_for_load_state(
                                    "networkidle",
                                    timeout=10000,
                                )
                            except Exception:
                                pass

                            dados = extrair_produto(
                                pagina_produto,
                                capturar_reviews=capturar_comentarios,
                            )
                            momento = datetime.now().astimezone()

                            analise_dimensional = analisar_dimensoes_produto(
                                dados
                            )
                            log_auditoria_dimensoes(analise_dimensional)

                            modelo_label_anatel, modelo_anatel = modelo_decisivo(
                                dados
                            )
                            nome_comercial_anatel = str(dados.get("modelo") or "")
                            
                            anatel = analisar_situacao_anatel(
                                codigo=dados.get("codigo_anatel_principal", ""),
                                marca=dados.get("marca", ""),
                                modelo_tecnico=modelo_anatel,
                                nome_comercial=nome_comercial_anatel,
                                base=base_anatel,
                            )
                            
                            log_auditoria_anatel(
                                dados,
                                anatel,
                                modelo_label_anatel,
                                modelo_anatel,
                                nome_comercial_anatel,
                            )

                            classificacao = classificar_produto(
                                dados,
                                analise_dimensional,
                                anatel,
                            )
                            classificacao.update(analise_dimensional)

                            linha = linha_produto(
                                dados,
                                classificacao,
                                anatel,
                                pasta_saida,
                                consulta,
                                momento,
                            )

                            status = linha["classificacao"]
                            log_auditoria_classificacao(linha)

                            if status == "DESCARTADO":
                                total_descartados += 1
                                continue

                            linha["print_path"] = salvar_print(
                                pagina_produto,
                                pasta_saida,
                                linha,
                            )
                            produtos.append(linha)

                            comentarios.extend(
                                comentarios_para_linhas(
                                    linha,
                                    dados.get("comentarios") or [],
                                )
                            )

                            salvar_parquet_incremental(
                                pasta_saida,
                                produtos,
                                comentarios,
                            )

                        except Exception as exc:
                            log(
                                "erro produto",
                                f"Falha ao processar anúncio: {exc}",
                                nivel="ERRO",
                            )
                        finally:
                            try:
                                pagina_produto.close()
                            except Exception:
                                pass

                    if limite_atingido():
                        break
                    if (
                        limite_por_query > 0 and
                        processados_consulta >= limite_por_query
                    ):
                        break
                    if max_paginas > 0 and pagina_atual >= max_paginas:
                        break
                    if not _ir_proxima_pagina(pagina_busca):
                        break

                    pagina_atual += 1

        finally:
            salvar_parquet_incremental(
                pasta_saida,
                produtos,
                comentarios,
            )

            log(
                "chrome",
                "Execução finalizada; Chrome mantido aberto.",
            )

    resumo = {
        "pasta_saida": str(pasta_saida),
        "total_visitados": total_visitados,
        "total_irregulares": sum(
            1 for item in produtos
            if item.get("classificacao") == "IRREGULAR"
        ),
        "total_suspeitos": sum(
            1
            for item in produtos
            if item.get("classificacao") == "SUSPEITO"
        ),
        "total_nao_classificados": sum(
            1
            for item in produtos
            if item.get("classificacao") == "NAO_CLASSIFICADO"
        ),
        "total_descartados": total_descartados,
        "total_produtos_no_parquet": len(produtos),
        "total_comentarios": len(comentarios),
        "criterio_dimensional": "120 x 55 mm",
        "data_hora_finalizacao": datetime.now().astimezone().strftime(
            "%d/%m/%Y %H:%M:%S"
        ),
    }
    secao("Resumo")
    for chave, valor in resumo.items():
        log("resumo", f"{chave}: {valor}")

    return resumo