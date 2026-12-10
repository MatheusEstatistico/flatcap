# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
A pasta do projeto — Fase 2.

A decisão central da fase é `preparar`/`executar`, e o teste dela é o mesmo de
todas as outras: **o que a simulação desenha é lido do próprio plano**. Se a
simulação percorresse um caminho de código e a execução percorresse outro, a
rede de proteção seria decorativa.
"""

from __future__ import annotations

import hashlib
import os
import stat
from datetime import date, datetime

import pytest
from ruamel.yaml import YAML

from conftest import AGORA, linhas_do_historico
from flatcap.config import Config
from flatcap.ficha import ler as ler_ficha
from flatcap.modelo import CAMPO_ANEXO
from flatcap.nomes import LIMITE_CAMINHO_EXCEL, encurtar_nome, separar_extensao
from flatcap.projeto import (
    ARQUIVO_HISTORICO,
    ARQUIVO_PROJETO,
    PASTA_DADOS,
    PASTA_DESCRITIVA,
    STATUS,
    STATUS_INICIAL,
    SUBPASTAS,
    CaminhoLongoError,
    ClienteIncompletoError,
    ProjetoExistenteError,
    RegistroNaoEncontradoError,
    anotar,
    executar,
    frase_do_status,
    marcar_somente_leitura,
    nome_do_banco,
    preparar,
    tamanho_legivel,
)
from flatcap.redcap import ArquivoAusenteError, ArquivoRedcap

ANEXO = ArquivoRedcap(nome="banco do cliente.xlsx", conteudo=b"PK\x03\x04dados", tipo_mime="")


@pytest.fixture
def cfg(root) -> Config:
    return Config(api_url="https://x/redcap/api/", token="0" * 32, root=root)


@pytest.fixture
def redcap(monkeypatch):
    """
    Substitui as duas chamadas de rede que o `preparar` faz.
    """

    def instalar(registros, anexo=ANEXO):
        monkeypatch.setattr(
            "flatcap.projeto.exportar_registros", lambda *a, **k: registros
        )

        def exportar(*_a, **_k):
            if anexo is None:
                raise ArquivoAusenteError("sem anexo")
            return anexo

        monkeypatch.setattr("flatcap.projeto.exportar_arquivo", exportar)

    return instalar


REGISTRO = {
    "record_id": "42", "intro": "1", "matricula1": "00742",
    "prof1": "José Antônio de Sá", CAMPO_ANEXO: "banco.xlsx",
}


# ── O desenho da pasta ──────────────────────────────────────────────────────


def test_as_subpastas_sao_tres_e_nao_ha_pasta_de_relatorios():
    """
    Desvio deliberado do apêndice A do roteiro, registrado num comentário do
    `projeto.py` para que a Fase 6 não inventasse a pasta de volta — e ela não
    inventou. O `.docx` fica na raiz, que é onde a mão alcança primeiro.
    """
    assert SUBPASTAS == ("1. Dados originais", "2. Versões antigas", "3. Análises")
    assert not any("Relat" in nome for nome in SUBPASTAS)


def test_a_pasta_da_amostragem_nao_e_das_que_o_novo_cria(tmp_path):
    """
    A quarta pasta nasce no `flatcap amostragem`, que vem depois do `novo`: o `novo` não
    sabe se o pedido é de amostragem, e o projeto que nunca amostra não ganha uma pasta
    vazia.
    """
    from flatcap.projeto import (
        ARQUIVO_DESENHO,
        PASTA_AMOSTRAGEM,
        PASTA_ANTIGAS_DA_AMOSTRAGEM,
        pasta_da_amostragem,
    )

    assert PASTA_AMOSTRAGEM == "4. Amostragem"
    assert PASTA_AMOSTRAGEM not in SUBPASTAS
    assert ARQUIVO_DESENHO == "desenho.yaml"
    assert PASTA_ANTIGAS_DA_AMOSTRAGEM == "Versões antigas"
    assert pasta_da_amostragem(tmp_path) == tmp_path / "4. Amostragem"


def test_a_pasta_da_descritiva_mora_aqui():
    """
    Subiu do `descritiva.py` na Fase 6: o desenho da pasta é assunto deste
    módulo, e o `relatorio.py` precisa saber onde a rodada está sem importar o
    módulo que carrega o `pandas`.
    """
    from flatcap.descritiva import PASTA_DESCRITIVA as reexportado

    assert PASTA_DESCRITIVA == reexportado == "descritiva"


class TestNomeDoBanco:
    def test_o_prefixo_ordena_e_marca_a_versao_intocada(self):
        nome = nome_do_banco(ANEXO, date(2026, 9, 1), "42")
        assert nome.startswith("00_redcap_2026-09-01_")

    def test_o_nome_original_e_sanitizado(self):
        anexo = ArquivoRedcap(nome="base: final*.xlsx", conteudo=b"x", tipo_mime="")
        nome = nome_do_banco(anexo, date(2026, 9, 1), "42")
        assert ":" not in nome and "*" not in nome

    def test_sem_nome_usa_o_record_id(self):
        anexo = ArquivoRedcap(nome="", conteudo=b"x", tipo_mime="")
        assert "banco_42" in nome_do_banco(anexo, date(2026, 9, 1), "42")

    def test_sem_extensao_deduz_do_mime(self):
        anexo = ArquivoRedcap(nome="base", conteudo=b"x", tipo_mime="text/csv")
        assert nome_do_banco(anexo, date(2026, 9, 1), "42").endswith(".csv")

    def test_mime_generico_nao_inventa_extensao(self):
        anexo = ArquivoRedcap(nome="base", conteudo=b"x", tipo_mime="application/octet-stream")
        assert nome_do_banco(anexo, date(2026, 9, 1), "42").endswith("base")


class TestCaminhoLongo:
    """
    O caso real: o cliente anexou `<título inteiro do estudo>.csv.zip`, a pasta base
    mora no OneDrive, e o caminho do banco passou de 260 caracteres. O Windows
    criou as pastas e recusou o arquivo com um `[Errno 2]` que não dizia o motivo.
    """

    TITULO = (
        "Avaliacao da qualidade de vida visual em pacientes de um ambulatorio "
        "universitario.csv.zip"
    )

    def test_a_extensao_dupla_fica_inteira(self):
        assert separar_extensao(self.TITULO)[1] == ".csv.zip"
        assert separar_extensao("banco v2.1 final.xlsx") == ("banco v2.1 final", ".xlsx")
        assert separar_extensao(".env") == (".env", "")

    def test_encurtar_preserva_a_extensao(self):
        curto = encurtar_nome(self.TITULO, 40)
        assert len(curto) <= 40
        assert curto.endswith(".csv.zip")
        assert curto.startswith("Avaliacao da qualidade")

    def test_nome_que_cabe_nao_muda(self):
        assert encurtar_nome("banco.xlsx", 40) == "banco.xlsx"

    def test_o_nome_do_banco_respeita_o_maximo(self):
        anexo = ArquivoRedcap(nome=self.TITULO, conteudo=b"x", tipo_mime="")
        nome = nome_do_banco(anexo, date(2026, 12, 10), "229", maximo=62)
        assert len(nome) <= 62
        assert nome.startswith("00_redcap_2026-12-10_Avaliacao")
        assert nome.endswith(".csv.zip")

    def test_preparar_encurta_o_banco_para_caber_no_excel(self, tmp_path, redcap):
        # A pasta base fica com 90 caracteres, seja qual for o `tmp_path` da máquina:
        # o do Windows já passa de 90, e a de 90 deixa o banco precisando encurtar.
        sobra = 90 - len(str(tmp_path)) - 1
        fundo = tmp_path / ("p" * sobra) if sobra > 0 else tmp_path
        fundo.mkdir(parents=True, exist_ok=True)
        cfg = Config(api_url="https://x/redcap/api/", token="0" * 32, root=fundo)
        redcap([REGISTRO], anexo=ArquivoRedcap(nome=self.TITULO, conteudo=b"x", tipo_mime=""))
        plano = preparar(cfg, "42", agora=AGORA)
        assert len(str(plano.banco.caminho)) <= LIMITE_CAMINHO_EXCEL
        assert len(plano.banco.caminho.name) < len("00_redcap_2026-09-09_" + self.TITULO)
        assert plano.banco.caminho.name.endswith(".csv.zip")

    def test_pasta_longa_demais_e_recusada_antes_de_escrever(self, tmp_path, redcap):
        fundo = tmp_path / ("p" * 120) / ("q" * 120)
        fundo.mkdir(parents=True)
        cfg = Config(api_url="https://x/redcap/api/", token="0" * 32, root=fundo)
        redcap([REGISTRO])
        with pytest.raises(CaminhoLongoError, match="Nada foi criado"):
            preparar(cfg, "42", agora=AGORA)
        assert list(fundo.iterdir()) == []


# ── Preparar ────────────────────────────────────────────────────────────────


class TestPreparar:
    def test_o_plano_traz_tudo_resolvido(self, cfg, redcap):
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        assert plano.raiz.name == "Projeto 042"
        assert plano.raiz.parent.name == "00742 - José Antônio de Sá"
        assert len(plano.subpastas) == 3
        assert plano.tem_anexo
        assert plano.projeto_yaml and plano.historico_md

    def test_nao_toca_no_disco(self, cfg, redcap, root):
        redcap([REGISTRO])
        preparar(cfg, "42", agora=AGORA)
        assert list(root.iterdir()) == []

    def test_o_sha_e_calculado_sobre_os_bytes_da_rede(self, cfg, redcap):
        """
        Antecipado da Fase 3 de propósito: calculado agora, o hash é um recibo
        do que foi baixado; calculado depois, seria calculado sobre o que
        estivesse no disco naquele dia — que é o que ele existe para verificar.
        """
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        assert plano.banco.sha256 == hashlib.sha256(ANEXO.conteudo).hexdigest()

    def test_registro_inexistente(self, cfg, redcap):
        redcap([])
        with pytest.raises(RegistroNaoEncontradoError) as erro:
            preparar(cfg, "99", agora=AGORA)
        assert "flatcap listar" in str(erro.value)

    @pytest.mark.parametrize(
        ("campo", "falta"), [("matricula1", "matrícula"), ("prof1", "nome")]
    )
    def test_cadastro_incompleto_recusa_dizendo_o_que_falta(self, cfg, redcap, campo, falta):
        redcap([{**REGISTRO, campo: ""}])
        with pytest.raises(ClienteIncompletoError) as erro:
            preparar(cfg, "42", agora=AGORA)
        assert falta in str(erro.value)
        # REGRESSÃO da 1.13.0: as duas últimas frases saíam coladas.
        assert "rode de novo.\nO `flatcap listar`" in str(erro.value)

    def test_pasta_ja_existente_carrega_o_caminho_no_erro(self, cfg, redcap, root):
        # A pasta do PROJETO. A do cliente, sozinha, é reaproveitada desde a
        # 1.1.0 — é o cliente que voltou com outro trabalho.
        (root / "00742 - José Antônio de Sá" / "Projeto 042").mkdir(parents=True)
        redcap([REGISTRO])
        with pytest.raises(ProjetoExistenteError) as erro:
            preparar(cfg, "42", agora=AGORA)
        assert erro.value.pasta.exists()

    def test_pasta_renomeada_a_mao_tambem_e_encontrada(self, cfg, redcap, root):
        """
        A pasta do cliente é achada pela matrícula e reaproveitada **como está
        no disco**, inclusive renomeada à mão. Até a 1.0.0 achá-la era recusar;
        desde a 1.1.0 é pôr o projeto novo dentro dela.
        """
        renomeada = root / "00742 (em andamento)"
        renomeada.mkdir()
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        assert plano.raiz == renomeada / "Projeto 042"
        assert not plano.cliente_novo

    def test_sem_anexo_a_pasta_e_planejada_assim_mesmo(self, cfg, redcap):
        redcap([REGISTRO], anexo=None)
        plano = preparar(cfg, "42", agora=AGORA)
        assert not plano.tem_anexo
        assert plano.banco is None


# ── Executar ────────────────────────────────────────────────────────────────


class TestExecutar:
    def test_cria_a_pasta_as_subpastas_e_os_dois_arquivos(self, cfg, redcap):
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        executar(plano)
        assert plano.raiz.is_dir()
        for nome in SUBPASTAS:
            assert (plano.raiz / nome).is_dir()
        assert (plano.raiz / ARQUIVO_PROJETO).is_file()
        assert (plano.raiz / ARQUIVO_HISTORICO).is_file()

    def test_o_banco_baixado_vai_para_dados_originais(self, cfg, redcap):
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        executar(plano)
        assert plano.banco.caminho.parent.name == PASTA_DADOS
        assert plano.banco.caminho.read_bytes() == ANEXO.conteudo

    def test_o_texto_do_plano_e_o_arquivo_gravado(self, cfg, redcap):
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        executar(plano)
        assert (plano.raiz / ARQUIVO_PROJETO).read_text(
            encoding="utf-8"
        ) == plano.projeto_yaml

    @pytest.mark.skipif(
        # `os.geteuid` só existe no POSIX: chamado direto, derrubava a coleta do
        # arquivo inteiro no Windows.
        getattr(os, "geteuid", lambda: -1)() == 0,
        reason="o root do POSIX ignora bit de permissão",
    )
    def test_o_redcap_nasce_somente_leitura(self, cfg, redcap):
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        executar(plano)
        modo = plano.banco.caminho.stat().st_mode
        assert not modo & stat.S_IWUSR

    def test_o_modo_e_conferido_mesmo_como_root(self, cfg, redcap):
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        executar(plano)
        assert marcar_somente_leitura(plano.banco.caminho)

    def test_a_pasta_que_apareceu_entre_a_simulacao_e_a_execucao(self, cfg, redcap):
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        plano.raiz.mkdir(parents=True)
        with pytest.raises(ProjetoExistenteError) as erro:
            executar(plano)
        assert "entre a simulação e a execução" in str(erro.value)


class TestProjetoYaml:
    def _corpo(self, plano) -> dict:
        """
        Lido com o YAML 1.2 do ruamel, como o resto do FlatCap lê a ficha.
        """
        return YAML(typ="safe").load(plano.projeto_yaml)

    def test_os_campos_do_apendice_c(self, cfg, redcap):
        redcap([REGISTRO])
        corpo = self._corpo(preparar(cfg, "42", agora=AGORA))
        assert set(corpo) >= {
            "record_id", "tipo", "matricula", "nome", "criado_em", "prazo",
            "status", "analises", "dados",
        }

    def test_matricula_e_record_id_saem_entre_aspas(self, cfg, redcap):
        redcap([REGISTRO])
        texto = preparar(cfg, "42", agora=AGORA).projeto_yaml
        assert "matricula: '00742'" in texto
        assert "record_id: '42'" in texto

    @pytest.mark.parametrize("matricula", ["0189", "01928", "08"])
    def test_a_matricula_com_8_ou_9_tambem_sai_entre_aspas(self, cfg, redcap, matricula):
        """
        REGRESSÃO da 1.18.0: o PyYAML segue o YAML 1.1, em que `00742` seria o octal
        482 — e ganha aspas —, mas `0189`, com 8 e 9, não é octal, e saía sem elas. O
        ruamel, que lê a ficha, segue o 1.2, e lia 189: o zero sumia do `flatcap
        status`, do nome do relatório e da busca pela matrícula.
        """
        redcap([{**REGISTRO, "matricula1": matricula}])
        plano = preparar(cfg, "42", agora=AGORA)
        assert f"matricula: '{matricula}'" in plano.projeto_yaml
        executar(plano)
        assert ler_ficha(plano.raiz).matricula == matricula

    @pytest.mark.parametrize("matricula", ["12e3", "0o17"])
    def test_a_matricula_que_o_yaml_leria_como_numero_volta_como_texto(
        self, cfg, redcap, matricula
    ):
        """
        REGRESSÃO da 1.18.1: o `novo` escrevia com o PyYAML (YAML 1.1), que não põe aspas
        em `12e3` nem em `0o17`, e o ruamel (1.2) os lia como 12000.0 e 15. Com o mesmo
        escritor dos dois lados, o que sai é o que volta.
        """
        redcap([{**REGISTRO, "matricula1": matricula}])
        plano = preparar(cfg, "42", agora=AGORA)
        executar(plano)
        assert ler_ficha(plano.raiz).matricula == matricula

    def test_o_prazo_nasce_nulo(self, cfg, redcap):
        """
        São 10 dias úteis contados da reunião, e a data da reunião está no
        calendário, não no REDCap.
        """
        redcap([REGISTRO])
        assert self._corpo(preparar(cfg, "42", agora=AGORA))["prazo"] is None

    def test_nao_ha_ancora_nem_alias(self, cfg, redcap):
        """
        `criado_em` e a `data` do banco são o mesmo objeto `date`, e o YAML
        deduplica. É YAML válido e volta certo na leitura — mas este arquivo
        existe para ser editado à mão, e apagar a linha que carrega a âncora
        deixaria o alias órfão, quebrando o arquivo **inteiro**.
        """
        redcap([REGISTRO])
        texto = preparar(cfg, "42", agora=AGORA).projeto_yaml
        assert "&id" not in texto
        assert "*id" not in texto

    def test_nome_com_dois_pontos_nao_quebra_o_arquivo(self, cfg, redcap):
        redcap([{**REGISTRO, "prof1": "Fulano: o Segundo"}])
        corpo = self._corpo(preparar(cfg, "42", agora=AGORA))
        assert corpo["nome"] == "Fulano: o Segundo"

    def test_o_cabecalho_explica_os_campos(self, cfg, redcap):
        redcap([REGISTRO])
        texto = preparar(cfg, "42", agora=AGORA).projeto_yaml
        assert "não\n# sobrescreve" in texto or "não sobrescreve" in texto

    def test_o_status_nasce_nao_iniciado(self, cfg, redcap):
        redcap([REGISTRO])
        corpo = self._corpo(preparar(cfg, "42", agora=AGORA))
        assert corpo["status"] == STATUS_INICIAL == "não iniciado"

    def test_o_cabecalho_lista_os_status_e_os_dois_formatos_do_prazo(self, cfg, redcap):
        """
        O cabeçalho é a documentação que você tem na mão quando abre a ficha para
        escrever o status e o prazo depois da reunião.
        """
        redcap([REGISTRO])
        texto = preparar(cfg, "42", agora=AGORA).projeto_yaml
        cabecalho = " ".join(
            linha.lstrip("# ") for linha in texto.splitlines() if linha.startswith("#")
        )
        cabecalho = " ".join(cabecalho.split())
        for status in STATUS:
            assert status in cabecalho
        assert "2026-11-04" in cabecalho and "04/11/2026" in cabecalho
        assert "ATRASADO" in cabecalho

    def test_o_cabecalho_ensina_a_trocar_o_status_pelo_terminal(self, cfg, redcap):
        """
        A ficha é onde você vai escrever o status; é ali que se aprende que o terminal
        escreve o mesmo, com a data no histórico.
        """
        redcap([REGISTRO])
        texto = preparar(cfg, "42", agora=AGORA).projeto_yaml
        cabecalho = " ".join(
            linha.lstrip("# ") for linha in texto.splitlines() if linha.startswith("#")
        )
        cabecalho = " ".join(cabecalho.split())
        assert "`flatcap status <id> --finalizado`" in cabecalho
        assert "historico.md" in cabecalho

    def test_os_seis_status_na_ordem_do_atendimento(self):
        """
        O cálculo amostral vem antes da coleta, e por isso antes do banco.
        """
        assert STATUS == (
            "não iniciado",
            "cálculo amostral",
            "aguardando banco de dados",
            "em andamento",
            "pronto",
            "finalizado",
        )


class TestHistorico:
    def test_a_primeira_linha_ja_nasce_escrita(self, cfg, redcap):
        redcap([REGISTRO])
        plano = preparar(cfg, "42", agora=AGORA)
        executar(plano)
        (linha,) = linhas_do_historico(plano.raiz)
        assert "flatcap novo 42" in linha
        assert plano.banco.caminho.name in linha

    def test_sem_anexo_a_linha_diz_isso(self, cfg, redcap):
        redcap([REGISTRO], anexo=None)
        plano = preparar(cfg, "42", agora=AGORA)
        executar(plano)
        assert "não tem anexo" in linhas_do_historico(plano.raiz)[0]

    def test_anotar_acrescenta_no_fim(self, projeto_vazio):
        antes = len(linhas_do_historico(projeto_vazio))
        anotar(projeto_vazio, "uma ação qualquer", datetime(2026, 9, 9, 15, 0))
        linhas = linhas_do_historico(projeto_vazio)
        assert len(linhas) == antes + 1
        assert "2026-09-09 15:00" in linhas[-1]

    def test_o_formato_da_linha_e_o_mesmo_para_todo_comando(self, projeto_vazio):
        """
        Fixado antes de haver mais de um comando, justamente para que nenhum
        inventasse o próprio.
        """
        anotar(projeto_vazio, "ação", datetime(2026, 9, 9, 15, 0))
        assert linhas_do_historico(projeto_vazio)[-1].startswith("- **2026-09-09 15:00** — ")

    def test_a_frase_do_status_e_uma_so(self):
        """
        O `flatcap relatorio` e o `flatcap status <id> --<status>` escrevem a mesma frase,
        e quem conta as trocas lendo o histórico procura uma. O de antes vai como estava
        escrito na ficha.
        """
        assert frase_do_status("em andamento", "pronto") == (
            "Status de `em andamento` para `pronto`."
        )
        assert frase_do_status("Em Andamento", "finalizado") == (
            "Status de `Em Andamento` para `finalizado`."
        )

    def test_a_frase_do_status_sem_o_de_antes(self):
        """
        A ficha sem `status:`, ou com ele em branco: a frase diz só para onde foi.
        """
        assert frase_do_status("", "finalizado") == "Status para `finalizado`."


class TestTamanhoLegivel:
    @pytest.mark.parametrize(
        ("bytes_", "esperado"),
        [(0, "0 B"), (512, "512 B"), (1024, "1,0 KiB"), (1536, "1,5 KiB"),
         (1048576, "1,0 MiB")],
    )
    def test_com_virgula_decimal(self, bytes_, esperado):
        """
        Pública porque a Fase 3 imprime a mesma coluna: dois formatadores
        diferentes para a mesma grandeza é como um relatório acaba com "1,5 MiB"
        numa tabela e "1572864" na seguinte.
        """
        assert tamanho_legivel(bytes_) == esperado


def test_o_executar_reverte_o_que_ja_criou_quando_falha(cfg, redcap, monkeypatch):
    """
    As Fases 3, 5 e 6 desfazem o que já fizeram quando algo falha no meio; esta
    não desfaz, e a mensagem da CLI admite: "A pasta pode ter ficado pela
    metade". Vale ou implementar a reversão, ou registrar a assimetria como
    deliberada — mas não deixar a diferença sem explicação.
    """
    redcap([REGISTRO])
    plano = preparar(cfg, "42", agora=AGORA)

    original = type(plano.raiz).mkdir
    chamadas = {"n": 0}

    def falhar_na_terceira(self, *args, **kwargs):
        chamadas["n"] += 1
        if chamadas["n"] == 3:
            raise OSError("disco cheio (simulado)")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(type(plano.raiz), "mkdir", falhar_na_terceira)
    with pytest.raises(OSError):
        executar(plano)
    assert not plano.raiz.exists(), "a pasta pela metade ficou no disco"
