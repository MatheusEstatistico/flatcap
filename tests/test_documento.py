# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
O `.docx` — Fase 6.

Este módulo escreve e não decide, então o teste aqui é sobre o **documento que
sai**, não sobre números. Quatro das cinco coisas mais graves encontradas na
fase só apareceram ao abrir as páginas; as que dá para verificar em XML estão
aqui, e a que não dá está escrita no fim do arquivo, como lembrete.
"""

from __future__ import annotations

import os
import stat
from datetime import datetime

import pytest
from docx import Document
from docx.shared import Pt

import bancos
from conftest import acrescentar_a_ficha
from flatcap.documento import (
    ARQUIVO_TEMPLATE,
    ESTILO_LEGENDA,
    ESTILO_SECAO,
    ESTILO_TABELA,
    ESTILO_TITULO,
    escrever_template,
)
from flatcap.projeto import PASTA_ANALISES
from flatcap.relatorio import RelatorioError, executar_relatorio, preparar_relatorio

QUANDO = datetime(2026, 9, 9, 10, 0)


@pytest.fixture
def documento(projeto_com_rodada):
    """
    Devolve o `.docx` já escrito e aberto, com o `Relatorio` que o gerou.
    """

    def escrever_um(quadro=None, template=None, **argumentos):
        raiz = projeto_com_rodada(quadro)
        plano = preparar_relatorio(raiz, agora=QUANDO, template=template, **argumentos)
        executar_relatorio(plano)
        return Document(str(plano.destino)), plano

    return escrever_um


def _pintadas(quadro) -> list[int]:
    """As linhas da tabela com o verde da linha `Total`."""
    from docx.oxml.ns import qn

    from flatcap.documento import FUNDO_TOTAL

    return [
        indice
        for indice, linha in enumerate(quadro.rows)
        if any(s.get(qn("w:fill")) == FUNDO_TOTAL
               for celula in linha.cells for s in celula._tc.iter(qn("w:shd")))
    ]


def _textos(doc) -> list[str]:
    return [p.text for p in doc.paragraphs if p.text.strip()]


# ── A primeira página ───────────────────────────────────────────────────────


class TestPrimeiraPagina:
    def test_titulo_subtitulo_e_texto_de_abertura_nessa_ordem(self, documento):
        doc, plano = documento()
        textos = _textos(doc)
        assert textos[0] == plano.relatorio.titulo
        assert textos[1] == plano.relatorio.subtitulo
        assert textos[2].startswith(plano.relatorio.texto[0][:20])

    def test_o_texto_de_abertura_sai_um_paragrafo_por_linha_da_tupla(self, documento):
        doc, plano = documento()
        textos = _textos(doc)
        for paragrafo in plano.relatorio.texto:
            assert paragrafo in textos

    def test_a_metodologia_fecha_a_primeira_pagina(self, documento):
        """
        Depois dos objetivos: o subtítulo, o parágrafo, e a primeira seção na página
        seguinte.
        """
        doc, plano = documento()
        relatorio = plano.relatorio
        textos = _textos(doc)
        posicao = textos.index(relatorio.titulo_da_metodologia)
        assert textos[posicao - 1] == relatorio.texto[-1]
        assert textos[posicao + 1] == relatorio.metodologia[0]
        assert textos[posicao + 2] == plano.secoes[0].rotulo

    def test_o_subtitulo_da_metodologia_e_o_do_documento(self, documento):
        """
        "Em formato de subtítulo": o mesmo estilo da linha `matrícula - nome`, que se
        ajusta no Word pelo `FlatCap Subtitulo`, e preso ao parágrafo que vem depois.
        """
        doc, plano = documento()
        relatorio = plano.relatorio
        subtitulo = next(p for p in doc.paragraphs if p.text == relatorio.subtitulo)
        titulo = next(p for p in doc.paragraphs if p.text == relatorio.titulo_da_metodologia)
        assert titulo.text == "Metodologia Estatística (texto padrão)"
        assert titulo.style.name == subtitulo.style.name == "FlatCap Subtitulo"
        assert titulo.paragraph_format.keep_with_next is True
        corpo = next(p for p in doc.paragraphs if p.text == relatorio.metodologia[0])
        assert corpo.style.name != titulo.style.name

    def test_sem_subtitulo_o_paragrafo_sai_assim_mesmo(self, documento, tmp_path):
        """`TITULO = ""` no `metodologia.py`: o parágrafo vem logo depois dos objetivos."""
        from dataclasses import replace

        from flatcap.documento import escrever

        _, plano = documento()
        destino = escrever(
            replace(plano.relatorio, titulo_da_metodologia=""), tmp_path / "sem_titulo.docx"
        )
        textos = _textos(Document(str(destino)))
        assert "Metodologia Estatística (texto padrão)" not in textos
        posicao = textos.index(plano.relatorio.metodologia[0])
        assert textos[posicao - 1] == plano.relatorio.texto[-1]

    def test_sem_paragrafo_nao_sai_subtitulo_sozinho(self, documento, tmp_path):
        from dataclasses import replace

        from flatcap.documento import escrever

        _, plano = documento()
        destino = escrever(replace(plano.relatorio, metodologia=()), tmp_path / "sem.docx")
        assert plano.relatorio.titulo_da_metodologia not in _textos(Document(str(destino)))

    def test_so_a_metodologia_ja_abre_a_pagina(self, documento, tmp_path):
        """
        Sem texto de abertura e sem alerta, a metodologia sozinha já faz da primeira
        página uma página, e a primeira seção continua começando na seguinte.
        """
        from dataclasses import replace

        from flatcap.documento import escrever

        _, plano = documento()
        destino = escrever(
            replace(plano.relatorio, texto=(), alertas=()), tmp_path / "so_metodologia.docx"
        )
        doc = Document(str(destino))
        titulo = next(p for p in doc.paragraphs if p.text == plano.secoes[0].rotulo)
        assert titulo.paragraph_format.page_break_before is True

    def test_a_primeira_variavel_comeca_em_pagina_nova(self, documento):
        """
        `page_break_before` no título da seção, e não um parágrafo de quebra
        atrás dele: um parágrafo a mais deixaria a marca dele no alto da página
        seguinte, empurrando o título para baixo.
        """
        doc, plano = documento()
        primeira = plano.secoes[0].rotulo
        titulo = next(p for p in doc.paragraphs if p.text == primeira)
        assert titulo.paragraph_format.page_break_before is True

    def test_sem_texto_de_abertura_nao_ha_quebra(self, projeto_com_rodada, tmp_path):
        """
        Sem texto e sem alerta, a primeira página seria só o título e o
        subtítulo, e a quebra produziria uma página quase em branco.

        O `Relatorio` é montado à mão, e é o único jeito de chegar aqui: pelo
        `flatcap relatorio` o texto nunca vem vazio, porque o `montar_abertura`
        devolve pelo menos os dois marcadores `«a preencher: …»`. Trocar a
        `TEXTO_PADRAO` não alcança o ramo — ela é o valor padrão de um
        parâmetro, lido uma vez, quando o módulo é importado. A docstring de
        `documento._texto_padrao` diz para quem o ramo existe.
        """
        from dataclasses import replace

        from flatcap.documento import escrever

        plano = preparar_relatorio(projeto_com_rodada(), agora=QUANDO)
        destino = escrever(
            replace(plano.relatorio, texto=(), metodologia=(), alertas=()),
            tmp_path / "sem_abertura.docx",
        )
        doc = Document(str(destino))
        titulo = next(p for p in doc.paragraphs if p.text == plano.secoes[0].rotulo)
        assert not titulo.paragraph_format.page_break_before

    def test_a_procedencia_esta_nos_metadados(self, documento):
        """
        Depois da revisão de formatação, nenhuma página diz de qual versão do
        banco os números vieram — mas as propriedades do arquivo dizem, e o
        Windows as mostra sem ninguém abrir o Word.
        """
        doc, plano = documento()
        propriedades = doc.core_properties
        assert plano.relatorio.ficha.matricula in propriedades.subject
        assert plano.relatorio.manifesto.banco["arquivo"] in propriedades.comments
        assert "rodada descritiva de 09/09/2026" in propriedades.comments

    def test_sem_banco_os_metadados_dizem_sem_banco(self, documento, tmp_path):
        """
        O relatório da amostra sai de um projeto que só tem o `desenho.yaml`. Até a
        1.14.1 a linha dizia "a partir da descritiva · banco ?" para ele.
        """
        from dataclasses import replace

        from flatcap.documento import escrever

        _, plano = documento()
        manifesto = replace(plano.relatorio.manifesto, banco={}, analise="amostragem")
        destino = escrever(
            replace(plano.relatorio, manifesto=manifesto), tmp_path / "amostra.docx"
        )
        comentario = Document(str(destino)).core_properties.comments
        assert "rodada amostragem de" in comentario
        assert comentario.endswith("sem banco")
        assert "?" not in comentario

    def test_o_alerta_vem_antes_do_texto_de_abertura(self, projeto_com_rodada):
        """
        É a única coisa da primeira página que pode fazer alguém parar de enviar
        o documento; depois do texto padrão, ele seria lido tarde demais.
        """
        from flatcap.projeto import PASTA_DADOS

        raiz = projeto_com_rodada()
        alvo = raiz / PASTA_DADOS / "00_redcap_2026-09-01_banco.csv"
        alvo.write_text(alvo.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        plano = preparar_relatorio(raiz, agora=QUANDO)
        executar_relatorio(plano)
        doc = Document(str(plano.destino))
        aviso = doc.tables[0].cell(0, 0).text
        assert "Atenção" in aviso
        corpo = "\n".join(_textos(doc))
        assert corpo.index(plano.relatorio.titulo) < corpo.index(plano.relatorio.texto[0])

    def test_o_alerta_e_uma_caixa_de_uma_celula_com_fundo(self, projeto_com_rodada):
        from flatcap.projeto import PASTA_DADOS

        raiz = projeto_com_rodada()
        alvo = raiz / PASTA_DADOS / "00_redcap_2026-09-01_banco.csv"
        alvo.write_text("estragado", encoding="utf-8")
        plano = preparar_relatorio(raiz, agora=QUANDO)
        executar_relatorio(plano)
        doc = Document(str(plano.destino))
        caixa = doc.tables[0]
        assert (len(caixa.rows), len(caixa.columns)) == (1, 1)
        assert "FBEFC8" in caixa.cell(0, 0)._tc.xml


# ── As seções ───────────────────────────────────────────────────────────────


class TestSecoes:
    def test_uma_secao_por_variavel_na_ordem_do_manifesto(self, documento):
        doc, plano = documento()
        textos = _textos(doc)
        posicoes = [textos.index(s.rotulo) for s in plano.secoes]
        assert posicoes == sorted(posicoes)

    def test_a_legenda_vem_acima_da_tabela_e_acima_da_figura(self, documento):
        doc, _ = documento()
        textos = _textos(doc)
        assert any(t.startswith("Tabela 1.") for t in textos)
        assert any(t.startswith("Figura 1.") for t in textos)

    def test_as_series_de_numeracao_sao_separadas_e_continuas(self, documento):
        doc, plano = documento()
        textos = _textos(doc)
        tabelas = [t for t in textos if t.startswith("Tabela ")]
        figuras = [t for t in textos if t.startswith("Figura ")]
        assert [t.split(".")[0] for t in tabelas] == [
            f"Tabela {i}" for i in range(1, plano.total_tabelas + 1)
        ]
        assert [f.split(".")[0] for f in figuras] == [
            f"Figura {i}" for i in range(1, plano.total_figuras + 1)
        ]

    def test_a_legenda_anda_com_o_objeto_que_nomeia(self, documento):
        """
        Sem `keep_with_next`, `Figura 2. Escolaridade` termina uma página e a
        figura começa a seguinte — e quem lê passa a página procurando o que a
        legenda prometeu.
        """
        doc, _ = documento()
        legendas = [p for p in doc.paragraphs if p.text.startswith(("Tabela ", "Figura "))]
        assert legendas
        assert all(p.paragraph_format.keep_with_next for p in legendas)

    def test_o_texto_das_celulas_atravessa_intacto(self, documento):
        """
        `28,7` no `.csv` é `28,7` no Word. A leitura usa o módulo `csv` da
        biblioteca padrão, e não o `pandas`, exatamente para isto.
        """
        doc, plano = documento()
        tabela = next(t for t in plano.relatorio.tabelas if t.arquivo == "resumo_idade.csv")
        media = next(linha[1] for linha in tabela.linhas if linha[0] == "média")
        assert any(media in celula.text for quadro in doc.tables for linha in quadro.rows
                   for celula in linha.cells)

    def test_caractere_de_controle_sai_do_texto_e_nao_derruba_o_docx(self, documento):
        """
        REGRESSÃO: `Pronto\\x1fSocorro` terminava em `ValueError: All strings must
        be XML compatible`, sem `.docx`.
        """
        import bancos

        quadro = bancos.completo()
        quadro["sexo"] = quadro["sexo"].replace("Feminino", "Pronto\x1fSocorro")
        doc, _ = documento(quadro)
        celulas = [c.text for t in doc.tables for linha in t.rows for c in linha.cells]
        assert "ProntoSocorro" in celulas

    def test_a_linha_total_sai_em_negrito(self, documento):
        doc, _ = documento()
        for quadro in doc.tables:
            for linha in quadro.rows:
                if linha.cells[0].text.strip() == "Total":
                    trechos = [
                        t for celula in linha.cells for p in celula.paragraphs
                        for t in p.runs
                    ]
                    assert all(t.bold for t in trechos if t.text.strip())
                    return
        pytest.fail("nenhuma tabela do documento tem linha Total")

    def test_a_categoria_total_nao_sai_como_a_soma(self, documento):
        """
        REGRESSÃO da 1.24.9. Numa variável com as categorias `Parcial` e `Total`, as
        duas linhas «Total» saíam verdes e em negrito: a categoria e a soma. O
        destaque era decidido pelo texto da célula; agora é a última linha.
        """
        import bancos

        quadro = bancos.completo()
        quadro["sexo"] = quadro["sexo"].replace({"Feminino": "Parcial", "Masculino": "Total"})
        doc, _ = documento(quadro)
        (tabela,) = [
            q for q in doc.tables
            if [linha.cells[0].text.strip() for linha in q.rows].count("Total") == 2
        ]
        assert _pintadas(tabela) == [len(tabela.rows) - 1]

    def test_tabela_sem_soma_que_termina_na_categoria_total_nao_pinta(
        self, documento, tmp_path
    ):
        """
        A Tabela 1 com `cirurgia` (`Parcial`, `Total`) como última variável termina
        numa linha «Total» que é categoria. Só as tabelas que somam pintam a última.
        """
        from dataclasses import replace

        _, plano = documento()
        secao = plano.secoes[0]
        tabela = secao.tabelas[0]
        assert tabela.linhas[-1][0] == "Total"
        tabela = replace(tabela, especie="caracterizacao")
        primeira = replace(secao, tabelas=(tabela,), figuras=(), na_primeira_pagina=True)
        doc = _com_formulas(plano, tmp_path, *plano.relatorio.metodologia, secoes=(primeira,))
        (quadro,) = doc.tables
        assert _pintadas(quadro) == []

    def test_o_rotulo_a_esquerda_e_o_numero_a_direita(self, documento):
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        doc, _ = documento()
        quadro = next(t for t in doc.tables if len(t.columns) > 2)
        linha = quadro.rows[1]
        assert linha.cells[0].paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.LEFT
        assert linha.cells[1].paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.RIGHT

    def test_a_coluna_de_texto_vai_a_esquerda_mesmo_nao_sendo_a_primeira(
        self, projeto_com_rodada
    ):
        """
        O cruzamento tem dois rótulos. Pela regra antiga — a primeira coluna à
        esquerda, o resto à direita —, `Fundamental` sairia alinhado pela última
        letra embaixo de `escolaridade`. O cabeçalho acompanha a coluna.
        """
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        from conftest import acrescentar_a_ficha
        from flatcap.cruzamento import executar_cruzamento, preparar_cruzamento

        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, "cruzamento:\n  - [sexo, escolaridade]\n")
        executar_cruzamento(preparar_cruzamento(raiz, agora=QUANDO))
        plano = preparar_relatorio(raiz, agora=QUANDO)
        executar_relatorio(plano)

        doc = Document(str(plano.destino))
        quadro = next(
            t for t in doc.tables
            if [c.text.strip() for c in t.rows[0].cells][:2] == ["sexo", "escolaridade"]
        )
        esquerda, direita = WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.RIGHT
        for linha in (quadro.rows[0], quadro.rows[1]):
            alinhamentos = [c.paragraphs[0].alignment for c in linha.cells]
            assert alinhamentos == [esquerda, esquerda, direita, direita]

    def test_o_que_conta_como_numero_na_hora_de_alinhar(self):
        """
        Número, percentual, valor-p, número com sinal e data ficam à direita; o
        traço e a célula vazia não puxam para lado nenhum. A coluna `leitura` da
        normalidade, que é frase, passa a ir à esquerda — como toda coluna de texto.
        """
        from flatcap.documento import _colunas_de_texto
        from flatcap.relatorio import TabelaLida

        def colunas(*linhas):
            return _colunas_de_texto(
                TabelaLida("x.csv", "", "", colunas=tuple(f"c{i}" for i in range(len(linhas[0]))),
                           linhas=linhas)
            )

        assert colunas(("Feminino", "15", "26,8", "25,0"), ("Total", "60", "100,0", "—")) == {0}
        assert colunas(("Feminino", "Superior", "15", "26,8"), ("Total", "", "60", "100,0")) == {
            0, 1,
        }
        assert colunas(("idade", "60", "+0,45", "−1,20", "< 0,001", "simétrica")) == {0, 5}
        assert colunas(("primeira data", "01/03/2026"), ("amplitude (dias)", "365")) == {0}

    def test_o_cabecalho_da_tabela_se_repete_a_cada_pagina(self, documento):
        doc, _ = documento()
        quadro = next(t for t in doc.tables if len(t.columns) > 1)
        assert "tblHeader" in quadro.rows[0]._tr.xml

    def test_a_coluna_do_rotulo_leva_mais_espaco_que_as_de_numero(self, documento):
        """
        No autoajuste do Word, `% dos válidos` no cabeçalho é mais largo do que
        qualquer número da coluna — e o resultado era uma coluna de rótulos
        espremida ao lado de três colunas de números folgadas.
        """
        doc, _ = documento()
        quadro = next(t for t in doc.tables if len(t.columns) == 4)
        larguras = [c.width for c in quadro.columns]
        assert larguras[0] > larguras[1]

    def test_tabela_de_um_rotulo_so_fica_na_reparticao_de_sempre(self, documento):
        """
        A regra nova é só para tabela com mais de uma coluna de texto. As da
        descritiva — um rótulo e números — saem exatamente como saíam: um terço
        para o rótulo, o resto em partes iguais.
        """
        doc, _ = documento()
        secao = doc.sections[-1]
        util = secao.page_width - secao.left_margin - secao.right_margin
        quadro = next(t for t in doc.tables if len(t.columns) == 4)
        larguras = [c.width for c in quadro.columns]
        # O Word guarda a largura em vigésimos de ponto: a volta perde até um.
        um_vigesimo = 635
        assert larguras[0] == pytest.approx(util * 0.34, abs=um_vigesimo)
        for largura in larguras[1:]:
            assert largura == pytest.approx(util * (1 - 0.34) / 3, abs=um_vigesimo)

    def test_varias_colunas_de_texto_repartem_pelo_conteudo(self):
        """
        A tabela da associação: o nome do teste leva o espaço, e não a
        `variável 1` quase vazia — até a 1.4.0, `Qui-quadrado com correção de
        Yates` quebrava em três linhas ao lado dela.
        """
        from flatcap.documento import _colunas_de_texto, _larguras_pelo_conteudo
        from flatcap.relatorio import TabelaLida

        tabela = TabelaLida(
            "associacao.csv",
            "associacao",
            "Testes de associação",
            colunas=("variável 1", "variável 2", "n", "teste", "p-valor"),
            linhas=(
                ("Grupo", "Desfecho", "79", "Qui-quadrado com correção de Yates", "0,017"),
                ("Grupo", "Escolaridade", "80", "Exato de Fisher", "< 0,001"),
            ),
        )
        util = int(Pt(453))  # a mancha de uma A4 com 2,5 cm de margem
        larguras = _larguras_pelo_conteudo(tabela, _colunas_de_texto(tabela), util)

        assert larguras is not None
        assert sum(larguras) <= util
        variavel_1, variavel_2, n, teste, p = larguras
        assert teste > variavel_2 > variavel_1
        assert teste > 2 * p
        assert n < variavel_1

    def test_cabecalho_de_numero_nao_quebra_no_meio_da_palavra(self):
        """
        O defeito da tabela da normalidade: `faltantes` e `assimetria` partidos em
        duas linhas porque todas as colunas depois da primeira tinham a mesma
        largura.
        """
        from flatcap.documento import (
            _CM_POR_CARACTERE,
            _EMU_POR_CM,
            _colunas_de_texto,
            _larguras_pelo_conteudo,
        )
        from flatcap.relatorio import TabelaLida

        colunas = ("variável", "n", "faltantes", "assimetria", "curtose", "W", "valor-p", "leitura")
        tabela = TabelaLida(
            "normalidade.csv",
            "normalidade",
            "Pressupostos — normalidade",
            colunas=colunas,
            linhas=(
                ("Idade (anos)", "80", "0", "+0,01", "-1,22", "0,951", "0,004",
                 "simétrica; achatada; o teste rejeita a normal"),
            ),
        )
        larguras = _larguras_pelo_conteudo(tabela, _colunas_de_texto(tabela), int(Pt(453)))
        assert larguras is not None
        for posicao in (2, 3, 4, 6):
            assert larguras[posicao] >= len(colunas[posicao]) * _CM_POR_CARACTERE * _EMU_POR_CM

    def test_a_palavra_curta_de_texto_leva_um_caractere_de_folga(self):
        """
        O defeito da tabela da correlação: `Spearman`, na coluna `método`, recebia a
        largura média de oito caracteres, e o `m` passa da média — a palavra saía
        partida em `Spearma` e `n`. O piso da coluna de texto é a palavra mais longa
        com um caractere a mais.
        """
        from flatcap.documento import (
            _CM_POR_CARACTERE,
            _EMU_POR_CM,
            _RESPIRO_CM,
            _colunas_de_texto,
            _larguras_pelo_conteudo,
        )
        from flatcap.relatorio import TabelaLida

        tabela = TabelaLida(
            "correlacao.csv",
            "correlacao",
            "Correlações",
            colunas=(
                "variável 1", "variável 2", "n", "método", "coeficiente", "IC 95%", "p-valor",
            ),
            linhas=(
                ("Idade (anos)", "Renda familiar (R$)", "118", "Spearman", "-0,01",
                 "-0,19 a 0,17", "0,919"),
                ("Intensidade da dor (0 a 5)", "Escore de ansiedade (0 a 10)", "120",
                 "Kendall", "0,42", "0,31 a 0,51", "< 0,001"),
            ),
        )
        larguras = _larguras_pelo_conteudo(tabela, _colunas_de_texto(tabela), int(Pt(453)))
        assert larguras is not None
        assert larguras[3] >= ((len("Spearman") + 1) * _CM_POR_CARACTERE + _RESPIRO_CM) * (
            _EMU_POR_CM
        ) - 1

    def test_quando_nem_as_palavras_cabem_volta_a_reparticao_de_sempre(self):
        from flatcap.documento import _colunas_de_texto, _larguras_pelo_conteudo
        from flatcap.relatorio import TabelaLida

        tabela = TabelaLida(
            "x.csv", "", "",
            colunas=("a", "b"),
            linhas=(("palavra" * 20, "outrapalavra" * 20),),
        )
        assert _larguras_pelo_conteudo(tabela, _colunas_de_texto(tabela), int(Pt(453))) is None

    def test_a_figura_ocupa_a_largura_util_da_pagina(self, documento):
        doc, _ = documento()
        secao = doc.sections[-1]
        util = secao.page_width - secao.left_margin - secao.right_margin
        formas = doc.inline_shapes
        assert formas
        assert all(abs(f.width - util) < Pt(2) for f in formas)


# ── A segunda página ────────────────────────────────────────────────────────


CARACTERIZACAO = "caracterizacao:\n  - sexo: [idade, imc, escolaridade]\n"
# Três grupos de escolaridade: a tabela deitada.
CARACTERIZACAO_DEITADA = "caracterizacao:\n  - escolaridade: [idade, imc, sexo]\n"


@pytest.fixture
def com_tabela_1(projeto_com_rodada):
    """O `.docx` de um projeto com a descritiva e a caracterização, e o plano dele."""

    def escrever_um(bloco: str = CARACTERIZACAO):
        from conftest import acrescentar_a_ficha
        from flatcap.caracterizacao import executar_caracterizacao, preparar_caracterizacao

        raiz = projeto_com_rodada()
        acrescentar_a_ficha(raiz, bloco)
        executar_caracterizacao(preparar_caracterizacao(raiz, agora=QUANDO))
        plano = preparar_relatorio(raiz, agora=QUANDO)
        executar_relatorio(plano)
        return Document(str(plano.destino)), plano

    return escrever_um


def _quebras(doc) -> list[str]:
    """Os parágrafos que começam página nova pelo `page_break_before`."""
    return [p.text for p in doc.paragraphs if p.paragraph_format.page_break_before]


def _tabela_1(doc):
    return next(t for t in doc.tables if t.rows[0].cells[0].text == "Característica")


class TestSegundaPagina:
    def test_a_tabela_1_abre_a_segunda_pagina_e_a_descritiva_a_seguinte(self, com_tabela_1):
        doc, plano = com_tabela_1()
        assert _quebras(doc) == ["Caracterização dos participantes", plano.secoes[1].rotulo]
        assert len(doc.sections) == 1
        legendas = [p.text for p in doc.paragraphs if p.text.startswith("Tabela ")]
        assert legendas[0] == "Tabela 1. Características dos participantes, por sexo"

    def test_as_categorias_saem_recuadas(self, com_tabela_1):
        doc, plano = com_tabela_1()
        recuo = set(plano.secoes[0].tabelas[0].recuo)
        assert recuo
        for indice, linha in enumerate(_tabela_1(doc).rows[1:]):
            # O Word guarda o recuo em vinte avos de ponto: 0,4 cm volta como 0,4004.
            recuado = linha.cells[0].paragraphs[0].paragraph_format.left_indent
            assert (round(recuado.cm, 2) if recuado is not None else None) == (
                0.4 if indice in recuo else None
            )

    def test_a_letra_do_teste_sai_sobrescrita_e_o_texto_e_o_do_csv(self, com_tabela_1):
        doc, plano = com_tabela_1()
        lida = plano.secoes[0].tabelas[0]
        quadro = _tabela_1(doc)
        assert [[c.text for c in linha.cells] for linha in quadro.rows] == [
            list(lida.colunas), *(list(linha) for linha in lida.linhas)
        ]
        celulas_do_p = [linha.cells[-1] for linha in quadro.rows[1:] if linha.cells[-1].text]
        assert celulas_do_p
        for celula in celulas_do_p:
            *numero, letra = celula.paragraphs[0].runs
            assert letra.font.superscript is True and len(letra.text) == 1
            assert not any(trecho.font.superscript for trecho in numero)
        assert not any(
            trecho.font.superscript
            for linha in quadro.rows
            for celula in linha.cells[:-1]
            for trecho in celula.paragraphs[0].runs
        )

    def test_o_p_vai_a_direita_e_os_resumos_a_esquerda(self, com_tabela_1):
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        doc, _ = com_tabela_1()
        linha = _tabela_1(doc).rows[1]
        alinhamentos = [celula.paragraphs[0].alignment for celula in linha.cells]
        esquerda, direita = WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.RIGHT
        assert alinhamentos == [esquerda, esquerda, esquerda, esquerda, direita]

    def test_o_rodape_sai_embaixo_em_letra_pequena_preso_a_tabela(self, com_tabela_1):
        doc, plano = com_tabela_1()
        rodape = plano.secoes[0].tabelas[0].rodape
        paragrafos = [p for p in doc.paragraphs if p.text in rodape]
        assert [p.text for p in paragrafos] == list(rodape)
        legenda = paragrafos[0]
        letras = [trecho.text for trecho in legenda.runs if trecho.font.superscript]
        assert letras == ["a", "b"]
        assert all(trecho.font.size == Pt(8.5) for p in paragrafos for trecho in p.runs)
        assert [p.paragraph_format.keep_with_next for p in paragrafos] == [True, False]
        ultima = _tabela_1(doc).rows[-1]
        assert all(c.paragraphs[0].paragraph_format.keep_with_next for c in ultima.cells)

    def test_a_variavel_nao_se_parte_entre_paginas(self, com_tabela_1):
        """Cada linha se prende à recuada debaixo dela: o bloco da variável anda junto."""
        doc, plano = com_tabela_1()
        recuo = plano.secoes[0].tabelas[0].recuo
        linhas = _tabela_1(doc).rows
        for indice in recuo:
            assert linhas[indice].cells[0].paragraphs[0].paragraph_format.keep_with_next

    def test_a_tabela_deitada_e_a_volta_ao_retrato(self, com_tabela_1):
        """
        Três grupos: uma seção do Word em paisagem para a Tabela 1, e a seguinte de volta
        ao retrato — as duas quebras de seção já abrem a página, e nenhum título leva o
        `page_break_before`, que daria página em branco.
        """
        from docx.enum.section import WD_ORIENT

        doc, plano = com_tabela_1(CARACTERIZACAO_DEITADA)
        retrato, paisagem, volta = doc.sections
        assert retrato.orientation == volta.orientation == WD_ORIENT.PORTRAIT
        assert paisagem.orientation == WD_ORIENT.LANDSCAPE
        assert paisagem.page_width == retrato.page_height
        assert paisagem.page_height == retrato.page_width
        assert (volta.page_width, volta.page_height) == (retrato.page_width, retrato.page_height)
        assert _quebras(doc) == []
        assert paisagem.footer.is_linked_to_previous and volta.footer.is_linked_to_previous
        assert paisagem.header.is_linked_to_previous and volta.header.is_linked_to_previous
        assert "w:start" not in doc.element.body.xml.split("<w:pgNumType", 1)[-1][:40]

        # A quebra vai no parágrafo que fecha a página de antes, e não num parágrafo novo:
        # o da metodologia, e o que vem depois do rodapé da tabela.
        fechos = [p for p in doc.paragraphs if p._p.pPr is not None and p._p.pPr.sectPr is not None]
        assert [p.text for p in fechos][0] == plano.relatorio.metodologia[0]
        assert len(fechos) == 2

    def test_sem_caracterizacao_o_docx_de_hoje(self, documento):
        """
        Nenhum dos campos novos chega às outras tabelas: uma seção só, uma quebra só — a
        da primeira seção —, nenhum sobrescrito e nenhum recuo de célula.
        """
        doc, plano = documento()
        assert len(doc.sections) == 1
        assert _quebras(doc) == [plano.secoes[0].rotulo]
        xml = doc.element.body.xml
        assert "w:vertAlign" not in xml
        assert not any(
            celula.paragraphs[0].paragraph_format.left_indent is not None
            for quadro in doc.tables
            for linha in quadro.rows
            for celula in linha.cells
        )

    def test_o_que_conta_como_p_com_a_letra(self):
        from flatcap.documento import _colunas_de_texto, _letra_do_teste
        from flatcap.relatorio import TabelaLida

        assert _letra_do_teste("0,026a") == ("0,026", "a")
        assert _letra_do_teste("< 0,001b") == ("< 0,001", "b")
        for celula in ("Sim", "—", "39 (38,2)", "58,5 (10,49)", "3b descalço"):
            assert _letra_do_teste(celula) == (celula, "")
        corpo = (("Idade", "52 (9)", "0,026a"), ("Sexo", "", "—"))
        sem = TabelaLida("t.csv", "t", "T", colunas=("a", "b", "p"), linhas=corpo)
        com = TabelaLida(
            "t.csv", "t", "T", colunas=("a", "b", "p"), linhas=corpo, rodape=("a t de Welch.",)
        )
        assert _colunas_de_texto(sem) == frozenset({0, 1, 2})
        assert _colunas_de_texto(com) == frozenset({0, 1})


# ── As fórmulas da metodologia da amostra ───────────────────────────────────


def _com_formulas(plano, tmp_path, *blocos, secoes=None):
    """O relatório das análises com a metodologia trocada pelos `blocos` — o caminho
    por onde a conta da amostra chega ao documento."""
    from dataclasses import replace

    from flatcap.documento import escrever

    relatorio = replace(plano.relatorio, metodologia=blocos)
    if secoes is not None:
        relatorio = replace(relatorio, secoes=secoes)
    return Document(str(escrever(relatorio, tmp_path / "formulas.docx")))


def _n0():
    from flatcap.formulas import Simbolo, formula, fracao, parenteses, potencia

    z, p, e = Simbolo("z"), Simbolo("p"), Simbolo("e")
    return formula(
        Simbolo("n", "0"),
        "=",
        fracao(formula(potencia(z, "2"), "×", p, "×", parenteses("1", "−", p)), potencia(e, "2")),
        "=",
        "384,16",
    )


class TestFormulas:
    def test_a_formula_em_destaque_e_equacao_do_word(self, documento, tmp_path):
        """A equação em exibição (`m:oMathPara`), centralizada, com a fração empilhada,
        o expoente, o índice e os parênteses que crescem."""
        from docx.oxml.ns import qn

        from flatcap.formulas import Equacao

        _, plano = documento()
        doc = _com_formulas(plano, tmp_path, Equacao(_n0()))
        (exibida,) = doc.element.body.findall(f".//{qn('m:oMathPara')}")
        assert exibida.find(f"{qn('m:oMathParaPr')}/{qn('m:jc')}").get(qn("m:val")) == "center"
        for estrutura in ("m:f", "m:sSup", "m:sSub", "m:d"):
            assert exibida.findall(f".//{qn(estrutura)}"), estrutura
        paragrafo = exibida.getparent()
        assert paragrafo.find(f"{qn('w:pPr')}/{qn('w:jc')}").get(qn("w:val")) == "center"

    def test_o_numero_e_texto_comum_e_o_operador_fica_em_pe(self, documento, tmp_path):
        """
        O número com vírgula decimal sai como texto comum (`m:nor`): como símbolo
        matemático, a vírgula é pontuação, e o Word poria um espaço depois dela. O
        operador leva o estilo normal (`m:sty p`), e a letra, o itálico das equações.
        """
        from docx.oxml.ns import qn

        from flatcap.formulas import Equacao

        _, plano = documento()
        doc = _com_formulas(plano, tmp_path, Equacao(_n0()))
        corridas = {
            corrida.find(qn("m:t")).text: corrida
            for corrida in doc.element.body.iter(qn("m:r"))
        }
        assert corridas["384,16"].find(f"{qn('m:rPr')}/{qn('m:nor')}") is not None
        assert corridas["="].find(f"{qn('m:rPr')}/{qn('m:sty')}").get(qn("m:val")) == "p"
        assert corridas["z"].find(qn("m:rPr")) is None
        fonte = corridas["z"].find(f"{qn('w:rPr')}/{qn('w:rFonts')}")
        assert fonte.get(qn("w:ascii")) == "Cambria Math"

    def test_o_teto_escreve_os_colchetes_dele(self, documento, tmp_path):
        from docx.oxml.ns import qn

        from flatcap.formulas import Equacao, formula, teto

        _, plano = documento()
        doc = _com_formulas(plano, tmp_path, Equacao(formula(teto("348,89"))))
        (propriedades,) = doc.element.body.findall(f".//{qn('m:dPr')}")
        assert propriedades.find(qn("m:begChr")).get(qn("m:val")) == "⌈"
        assert propriedades.find(qn("m:endChr")).get(qn("m:val")) == "⌉"

    def test_a_formula_da_linha_sai_como_texto(self, documento, tmp_path):
        """
        `com N = 1700 unidades`: o N em itálico e os espaços inquebráveis, e nenhuma
        equação do Word, que esticaria a altura da linha. Os espaços em volta da fórmula
        ficam.
        """
        from docx.oxml.ns import qn

        from flatcap.formulas import ESPACO_DA_FORMULA, paragrafo

        _, plano = documento()
        doc = _com_formulas(plano, tmp_path, paragrafo("Com $N = 1700$ unidades, e $n_0$."))
        escrito = next(p for p in doc.paragraphs if p.text.startswith("Com "))
        espaco = ESPACO_DA_FORMULA
        assert escrito.text == f"Com N{espaco}={espaco}1700 unidades, e n0."
        assert not escrito._p.findall(f".//{qn('m:oMath')}")
        italicos = [corrida.text for corrida in escrito.runs if corrida.italic]
        assert italicos == ["N", "n"]
        (indice,) = [corrida for corrida in escrito.runs if corrida.font.subscript]
        assert indice.text == "0" and not indice.italic
        assert not any(corrida.font.superscript for corrida in escrito.runs)

    def test_a_formula_da_linha_com_fracao_e_equacao(self, documento, tmp_path):
        from docx.oxml.ns import qn

        from flatcap.formulas import Paragrafo, formula, fracao

        _, plano = documento()
        doc = _com_formulas(
            plano, tmp_path, Paragrafo(("vale ", formula(fracao("1", "2")), " da amostra"))
        )
        escrito = next(p for p in doc.paragraphs if p.text.startswith("vale "))
        assert escrito._p.findall(f".//{qn('m:oMath')}")
        assert not escrito._p.findall(f".//{qn('m:oMathPara')}")
        assert escrito.text == "vale  da amostra"  # a equação não entra no `text`

    def test_a_frase_e_a_legenda_presas_ao_que_explicam(self, documento, tmp_path):
        """A frase que apresenta a fórmula fica presa a ela, com metade do respiro; a
        legenda do «Onde:», à esquerda, colada e presa a si mesma."""
        from flatcap.formulas import Equacao, paragrafo

        _, plano = documento()
        doc = _com_formulas(
            plano,
            tmp_path,
            paragrafo("Primeiro, calculou-se:"),
            Equacao(_n0()),
            paragrafo("Onde:", junto=True),
            paragrafo("$z$ = o z;", junto=True),
            paragrafo("$e$ = a margem.", junto=True),
            paragrafo("Arredondado para cima, 385."),
        )
        por_texto = {p.text: p for p in doc.paragraphs if p.text}
        apresenta = por_texto["Primeiro, calculou-se:"].paragraph_format
        assert apresenta.keep_with_next is True
        assert apresenta.space_after == Pt(4)
        onde = por_texto["Onde:"]
        assert onde.paragraph_format.keep_with_next is True
        assert onde.alignment == 0  # à esquerda
        primeira, ultima = por_texto["z = o z;"], por_texto["e = a margem."]
        assert primeira.paragraph_format.space_after == Pt(1)
        assert primeira.paragraph_format.keep_with_next is True
        assert ultima.paragraph_format.space_after == Pt(8)
        assert not ultima.paragraph_format.keep_with_next
        assert por_texto["Arredondado para cima, 385."].alignment == 3  # justificado

    def test_o_texto_da_metodologia_das_analises_nao_muda(self, documento):
        """O relatório das análises não tem fórmula nenhuma."""
        from docx.oxml.ns import qn

        doc, _ = documento()
        assert not doc.element.body.findall(f".//{qn('m:oMath')}")


class TestSecaoDaPrimeiraPagina:
    def test_sem_titulo_e_sem_quebra(self, documento, tmp_path):
        """A tabela da amostra continua a primeira página: a legenda dela já diz o que
        ela é."""
        from dataclasses import replace

        _, plano = documento()
        primeira = replace(plano.secoes[0], na_primeira_pagina=True)
        doc = _com_formulas(
            plano, tmp_path, *plano.relatorio.metodologia, secoes=(primeira,)
        )
        assert primeira.rotulo not in _textos(doc)
        assert _quebras(doc) == []
        assert any(texto.startswith("Tabela 1. ") for texto in _textos(doc))

    def test_o_fim_encolhe_so_no_documento_da_primeira_pagina(self, documento, tmp_path):
        """O parágrafo vazio depois da última tabela encolhe a um ponto, para não abrir
        uma segunda página em branco — e só no documento que termina nela."""
        from dataclasses import replace

        doc, plano = documento()
        assert doc.paragraphs[-1].paragraph_format.line_spacing is None

        primeira = replace(plano.secoes[0], na_primeira_pagina=True, figuras=())
        doc = _com_formulas(
            plano, tmp_path, *plano.relatorio.metodologia, secoes=(primeira,)
        )
        ultimo = doc.paragraphs[-1]
        assert ultimo.text == ""
        assert ultimo.paragraph_format.line_spacing == Pt(1)
        assert ultimo.paragraph_format.space_after == Pt(0)

    def test_o_relatorio_das_analises_nao_usa(self, documento):
        _, plano = documento()
        assert not any(secao.na_primeira_pagina for secao in plano.secoes)
        assert not any(tabela.ultima_em_destaque for tabela in plano.relatorio.tabelas)

    def test_a_ultima_linha_em_destaque_qualquer_que_seja_o_rotulo(self, documento, tmp_path):
        """O verde da linha `Total` na última linha, mesmo sem o rótulo `Total`."""
        from dataclasses import replace

        from docx.oxml.ns import qn

        from flatcap.documento import FUNDO_TOTAL

        _, plano = documento()
        secao = plano.secoes[0]
        tabela = replace(secao.tabelas[0], ultima_em_destaque=True)
        tabela = replace(tabela, linhas=tuple(
            linha for linha in tabela.linhas if linha[0].strip() != "Total"
        ))
        primeira = replace(secao, tabelas=(tabela,), figuras=(), na_primeira_pagina=True)
        doc = _com_formulas(plano, tmp_path, *plano.relatorio.metodologia, secoes=(primeira,))
        (quadro,) = doc.tables
        pintadas = [
            indice
            for indice, linha in enumerate(quadro.rows)
            if any(s.get(qn("w:fill")) == FUNDO_TOTAL
                   for celula in linha.cells for s in celula._tc.iter(qn("w:shd")))
        ]
        assert pintadas == [len(quadro.rows) - 1]


# ── O contrato com o template ───────────────────────────────────────────────


class TestFilaDeEstilos:
    """
    O modelo manda, e o código se adapta ao que encontra.
    """

    def test_o_template_gerado_traz_os_estilos_flatcap(self, tmp_path):
        caminho = escrever_template(tmp_path / ARQUIVO_TEMPLATE)
        estilos = {e.name for e in Document(str(caminho)).styles}
        for fila in (ESTILO_TITULO, ESTILO_SECAO, ESTILO_LEGENDA):
            assert fila[0] in estilos

    def test_o_corpo_do_template_sai_vazio(self, tmp_path):
        """
        Um modelo com instruções dentro imprimiria as instruções em cima de todo
        relatório que você entrega.
        """
        caminho = escrever_template(tmp_path / ARQUIVO_TEMPLATE)
        assert _textos(Document(str(caminho))) == []

    def test_o_corpo_do_modelo_e_preservado_e_vem_antes(self, projeto_com_rodada, tmp_path):
        """
        É assim que uma capa institucional continua sendo a capa.
        """
        modelo = tmp_path / ARQUIVO_TEMPLATE
        doc = Document()
        doc.add_paragraph("FACULDADE — Assessoria Estatística")
        doc.save(str(modelo))

        raiz = projeto_com_rodada()
        plano = preparar_relatorio(raiz, agora=QUANDO, template=modelo)
        executar_relatorio(plano)
        textos = _textos(Document(str(plano.destino)))
        assert textos[0] == "FACULDADE — Assessoria Estatística"
        assert textos[1] == plano.relatorio.titulo

    def test_paragrafos_vazios_do_fim_do_modelo_sao_descartados(
        self, projeto_com_rodada, tmp_path
    ):
        modelo = tmp_path / ARQUIVO_TEMPLATE
        doc = Document()
        doc.add_paragraph("Capa")
        for _ in range(6):
            doc.add_paragraph("")
        doc.save(str(modelo))

        raiz = projeto_com_rodada()
        plano = preparar_relatorio(raiz, agora=QUANDO, template=modelo)
        executar_relatorio(plano)
        saida = Document(str(plano.destino))
        indice = [p.text for p in saida.paragraphs].index("Capa")
        assert saida.paragraphs[indice + 1].text == plano.relatorio.titulo

    def test_sem_table_grid_no_modelo_a_borda_e_escrita_a_mao(
        self, projeto_com_rodada, tmp_path
    ):
        """
        O Word só grava a definição dos estilos que o documento chegou a usar:
        um modelo institucional em que ninguém nunca inseriu uma tabela não traz
        o `Table Grid`, e sem o degrau de baixo o relatório sairia com tabelas
        sem uma linha separando as colunas.
        """
        modelo = tmp_path / ARQUIVO_TEMPLATE
        doc = Document()
        for nome in ESTILO_TABELA:
            try:
                doc.styles[nome].delete()
            except KeyError:
                pass
        doc.save(str(modelo))

        raiz = projeto_com_rodada()
        plano = preparar_relatorio(raiz, agora=QUANDO, template=modelo)
        executar_relatorio(plano)
        saida = Document(str(plano.destino))
        quadro = next(t for t in saida.tables if len(t.columns) > 1)
        assert "tblBorders" in quadro._tbl.xml

    def test_o_estilo_do_modelo_vence_a_formatacao_a_mao(self, projeto_com_rodada, tmp_path):
        """
        Passar por cima do que você ajustou no Word é exatamente o que a
        separação template/código existe para impedir.
        """
        from docx.enum.style import WD_STYLE_TYPE

        modelo = tmp_path / ARQUIVO_TEMPLATE
        doc = Document()
        estilo = doc.styles.add_style("FlatCap Titulo", WD_STYLE_TYPE.PARAGRAPH)
        estilo.font.size = Pt(33)
        doc.save(str(modelo))

        raiz = projeto_com_rodada()
        plano = preparar_relatorio(raiz, agora=QUANDO, template=modelo)
        executar_relatorio(plano)
        saida = Document(str(plano.destino))
        titulo = next(p for p in saida.paragraphs if p.text == plano.relatorio.titulo)
        assert titulo.style.name == "FlatCap Titulo"
        assert all(t.font.size is None for t in titulo.runs)

    def test_modelo_que_nao_abre_vira_mensagem_e_nao_traceback(
        self, projeto_com_rodada, tmp_path
    ):
        modelo = tmp_path / "quebrado.docx"
        modelo.write_bytes(b"isto nao e um docx")
        raiz = projeto_com_rodada()
        plano = preparar_relatorio(raiz, agora=QUANDO, template=modelo)
        with pytest.raises(RelatorioError) as erro:
            executar_relatorio(plano)
        assert "flatcap template" in str(erro.value)


class TestGravacao:
    def test_a_gravacao_e_atomica(self, projeto_com_rodada, monkeypatch):
        """
        Meio `.docx` não é um documento incompleto — é um arquivo que o Word se
        recusa a abrir.
        """
        import flatcap.documento as modulo

        raiz = projeto_com_rodada()
        plano = preparar_relatorio(raiz, agora=QUANDO)

        original = modulo.Document

        class DocumentoQueFalhaAoSalvar:
            def __init__(self, *a, **k):
                self._interno = original(*a, **k)

            def __getattr__(self, nome):
                return getattr(self._interno, nome)

            def save(self, *_a, **_k):
                raise OSError("disco cheio (simulado)")

        monkeypatch.setattr(modulo, "Document", DocumentoQueFalhaAoSalvar)
        with pytest.raises(OSError):
            executar_relatorio(plano)
        assert not plano.destino.exists()
        assert not list(plano.raiz.glob("*.tmp"))

    @pytest.mark.skipif(os.name != "posix", reason="no Windows, quem decide é a pasta")
    def test_o_docx_sai_com_a_permissao_do_umask(self, projeto_com_rodada):
        """
        REGRESSÃO da 1.13.0: o `.docx` saía `0o600`, legível só pelo dono — o
        modo do temporário do `tempfile`. Ver o `ficha.temporario_ao_lado`.
        """
        raiz = projeto_com_rodada()
        plano = preparar_relatorio(raiz, agora=QUANDO)

        anterior = os.umask(0o022)
        try:
            executar_relatorio(plano)
        finally:
            os.umask(anterior)

        assert stat.S_IMODE(plano.destino.stat().st_mode) == 0o644

    def test_o_arquivo_gerado_abre(self, documento):
        doc, plano = documento()
        assert plano.destino.stat().st_size > 10_000
        assert len(doc.tables) >= len(plano.relatorio.tabelas)


def test_o_que_so_se_ve_abrindo_o_documento():
    """
    Lembrete, não teste. Quatro dos cinco defeitos de formatação da Fase 6 —
    a coluna espremida, as duas famílias de fonte na mesma página, a legenda
    órfã e o `Total` na página seguinte — não teriam sido pegos por nenhuma
    asserção em XML.

    Antes de mesclar: gerar o `.docx` de um projeto de verdade, abrir no Word e
    ler as páginas. É o passo 4 do ritual do roteiro, e é o que encontrou três
    das quatro coisas mais graves deste projeto.
    """
    assert True


# ── O pós-teste da comparação ───────────────────────────────────────────────────


class TestPosTesteNoDocumento:
    def test_logo_depois_da_tabela_dos_k_grupos_com_a_legenda_na_serie(
        self, projeto_com_rodada
    ):
        """
        A ANOVA de Welch da nota rejeita e a do IMC não: uma tabela de pós-teste só, logo
        depois da dos k grupos, com a legenda seguinte da série — e, célula por célula, a
        do `.csv`.
        """
        from flatcap.comparacao import executar_comparacao, preparar_comparacao

        raiz = projeto_com_rodada(bancos.para_comparar_grupos())
        acrescentar_a_ficha(
            raiz, "comparacao:\n  - [nota, escolaridade]\n  - [imc, escolaridade]\n"
        )
        executar_comparacao(preparar_comparacao(raiz, agora=QUANDO))
        plano = preparar_relatorio(raiz, agora=QUANDO)
        executar_relatorio(plano)
        doc = Document(str(plano.destino))

        legendas = [p.text for p in doc.paragraphs if p.text.startswith("Tabela ")]
        k_grupos = next(i for i, t in enumerate(legendas) if "três grupos ou mais" in t)
        assert legendas[k_grupos + 1] == (
            f"Tabela {k_grupos + 2}. Pós-teste: nota por escolaridade"
        )
        assert sum("Pós-teste" in legenda for legenda in legendas) == 1

        cabecalhos = [[c.text.strip() for c in t.rows[0].cells] for t in doc.tables]
        posicao = cabecalhos.index(["par", "n", "diferença (IC 95%)", "p ajustado"])
        assert cabecalhos[posicao - 1][:2] == ["variável", "grupo"]
        csv = raiz / PASTA_ANALISES / "comparacao" / "pos_teste_nota_por_escolaridade.csv"
        do_csv = [
            linha.split(";")
            for linha in csv.read_text(encoding="utf-8-sig").splitlines()
            if linha and not linha.startswith("#")
        ]
        tabela = doc.tables[posicao]
        assert [[c.text.strip() for c in linha.cells] for linha in tabela.rows] == do_csv
        assert do_csv[1][0] == "Fundamental × Médio"
