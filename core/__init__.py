"""Código compartilhado por todos os crawlers.

Cada pasta de marketplace (Mercado_livre, Shopee, Amazon...) cuida apenas
do que é específico do site: navegação, seletores e extração. O que é igual
para todos fica aqui:

- texto.py        normalização de texto e chaves
- logs.py         log, secao e bloco no terminal
- anatel.py       leitura da base Anatel, BaseAnatel e a regra padrão de conferência
- saida.py        pastas de saída, ids, metadados e gravação em Parquet
- mini_celular.py análise de dimensões e classificação de mini celulares
- chrome.py       conexão com o Chrome aberto em modo de depuração
- relatorio.py    montagem da linha do produto, prints de evidência e logs de auditoria

Para importar o core a partir de um script dentro de uma pasta de site,
o main de cada site coloca a raiz do projeto no sys.path.
"""
