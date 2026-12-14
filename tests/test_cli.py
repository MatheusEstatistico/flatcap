# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Os comandos — a fiação.

Esta camada não contém regra de negócio: ela lê argumentos, chama as camadas de
baixo, formata a saída e escolhe o código de saída do processo. O teste aqui é
sobre **essas quatro coisas**, e nada mais — quem testa "quais são as 10 mais
recentes" é o `test_modelo.py`, porque a regra mora lá.

Três invariantes atravessam o arquivo:

**Todo comando que escreve simula por padrão.** Sem `--sim`, nada no
disco muda. É a rede de proteção, e ela é conferida comando a comando. A
exceção é a troca de status, `flatcap status <id> --<status>`: uma palavra da
ficha, que o histórico guarda e o mesmo comando desfaz — e a saída diz como.

**Erro previsto vira painel, não traceback.** Toda exceção declarada pelos
módulos é capturada; qualquer outra é bug e deve subir inteira.

**O código de saída é escolhido.** Recusa por juízo sai com 1; "nada para
fazer" sai com 0, para não quebrar script.
"""

from __future__ import annotations

import shutil

import pytest
from typer.testing import CliRunner

import bancos
from conftest import (
    MATRICULA,
    RECORD_ID,
    acrescentar_a_ficha,
    escrever_analises,
    marcar_numericas,
)
from flatcap import __version__
from flatcap.cli import app
from flatcap.projeto import (
    ARQUIVO_DESENHO,
    ARQUIVO_PROJETO,
    PASTA_AMOSTRAGEM,
    PASTA_ANALISES,
    PASTA_ANTIGAS,
    PASTA_ANTIGAS_DA_AMOSTRAGEM,
    PASTA_ASSOCIACAO,
    PASTA_CARACTERIZACAO,
    PASTA_COMPARACAO,
    PASTA_CORRELACAO,
    PASTA_CRUZAMENTO,
    PASTA_DESCRITIVA,
    PASTA_REGRESSAO,
)

runner = CliRunner()


@pytest.fixture
def rodar(env_valido, monkeypatch):
    """
    Roda um comando com o ambiente preenchido — e com token inválido, que é o
    que prova que os comandos das Fases 3 a 6 não tocam a rede.
    """

    def executar(*argumentos: str):
        return runner.invoke(app, list(argumentos), catch_exceptions=False)

    return executar


def _saida(resultado) -> str:
    """
    A saída sem as quebras que o `rich` insere para caber na largura do terminal.
    """
    return " ".join(resultado.output.split())


def _sem_moldura(resultado) -> str:
    """
    A saída sem as quebras **e sem a moldura dos painéis**.

    Uma frase que atravessa a quebra de linha dentro de um painel chega ao `_saida`
    com as duas bordas no meio — `a média de │ │ um código` —, e o teste falharia por
    causa da largura do terminal, e não do que o comando disse.
    """
    return " ".join(resultado.output.replace("│", " ").split())


# ── Opções globais ──────────────────────────────────────────────────────────


class TestGlobais:
    def test_version(self, rodar):
        resultado = rodar("--version")
        assert resultado.exit_code == 0
        assert __version__ in resultado.output

    def test_version_diz_a_licenca(self, rodar):
        """O aviso que a GPL pede, no formato dos programas GNU."""
        saida = _saida(rodar("--version"))
        assert "GPL-3.0-or-later" in saida
        assert "NÃO HÁ GARANTIA" in saida

    def test_sem_argumento_mostra_a_ajuda(self):
        resultado = runner.invoke(app, [])
        assert "doctor" in resultado.output and "relatorio" in resultado.output

    def test_configuracao_incompleta_vira_painel(self, monkeypatch, tmp_path):
        for chave in ("REDCAP_API_URL", "REDCAP_TOKEN", "FLATCAP_ROOT"):
            monkeypatch.delenv(chave, raising=False)
        monkeypatch.chdir(tmp_path)
        resultado = runner.invoke(app, ["listar"])
        assert resultado.exit_code == 1
        assert "Configuração" in resultado.output


# ── doctor ──────────────────────────────────────────────────────────────────


class TestDoctor:
    @pytest.fixture(autouse=True)
    def _sem_rede(self, monkeypatch):
        monkeypatch.setattr(
            "flatcap.cli.exportar_projeto",
            lambda *a, **k: {"project_title": "Assessoria", "project_id": "1234"},
        )

    def test_o_root_dentro_do_git_e_um_aviso_na_tabela_e_nao_uma_falha(self, rodar, root):
        (root / ".git").mkdir()
        resultado = rodar("doctor")
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "AVISO" in saida
        assert "Fora de repositório Git │ AVISO" in saida
        assert saida.count("O FLATCAP_ROOT está dentro de um repositório Git") == 1

    def test_sem_git_a_linha_sai_ok(self, rodar):
        saida = _saida(rodar("doctor"))
        assert "AVISO" not in saida
        assert "Fora de repositório Git" in saida

    def test_mostra_o_projeto_e_o_token_mascarado(self, rodar):
        resultado = rodar("doctor")
        assert resultado.exit_code == 0
        assert "Assessoria" in _saida(resultado)
        assert "0" * 32 not in resultado.output

    def test_diz_qual_implementacao_de_yaml_esta_carregada(self, rodar):
        assert "ruamel" in _saida(rodar("doctor")).lower()

    def test_biblioteca_faltando_sai_como_falha_e_nao_como_traceback(
        self, rodar, sem_modulo
    ):
        """
        Este é o comando que existe para responder "o que está errado?". Ele
        não pode morrer no meio do próprio diagnóstico. Escapou dos testes uma
        vez porque a máquina que os roda é a única em que ele nunca falha.
        """
        sem_modulo("matplotlib")
        resultado = rodar("doctor")
        assert resultado.exit_code == 1
        assert "FALHA" in resultado.output
        assert "Instalação incompleta" in _saida(resultado)

    def test_a_tabela_inteira_sai_antes_do_painel(self, rodar, sem_modulo):
        """
        Saber que a rede está de pé faz parte do diagnóstico mesmo quando falta
        biblioteca.
        """
        sem_modulo("matplotlib")
        saida = _saida(rodar("doctor"))
        assert saida.index("Conexão REDCap") < saida.index("Instalação incompleta")

    def test_a_mensagem_diz_o_nome_no_pip_e_nao_o_do_import(self, rodar, sem_modulo):
        """
        `import docx` vem do pacote `python-docx`, e quem lê "falta `docx`" no
        terminal instala outro pacote — que existe, e não é este.
        """
        sem_modulo("docx")
        saida = _saida(rodar("doctor"))
        assert "python-docx" in saida

    def test_a_dica_do_uv_reinstala_da_origem_e_nao_do_pypi(self, rodar, sem_modulo):
        """
        REGRESSÃO — a dica que procurava o FlatCap no PyPI.

        O `uv tool install --reinstall flatcap` resolve o nome no índice, e o FlatCap
        não está lá: numa instalação feita por `git+https://…`, o uv responde que o
        pacote não existe — e, se alguém registrar o nome, instala o pacote dessa
        pessoa. O `uv tool upgrade --reinstall flatcap` reinstala da origem guardada na
        instalação. Os dois foram conferidos com o uv contra um clone.
        """
        sem_modulo("matplotlib")
        saida = _sem_moldura(rodar("doctor"))
        assert "uv tool upgrade --reinstall flatcap" in saida
        assert "uv tool install --reinstall" not in saida

    def test_criar_env_escreve_o_da_conta_e_nao_sobrescreve(self, rodar):
        from flatcap.config import arquivo_env_da_conta

        primeira = rodar("doctor", "--criar-env")
        assert primeira.exit_code == 0
        assert arquivo_env_da_conta().is_file()
        assert ".env criado" in _saida(primeira)

        segunda = rodar("doctor", "--criar-env")
        assert segunda.exit_code == 0
        assert "já existe" in _sem_moldura(segunda)

    def test_falha_de_conexao_vira_painel(self, rodar, monkeypatch):
        from flatcap.redcap import RedcapError

        def falhar(*_a, **_k):
            raise RedcapError("Não foi possível chegar ao servidor")

        monkeypatch.setattr("flatcap.cli.exportar_projeto", falhar)
        resultado = rodar("doctor")
        assert resultado.exit_code == 1
        assert "Conexão com o REDCap" in _saida(resultado)


# ── listar ──────────────────────────────────────────────────────────────────


class TestListar:
    @pytest.fixture
    def com_registros(self, monkeypatch, registros):
        monkeypatch.setattr("flatcap.cli.exportar_registros", lambda *a, **k: registros)
        return registros

    def test_a_tabela_traz_as_seis_colunas(self, rodar, com_registros):
        saida = _saida(rodar("listar"))
        for coluna in ("id", "Tipo", "Matrícula", "Nome", "Anexo", "Pasta local"):
            assert coluna in saida

    def test_o_resumo_conta_o_que_exige_atencao(self, rodar, com_registros):
        saida = _saida(rodar("listar"))
        assert "solicitações" in saida
        assert "sem pasta local" in saida

    def test_a_coluna_de_pasta_local_bate_o_redcap_contra_o_disco(
        self, rodar, com_registros, projeto_vazio
    ):
        saida = _saida(rodar("listar"))
        assert projeto_vazio.name.split(" - ")[0] in saida
        assert "6 sem pasta local" in saida, "a coluna precisa refletir o disco"

    def test_n_corta_pelas_mais_recentes_sem_reordenar(self, rodar, com_registros):
        saida = _saida(rodar("listar", "-n", "2"))
        assert "2 de 7" in saida
        assert "45" in saida

    def test_o_resumo_se_le_numa_linha(self, rodar, com_registros):
        """
        REGRESSÃO da 1.13.0: `7 solicitações. . 6 sem pasta local. . 2 sem
        anexo`, e a dica mandava rodar `-n` para ver todas — que é justamente o
        que corta.
        """
        saida = _saida(rodar("listar", "-n", "2"))
        assert ". ." not in saida
        assert "Rode sem `-n` para ver as 7" in saida

    def test_uma_solicitacao_no_singular(self, rodar, monkeypatch, registros):
        monkeypatch.setattr("flatcap.cli.exportar_registros", lambda *a, **k: registros[:1])
        saida = _saida(rodar("listar"))
        assert "1 solicitação" in saida
        assert "solicitações" not in saida

    def test_n_zero_e_recusado_pelo_typer(self, rodar, com_registros):
        assert rodar("listar", "-n", "0").exit_code != 0

    def test_sem_solicitacao_nenhuma(self, rodar, monkeypatch):
        monkeypatch.setattr("flatcap.cli.exportar_registros", lambda *a, **k: [])
        assert "Nenhuma nova solicitação" in rodar("listar").output

    def test_o_corte_vem_antes_da_conferencia_de_anexos(
        self, rodar, com_registros, monkeypatch
    ):
        """
        A conferência custa um download por registro. Combinar `-n 10` com ela
        num projeto de 200 registros passa de 200 chamadas para 10.
        """
        conferidos: list[str] = []

        def contar(_cfg, record_id, _campo):
            conferidos.append(record_id)
            return False

        monkeypatch.setattr("flatcap.cli.tem_arquivo", contar)
        rodar("listar", "-n", "2", "--conferir-anexos")
        assert len(conferidos) <= 2

    def test_nome_com_colchete_nao_vira_marcacao_do_rich(self, rodar, monkeypatch):
        monkeypatch.setattr(
            "flatcap.cli.exportar_registros",
            lambda *a, **k: [
                {"record_id": "1", "intro": "1", "matricula1": "1", "prof1": "Ana [bold]"}
            ],
        )
        assert "[bold]" in _saida(rodar("listar"))


# ── status ──────────────────────────────────────────────────────────────────


class TestStatus:
    """
    O painel dos projetos com pasta. O relógio é o da suíte (`AGORA`, 09/09/2026), e
    as fichas são escritas à mão, como você as deixa depois da reunião.
    """

    @pytest.fixture(autouse=True)
    def _relogio(self, congelar_relogio):
        congelar_relogio()

    @staticmethod
    def projeto(root, record_id: str, **ficha):
        from conftest import NOME, escrever_ficha

        matricula = ficha.pop("matricula", MATRICULA)
        raiz = root / f"{matricula} - {NOME}" / f"Projeto {int(record_id):03d}"
        raiz.mkdir(parents=True)
        escrever_ficha(raiz, record_id=record_id, matricula=matricula, **ficha)
        return raiz

    def test_a_tabela_traz_as_seis_colunas_com_o_nome_depois_da_matricula(self, rodar, root):
        from conftest import NOME

        self.projeto(root, "6", prazo="2026-12-20")
        resultado = rodar("status")
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        colunas = ("id", "Matrícula", "Nome", "Pasta local", "Status", "Prazo")
        posicoes = [saida.index(coluna) for coluna in colunas]
        assert posicoes == sorted(posicoes), "as colunas saem nesta ordem"
        # Com a data na coluna do prazo, o nome quebra entre palavras no terminal estreito.
        assert all(parte in saida for parte in NOME.split()) and "Projeto 006" in saida

    def test_cada_status_sai_na_cor_dele(self):
        """
        As cores escolhidas, uma por status que aparece, e o status fora da lista numa
        outra, que não se confunde com o amarelo do `aguardando banco de dados`.
        """
        from pathlib import Path

        from flatcap.cli import CORES_DO_STATUS, _celula_do_status
        from flatcap.painel import LinhaDoPainel

        assert CORES_DO_STATUS == {
            "não iniciado": "#ffffff",
            "cálculo amostral": "#00d7d7",
            "aguardando banco de dados": "#dbe91c",
            "em andamento": "#5f87ff",
            "pronto": "#1cca27",
        }

        def celula(status: str, reconhecido: bool = True):
            linha = LinhaDoPainel(
                pasta=Path("Projeto 006"), record_id="6", matricula=MATRICULA, nome="Ana",
                status=status, status_reconhecido=reconhecido, prazo=None,
            )
            return _celula_do_status(linha)

        for status, cor in CORES_DO_STATUS.items():
            texto = celula(status)
            assert (texto.plain, str(texto.style)) == (status, cor)
        fora = celula("entregue", reconhecido=False)
        assert str(fora.style) == "magenta"
        assert fora.style not in CORES_DO_STATUS.values()

    def test_todo_status_que_aparece_tem_a_sua_cor(self):
        """
        O status novo que entrar no `projeto.STATUS` sem cor sairia sem cor nenhuma,
        e em silêncio. O `finalizado` não tem: só aparece no `--todos` e no painel de
        um projeto só, na cor do texto.
        """
        from flatcap.cli import CORES_DO_STATUS
        from flatcap.projeto import STATUS, STATUS_FINALIZADO

        assert set(CORES_DO_STATUS) == set(STATUS) - {STATUS_FINALIZADO}
        cores = [cor.casefold() for cor in CORES_DO_STATUS.values()]
        assert len(set(cores)) == len(cores), "duas linhas da mesma cor não se separam"

    def test_as_cores_chegam_ao_terminal(self, rodar, root, monkeypatch):
        """
        Num terminal de 24 bits, a cor é a escrita, sem aproximação.
        """
        from rich.console import Console

        terminal = Console(force_terminal=True, color_system="truecolor", width=120)
        monkeypatch.setattr("flatcap.cli.console", terminal)
        self.projeto(root, "6", status="em andamento")
        self.projeto(root, "41", status="pronto")
        self.projeto(root, "58", status="cálculo amostral")
        saida = rodar("status").output
        assert "\x1b[38;2;95;135;255m" in saida  # #5f87ff
        assert "\x1b[38;2;28;202;39m" in saida  # #1cca27
        assert "\x1b[38;2;0;215;215m" in saida  # #00d7d7

    def test_o_atrasado_sai_em_ff0000_na_tabela_e_no_resumo(self, rodar, root, monkeypatch):
        from rich.console import Console

        from flatcap.cli import COR_DO_ATRASADO

        assert COR_DO_ATRASADO == "bold #ff0000"
        terminal = Console(force_terminal=True, color_system="truecolor", width=120)
        monkeypatch.setattr("flatcap.cli.console", terminal)
        self.projeto(root, "6", prazo="2026-09-01")
        saida = rodar("status").output
        vermelho = "\x1b[1;38;2;255;0;0m"
        assert f"{vermelho}ATRASADO" in saida
        assert f"{vermelho} atrasado" in saida  # o Rich realça o número à parte

    def test_sem_nome_na_ficha(self, rodar, root):
        self.projeto(root, "6", nome="null")
        assert "(sem nome)" in _saida(rodar("status"))

    def test_o_prazo_sai_como_data_e_o_que_passou_como_atrasado(self, rodar, root):
        self.projeto(root, "6", prazo="2026-09-15")
        self.projeto(root, "41", prazo="08/09/2026")
        saida = _saida(rodar("status"))
        assert "15/09/2026" in saida
        assert "ATRASADO" in saida
        assert "08/09/2026" not in saida, "o atrasado mostra ATRASADO no lugar da data"

    def test_o_pronto_mostra_a_data_mesmo_depois_do_prazo(self, rodar, root):
        self.projeto(root, "6", prazo="2026-09-01", status="pronto")
        saida = _saida(rodar("status"))
        assert "01/09/2026" in saida
        assert "ATRASADO" not in saida

    def test_o_finalizado_nao_aparece(self, rodar, root):
        self.projeto(root, "6", status="finalizado")
        self.projeto(root, "41")
        saida = _saida(rodar("status"))
        assert "Projeto 041" in saida
        assert "Projeto 006" not in saida
        assert "1 finalizado fora do painel" in saida

    def test_com_todos_o_finalizado_aparece(self, rodar, root):
        """
        Sem ATRASADO, como no painel de um projeto só, e sem a contagem de fora: ninguém
        ficou fora.
        """
        self.projeto(root, "6", status="finalizado", prazo="2026-09-01")
        self.projeto(root, "41")
        resultado = rodar("status", "--todos")
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "Projeto 006" in saida and "Projeto 041" in saida
        assert "finalizado" in saida
        assert "01/09/2026" in saida and "ATRASADO" not in saida
        assert "2 projetos" in saida
        assert "fora do painel" not in saida

    def test_o_resumo_conta_o_que_exige_atencao(self, rodar, root):
        self.projeto(root, "6", prazo="2026-09-01")
        self.projeto(root, "41", prazo="2026-09-01")
        self.projeto(root, "137")
        saida = _saida(rodar("status"))
        assert "3 projetos · 2 atrasados · 1 sem prazo." in saida

    def test_cada_projeto_sai_numa_tabela_so(self, rodar, root):
        """
        A primeira tabela traz os que têm prazo; a segunda, embaixo dela, só os sem
        prazo, de qualquer status, e sem a coluna do prazo. Desde a 1.25.1, o sem prazo
        não se repete em cima.
        """
        self.projeto(root, "6", prazo="2026-12-20")
        self.projeto(root, "41", status="pronto")
        self.projeto(root, "58", status="cálculo amostral")
        saida = _saida(rodar("status"))
        titulo = saida.index("Sem prazo")
        primeira, segunda = saida[:titulo], saida[titulo:]
        assert "Projeto 006" in primeira
        assert "Projeto 041" not in primeira and "Projeto 058" not in primeira
        assert "Projeto 006" not in segunda
        assert "Projeto 041" in segunda and "Projeto 058" in segunda
        assert "pronto" in segunda and "cálculo amostral" in segunda
        assert "Status" in segunda and "Prazo" not in segunda
        assert segunda.index("Projeto 058") < segunda.index("3 projetos")

    def test_sem_a_primeira_tabela_quando_nenhum_tem_prazo(self, rodar, root):
        self.projeto(root, "6")
        self.projeto(root, "41", status="pronto")
        saida = _saida(rodar("status"))
        assert "Prazo" not in saida
        assert saida.index("Sem prazo") < saida.index("Projeto 006")
        assert "2 projetos · 2 sem prazo." in saida

    def test_o_finalizado_sem_prazo_do_todos_fica_em_cima(self, rodar, root):
        self.projeto(root, "6", status="finalizado")
        saida = _saida(rodar("status", "--todos"))
        assert "Projeto 006" in saida and "Prazo" in saida
        assert "Sem prazo —" not in saida

    def test_sem_a_segunda_tabela_quando_todos_tem_prazo(self, rodar, root):
        self.projeto(root, "6", prazo="2026-12-20")
        self.projeto(root, "41", prazo="semana que vem")
        self.projeto(root, "58", status="finalizado")
        assert "Sem prazo" not in _saida(rodar("status", "--todos"))

    def test_status_e_prazo_que_nao_se_leem_aparecem_e_ensinam(self, rodar, root):
        self.projeto(root, "6", status="entregue", prazo="semana que vem")
        resultado = rodar("status")
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "entregue" in saida and "semana que vem" in saida
        assert "Status fora da lista" in saida and "finalizado" in saida
        assert "cálculo amostral" in saida, "o aviso lista todos os válidos"
        assert "Prazo que não é data" in saida and "04/11/2026" in saida

    def test_a_ficha_que_nao_abre_e_avisada(self, rodar, root):
        self.projeto(root, "6")
        quebrada = root / "00999 - Quebrada" / "Projeto 999"
        quebrada.mkdir(parents=True)
        (quebrada / ARQUIVO_PROJETO).write_text("nome: Fulano: o Segundo\n", encoding="utf-8")
        resultado = rodar("status")
        assert resultado.exit_code == 0
        assert "1 ficha não abre" in _saida(resultado)

    def test_sem_projeto_nenhum(self, rodar, root):
        resultado = rodar("status")
        assert resultado.exit_code == 0
        assert "Nenhum projeto com pasta" in _saida(resultado)

    def test_so_finalizados(self, rodar, root):
        self.projeto(root, "6", status="finalizado")
        assert "Nenhum projeto em aberto — 1 finalizado" in _saida(rodar("status"))

    def test_nao_toca_a_rede_nem_escreve(self, rodar, root, monkeypatch):
        def bomba(*_a, **_k):
            raise AssertionError("o status tentou falar com a rede")

        monkeypatch.setattr("flatcap.redcap.requests.post", bomba)
        raiz = self.projeto(root, "6", prazo="2026-09-01")
        antes = (raiz / ARQUIVO_PROJETO).read_bytes()
        assert rodar("status").exit_code == 0
        assert (raiz / ARQUIVO_PROJETO).read_bytes() == antes
        assert sorted(p.name for p in raiz.iterdir()) == [ARQUIVO_PROJETO]

    def test_o_status_com_colchete_nao_vira_marcacao_do_rich(self, rodar, root):
        self.projeto(root, "6", status="'[bold]entregue'")
        assert "[bold]entregue" in _saida(rodar("status"))

    # ── a troca: flatcap status <id> --<status> ──

    def test_a_opcao_troca_o_status_e_o_historico_registra(self, rodar, root):
        from conftest import linhas_do_historico
        from flatcap.ficha import ler

        raiz = self.projeto(root, "41")
        resultado = rodar("status", "41", "--finalizado")
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "Status trocado: em andamento → finalizado. O projeto sai do painel." in saida
        assert ler(raiz).status == "finalizado"
        assert linhas_do_historico(raiz)[-1].endswith(
            "— `flatcap status 41` — Status de `em andamento` para `finalizado`."
        )

    def test_escreve_sem_sim_e_diz_como_voltar(self, rodar, root):
        """
        A exceção à regra do `--sim`: a troca é escrita na hora, e o que a torna segura
        está na tela — o status de antes e o comando que o devolve, pronto para copiar.
        """
        from flatcap.ficha import ler

        raiz = self.projeto(root, "41", status="aguardando banco de dados")
        saida = _saida(rodar("status", "41", "--em-andamento"))
        assert "Para voltar: flatcap status 41 --aguardando-banco-de-dados" in saida

        assert rodar("status", "41", "--aguardando-banco-de-dados").exit_code == 0
        assert ler(raiz).status == "aguardando banco de dados"

    @pytest.mark.parametrize(
        "status",
        [
            "não iniciado",
            "cálculo amostral",
            "aguardando banco de dados",
            "em andamento",
            "pronto",
            "finalizado",
        ],
    )
    def test_cada_status_tem_a_sua_opcao(self, rodar, root, status):
        from flatcap.cli import OPCOES_DO_STATUS
        from flatcap.ficha import ler

        raiz = self.projeto(root, "41", status="entregue")
        assert rodar("status", "41", OPCOES_DO_STATUS[status]).exit_code == 0
        assert ler(raiz).status == status

    def test_a_opcao_e_o_nome_do_status_sem_acento(self):
        """
        Uma regra só, para não decorar seis: o status sem acento, com hífen no lugar do
        espaço. E o próximo status que entrar no `projeto.STATUS` sem opção quebra aqui,
        em vez de ficar sem jeito de ser escrito pelo terminal.
        """
        import unicodedata

        from flatcap.cli import OPCOES_DO_STATUS
        from flatcap.projeto import STATUS

        assert list(OPCOES_DO_STATUS) == list(STATUS)
        for status, opcao in OPCOES_DO_STATUS.items():
            sem_acento = "".join(
                letra
                for letra in unicodedata.normalize("NFKD", status)
                if not unicodedata.combining(letra)
            )
            assert opcao == "--" + sem_acento.replace(" ", "-")

        ajuda = _saida(runner.invoke(app, ["status", "--help"]))
        for opcao in OPCOES_DO_STATUS.values():
            assert opcao in ajuda
        assert "--sim" not in ajuda.replace("sem --sim", "")

    def test_o_atalho_do_aguardando(self, rodar, root):
        from flatcap.ficha import ler

        raiz = self.projeto(root, "41")
        assert rodar("status", "41", "--aguardando").exit_code == 0
        assert ler(raiz).status == "aguardando banco de dados"

    def test_pela_matricula(self, rodar, root):
        from flatcap.ficha import ler

        raiz = self.projeto(root, "41")
        assert rodar("status", MATRICULA, "--pronto").exit_code == 0
        assert ler(raiz).status == "pronto"

    def test_o_status_em_que_ja_esta_nao_escreve_e_sai_com_zero(self, rodar, root):
        """
        "Nada para fazer" sai com 0, como em todo comando: não quebra script.
        """
        raiz = self.projeto(root, "41", status="Em Andamento")
        antes = (raiz / ARQUIVO_PROJETO).read_bytes()
        resultado = rodar("status", "41", "--em-andamento")
        assert resultado.exit_code == 0
        assert "já está `em andamento`" in _sem_moldura(resultado)
        assert (raiz / ARQUIVO_PROJETO).read_bytes() == antes
        assert sorted(p.name for p in raiz.iterdir()) == [ARQUIVO_PROJETO]

    def test_o_status_fora_da_lista_troca_sem_dica_de_volta(self, rodar, root):
        """
        `entregue` não tem opção que o devolva. Ele vai para o histórico como estava.
        """
        self.projeto(root, "41", status="entregue")
        saida = _saida(rodar("status", "41", "--pronto"))
        assert "Status trocado: entregue → pronto." in saida
        assert "Para voltar" not in saida

    def test_dois_status_de_uma_vez_sao_recusados(self, rodar, root):
        raiz = self.projeto(root, "41")
        antes = (raiz / ARQUIVO_PROJETO).read_bytes()
        resultado = rodar("status", "41", "--pronto", "--finalizado")
        assert resultado.exit_code == 1
        assert "Um status por vez: --pronto e --finalizado" in _sem_moldura(resultado)
        assert (raiz / ARQUIVO_PROJETO).read_bytes() == antes

    def test_a_opcao_sem_o_id_e_recusada_antes_da_configuracao(self):
        """
        A linha de comando errada é dita primeiro: sem `.env` nenhum — o `ambiente_limpo`
        do `conftest` esconde o da máquina —, a recusa é a do `<id>` que falta, e não a
        da configuração.
        """
        resultado = runner.invoke(app, ["status", "--finalizado"])
        assert resultado.exit_code == 1
        saida = _sem_moldura(resultado)
        assert "Falta dizer de qual projeto" in saida
        assert "flatcap status <id> --finalizado" in saida

    def test_o_id_sem_opcao_mostra_a_linha_mesmo_finalizado(self, rodar, root):
        """
        O finalizado sai do painel de todos, e não do de um projeto só. E sem ATRASADO:
        o projeto finalizado já teve o seu relatório.
        """
        raiz = self.projeto(root, "41", status="finalizado", prazo="2026-09-01")
        antes = (raiz / ARQUIVO_PROJETO).read_bytes()
        resultado = rodar("status", "41")
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "Projeto 041" in saida and "finalizado" in saida
        assert "01/09/2026" in saida and "ATRASADO" not in saida
        assert "Para trocar o status: flatcap status 41" in saida
        assert "--em-andamento" in saida
        assert (raiz / ARQUIVO_PROJETO).read_bytes() == antes

    def test_o_projeto_que_nao_existe_sai_com_um(self, rodar, root):
        self.projeto(root, "41")
        resultado = rodar("status", "999", "--finalizado")
        assert resultado.exit_code == 1
        assert "Nenhum projeto" in _saida(resultado)

    def test_a_ficha_que_nao_se_grava_vira_painel(self, rodar, root, monkeypatch):
        from flatcap.ficha import ler

        def falhar(*_a, **_k):
            raise PermissionError("arquivo aberto noutro programa (simulado)")

        raiz = self.projeto(root, "41")
        monkeypatch.setattr("flatcap.ficha.escrever_atomico", falhar)
        resultado = rodar("status", "41", "--finalizado")
        assert resultado.exit_code == 1
        saida = _sem_moldura(resultado)
        assert "Escrita em disco" in saida and "A ficha ficou como estava" in saida
        assert ler(raiz).status == "em andamento"

    def test_o_historico_que_nao_se_escreve_vira_aviso(self, rodar, root, monkeypatch):
        from flatcap.ficha import ler

        def falhar(*_a, **_k):
            raise OSError("disco cheio (simulado)")

        raiz = self.projeto(root, "41")
        monkeypatch.setattr("flatcap.painel.anotar", falhar)
        resultado = rodar("status", "41", "--finalizado")
        assert resultado.exit_code == 0
        assert "não consegui escrever no historico.md" in _saida(resultado)
        assert ler(raiz).status == "finalizado"

    def test_a_troca_nao_toca_a_rede(self, rodar, root, monkeypatch):
        def bomba(*_a, **_k):
            raise AssertionError("a troca de status tentou falar com a rede")

        monkeypatch.setattr("flatcap.redcap.requests.post", bomba)
        self.projeto(root, "41")
        assert rodar("status", "41").exit_code == 0
        assert rodar("status", "41", "--finalizado").exit_code == 0


# ── abrir ───────────────────────────────────────────────────────────────────


class TestAbrir:
    """
    O gerenciador de arquivos é trocado por uma lista que anota o que ele abriria: a
    suíte não abre janela nenhuma.
    """

    @pytest.fixture
    def abertas(self, monkeypatch):
        pastas = []
        monkeypatch.setattr("flatcap.cli._abrir_no_gerenciador", pastas.append)
        return pastas

    def test_abre_a_pasta_do_projeto_pelo_record_id(self, rodar, root, abertas):
        raiz = TestStatus.projeto(root, "123")
        resultado = rodar("abrir", "123")
        assert resultado.exit_code == 0
        assert abertas == [raiz]
        assert raiz.name == "Projeto 123"
        assert "Abrindo" in resultado.output
        assert "Projeto 123" in resultado.output

    def test_abre_pela_matricula_tambem(self, rodar, root, abertas):
        raiz = TestStatus.projeto(root, "6")
        assert rodar("abrir", MATRICULA).exit_code == 0
        assert abertas == [raiz]

    def test_projeto_que_nao_existe_vira_painel_e_nao_abre_nada(self, rodar, root, abertas):
        TestStatus.projeto(root, "6")
        resultado = rodar("abrir", "999")
        assert resultado.exit_code == 1
        assert abertas == []

    def test_sem_gerenciador_de_arquivos_diz_onde_esta_a_pasta(
        self, rodar, root, monkeypatch
    ):
        def sem_xdg_open(_pasta):
            raise FileNotFoundError("xdg-open")

        monkeypatch.setattr("flatcap.cli._abrir_no_gerenciador", sem_xdg_open)
        raiz = TestStatus.projeto(root, "123")
        resultado = rodar("abrir", "123")
        assert resultado.exit_code == 1
        assert "Não consegui abrir o gerenciador de arquivos" in _sem_moldura(resultado)
        assert raiz.name in _sem_moldura(resultado)

    @pytest.mark.parametrize(
        ("plataforma", "programa"), [("linux", "xdg-open"), ("darwin", "open")]
    )
    def test_chama_o_programa_do_sistema(self, monkeypatch, tmp_path, plataforma, programa):
        from flatcap.cli import _abrir_no_gerenciador

        chamadas = []
        monkeypatch.setattr("flatcap.cli.sys.platform", plataforma)
        monkeypatch.setattr(
            "flatcap.cli.subprocess.run", lambda args, **_k: chamadas.append(args)
        )
        _abrir_no_gerenciador(tmp_path)
        assert chamadas == [[programa, str(tmp_path)]]


# ── novo ────────────────────────────────────────────────────────────────────


class TestNovo:
    @pytest.fixture
    def com_redcap(self, monkeypatch, registros):
        from flatcap.redcap import ArquivoRedcap

        monkeypatch.setattr(
            "flatcap.projeto.exportar_registros",
            lambda cfg, fields=None, records=None: [
                r for r in registros if r["record_id"] in (records or [])
            ],
        )
        monkeypatch.setattr(
            "flatcap.projeto.exportar_arquivo",
            lambda *a, **k: ArquivoRedcap("banco.xlsx", b"PK\x03\x04", ""),
        )

    def test_simula_por_padrao(self, rodar, com_redcap, root):
        resultado = rodar("novo", "40")
        assert resultado.exit_code == 0
        assert "Simulação" in _saida(resultado)
        assert list(root.iterdir()) == []

    def test_a_arvore_desenha_o_que_seria_criado(self, rodar, com_redcap):
        saida = _saida(rodar("novo", "40"))
        assert "1. Dados originais" in saida
        assert "00_redcap_" in saida
        assert "somente leitura" in saida

    def test_com_sim_cria(self, rodar, com_redcap, root):
        resultado = rodar("novo", "40", "--sim")
        assert resultado.exit_code == 0
        projeto = root / "00740 - Ana Cláudia Menezes" / "Projeto 040"
        assert (projeto / ARQUIVO_PROJETO).is_file()

    def test_registro_sem_anexo_avisa_e_cria_assim_mesmo(
        self, rodar, com_redcap, monkeypatch, root
    ):
        from flatcap.redcap import ArquivoAusenteError

        def sem_anexo(*_a, **_k):
            raise ArquivoAusenteError("sem anexo")

        monkeypatch.setattr("flatcap.projeto.exportar_arquivo", sem_anexo)
        resultado = rodar("novo", "42", "--sim")
        assert resultado.exit_code == 0
        assert "não tem anexo" in _saida(resultado)

    def test_pasta_ja_existente_sai_com_zero(self, rodar, com_redcap, root):
        """
        Idempotência que serve para script: encadear `novo` sobre a saída do
        `listar` não pode quebrar porque um dos projetos já existe.
        """
        (root / "00740 - Ana Cláudia Menezes" / "Projeto 040").mkdir(parents=True)
        resultado = rodar("novo", "40")
        assert resultado.exit_code == 0
        assert "Nada para fazer" in _saida(resultado)

    def test_cadastro_incompleto_sai_com_um(self, rodar, com_redcap):
        """
        Sem matrícula ou sem nome, a pasta sairia com um nome que você teria de
        corrigir à mão — e o `listar` deixaria de reencontrá-la.
        """
        resultado = rodar("novo", "44")
        assert resultado.exit_code == 1
        assert "Solicitação" in _saida(resultado)

    def test_registro_inexistente_sai_com_um(self, rodar, com_redcap):
        assert rodar("novo", "999").exit_code == 1


# ── amostragem ──────────────────────────────────────────────────────────────


class TestAmostragem:
    DESENHO = "desenho: aas\npopulacao: 1200\nconfianca: 95\nmargem: 5\nproporcao: 50\n"

    @staticmethod
    def desenhar(raiz, texto=DESENHO):
        pasta = raiz / PASTA_AMOSTRAGEM
        pasta.mkdir(exist_ok=True)
        (pasta / ARQUIVO_DESENHO).write_text(texto, encoding="utf-8")
        return pasta

    def test_sem_projeto_lembra_que_vem_depois_do_novo(self, rodar, root):
        resultado = rodar("amostragem", "999")
        assert resultado.exit_code == 1
        saida = _sem_moldura(resultado)
        assert "A amostragem não cria projeto" in saida
        assert "flatcap novo <record_id>" in saida

    def test_a_primeira_rodada_simula_e_mostra_o_modelo(self, rodar, projeto_vazio):
        resultado = rodar("amostragem", RECORD_ID)
        assert resultado.exit_code == 0
        saida = _sem_moldura(resultado)
        assert "Primeira rodada" in saida
        assert "desenho: aas" in saida
        assert "Simulação" in saida
        assert not (projeto_vazio / PASTA_AMOSTRAGEM).exists()

    def test_a_primeira_rodada_com_sim_escreve_o_modelo(self, rodar, projeto_vazio):
        resultado = rodar("amostragem", MATRICULA, "--sim")
        assert resultado.exit_code == 0
        assert (projeto_vazio / PASTA_AMOSTRAGEM / ARQUIVO_DESENHO).is_file()
        saida = _sem_moldura(resultado)
        assert "Desenho escrito" in saida
        assert f"rode `flatcap amostragem {RECORD_ID}` de novo" in saida

    def test_a_conta_simula_por_padrao(self, rodar, projeto_vazio):
        pasta = self.desenhar(projeto_vazio)
        resultado = rodar("amostragem", RECORD_ID)
        assert resultado.exit_code == 0
        saida = _sem_moldura(resultado)
        assert "Tamanho da amostra" in saida
        assert "292" in saida
        assert "Título Relatório de Amostragem" in saida
        assert [p.name for p in pasta.iterdir()] == [ARQUIVO_DESENHO]

    def test_a_conta_com_sim_escreve_a_rodada(self, rodar, projeto_vazio):
        pasta = self.desenhar(projeto_vazio)
        resultado = rodar("amostragem", RECORD_ID, "--sim")
        assert resultado.exit_code == 0
        assert (pasta / "tamanho.csv").is_file()
        assert (pasta / "manifesto.json").is_file()
        assert len(list(pasta.glob("Amostragem_*.docx"))) == 1
        assert "Tamanho da amostra: 292 de 1200" in _sem_moldura(resultado)

    def test_o_desenho_invalido_sai_com_um_e_lista_tudo(self, rodar, projeto_vazio):
        self.desenhar(projeto_vazio, self.DESENHO.replace("95", "0.95") + "pereda: 10\n")
        resultado = rodar("amostragem", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _sem_moldura(resultado)
        assert "Desenho da amostra" in saida
        assert "tem 2 problema(s)" in saida

    def test_refazer_mostra_o_arquivamento_e_avisa_a_mudanca(self, rodar, projeto_vazio):
        pasta = self.desenhar(projeto_vazio)
        rodar("amostragem", RECORD_ID, "--sim")
        self.desenhar(projeto_vazio, self.DESENHO + "perda: 10\n")
        resultado = rodar("amostragem", RECORD_ID, "--sim")
        assert resultado.exit_code == 0
        saida = _sem_moldura(resultado)
        assert "era 292, e passa a ser 325" in saida
        assert "recebe a rodada anterior" in saida
        assert "Rodada anterior arquivada em 4. Amostragem/Versões antigas/amostragem_" in saida
        assert len(list((pasta / PASTA_ANTIGAS_DA_AMOSTRAGEM).iterdir())) == 1

    def test_o_titulo_aparece_na_simulacao(self, rodar, projeto_vazio):
        self.desenhar(projeto_vazio)
        saida = _sem_moldura(rodar("amostragem", RECORD_ID, "--titulo", "Cálculo amostral"))
        assert "Título Cálculo amostral" in saida

    def test_template_inexistente_sai_com_um(self, rodar, projeto_vazio, tmp_path):
        self.desenhar(projeto_vazio)
        resultado = rodar("amostragem", RECORD_ID, "--template", str(tmp_path / "x.docx"))
        assert resultado.exit_code == 1
        assert "Relatório" in _saida(resultado)

    def test_a_ficha_em_branco_avisa_no_terminal(self, rodar, projeto_vazio):
        from conftest import escrever_ficha

        escrever_ficha(projeto_vazio, finalidade=None)
        self.desenhar(projeto_vazio)
        saida = _sem_moldura(rodar("amostragem", RECORD_ID, "--sim"))
        assert "Vai escrito no documento" in saida
        assert "Leia antes de enviar" in saida


# ── dados ───────────────────────────────────────────────────────────────────


class TestDados:
    @pytest.fixture
    def revisado(self, tmp_path):
        pasta = tmp_path / "downloads"
        pasta.mkdir(exist_ok=True)
        return bancos.csv_do_r(pasta / "corrigido.csv", bancos.com_coluna_constante())

    def test_adicionar_simula_por_padrao(self, rodar, projeto_com_banco, revisado):
        raiz = projeto_com_banco()
        antes = sorted(p.name for p in raiz.rglob("*"))
        resultado = rodar("dados", "adicionar", RECORD_ID, str(revisado))
        assert "Simulação" in _saida(resultado)
        assert sorted(p.name for p in raiz.rglob("*")) == antes

    def test_adicionar_com_sim(self, rodar, projeto_com_banco, revisado):
        projeto_com_banco()
        resultado = rodar("dados", "adicionar", MATRICULA, str(revisado), "--sim")
        assert resultado.exit_code == 0
        assert "Versão 01 registrada" in _saida(resultado)

    def test_reenvio_identico_sai_com_zero(self, rodar, projeto_com_banco, revisado):
        projeto_com_banco()
        rodar("dados", "adicionar", RECORD_ID, str(revisado), "--sim")
        resultado = rodar("dados", "adicionar", RECORD_ID, str(revisado))
        assert resultado.exit_code == 0
        assert "Nada para fazer" in _saida(resultado)

    def test_arquivo_inexistente_sai_com_um(self, rodar, projeto_com_banco, tmp_path):
        projeto_com_banco()
        resultado = rodar("dados", "adicionar", RECORD_ID, str(tmp_path / "x.csv"))
        assert resultado.exit_code == 1
        assert "Arquivo de origem" in _saida(resultado)

    def test_listar_mostra_a_cronologia(self, rodar, projeto_com_banco):
        projeto_com_banco()
        saida = _saida(rodar("dados", "listar", RECORD_ID))
        assert "Integridade" in saida
        assert "confere" in saida

    def test_listar_aponta_o_alterado_em_vermelho(self, rodar, projeto_com_banco):
        from flatcap.projeto import PASTA_DADOS

        raiz = projeto_com_banco()
        alvo = raiz / PASTA_DADOS / "00_redcap_2026-09-01_banco.csv"
        alvo.write_text("estragado", encoding="utf-8")
        saida = _saida(rodar("dados", "listar", RECORD_ID))
        assert "ALTERADO" in saida

    def test_rapido_nao_reconfere(self, rodar, projeto_com_banco):
        projeto_com_banco()
        saida = _saida(rodar("dados", "listar", RECORD_ID, "--rapido"))
        assert "não foi conferido" in saida

    def test_projeto_inexistente_sai_com_um(self, rodar, projeto_com_banco):
        projeto_com_banco()
        resultado = rodar("dados", "listar", "99999")
        assert resultado.exit_code == 1
        assert "Projeto" in _saida(resultado)


# ── perfil, descritiva, relatorio, template ─────────────────────────────────


class TestPerfil:
    def test_simula_por_padrao(self, rodar, projeto_com_banco):
        raiz = projeto_com_banco()
        resultado = rodar("perfil", RECORD_ID)
        assert resultado.exit_code == 0
        assert not (raiz / "perfil.md").exists()

    def test_com_sim_escreve_os_dois(self, rodar, projeto_com_banco):
        raiz = projeto_com_banco()
        assert rodar("perfil", RECORD_ID, "--sim").exit_code == 0
        assert (raiz / "perfil.md").is_file()
        assert (raiz / "dicionario.csv").is_file()

    def test_avisa_para_revisar_o_tipo_na_primeira_vez(self, rodar, projeto_com_banco):
        projeto_com_banco()
        assert "Revise a coluna" in _saida(rodar("perfil", RECORD_ID, "--sim"))

    def test_projeto_sem_banco_sai_com_um(self, rodar, projeto_vazio):
        resultado = rodar("perfil", RECORD_ID)
        assert resultado.exit_code == 1
        assert "Banco de dados" in _saida(resultado)

    def test_aba_escolhe_a_planilha(self, rodar, projeto_com_banco, tmp_path):
        raiz = projeto_com_banco()
        from conftest import escrever_ficha, sha_e_tamanho
        from flatcap.projeto import PASTA_DADOS

        alvo = raiz / PASTA_DADOS / "00_redcap_2026-09-01_banco.xlsx"
        bancos.xlsx_com_duas_abas(alvo)
        (raiz / PASTA_DADOS / "00_redcap_2026-09-01_banco.csv").unlink()
        sha, tamanho = sha_e_tamanho(alvo)
        escrever_ficha(
            raiz,
            dados=[
                {"arquivo": alvo.name, "origem": "redcap", "sha256": sha,
                 "tamanho_bytes": tamanho, "data": "2026-09-01"}
            ],
        )
        assert "Dicionário" in _saida(rodar("perfil", RECORD_ID, "--aba", "Dicionário"))


class TestDescritiva:
    def test_simula_por_padrao(self, rodar, projeto_com_banco):
        raiz = projeto_com_banco()
        rodar("perfil", RECORD_ID, "--sim")
        resultado = rodar("descritiva", RECORD_ID)
        assert resultado.exit_code == 0
        assert not (raiz / PASTA_ANALISES / PASTA_DESCRITIVA).exists()

    def test_com_sim_escreve_a_pasta(self, rodar, projeto_com_banco):
        raiz = projeto_com_banco()
        rodar("perfil", RECORD_ID, "--sim")
        assert rodar("descritiva", RECORD_ID, "--sim").exit_code == 0
        assert (raiz / PASTA_ANALISES / PASTA_DESCRITIVA / "manifesto.json").is_file()

    def test_a_tabela_diz_de_qual_variavel_sai_cada_arquivo(self, rodar, projeto_com_banco):
        projeto_com_banco()
        rodar("perfil", RECORD_ID, "--sim")
        saida = _saida(rodar("descritiva", RECORD_ID))
        assert "freq_sexo.csv" in saida

    def test_sem_graficos(self, rodar, projeto_com_banco):
        raiz = projeto_com_banco()
        rodar("perfil", RECORD_ID, "--sim")
        rodar("descritiva", RECORD_ID, "--sem-graficos", "--sim")
        pasta = raiz / PASTA_ANALISES / PASTA_DESCRITIVA
        assert not list(pasta.glob("*.png"))

    def test_numerica_como_texto_sai_com_um(self, rodar, projeto_com_banco):
        # No `.xlsx`, `22,5` é célula de texto: o perfil sugere `numerica`, e a
        # descritiva recusa. (No `.csv` com `;`, ela é lida como número.)
        projeto_com_banco(bancos.com_virgula_decimal(), nome="00_redcap_2026-09-01_banco.xlsx")
        rodar("perfil", RECORD_ID, "--sim")
        resultado = rodar("descritiva", RECORD_ID)
        assert resultado.exit_code == 1
        assert "Descritiva" in _saida(resultado)

    def test_o_csv_do_excel_em_portugues_vai_do_perfil_a_descritiva(
        self, rodar, projeto_com_banco
    ):
        """
        REGRESSÃO da 1.14.0: o `.csv` com `;` e vírgula decimal — o formato mais
        comum de chegar — parava na descritiva, que recusava `imc` como "numérica que
        chegou como texto". Agora ele passa, e o perfil diz que leu a vírgula.
        """
        raiz = projeto_com_banco(bancos.com_virgula_decimal())
        perfil = rodar("perfil", RECORD_ID, "--sim")
        assert perfil.exit_code == 0
        assert "vírgula decimal em 1 coluna(s)" in _saida(perfil)
        assert "vírgula decimal em 1 coluna(s)" in (raiz / "perfil.md").read_text(
            encoding="utf-8"
        )
        assert rodar("descritiva", RECORD_ID, "--sim").exit_code == 0
        resumo = raiz / PASTA_ANALISES / PASTA_DESCRITIVA / "resumo_imc.csv"
        assert "média;" in resumo.read_text(encoding="utf-8-sig")

    def test_sem_dicionario_sai_com_um(self, rodar, projeto_com_banco):
        projeto_com_banco()
        resultado = rodar("descritiva", RECORD_ID)
        assert resultado.exit_code == 1
        assert "flatcap perfil" in _saida(resultado)

    def test_coluna_com_espaco_no_fim_do_nome_nao_trava_o_projeto(
        self, rodar, projeto_com_banco
    ):
        """
        REGRESSÃO da 1.14.0: `Idade ` no banco travava o projeto num laço. A
        descritiva dizia que o dicionário não conhecia a coluna, o perfil a
        acrescentava de novo, e na volta a variável aparecia duas vezes.
        """
        raiz = projeto_com_banco(bancos.completo().rename(columns={"idade": "idade "}))
        for comando in ("perfil", "descritiva", "perfil", "descritiva"):
            resultado = rodar(comando, RECORD_ID, "--sim")
            assert resultado.exit_code == 0, _saida(resultado)
        dicionario = (raiz / "dicionario.csv").read_text(encoding="utf-8-sig")
        assert dicionario.count("\nidade;") == 1
        assert "idade ;" not in dicionario
        assert (raiz / PASTA_ANALISES / PASTA_DESCRITIVA / "resumo_idade.csv").is_file()

    def test_quebra_de_linha_no_nome_da_coluna_nao_estraga_o_relatorio(
        self, rodar, projeto_com_banco
    ):
        """
        REGRESSÃO da 1.14.0: o `Peso` e `(kg)` do Alt+Enter no cabeçalho partiam o
        comentário do `resumo_*.csv` em duas linhas, a segunda sem `#`, e o relatório
        a tomava pelo cabeçalho da tabela — duas tabelas de uma coluna só no `.docx`,
        com `# variável: Peso` dentro, e o comando terminando com "Relatório escrito".
        """
        from docx import Document

        raiz = projeto_com_banco(bancos.completo().rename(columns={"imc": "imc\n(kg/m²)"}))
        for comando in ("perfil", "descritiva", "relatorio"):
            resultado = rodar(comando, RECORD_ID, "--sim")
            assert resultado.exit_code == 0, _saida(resultado)

        (resumo,) = (raiz / PASTA_ANALISES / PASTA_DESCRITIVA).glob("resumo_imc*.csv")
        linhas = resumo.read_text(encoding="utf-8-sig").splitlines()
        assert "# variável: imc (kg/m²)" in linhas
        cabecalho = next(linha for linha in linhas if not linha.startswith("#"))
        assert cabecalho == "estatistica;valor"

        documento = Document(str(next(raiz.glob("Relatorio_*.docx"))))
        for tabela in documento.tables:
            if len(tabela.rows) == 1:  # a caixa de aviso, de uma célula só
                continue
            assert len(tabela.columns) >= 2
            assert not any(
                celula.text.startswith("#") for linha in tabela.rows for celula in linha.cells
            )

    def test_regerar_avisa_que_arquivou(self, rodar, projeto_com_banco):
        projeto_com_banco()
        rodar("perfil", RECORD_ID, "--sim")
        rodar("descritiva", RECORD_ID, "--sim")
        saida = _saida(rodar("descritiva", RECORD_ID, "--sim"))
        assert PASTA_ANTIGAS in saida


class TestCruzamento:
    BLOCO = "cruzamento:\n  - [sexo, escolaridade]\n"

    def test_simula_por_padrao_e_mostra_a_tabela(self, rodar, projeto_com_rodada):
        """
        A simulação existe para ler o que vai para o documento antes de escrever:
        a tabela sai inteira no terminal, com as mesmas células do `.csv`.
        """
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        resultado = rodar("cruzamento", RECORD_ID)
        assert resultado.exit_code == 0
        assert not (raiz / PASTA_ANALISES / PASTA_CRUZAMENTO).exists()
        saida = _saida(resultado)
        assert "sexo × escolaridade" in saida
        assert "Feminino" in saida and "(sem informação)" in saida
        assert "Simulação" in saida

    def test_com_sim_escreve_a_pasta(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        assert rodar("cruzamento", RECORD_ID, "--sim").exit_code == 0
        pasta = raiz / PASTA_ANALISES / PASTA_CRUZAMENTO
        assert (pasta / "cruz_sexo_x_escolaridade.csv").is_file()
        assert (pasta / "manifesto.json").is_file()

    def test_sem_a_lista_sai_com_um_e_ensina_a_escrever(self, rodar, projeto_com_rodada):
        """
        O par do exemplo tem colchete, e colchete é marcação para o `rich`. A
        mensagem que ensina a escrever a lista não pode chegar sem ela.
        """
        projeto_com_rodada()
        resultado = rodar("cruzamento", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _saida(resultado)
        assert "Cruzamento" in saida
        assert "- [sexo, escolaridade]" in saida

    def test_par_com_numerica_sai_com_um(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "cruzamento:\n  - [sexo, idade]\n")
        resultado = rodar("cruzamento", RECORD_ID)
        assert resultado.exit_code == 1
        assert "`idade` está marcada `numerica`" in _saida(resultado)

    def test_rotulo_com_colchete_nao_vira_marcacao_do_rich(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        dicionario = raiz / "dicionario.csv"
        dicionario.write_text(
            dicionario.read_text(encoding="utf-8-sig").replace(
                "\nsexo;sexo;", "\nsexo;Sexo [autodeclarado];"
            ),
            encoding="utf-8-sig",
        )
        acrescentar_a_ficha(raiz, self.BLOCO)
        assert "Sexo [autodeclarado] × escolaridade" in _saida(rodar("cruzamento", RECORD_ID))

    def test_regerar_avisa_que_arquivou(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        rodar("cruzamento", RECORD_ID, "--sim")
        saida = _saida(rodar("cruzamento", RECORD_ID, "--sim"))
        assert PASTA_ANTIGAS in saida


class TestAssociacao:
    BLOCO = "associacao:\n  - [sexo, escolaridade]\n"

    def test_simula_por_padrao_e_mostra_a_tabela_e_a_escolha(self, rodar, projeto_com_rodada):
        """
        A simulação mostra a tabela que vai para o documento **e** por que cada par
        foi para o teste em que foi — é nela que a escolha se confere.
        """
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        resultado = rodar("associacao", RECORD_ID)
        assert resultado.exit_code == 0
        assert not (raiz / PASTA_ANALISES / PASTA_ASSOCIACAO).exists()
        saida = _saida(resultado)
        assert "Exato de Fisher" in saida
        assert "V de Cramér" in saida
        assert "Escolha do teste (regra de Cochran)" in saida
        assert "sexo × escolaridade: 2×3, n = 24" in saida
        assert "Simulação" in saida

    def test_com_sim_escreve_a_pasta(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        assert rodar("associacao", RECORD_ID, "--sim").exit_code == 0
        pasta = raiz / PASTA_ANALISES / PASTA_ASSOCIACAO
        assert (pasta / "associacao.csv").is_file()
        assert (pasta / "manifesto.json").is_file()

    def test_sem_a_lista_sai_com_um_e_ensina_as_duas_formas(self, rodar, projeto_com_rodada):
        projeto_com_rodada()
        resultado = rodar("associacao", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _saida(resultado)
        assert "Associação" in saida
        assert "- [sexo, desfecho]" in saida
        assert "- desfecho: [sexo, escolaridade, tabagismo]" in saida

    def test_o_help_mostra_as_duas_formas(self):
        """O colchete é marcação para o `rich`: sem o escape, o exemplo some."""
        saida = _saida(runner.invoke(app, ["associacao", "--help"]))
        assert "- [sexo, desfecho]" in saida
        assert "- desfecho: [sexo, escolaridade, tabagismo]" in saida

    def test_par_com_numerica_sai_com_um(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "associacao:\n  - [sexo, idade]\n")
        resultado = rodar("associacao", RECORD_ID)
        assert resultado.exit_code == 1
        assert "`idade` está marcada `numerica`" in _saida(resultado)

    def test_regerar_avisa_que_arquivou(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        rodar("associacao", RECORD_ID, "--sim")
        saida = _saida(rodar("associacao", RECORD_ID, "--sim"))
        assert PASTA_ANTIGAS in saida


class TestCorrelacao:
    BLOCO = "correlacao:\n  - [idade, imc]\n"

    def test_simula_por_padrao_e_mostra_a_tabela_e_a_escolha(self, rodar, projeto_com_rodada):
        """
        A simulação mostra a tabela que vai para o documento **e** por que cada par
        foi para o método em que foi — é nela que a escolha se confere.
        """
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        resultado = rodar("correlacao", RECORD_ID)
        assert resultado.exit_code == 0
        assert not (raiz / PASTA_ANALISES / PASTA_CORRELACAO).exists()
        saida = _saida(resultado)
        assert "Pearson" in saida and "IC 95%" in saida
        assert "Escolha do método (regra dos pressupostos)" in saida
        assert "idade × imc: n = 24; o Shapiro-Wilk não rejeita a normal" in saida
        assert "1 dispersão(ões) .png" in saida
        assert "Simulação" in saida

    def test_com_sim_escreve_a_pasta(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        assert rodar("correlacao", RECORD_ID, "--sim").exit_code == 0
        pasta = raiz / PASTA_ANALISES / PASTA_CORRELACAO
        assert (pasta / "correlacao.csv").is_file()
        assert (pasta / "disp_idade_x_imc.png").is_file()
        assert (pasta / "manifesto.json").is_file()

    def test_sem_graficos_nao_desenha(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        assert rodar("correlacao", RECORD_ID, "--sem-graficos", "--sim").exit_code == 0
        assert not list((raiz / PASTA_ANALISES / PASTA_CORRELACAO).glob("*.png"))

    def test_sem_a_lista_sai_com_um_e_ensina_as_tres_formas(self, rodar, projeto_com_rodada):
        projeto_com_rodada()
        resultado = rodar("correlacao", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _saida(resultado)
        assert "Correlação" in saida
        assert "- [idade, imc]" in saida
        assert "- [dor, ansiedade, kendall]" in saida

    def test_o_help_mostra_as_tres_formas(self):
        """O colchete é marcação para o `rich`: sem o escape, o exemplo some."""
        saida = _saida(runner.invoke(app, ["correlacao", "--help"]))
        assert "- [idade, imc]" in saida
        assert "- idade: [pressao, colesterol]" in saida
        assert "- [dor, ansiedade, kendall]" in saida

    def test_categorica_em_texto_sai_com_um(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "correlacao:\n  - [escolaridade, idade]\n")
        resultado = rodar("correlacao", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _saida(resultado)
        assert "Correlação" in saida
        assert "chegaram em texto" in saida

    def test_o_metodo_contra_a_regra_aparece_na_simulacao(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "correlacao:\n  - [idade, imc, kendall]\n")
        saida = _saida(rodar("correlacao", RECORD_ID))
        assert "Kendall escrito na ficha" in saida
        assert "contra a regra — ela escolheria Pearson" in saida
        assert "1 com o método escrito na ficha" in saida

    def test_regerar_avisa_que_arquivou(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        rodar("correlacao", RECORD_ID, "--sem-graficos", "--sim")
        saida = _saida(rodar("correlacao", RECORD_ID, "--sem-graficos", "--sim"))
        assert PASTA_ANTIGAS in saida


class TestRegressao:
    BLOCO = "regressao:\n  - imc: [idade, sexo]\n"

    def test_simula_por_padrao_e_mostra_o_resumo_e_os_coeficientes(
        self, rodar, projeto_com_rodada
    ):
        """
        A simulação mostra o resumo, a tabela de coeficientes de cada modelo **e** por
        que cada modelo é o que é — é nela que a escolha se confere.
        """
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        resultado = rodar("regressao", RECORD_ID)
        assert resultado.exit_code == 0
        assert not (raiz / PASTA_ANALISES / PASTA_REGRESSAO).exists()
        saida = _saida(resultado)
        assert "F = 6,23;" in saida and "p-valor" in saida
        assert "Regressão linear múltipla — imc ~ idade + sexo" in saida
        assert "sexo: Feminino" in saida and "referência" in saida
        assert "Modelos (pelo tipo do desfecho no dicionário)" in saida
        assert "imc ~ idade + sexo: n = 24; desfecho numérico com 2 preditores" in saida
        assert "2 figura(s) .png" in saida
        assert "Simulação" in saida

    def test_com_sim_escreve_a_pasta(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        resultado = rodar("regressao", RECORD_ID, "--sim")
        assert resultado.exit_code == 0
        assert "Regressão escrita." in _saida(resultado)
        pasta = raiz / PASTA_ANALISES / PASTA_REGRESSAO
        assert (pasta / "regressao.csv").is_file()
        assert (pasta / "coef_imc_idade_sexo.csv").is_file()
        assert (pasta / "residuos_imc_idade_sexo.png").is_file()
        assert (pasta / "manifesto.json").is_file()

    def test_sem_graficos_nao_desenha(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        assert rodar("regressao", RECORD_ID, "--sem-graficos", "--sim").exit_code == 0
        assert not list((raiz / PASTA_ANALISES / PASTA_REGRESSAO).glob("*.png"))

    def test_sem_a_lista_sai_com_um_e_ensina_a_forma(self, rodar, projeto_com_rodada):
        projeto_com_rodada()
        resultado = rodar("regressao", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _saida(resultado)
        assert "Regressão" in saida
        assert "- pas: [idade, imc, sexo]" in saida
        assert "evento: Sim" in saida

    def test_o_help_mostra_a_forma(self):
        """O colchete é marcação para o `rich`: sem o escape, o exemplo some."""
        saida = _saida(runner.invoke(app, ["regressao", "--help"]))
        assert "- pas: [idade]" in saida
        assert "- obito: [idade, sexo]" in saida

    def test_o_modelo_sem_numeros_aparece_na_simulacao(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "regressao:\n  - sexo: [escolaridade, idade, imc]\n")
        saida = _saida(rodar("regressao", RECORD_ID))
        assert "Logística" in saida
        assert "0 modelos ajustados" in saida or "modelo ajustado" in saida


class TestComparacao:
    BLOCO = "comparacao:\n  - [imc, 25]\n"

    def test_simula_por_padrao_e_mostra_a_tabela_e_a_escolha(self, rodar, projeto_com_rodada):
        """
        A simulação mostra a tabela que vai para o documento **e** por que cada item
        foi para o teste em que foi — é nela que a escolha se confere.
        """
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        resultado = rodar("comparacao", RECORD_ID)
        assert resultado.exit_code == 0
        assert not (raiz / PASTA_ANALISES / PASTA_COMPARACAO).exists()
        saida = _saida(resultado)
        assert "Escolha do teste (regra dos pressupostos)" in saida
        assert "imc: n = 24; o Shapiro-Wilk não rejeita a normal" in saida
        assert "→ t de Student (t =" in saida
        assert "uma_amostra.csv" in saida
        assert "Simulação" in saida

    def test_com_sim_escreve_a_pasta(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        assert rodar("comparacao", RECORD_ID, "--sim").exit_code == 0
        pasta = raiz / PASTA_ANALISES / PASTA_COMPARACAO
        assert (pasta / "uma_amostra.csv").is_file()
        assert (pasta / "manifesto.json").is_file()

    def test_sem_a_lista_sai_com_um_e_ensina_a_forma(self, rodar, projeto_com_rodada):
        projeto_com_rodada()
        resultado = rodar("comparacao", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _saida(resultado)
        assert "Comparação" in saida
        assert "- [imc, 25]" in saida
        assert "- [pas, 120, t]" in saida
        assert "- pareado: [pas_0, pas_1]" in saida

    def test_o_help_mostra_a_forma(self):
        """O colchete é marcação para o `rich`: sem o escape, o exemplo some."""
        saida = _saida(runner.invoke(app, ["comparacao", "--help"]))
        assert "- [imc, 25]" in saida
        assert "- [pas, 120, t]" in saida
        assert "- [imc, sexo]" in saida
        assert "- pareado: [pas_0, pas_1]" in saida
        assert "- repetidas: [pas_0, pas_1, pas_2]" in saida

    def test_a_virgula_decimal_sai_com_um_e_ensina_o_numero(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "comparacao:\n  - [imc, 24,9]\n")
        resultado = rodar("comparacao", RECORD_ID)
        assert resultado.exit_code == 1
        assert "`[imc, 24.9]`" in _saida(resultado)

    def test_categorica_sai_com_um(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "comparacao:\n  - [sexo, 1]\n")
        resultado = rodar("comparacao", RECORD_ID)
        assert resultado.exit_code == 1
        assert "a média de um código não é uma média" in _sem_moldura(resultado)

    def test_o_wilcoxon_e_o_t_contra_a_regra_aparecem_na_simulacao(
        self, rodar, projeto_com_rodada
    ):
        """
        A renda rejeita a normal: a regra vai para o Wilcoxon, e o t escrito no item
        roda contra ela, com a frase que diz o que ela faria.
        """
        raiz = projeto_com_rodada(bancos.para_comparar())
        acrescentar_a_ficha(raiz, "comparacao:\n  - [renda, 2500]\n  - [renda, 3000, t]\n")
        saida = _saida(rodar("comparacao", RECORD_ID))
        assert (
            "o Shapiro-Wilk rejeita a normal (p < 0,001) → Wilcoxon (V = 1080; p aproximado "
            "pela normal, com correção de continuidade, porque há 50 valores ou mais)."
        ) in saida
        assert "contra a regra — ela escolheria Wilcoxon" in saida
        assert "sem teste" not in saida
        assert "2 testes; 1 com o método escrito na ficha" in saida

    def test_os_testes_de_postos_escritos_entre_grupos(self, rodar, projeto_com_rodada):
        """
        O Mann-Whitney e o Kruskal-Wallis escritos no item: a simulação diz o W e o
        qui-quadrado, e com `--sim` as duas tabelas saem com a mediana e os quartis.
        """
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(
            raiz,
            "comparacao:\n  - [imc, sexo, mannwhitney]\n  - [idade, escolaridade, kruskal]\n",
        )
        saida = _saida(rodar("comparacao", RECORD_ID))
        assert "Mann-Whitney escrito na ficha (W =" in saida
        assert "Kruskal-Wallis escrito na ficha (χ² =" in saida
        assert "2 testes; 2 com o método escrito na ficha" in saida
        assert rodar("comparacao", RECORD_ID, "--sim").exit_code == 0
        pasta = raiz / PASTA_ANALISES / PASTA_COMPARACAO
        for nome in ("dois_grupos.csv", "k_grupos.csv"):
            cabecalho = next(
                linha
                for linha in (pasta / nome).read_text(encoding="utf-8-sig").splitlines()
                if linha and not linha.startswith("#")
            )
            assert ";mediana [Q1 a Q3];" in cabecalho

    def test_o_friedman_pela_regra_e_escrito_nas_repetidas(self, rodar, projeto_com_rodada):
        """
        A dor de 0 a 4 chega do `perfil` como código; marcada `numerica` na reunião,
        ela rejeita a normal e vai para o Friedman pela regra. O peso, em que a ANOVA
        não pode, vai pelo Friedman escrito no item.
        """
        raiz = projeto_com_rodada(bancos.para_comparar_repetidas())
        marcar_numericas(raiz, "dor_0", "dor_1", "dor_2")
        acrescentar_a_ficha(
            raiz,
            "comparacao:\n  - repetidas: [dor_0, dor_1, dor_2]\n"
            "  - repetidas: [peso_0, peso_1, peso_2]\n    metodo: friedman\n",
        )
        saida = _saida(rodar("comparacao", RECORD_ID))
        assert "→ Friedman (χ² = 2,08; 2 gl)." in saida
        assert "Friedman escrito na ficha (χ² = 80; 2 gl)" in saida
        assert rodar("comparacao", RECORD_ID, "--sim").exit_code == 0
        assert (raiz / PASTA_ANALISES / PASTA_COMPARACAO / "repetidas.csv").is_file()

    def test_regerar_avisa_que_arquivou(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        rodar("comparacao", RECORD_ID, "--sim")
        saida = _saida(rodar("comparacao", RECORD_ID, "--sim"))
        assert PASTA_ANTIGAS in saida

    def test_entre_grupos_a_simulacao_mostra_a_tabela_e_a_escolha(
        self, rodar, projeto_com_rodada
    ):
        """
        A regra escolhe o t de Welch entre os dois sexos, e a simulação mostra por quê
        — e avisa que doze valores por grupo é pouco para o Shapiro-Wilk rejeitar. A
        tabela dos grupos sai com o título, o bloco da comparação e uma linha por
        grupo.
        """
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "comparacao:\n  - [imc, 25]\n  - [imc, sexo]\n")
        resultado = rodar("comparacao", RECORD_ID)
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "Comparação entre dois grupos" in saida
        assert "Feminino" in saida and "Masculino" in saida
        assert "dois_grupos.csv" in saida and "uma_amostra.csv" in saida
        assert "não rejeita a normal em nenhum dos dois grupos" in saida
        assert "→ t de Welch (t =" in saida
        assert "t de Welch com 12 valores em Feminino e 12 valores em Masculino" in saida

    def test_tres_grupos_com_a_anova_escrita(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "comparacao:\n  - [idade, escolaridade, anova]\n")
        resultado = rodar("comparacao", RECORD_ID, "--sim")
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "Comparação entre três grupos ou mais" in saida
        assert "ANOVA escrita na ficha (F =" in saida
        pasta = raiz / PASTA_ANALISES / PASTA_COMPARACAO
        assert (pasta / "k_grupos.csv").is_file()

    def test_tres_grupos_pela_regra_vao_para_a_anova_de_welch(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "comparacao:\n  - [idade, escolaridade]\n")
        saida = _saida(rodar("comparacao", RECORD_ID))
        assert "não rejeita a normal em nenhum dos 3 grupos" in saida
        assert "→ ANOVA de Welch (F =" in saida

    def test_medidas_repetidas(self, rodar, projeto_com_rodada):
        """
        A tabela das repetidas na simulação, com o ε na frase da escolha, e o `.csv`
        dela com `--sim`.
        """
        raiz = projeto_com_rodada(bancos.para_comparar_repetidas())
        acrescentar_a_ficha(raiz, "comparacao:\n  - repetidas: [pas_0, pas_1, pas_2]\n")
        saida = _saida(rodar("comparacao", RECORD_ID))
        assert "Comparação entre medidas repetidas" in saida
        assert "não rejeita a normal em nenhuma das 3 medidas" in saida
        assert "→ ANOVA de medidas repetidas (F = 37,04; 1,84 e 67,96 gl; ε = 0,918)" in saida
        assert rodar("comparacao", RECORD_ID, "--sim").exit_code == 0
        assert (raiz / PASTA_ANALISES / PASTA_COMPARACAO / "repetidas.csv").is_file()

    def test_duas_medidas_sao_o_pareado(self, rodar, projeto_com_rodada):
        """
        A tabela do pareado na simulação, com a normalidade das diferenças na frase da
        escolha, e o `.csv` dela com `--sim`.
        """
        raiz = projeto_com_rodada(bancos.para_comparar_repetidas())
        acrescentar_a_ficha(raiz, "comparacao:\n  - pareado: [pas_0, pas_1]\n")
        resultado = rodar("comparacao", RECORD_ID)
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "Comparação entre duas medidas pareadas" in saida
        assert "o Shapiro-Wilk não rejeita a normal das diferenças (p = 0,434)" in saida
        assert "→ t pareado (t = 5,08; 38 gl)" in saida
        assert rodar("comparacao", RECORD_ID, "--sim").exit_code == 0
        pasta = raiz / PASTA_ANALISES / PASTA_COMPARACAO
        assert sorted(p.name for p in pasta.iterdir()) == ["manifesto.json", "pareado.csv"]

    def test_duas_numericas_entre_colchetes_ensinam_o_pareado(self, rodar, projeto_com_rodada):
        """
        O pedido que levou ao pareado: duas equações da mesma TFG, nos mesmos pacientes,
        escritas como uma comparação entre grupos e com o método no terceiro lugar. A
        recusa diz como leu o item e escreve o do pareado — com os nomes de coluna como
        eles vêm, com espaço —, e o item escrito assim roda.
        """
        from statistics import NormalDist

        import pandas as pd

        escores = [NormalDist().inv_cdf((j + 0.5) / 40) for j in range(40)]
        ckd = [round(90 + 20 * escores[(7 * i) % 40], 1) for i in range(40)]
        ekfc = [round(v - 3 + 2 * escores[(11 * i) % 40], 1) for i, v in enumerate(ckd)]
        raiz = projeto_com_rodada(pd.DataFrame({"CKD EPI": ckd, "EKFC": ekfc}))
        acrescentar_a_ficha(raiz, "comparacao:\n  - [CKD EPI, EKFC, student]\n")
        resultado = rodar("comparacao", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _sem_moldura(resultado)
        assert (
            "[CKD EPI, EKFC, student] — lido como a média de `CKD EPI` entre os grupos de "
            "`EKFC`, pelo t de Student; mas o segundo nome é o da variável de grupo, que "
            "precisa ser `categorica`, e `EKFC` está marcada `numerica`"
        ) in saida
        assert (
            "são um pareado: o item `- pareado: [CKD EPI, EKFC]`, com o método, quando "
            "quiser escolhê-lo, na chave `metodo:` ao lado"
        ) in saida
        assert "ainda não está no FlatCap" not in saida

        ficha = raiz / ARQUIVO_PROJETO
        texto = ficha.read_text(encoding="utf-8")
        ficha.write_text(
            texto.replace("- [CKD EPI, EKFC, student]", "- pareado: [CKD EPI, EKFC]"),
            encoding="utf-8",
        )
        resultado = rodar("comparacao", RECORD_ID)
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "CKD EPI e EKFC: n = 40 com as duas medidas" in saida
        assert "→ t pareado (t =" in saida

    def test_entre_grupos_com_sim_escreve_as_duas_tabelas(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "comparacao:\n  - [imc, 25]\n  - [imc, sexo, student]\n")
        assert rodar("comparacao", RECORD_ID, "--sim").exit_code == 0
        pasta = raiz / PASTA_ANALISES / PASTA_COMPARACAO
        assert (pasta / "uma_amostra.csv").is_file()
        assert (pasta / "dois_grupos.csv").is_file()

    def test_o_metodo_de_dois_grupos_em_tres_sai_com_um(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "comparacao:\n  - [imc, escolaridade, student]\n")
        resultado = rodar("comparacao", RECORD_ID)
        assert resultado.exit_code == 1
        assert "`student` não se aplica a 3 grupos" in _sem_moldura(resultado)


class TestCaracterizacao:
    BLOCO = "caracterizacao:\n  - sexo: [idade, imc, escolaridade]\n"

    def test_simula_por_padrao_e_mostra_a_tabela_e_a_escolha(self, rodar, projeto_com_rodada):
        """
        A simulação mostra a tabela que vai para o documento, com o rodapé, **e** por que
        cada linha saiu na forma e no teste em que saiu.
        """
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        resultado = rodar("caracterizacao", RECORD_ID)
        assert resultado.exit_code == 0
        assert not (raiz / PASTA_ANALISES / PASTA_CARACTERIZACAO).exists()
        saida = _saida(resultado)
        assert "Características dos participantes, por sexo" in saida
        assert "a t de Welch; b Exato de Fisher." in saida
        assert "Escolha da forma e do teste:" in saida
        assert "idade por sexo: n = 24 (12 em Feminino e 12 em Masculino)" in saida
        assert "Percentuais sobre os casos com resposta." in saida
        assert "caracterizacao_sexo.csv" in saida
        assert "Simulação" in saida

    def test_com_sim_escreve_a_pasta(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, self.BLOCO)
        resultado = rodar("caracterizacao", RECORD_ID, "--sim")
        assert resultado.exit_code == 0
        assert "Caracterização escrita." in _saida(resultado)
        pasta = raiz / PASTA_ANALISES / PASTA_CARACTERIZACAO
        assert (pasta / "caracterizacao_sexo.csv").is_file()
        assert (pasta / "manifesto.json").is_file()

    def test_sem_a_lista_sai_com_um_e_ensina_a_forma(self, rodar, projeto_com_rodada):
        projeto_com_rodada()
        resultado = rodar("caracterizacao", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _saida(resultado)
        assert "Caracterização" in saida
        assert "- sexo: [idade, imc, escolaridade]" in saida
        assert "- por: sexo" in saida

    def test_o_item_fora_do_dicionario_sai_com_um(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "caracterizacao:\n  - sexo: [peso]\n")
        resultado = rodar("caracterizacao", RECORD_ID)
        assert resultado.exit_code == 1
        assert "`peso` não está no dicionario.csv" in _sem_moldura(resultado)

    def test_o_help_mostra_a_forma(self):
        """O colchete é marcação para o `rich`: sem o escape, o exemplo some."""
        saida = _saida(runner.invoke(app, ["caracterizacao", "--help"]))
        assert "- sexo: [idade, imc, escolaridade]" in saida
        assert "- [idade, imc, sexo]" in saida
        assert "p: nao" in saida

    def test_o_lote_roda_a_caracterizacao(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        escrever_analises(raiz, "analises: [caracterizacao]")
        acrescentar_a_ficha(raiz, self.BLOCO)
        resultado = rodar("analisar", RECORD_ID, "--sim")
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "Caracterização escrita." in saida
        assert "1 tabela" in saida


class TestAnalisar:
    LISTA = "analises: [descritiva, cruzamento, comparacao]"
    # O segundo item da comparação é o que dá aviso — 12 casos por grupo —, e o
    # `--resumo` precisa de um aviso para mostrar.
    BLOCOS = TestCruzamento.BLOCO + "comparacao:\n  - [imc, 25]\n  - [imc, sexo]\n"

    @pytest.fixture
    def projeto_do_lote(self, projeto_com_banco):
        """
        Banco, dicionário, a lista e os blocos — sem rodada nenhuma, para que o lote e
        os comandos um por um partam do mesmo lugar.
        """

        def montar(lista: str | None = None, blocos: str | None = None):
            from flatcap.perfil import executar_perfil, preparar_perfil

            raiz = projeto_com_banco()
            executar_perfil(preparar_perfil(raiz))
            escrever_analises(raiz, lista or self.LISTA)
            acrescentar_a_ficha(raiz, self.BLOCOS if blocos is None else blocos)
            return raiz

        return montar

    def test_simula_por_padrao_e_mostra_cada_analise_e_o_lote(self, rodar, projeto_do_lote):
        raiz = projeto_do_lote()
        resultado = rodar("analisar", RECORD_ID, "--sem-graficos")
        assert resultado.exit_code == 0
        assert not any((raiz / PASTA_ANALISES).iterdir())
        saida = _saida(resultado)
        assert "1/3 descritiva" in saida
        assert "2/3 cruzamento" in saida
        assert "3/3 comparacao" in saida
        assert "sexo × escolaridade" in saida  # a tabela do cruzamento, inteira
        assert "Escolha do teste (regra dos pressupostos)" in saida  # a nota da comparação
        assert "O lote" in saida
        assert "3 análises da lista `analises:` do projeto.yaml" in saida
        assert "Repita com --sim para escrever as 3 análises." in saida

    def test_a_saida_de_cada_analise_e_a_do_comando_dela(self, rodar, projeto_do_lote):
        """
        A escolha da saída foi "tudo, e o resumo no fim": o que o comando de cada
        análise mostraria antes de escrever está dentro da saída do lote, igual.
        """
        projeto_do_lote()
        lote = _saida(rodar("analisar", RECORD_ID, "--sem-graficos"))
        for comando in (
            ("descritiva", RECORD_ID, "--sem-graficos"),
            ("cruzamento", RECORD_ID),
            ("comparacao", RECORD_ID),
        ):
            sozinho = _saida(rodar(*comando)).split(" Simulação. ")[0]
            assert sozinho in lote, comando[0]

    def test_resumo_mostra_so_o_lote_e_os_avisos(self, rodar, projeto_do_lote):
        projeto_do_lote()
        resultado = rodar("analisar", RECORD_ID, "--sem-graficos", "--resumo")
        assert resultado.exit_code == 0
        saida = _saida(resultado)
        assert "1/3" not in saida
        assert "sexo × escolaridade" not in saida
        assert "3 análises da lista `analises:` do projeto.yaml" in saida
        assert "comparacao: `imc` por `sexo`: t de Welch com 12 valores" in saida

    def test_com_sim_escreve_todas(self, rodar, projeto_do_lote):
        raiz = projeto_do_lote()
        resultado = rodar("analisar", RECORD_ID, "--sem-graficos", "--sim")
        assert resultado.exit_code == 0
        for pasta in (PASTA_DESCRITIVA, PASTA_CRUZAMENTO, PASTA_COMPARACAO):
            assert (raiz / PASTA_ANALISES / pasta / "manifesto.json").is_file()
        saida = _saida(resultado)
        assert "Descritiva escrita." in saida
        assert "Cruzamento escrito." in saida
        assert "Comparação escrita." in saida
        assert "Lote escrito. 3 análises da lista em 3. Análises/" in saida
        assert f"flatcap relatorio {RECORD_ID} --sim" in saida

    def test_o_lote_e_a_soma_dos_comandos(
        self, rodar, projeto_do_lote, congelar_relogio, root, tmp_path, monkeypatch
    ):
        """
        O critério de pronto do `analises.py`, pela linha de comando inteira: o mesmo
        `FLATCAP_ROOT` em duas cópias, o lote numa e os três comandos na outra, com o
        relógio parado. `3. Análises/` sai igual byte a byte, e o histórico do lote é o
        dos comandos mais a linha dele.
        """
        from conftest import PASTA, PROJETO, linhas_do_historico

        congelar_relogio()
        raiz = projeto_do_lote()
        outro_root = tmp_path / "OutroRoot"
        shutil.copytree(root, outro_root)
        outra = outro_root / PASTA / PROJETO

        assert rodar("analisar", RECORD_ID, "--sem-graficos", "--sim").exit_code == 0
        monkeypatch.setenv("FLATCAP_ROOT", str(outro_root))
        assert rodar("descritiva", RECORD_ID, "--sem-graficos", "--sim").exit_code == 0
        assert rodar("cruzamento", RECORD_ID, "--sim").exit_code == 0
        assert rodar("comparacao", RECORD_ID, "--sim").exit_code == 0

        def arquivos(pasta):
            return {
                str(caminho.relative_to(pasta)): caminho.read_bytes()
                for caminho in sorted((pasta / PASTA_ANALISES).rglob("*"))
                if caminho.is_file()
            }

        assert arquivos(raiz) == arquivos(outra)
        assert linhas_do_historico(raiz)[:-1] == linhas_do_historico(outra)

    def test_o_historico_ganha_a_linha_de_cada_analise_e_a_do_lote(
        self, rodar, projeto_do_lote
    ):
        from conftest import linhas_do_historico

        raiz = projeto_do_lote()
        antes = len(linhas_do_historico(raiz))
        rodar("analisar", RECORD_ID, "--sem-graficos", "--sim")
        linhas = linhas_do_historico(raiz)
        assert len(linhas) == antes + 4
        assert f"`flatcap analisar {RECORD_ID}`" in linhas[-1]

    def test_lista_vazia_sai_com_um_e_ensina_a_linha(self, rodar, projeto_com_rodada):
        """O colchete da linha pronta é marcação para o `rich`: ela não pode sumir."""
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, TestCruzamento.BLOCO)
        resultado = rodar("analisar", RECORD_ID)
        assert resultado.exit_code == 1
        saida = _sem_moldura(resultado)
        assert "Análises" in saida
        assert "analises: [descritiva, cruzamento]" in saida

    def test_as_recusas_saem_num_painel_por_analise(self, rodar, projeto_do_lote):
        raiz = projeto_do_lote(
            "analises: [descritiva, correlacao, comparacao]",
            "correlacao:\n  - [idade, peso]\ncomparacao:\n  - [sexo, 25]\n",
        )
        resultado = rodar("analisar", RECORD_ID, "--sem-graficos")
        assert resultado.exit_code == 1
        saida = _sem_moldura(resultado)
        assert "Correlação" in saida and "Comparação" in saida
        assert "`peso` não está no dicionario.csv" in saida
        assert "2 das 3 análises da lista recusaram" in saida
        assert "Nada foi escrito nem arquivado" in saida
        assert not any((raiz / PASTA_ANALISES).iterdir())

    def test_nome_desconhecido_sai_com_um(self, rodar, projeto_do_lote):
        projeto_do_lote("analises: [descritiva, associação]", "")
        resultado = rodar("analisar", RECORD_ID)
        assert resultado.exit_code == 1
        assert "escreva `associacao`, sem acento" in _sem_moldura(resultado)

    def test_o_help_mostra_a_forma_da_lista(self):
        """O colchete é marcação para o `rich`: sem o escape, o exemplo some."""
        saida = _saida(runner.invoke(app, ["analisar", "--help"]))
        assert "analises: [descritiva, normalidade, correlacao, comparacao]" in saida
        assert "--resumo" in saida

    def test_o_painel_nao_promete_o_desfazer_que_falhou(self, rodar, projeto_do_lote, monkeypatch):
        """
        REGRESSÃO da 1.18.1: o painel dizia "foi desfeito" mesmo quando uma etapa do
        desfazer falhava, com a rodada anterior ainda em `2. Versões antigas/`.
        """
        def desfazer_pela_metade(_plano):
            erro = OSError(28, "No space left on device")
            erro.add_note("Falhei ao desfazer uma etapa (pasta aberta). Confira a pasta.")
            raise erro

        projeto_do_lote()
        monkeypatch.setattr("flatcap.cruzamento.executar_cruzamento", desfazer_pela_metade)
        resultado = rodar("cruzamento", RECORD_ID, "--sim")
        assert resultado.exit_code == 1
        saida = _sem_moldura(resultado)
        assert "Falhei ao desfazer uma etapa (pasta aberta)" in saida
        assert "foi desfeito" not in saida

    def test_a_falha_de_escrita_vira_painel_e_diz_onde_parou(
        self, rodar, projeto_do_lote, monkeypatch
    ):
        def disco_cheio(_plano):
            raise OSError(28, "No space left on device")

        projeto_do_lote()
        monkeypatch.setattr("flatcap.cruzamento.executar_cruzamento", disco_cheio)
        resultado = rodar("analisar", RECORD_ID, "--sem-graficos", "--sim")
        assert resultado.exit_code == 1
        saida = _sem_moldura(resultado)
        assert "Descritiva escrita." in saida
        assert "Escrita em disco" in saida
        assert "No space left on device" in saida
        assert "Parou na análise `cruzamento`" in saida
        assert "A análise `comparacao` não rodou." in saida

    def test_o_ctrl_c_sai_com_130_e_diz_onde_parou(self, rodar, projeto_do_lote, monkeypatch):
        """
        O `click` diria só «Aborted!». O que sobra para saber depois de um Ctrl+C no
        meio do lote é qual análise ficou escrita e qual pode ter ficado pela metade.
        """

        def interrompe(_plano):
            raise KeyboardInterrupt

        projeto_do_lote()
        monkeypatch.setattr("flatcap.cruzamento.executar_cruzamento", interrompe)
        resultado = rodar("analisar", RECORD_ID, "--sem-graficos", "--sim")
        assert resultado.exit_code == 130
        saida = _sem_moldura(resultado)
        assert "Interrompido" in saida
        assert "pode ter ficado pela metade" in saida

    def test_nao_toca_a_rede(self, rodar, projeto_do_lote, monkeypatch):
        def bomba(*_a, **_k):
            raise AssertionError("o lote tentou falar com a rede")

        monkeypatch.setattr("flatcap.redcap.requests.post", bomba)
        projeto_do_lote()
        assert rodar("analisar", RECORD_ID, "--sem-graficos").exit_code == 0
        assert rodar("analisar", RECORD_ID, "--sem-graficos", "--sim").exit_code == 0

    def test_toda_analise_do_registro_sabe_se_mostrar(self):
        """
        Uma análise que o lote rodasse sem estar no `_NA_TELA` seria uma análise que ele
        não saberia mostrar — o `KeyError` apareceria no meio da simulação.
        """
        from flatcap.analises import REGISTRO
        from flatcap.cli import _NA_TELA

        assert set(_NA_TELA) == {registro.nome for registro in REGISTRO}


class TestRelatorio:
    def test_simula_por_padrao(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        resultado = rodar("relatorio", RECORD_ID)
        assert resultado.exit_code == 0
        assert not list(raiz.glob("Relatorio_*.docx"))

    def test_com_sim_escreve(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        resultado = rodar("relatorio", RECORD_ID, "--sim")
        assert resultado.exit_code == 0
        assert list(raiz.glob("Relatorio_*.docx"))

    def test_a_simulacao_mostra_que_o_projeto_vai_ficar_pronto(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        antes = (raiz / ARQUIVO_PROJETO).read_bytes()
        saida = _saida(rodar("relatorio", RECORD_ID))
        assert "status: em andamento → pronto" in saida
        assert (raiz / ARQUIVO_PROJETO).read_bytes() == antes

    def test_com_sim_o_projeto_fica_pronto_e_o_painel_mostra(self, rodar, projeto_com_rodada):
        from flatcap.ficha import ler

        raiz = projeto_com_rodada()
        saida = _saida(rodar("relatorio", RECORD_ID, "--sim"))
        assert "O projeto passou para `pronto`" in saida
        assert ler(raiz).status == "pronto"

        painel = _saida(rodar("status"))
        assert "pronto" in painel and "Projeto 042" in painel

    def test_sem_descritiva_sai_com_um(self, rodar, projeto_com_banco):
        projeto_com_banco()
        resultado = rodar("relatorio", RECORD_ID)
        assert resultado.exit_code == 1
        assert "flatcap descritiva" in _saida(resultado)

    def test_o_alerta_aparece_no_terminal_e_avisa_para_ler_antes_de_enviar(
        self, rodar, projeto_com_rodada
    ):
        from flatcap.projeto import PASTA_DADOS

        raiz = projeto_com_rodada()
        alvo = raiz / PASTA_DADOS / "00_redcap_2026-09-01_banco.csv"
        alvo.write_text("estragado", encoding="utf-8")
        saida = _saida(rodar("relatorio", RECORD_ID, "--sim"))
        assert "Vai escrito no documento" in saida
        assert "Leia antes de enviar" in saida

    def test_titulo_troca_o_titulo(self, rodar, projeto_com_rodada):
        raiz = projeto_com_rodada()
        rodar("relatorio", RECORD_ID, "--titulo", "Relatório parcial", "--sim")
        from docx import Document

        documento = Document(str(next(raiz.glob("Relatorio_*.docx"))))
        assert documento.paragraphs[0].text == "Relatório parcial"

    def test_a_simulacao_mostra_o_titulo_que_sera_escrito(self, rodar, projeto_com_rodada):
        """
        A simulação existe para mostrar o que seria gravado. O cabeçalho do
        `relatorio` traz projeto, rodada, banco e modelo — e **não** traz o
        título, então `--titulo` só se confere depois de executar, que é
        exatamente o que a simulação existe para evitar.

        Uma linha em `_cabecalho_do_relatorio` resolve.
        """
        projeto_com_rodada()
        saida = _saida(rodar("relatorio", RECORD_ID, "--titulo", "Relatório parcial"))
        assert "Relatório parcial" in saida

    def test_template_inexistente_sai_com_um(self, rodar, projeto_com_rodada, tmp_path):
        projeto_com_rodada()
        resultado = rodar("relatorio", RECORD_ID, "--template", str(tmp_path / "x.docx"))
        assert resultado.exit_code == 1


class TestTemplate:
    def test_simula_por_padrao(self, rodar, root):
        resultado = rodar("template")
        assert resultado.exit_code == 0
        assert not (root / "template.docx").exists()

    def test_com_sim_escreve_no_root(self, rodar, root):
        assert rodar("template", "--sim").exit_code == 0
        assert (root / "template.docx").is_file()

    def test_avisa_que_vai_substituir(self, rodar, root):
        (root / "template.docx").write_bytes(b"PK")
        assert "seus ajustes no Word se perdem" in _saida(rodar("template"))

    def test_saida_escolhe_o_destino(self, rodar, tmp_path):
        alvo = tmp_path / "meu_modelo.docx"
        rodar("template", "--saida", str(alvo), "--sim")
        assert alvo.is_file()


# ── O que vale para todos ───────────────────────────────────────────────────


class TestInvariantes:
    @pytest.mark.parametrize(
        "comando",
        [
            ("novo", "40"),
            ("amostragem", RECORD_ID),
            ("dados", "adicionar", RECORD_ID, "ARQUIVO"),
            ("perfil", RECORD_ID),
            ("descritiva", RECORD_ID),
            ("normalidade", RECORD_ID),
            ("cruzamento", RECORD_ID),
            ("associacao", RECORD_ID),
            ("correlacao", RECORD_ID),
            ("comparacao", RECORD_ID),
            ("analisar", RECORD_ID),
            ("relatorio", RECORD_ID),
            ("template",),
        ],
    )
    def test_todo_comando_que_escreve_tem_a_opcao_sim(self, comando):
        caminho = list(comando[:-1]) if len(comando) > 1 else list(comando)
        ajuda = runner.invoke(app, [*caminho, "--help"])
        texto = " ".join(ajuda.output.split())
        assert "--sim" in texto

    def test_nenhum_comando_de_disco_toca_a_rede(self, rodar, projeto_com_rodada, monkeypatch):
        """
        Do `dados adicionar` em diante, nada fala com o REDCap. A prova é
        substituir o `requests.post` por uma bomba.
        """

        def bomba(*_a, **_k):
            raise AssertionError("um comando de disco tentou falar com a rede")

        monkeypatch.setattr("flatcap.redcap.requests.post", bomba)
        raiz = projeto_com_rodada()
        acrescentar_a_ficha(
            raiz,
            TestCruzamento.BLOCO
            + TestAssociacao.BLOCO
            + TestCorrelacao.BLOCO
            + TestComparacao.BLOCO,
        )
        assert rodar("amostragem", RECORD_ID).exit_code == 0
        TestAmostragem.desenhar(raiz)
        for comando in (
            ("status",),
            ("status", RECORD_ID),
            ("status", RECORD_ID, "--aguardando"),
            ("amostragem", RECORD_ID),
            ("dados", "listar", RECORD_ID),
            ("perfil", RECORD_ID),
            ("descritiva", RECORD_ID),
            ("normalidade", RECORD_ID, "--sem-graficos"),
            ("cruzamento", RECORD_ID),
            ("associacao", RECORD_ID),
            ("correlacao", RECORD_ID, "--sem-graficos"),
            ("comparacao", RECORD_ID),
            ("relatorio", RECORD_ID),
        ):
            assert rodar(*comando).exit_code == 0, comando

    def test_o_historico_ganha_uma_linha_por_comando_que_escreve(
        self, rodar, projeto_com_banco
    ):
        from conftest import linhas_do_historico

        raiz = projeto_com_banco()
        acrescentar_a_ficha(
            raiz,
            TestCruzamento.BLOCO
            + TestAssociacao.BLOCO
            + TestCorrelacao.BLOCO
            + TestComparacao.BLOCO,
        )
        antes = len(linhas_do_historico(raiz))
        rodar("amostragem", RECORD_ID, "--sim")  # o modelo do desenho.yaml
        rodar("amostragem", RECORD_ID, "--sim")  # a conta, com o modelo como veio
        rodar("perfil", RECORD_ID, "--sim")
        rodar("descritiva", RECORD_ID, "--sim")
        rodar("normalidade", RECORD_ID, "--sem-graficos", "--sim")
        rodar("cruzamento", RECORD_ID, "--sim")
        rodar("associacao", RECORD_ID, "--sim")
        rodar("correlacao", RECORD_ID, "--sem-graficos", "--sim")
        rodar("comparacao", RECORD_ID, "--sim")
        rodar("relatorio", RECORD_ID, "--sim")
        rodar("status", RECORD_ID, "--finalizado")  # sem `--sim`: a troca é escrita na hora
        assert len(linhas_do_historico(raiz)) == antes + 11

    def test_a_cli_nao_tem_regra_de_negocio(self):
        """
        "Quais são as 10 mais recentes" está em `modelo.py`, não aqui, porque dá
        para testá-la sem simular terminal. O guarda: a `cli` não faz conta
        estatística nem abre banco no topo do módulo.
        """
        import ast
        import inspect

        import flatcap.cli as modulo

        arvore = ast.parse(inspect.getsource(modulo))
        topo = {
            alias.name.split(".")[0]
            for no in arvore.body
            if isinstance(no, ast.Import)
            for alias in no.names
        } | {
            no.module.split(".")[0]
            for no in arvore.body
            if isinstance(no, ast.ImportFrom) and no.module
        }
        assert {"pandas", "matplotlib", "docx"}.isdisjoint(topo)
