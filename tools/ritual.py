#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
O ritual de cada mudança num comando só — o mesmo que a CI roda, para que a máquina e a
CI não possam divergir.

    python tools/ritual.py                 os cinco passos, na ordem
    python tools/ritual.py --rapido        sem a ponta a ponta: o do dia a dia
    python tools/ritual.py --so ruff,doc   só os passos nomeados
    python tools/ritual.py --contra REF    o `git diff --check` contra REF, e não o HEAD

Os passos vão dos rápidos para os lentos: um erro do `ruff` não espera a suíte.

    ruff    ruff check src tests tools
    doc     python tools/gerar_doc.py --conferir
    diff    git diff --check HEAD
    pytest  a suíte offline
    e2e     pytest -m e2e

O ritual não para no primeiro erro: roda todos e diz no fim quais falharam, porque
descobrir o segundo problema só depois de consertar o primeiro é o jeito mais lento. Sai
com 1 se algum passo falhou.

Cada passo roda com o mesmo Python que rodou o ritual (`python -m ruff`, `python -m
pytest`), e não com o do `PATH`: no Windows, sem o ambiente ativado, o `pytest` do `PATH`
é de outro Python, ou não existe.

O `diff` acusa espaço sobrando e marcador de conflito no que mudou desde o HEAD — o que o
commit vai levar. Na CI a cópia é limpa e igual ao HEAD, e por isso ela passa
`--contra HEAD~1`: no pull request, o merge commit contra o `main`. Fora de um clone Git o
passo sai como pulado, e não como falha.

Só biblioteca padrão, e sem importar o FlatCap, como o `gerar_doc.py`.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

OK, FALHA, PULADO = "OK", "FALHA", "pulado"
_CORES = {OK: "32", FALHA: "31", PULADO: "33"}


@dataclass(frozen=True)
class Passo:
    """Um passo do ritual: o nome que o `--so` aceita e o comando."""

    nome: str
    comando: tuple[str, ...]
    so_no_git: bool = False  # fora de um clone Git, sai como pulado


def passos_do_ritual(contra: str = "HEAD") -> tuple[Passo, ...]:
    """
    Os cinco passos, na ordem em que rodam.
    """
    python = sys.executable
    return (
        Passo("ruff", (python, "-m", "ruff", "check", "src", "tests", "tools")),
        Passo("doc", (python, "tools/gerar_doc.py", "--conferir")),
        # Sem paginador: num terminal, o `git diff` abriria o `less` e o ritual esperaria um `q`.
        Passo("diff", ("git", "--no-pager", "diff", "--check", contra), so_no_git=True),
        Passo("pytest", (python, "-m", "pytest")),
        Passo("e2e", (python, "-m", "pytest", "-m", "e2e")),
    )


def _num_clone_git(raiz: Path) -> bool:
    try:
        saida = subprocess.run(
            ("git", "rev-parse", "--is-inside-work-tree"),
            cwd=raiz,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:  # o Git nem está instalado
        return False
    return saida.returncode == 0 and saida.stdout.strip() == "true"


def _com_cor() -> bool:
    """
    Cor só num terminal: no log da CI e num arquivo, a sequência ANSI é lixo.
    """
    if not sys.stdout.isatty():
        return False
    if os.name != "nt":
        return True
    # O console do Windows só entende ANSI depois que o programa liga o modo VT; se não
    # ligar, sai sem cor.
    import ctypes

    kernel32 = ctypes.windll.kernel32
    saida = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
    modo = ctypes.c_ulong()
    return bool(
        kernel32.GetConsoleMode(saida, ctypes.byref(modo))
        and kernel32.SetConsoleMode(saida, modo.value | 0x0004)  # o modo VT
    )


def _segundos(segundos: float) -> str:
    return f"{segundos:.1f} s".replace(".", ",")


def _legivel(comando: tuple[str, ...]) -> str:
    return " ".join("python" if parte == sys.executable else parte for parte in comando)


def rodar(passos: list[Passo], raiz: Path) -> list[tuple[str, str, float]]:
    """
    Roda os passos em ordem, todos, e devolve `(nome, desfecho, segundos)` de cada um.
    """
    cor = _com_cor()

    def pintar(desfecho: str) -> str:
        return f"\033[{_CORES[desfecho]}m{desfecho}\033[0m" if cor else desfecho

    resultados = []
    for passo in passos:
        # `flush`: a saída do passo vai direto para o terminal, e o título tem de sair antes.
        print(f"\n== {passo.nome}: {_legivel(passo.comando)}", flush=True)
        if passo.so_no_git and not _num_clone_git(raiz):
            print(f"== {passo.nome}: {pintar(PULADO)} (fora de um clone Git)", flush=True)
            resultados.append((passo.nome, PULADO, 0.0))
            continue
        inicio = time.monotonic()
        codigo = subprocess.run(passo.comando, cwd=raiz).returncode
        segundos = time.monotonic() - inicio
        desfecho = OK if codigo == 0 else FALHA
        print(f"== {passo.nome}: {pintar(desfecho)} em {_segundos(segundos)}", flush=True)
        resultados.append((passo.nome, desfecho, segundos))

    print("\nResumo do ritual:")
    for nome, desfecho, segundos in resultados:
        tempo = "fora de um clone Git" if desfecho == PULADO else _segundos(segundos)
        # O preenchimento conta a palavra, e não a sequência da cor.
        print(f"  {nome:<8}{pintar(desfecho)}{' ' * (8 - len(desfecho))}{tempo}")
    falhas = [nome for nome, desfecho, _ in resultados if desfecho == FALHA]
    if falhas:
        print(f"Falhou: {', '.join(falhas)}.")
    else:
        print("Tudo em ordem.")
    return resultados


def main(
    argumentos: list[str] | None = None,
    passos: tuple[Passo, ...] | None = None,
    raiz: Path = RAIZ,
) -> int:
    leitor = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    escolha = leitor.add_mutually_exclusive_group()
    escolha.add_argument("--rapido", action="store_true", help="pula a ponta a ponta (e2e)")
    escolha.add_argument("--so", metavar="PASSOS", help="só estes passos, separados por vírgula")
    leitor.add_argument(
        "--contra",
        metavar="REF",
        default="HEAD",
        help="o `git diff --check` compara com REF (padrão: HEAD)",
    )
    opcoes = leitor.parse_args(argumentos)

    todos = passos if passos is not None else passos_do_ritual(opcoes.contra)
    existentes = [passo.nome for passo in todos]
    if opcoes.so is not None:
        pedidos = [nome.strip() for nome in opcoes.so.split(",")]
        desconhecidos = [nome for nome in pedidos if nome not in existentes]
        if desconhecidos:
            leitor.error(
                f"passo desconhecido: {', '.join(desconhecidos)}. "
                f"Os que existem: {', '.join(existentes)}."
            )
        escolhidos = [passo for passo in todos if passo.nome in pedidos]
    elif opcoes.rapido:
        escolhidos = [passo for passo in todos if passo.nome != "e2e"]
    else:
        escolhidos = list(todos)

    resultados = rodar(escolhidos, raiz)
    return 1 if any(desfecho == FALHA for _, desfecho, _ in resultados) else 0


if __name__ == "__main__":
    sys.exit(main())
