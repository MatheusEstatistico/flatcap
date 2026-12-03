# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
O `tools/ritual.py` — a lógica, e não a suíte.

Cada passo destes testes é um `python -c` que anota o próprio nome num arquivo e passa
ou falha. Nenhum deles roda a suíte de verdade: o ritual rodando o `pytest` de dentro do
`pytest` rodaria a si mesmo.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

import ritual
from ritual import Passo

NOMES = ["ruff", "doc", "diff", "pytest", "e2e"]


def _passo(nome: str, codigo: int = 0, so_no_git: bool = False) -> Passo:
    """
    Um passo que anota o nome em `rodados.txt` e sai com `codigo`.
    """
    script = (
        "import sys; "
        f"open('rodados.txt', 'a', encoding='utf-8').write('{nome}\\n'); "
        f"sys.exit({codigo})"
    )
    return Passo(nome, (sys.executable, "-c", script), so_no_git=so_no_git)


def _todos(**codigos: int) -> tuple[Passo, ...]:
    return tuple(_passo(nome, codigos.get(nome, 0)) for nome in NOMES)


def _rodados(pasta: Path) -> list[str]:
    arquivo = pasta / "rodados.txt"
    return arquivo.read_text(encoding="utf-8").split() if arquivo.exists() else []


class TestOsPassos:
    def test_a_ordem_vai_dos_rapidos_para_os_lentos(self):
        assert [passo.nome for passo in ritual.passos_do_ritual()] == NOMES

    def test_o_python_dos_passos_e_o_que_rodou_o_ritual(self):
        """
        No Windows sem o ambiente ativado, o `pytest` do `PATH` é de outro Python.
        """
        for passo in ritual.passos_do_ritual():
            if passo.nome != "diff":
                assert passo.comando[0] == sys.executable, passo.nome

    def test_o_diff_compara_com_o_head_ou_com_o_contra(self):
        diff = {passo.nome: passo for passo in ritual.passos_do_ritual()}["diff"]
        assert diff.comando == ("git", "--no-pager", "diff", "--check", "HEAD")
        assert diff.so_no_git

        diff = {passo.nome: passo for passo in ritual.passos_do_ritual("HEAD~1")}["diff"]
        assert diff.comando == ("git", "--no-pager", "diff", "--check", "HEAD~1")


class TestRodar:
    def test_roda_todos_na_ordem(self, tmp_path):
        assert ritual.main([], passos=_todos(), raiz=tmp_path) == 0
        assert _rodados(tmp_path) == NOMES

    def test_um_passo_falhando_nao_para_os_outros(self, tmp_path, capsys):
        """
        Descobrir o segundo problema só depois de consertar o primeiro é o jeito mais
        lento: o ritual roda tudo e diz no fim o que falhou.
        """
        assert ritual.main([], passos=_todos(doc=1, pytest=2), raiz=tmp_path) == 1
        assert _rodados(tmp_path) == NOMES
        saida = capsys.readouterr().out
        assert "Falhou: doc, pytest." in saida
        assert "== ruff: OK em" in saida
        assert "== doc: FALHA em" in saida

    def test_o_so_roda_os_nomeados_na_ordem_do_ritual(self, tmp_path):
        assert ritual.main(["--so", "pytest, ruff"], passos=_todos(), raiz=tmp_path) == 0
        assert _rodados(tmp_path) == ["ruff", "pytest"]

    def test_o_so_recusa_passo_desconhecido_e_lista_os_que_existem(self, tmp_path, capsys):
        with pytest.raises(SystemExit) as saida:
            ritual.main(["--so", "ruff,testes"], passos=_todos(), raiz=tmp_path)
        assert saida.value.code == 2
        erro = capsys.readouterr().err
        assert "passo desconhecido: testes" in erro
        assert "ruff, doc, diff, pytest, e2e" in erro
        assert _rodados(tmp_path) == []

    def test_o_rapido_pula_a_ponta_a_ponta(self, tmp_path):
        assert ritual.main(["--rapido"], passos=_todos(), raiz=tmp_path) == 0
        assert _rodados(tmp_path) == ["ruff", "doc", "diff", "pytest"]


class TestForaDoGit:
    @pytest.fixture(autouse=True)
    def _sem_clone_acima(self, monkeypatch, tmp_path):
        # O Git procura o clone subindo pelas pastas: sem o teto, um `tmp` dentro de
        # um clone qualquer faria o teste depender da máquina.
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
        monkeypatch.delenv("GIT_DIR", raising=False)

    def test_o_diff_sai_pulado_e_nao_como_falha(self, tmp_path, capsys):
        passos = (_passo("ruff"), _passo("diff", codigo=1, so_no_git=True))
        assert ritual.main([], passos=passos, raiz=tmp_path) == 0
        assert _rodados(tmp_path) == ["ruff"]
        assert "== diff: pulado (fora de um clone Git)" in capsys.readouterr().out

    def test_dentro_de_um_clone_o_diff_roda(self, tmp_path):
        subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
        passos = (_passo("diff", codigo=1, so_no_git=True),)
        assert ritual.main([], passos=passos, raiz=tmp_path) == 1
        assert _rodados(tmp_path) == ["diff"]
