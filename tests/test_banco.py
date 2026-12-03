# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Abrir o banco — Fase 4.

Um módulo só responde "qual arquivo é o banco deste projeto, agora?", e as três
fases que perguntam recebem a mesma resposta. O teste que importa aqui não é o
do caminho feliz: é o dos arquivos que chegam torto — o `.csv` do Excel em
português, o do R, o de uma coluna só, o `.xlsx` com três abas, o `.xls`
renomeado.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

import bancos
from flatcap.banco import (
    EXTENSOES_SUPORTADAS,
    FORMATOS_DATA,
    AbaInexistenteError,
    BancoAusenteError,
    BancoIlegivelError,
    BancoNaoRegistradoError,
    BancoVazioError,
    FormatoNaoSuportadoError,
    abrir,
    abrir_arquivo,
    casas_do_resumo,
    diagnosticar_datas,
    formato_de_data,
    versao_vigente,
)
from flatcap.ficha import Ficha, Versao
from flatcap.ficha import versao_vigente as vigente_da_ficha
from flatcap.projeto import PASTA_ANTIGAS, PASTA_DADOS

# ── Codificação e separador ─────────────────────────────────────────────────


class TestLeituraDeCsv:
    """
    Um `.csv` do Excel em português vem com `;` e cp1252; um do R vem com `,` e
    UTF-8. Os dois chegam com a mesma extensão e nenhuma marca que os distinga.
    Sem descobrir os dois, metade dos arquivos abre como uma coluna só de texto
    — e produz um perfil perfeitamente formatado e completamente errado.
    """

    def test_csv_do_excel_ptbr(self, tmp_path):
        caminho = bancos.csv_do_excel_ptbr(tmp_path / "b.csv")
        quadro, leitura = abrir_arquivo(caminho)
        assert leitura.separador == ";"
        assert leitura.codificacao == "cp1252"
        assert "sexo" in quadro.columns
        assert "José" not in str(quadro.iloc[0, 0])  # só para provar que decodificou

    def test_a_virgula_decimal_do_excel_ptbr_e_lida_como_numero(self, tmp_path):
        """
        REGRESSÃO da 1.14.0. `;` entre campos e `22,5` na célula é o que o Excel em
        português salva, e a vírgula ali é a convenção do arquivo, não um defeito. O
        leitor entregava a coluna como texto, o perfil mandava o cliente "corrigir"
        um arquivo certo, e toda análise recusava a coluna.
        """
        caminho = bancos.csv_do_excel_ptbr(tmp_path / "b.csv")
        assert b";22,5;" in caminho.read_bytes()
        quadro, leitura = abrir_arquivo(caminho)
        assert pd.api.types.is_float_dtype(quadro["imc"])
        assert list(quadro["imc"]) == list(bancos.completo()["imc"])
        assert leitura.virgula_decimal == ("imc",)
        assert "vírgula decimal em 1 coluna(s)" in leitura.descrever()

    def test_a_virgula_decimal_e_a_coluna_inteira_ou_nada(self, tmp_path):
        """
        Um valor que não seja número à brasileira deixa a coluna como veio — e o
        perfil aponta o que está torto. Converter os que convertem e deixar os outros
        faltantes é como uma média sai de 80% dos casos sem ninguém saber.
        """
        caminho = tmp_path / "b.csv"
        caminho.write_text(
            "id;peso;renda;cient;nota\n"
            "1;70,5;1.234,56;1,5E-05;7,5\n"
            "2;82;999,9;2,0E-05;não sei\n"
            "3;;12.345,00;;12.5\n",
            encoding="utf-8",
        )
        quadro, leitura = abrir_arquivo(caminho)
        assert leitura.virgula_decimal == ("peso", "renda", "cient")
        assert quadro["peso"].tolist()[:2] == [70.5, 82.0]
        assert pd.isna(quadro["peso"].iloc[2])
        assert quadro["renda"].tolist() == [1234.56, 999.9, 12345.0]
        assert quadro["cient"].tolist()[:2] == [1.5e-05, 2e-05]
        assert quadro["nota"].tolist() == ["7,5", "não sei", "12.5"]

    def test_no_csv_separado_por_virgula_a_virgula_entre_aspas_fica_texto(self, tmp_path):
        """
        Com `,` entre campos, `"22,5"` entre aspas é o arquivo salvo numa configuração
        regional e aberto em outra — o perfil denuncia, e o leitor não adivinha.
        """
        caminho = tmp_path / "b.csv"
        caminho.write_text('id,imc\n1,"22,5"\n2,"27,1"\n', encoding="utf-8")
        quadro, leitura = abrir_arquivo(caminho)
        assert leitura.virgula_decimal == ()
        assert quadro["imc"].tolist() == ["22,5", "27,1"]

    def test_csv_do_r(self, tmp_path):
        caminho = bancos.csv_do_r(tmp_path / "b.csv")
        _, leitura = abrir_arquivo(caminho)
        assert leitura.separador == ","
        assert leitura.codificacao == "utf-8"

    def test_utf8_e_tentado_antes_de_latin1(self, tmp_path):
        """
        A ordem importa: UTF-8 é a única que **falha** quando o palpite está
        errado, o que a torna um teste de verdade. `latin-1` decodifica qualquer
        byte sem reclamar — tentada antes, aceitaria um arquivo UTF-8 e
        devolveria "JosÃ©".
        """
        caminho = tmp_path / "b.csv"
        caminho.write_text("nome;cidade\nJosé;São Paulo\n", encoding="utf-8", newline="\n")
        quadro, leitura = abrir_arquivo(caminho)
        assert leitura.codificacao == "utf-8"
        assert str(quadro["cidade"].iloc[0]) == "São Paulo"

    def test_bom_e_reconhecido(self, tmp_path):
        caminho = tmp_path / "b.csv"
        caminho.write_bytes("nome;idade\nAna;30\n".encode("utf-8-sig"))
        quadro, leitura = abrir_arquivo(caminho)
        assert leitura.codificacao == "utf-8-sig"
        assert list(quadro.columns) == ["nome", "idade"]

    def test_arquivo_grande_com_acento_no_corte_da_amostra(self, tmp_path):
        """
        REGRESSÃO — a mojibake silenciosa.

        A codificação é decidida sobre os primeiros 64 KiB do arquivo, e a
        amostra é cortada num byte qualquer. Quando esse byte é o primeiro de um
        caractere de dois bytes, o UTF-8 estrito falha na sequência truncada, o
        palpite cai em cp1252 — e o arquivo **inteiro** é lido em cp1252.

        O que chega à tabela, ao `dicionario.csv` e ao `.docx` é `SÃ£o Paulo`. E
        como a fusão do dicionário nunca reescreve linha existente, a categoria
        corrompida fica lá até alguém editar à mão.

        O conserto é cortar a amostra no último `\\n` antes de decodificar: o
        detector não precisa de um byte que ele não sabe interpretar.
        """
        caminho = bancos.csv_utf8_com_acento_no_corte(tmp_path / "grande.csv")
        quadro, leitura = abrir_arquivo(caminho)
        assert leitura.codificacao.startswith("utf-8")
        assert str(quadro["cidade"].iloc[1]) == "São Paulo"

    def test_o_primeiro_acento_depois_da_amostra(self, tmp_path):
        """
        REGRESSÃO da 1.13.0 — o outro lado da amostra. Um `.csv` do Excel em
        cp1252 cujos primeiros 64 KiB são só ASCII passava no teste do UTF-8, e o
        `pandas` estourava no `Não` da linha 3000: "não consegui abrir" sobre um
        arquivo que abre no Excel. A escolha da amostra agora é confirmada no
        arquivo inteiro.
        """
        caminho = tmp_path / "grande.csv"
        linhas = ["id;grupo;obs"] + [f"{i};{i % 3};" for i in range(1, 9000)]
        linhas.append("9000;1;Não respondeu")
        caminho.write_bytes(("\n".join(linhas) + "\n").encode("cp1252"))
        assert caminho.stat().st_size > 64 * 1024

        quadro, leitura = abrir_arquivo(caminho)

        assert leitura.codificacao == "cp1252"
        assert str(quadro["obs"].iloc[-1]) == "Não respondeu"

    def test_csv_de_uma_coluna_nao_e_partido_pela_virgula_decimal(self, tmp_path):
        """
        O defeito herdado que a Fase 5 consertou. O cabeçalho `peso` não tem
        separador; caindo em `,` como padrão, `70,5` virava dois campos e o
        `pandas` promovia a primeira metade a índice. O que chegava à análise
        era `peso` valendo 5, 2, 0 — e nada na saída denunciava.
        """
        caminho = bancos.csv_de_uma_coluna(tmp_path / "peso.csv")
        quadro, leitura = abrir_arquivo(caminho)
        assert list(quadro.columns) == ["peso"]
        # Sem a vírgula como separador, ela é o decimal — desde a 1.14.1, lida como tal.
        assert quadro["peso"].tolist() == [70.5, 82.3, 61.0]
        assert leitura.virgula_decimal == ("peso",)

    def test_linha_com_campo_a_mais_nao_desloca_as_colunas(self, tmp_path):
        """
        `index_col=False`: sem isso, uma linha com mais campos do que o
        cabeçalho faz o `pandas` promover a primeira coluna a índice, e a tabela
        inteira anda uma casa para a esquerda sem que nada avise.
        """
        caminho = tmp_path / "b.csv"
        caminho.write_text(
            "nome;cidade\nAna;Belo Horizonte\nJoão;São Paulo;extra\n",
            encoding="utf-8",
            newline="\n",
        )
        quadro, leitura = abrir_arquivo(caminho)
        assert list(quadro.columns) == ["nome", "cidade"]
        assert str(quadro["nome"].iloc[0]) == "Ana"
        assert leitura.avisos, "o campo descartado precisa virar aviso, não silêncio"

    def test_o_nome_da_coluna_sai_numa_linha_e_sem_espaco_nas_pontas(self, tmp_path):
        """
        REGRESSÃO da 1.14.0. `Idade ` travava o projeto num laço entre o perfil e a
        descritiva, e `Peso` + `(kg)` em duas linhas (o Alt+Enter do Excel) partia o
        comentário das tabelas. O que mudou viaja na `Leitura`, para o perfil contar.
        """
        caminho = tmp_path / "b.csv"
        caminho.write_text(
            'id;Idade ;"Peso\n(kg)"; sexo;pressão sistólica\n1;30;70,5;F;120\n',
            encoding="utf-8",
            # Sem `newline`, o Windows grava `\r\n` também dentro do `"Peso\n(kg)"`.
            newline="\n",
        )
        quadro, leitura = abrir_arquivo(caminho)
        assert list(quadro.columns) == ["id", "Idade", "Peso (kg)", "sexo", "pressão sistólica"]
        assert leitura.nomes_ajustados == (
            ("Idade ", "Idade"),
            ("Peso\n(kg)", "Peso (kg)"),
            (" sexo", "sexo"),
        )

    def test_o_nome_que_colidiria_com_outro_fica_como_veio(self, tmp_path):
        """
        `sexo` e `sexo ` são duas colunas no arquivo. Limpar a segunda juntaria as
        duas numa variável só — a colisão é o `cabecalho_repetido` do perfil.
        """
        caminho = tmp_path / "b.csv"
        caminho.write_text("sexo;sexo ;idade \nF;M;30\n", encoding="utf-8")
        quadro, leitura = abrir_arquivo(caminho)
        assert list(quadro.columns) == ["sexo", "sexo ", "idade"]
        assert leitura.nomes_ajustados == (("idade ", "idade"),)

    def test_o_nome_de_coluna_do_xlsx_tambem(self, tmp_path):
        caminho = tmp_path / "b.xlsx"
        bancos.completo().rename(columns={"idade": " idade\n(anos) "}).to_excel(
            caminho, index=False
        )
        quadro, leitura = abrir_arquivo(caminho)
        assert "idade (anos)" in quadro.columns
        assert leitura.nomes_ajustados == ((" idade\n(anos) ", "idade (anos)"),)

    def test_csv_sem_nenhuma_linha_de_dados(self, tmp_path):
        caminho = tmp_path / "b.csv"
        caminho.write_text("nome;idade\n", encoding="utf-8", newline="\n")
        with pytest.raises(BancoVazioError):
            abrir_arquivo(caminho)

    def test_csv_de_zero_bytes(self, tmp_path):
        caminho = tmp_path / "b.csv"
        caminho.write_bytes(b"")
        with pytest.raises(BancoVazioError):
            abrir_arquivo(caminho)


# ── Planilhas ───────────────────────────────────────────────────────────────


class TestLeituraDeXlsx:
    def test_sem_aba_le_a_primeira_e_avisa_quais_ficaram_de_fora(self, tmp_path):
        caminho = bancos.xlsx_com_duas_abas(tmp_path / "b.xlsx")
        _, leitura = abrir_arquivo(caminho)
        assert leitura.aba == "Dados"
        assert leitura.outras_abas == ("Dicionário",)

    def test_com_aba_le_a_pedida(self, tmp_path):
        caminho = bancos.xlsx_com_duas_abas(tmp_path / "b.xlsx")
        _, leitura = abrir_arquivo(caminho, aba="Dicionário")
        assert leitura.aba == "Dicionário"

    def test_aba_inexistente_lista_as_que_existem(self, tmp_path):
        caminho = bancos.xlsx_com_duas_abas(tmp_path / "b.xlsx")
        with pytest.raises(AbaInexistenteError) as erro:
            abrir_arquivo(caminho, aba="Planilha1")
        assert "Dados" in str(erro.value)

    def test_arquivo_corrompido_vira_mensagem_e_nao_traceback(self, tmp_path):
        """
        Um `.csv` renomeado para `.xlsx` estoura em lugares diferentes de duas
        bibliotecas de terceiros. O que interessa a quem acabou de receber o
        arquivo do cliente é sempre a mesma frase.
        """
        caminho = bancos.arquivo_corrompido(tmp_path / "b.xlsx")
        with pytest.raises(BancoIlegivelError) as erro:
            abrir_arquivo(caminho)
        assert "Excel" in str(erro.value)


class TestFormatoNaoSuportado:
    @pytest.mark.parametrize(
        ("extensao", "pista"),
        [(".xls", "Excel antigo"), (".sav", "SPSS"), (".dta", "Stata"), (".pdf", "PDF")],
    )
    def test_a_mensagem_diz_o_que_fazer(self, tmp_path, extensao, pista):
        """
        "Formato não suportado" sozinho não ajuda ninguém que acabou de receber
        o arquivo do cliente.
        """
        caminho = tmp_path / f"b{extensao}"
        caminho.write_bytes(b"qualquer coisa")
        with pytest.raises(FormatoNaoSuportadoError) as erro:
            abrir_arquivo(caminho)
        assert pista in str(erro.value)

    def test_extensao_desconhecida_tambem_orienta(self, tmp_path):
        caminho = tmp_path / "b.parquet"
        caminho.write_bytes(b"x")
        with pytest.raises(FormatoNaoSuportadoError) as erro:
            abrir_arquivo(caminho)
        assert "dados adicionar" in str(erro.value)

    def test_a_lista_de_suportados_e_a_do_modulo(self):
        assert EXTENSOES_SUPORTADAS == (".xlsx", ".csv")


# ── Qual versão vale ────────────────────────────────────────────────────────


class TestVersaoVigente:
    def test_o_nome_reexportado_e_o_mesmo_objeto_do_ficha(self):
        """
        `versao_vigente` desceu para o `ficha.py` na Fase 6 para que o
        `relatorio.py` a use sem carregar o `pandas`. O `banco.py` reexporta o
        nome, e nenhum chamador mudou — mas só enquanto forem o mesmo objeto.
        """
        assert versao_vigente is vigente_da_ficha

    def test_e_a_de_maior_sequencia_e_nao_a_ultima_da_lista(self, tmp_path):
        """
        A ficha é editada à mão: uma entrada acrescentada fora de ordem faria a
        última da lista deixar de ser a mais nova.
        """
        ficha = Ficha(
            raiz=tmp_path,
            record_id="42",
            matricula="00742",
            nome="Ana",
            tipo="professor",
            status="novo",
            dados=(
                Versao("02_revisado_2026-09-05_b.xlsx", "cliente_pos_reuniao", "b" * 64, 1),
                Versao("00_redcap_2026-09-01_b.xlsx", "redcap", "a" * 64, 1),
            ),
        )
        assert versao_vigente(ficha).arquivo.startswith("02_")

    def test_ficha_sem_dados_devolve_nada(self, tmp_path):
        ficha = Ficha(tmp_path, "42", "00742", "Ana", "professor", "novo", ())
        assert versao_vigente(ficha) is None


class TestAbrir:
    def test_abre_a_versao_vigente_registrada(self, projeto_com_banco):
        raiz = projeto_com_banco()
        banco = abrir(raiz)
        assert banco.linhas == len(bancos.completo())
        assert banco.confere is True

    def test_projeto_sem_versao_registrada(self, projeto_vazio):
        with pytest.raises(BancoNaoRegistradoError) as erro:
            abrir(projeto_vazio)
        assert "dados adicionar" in str(erro.value)

    def test_arquivo_largado_na_pasta_nao_vira_banco(self, projeto_vazio):
        """
        A busca é pela ficha, não pela pasta. Um arquivo copiado à mão em
        `1. Dados originais/` não é uma versão registrada, e o perfil é sempre
        de uma versão registrada — é o que permite escrever no `perfil.md` qual
        arquivo foi lido e com qual `sha256`.
        """
        solto = projeto_vazio / PASTA_DADOS / "banco_do_cliente.csv"
        bancos.csv_do_r(solto)
        with pytest.raises(BancoNaoRegistradoError) as erro:
            abrir(projeto_vazio)
        assert "banco_do_cliente.csv" in str(erro.value)

    def test_versao_registrada_e_ausente_do_disco_recusa(self, projeto_com_banco):
        raiz = projeto_com_banco()
        (raiz / PASTA_DADOS / "00_redcap_2026-09-01_banco.csv").unlink()
        with pytest.raises(BancoAusenteError) as erro:
            abrir(raiz)
        assert "não apague a entrada da ficha" in str(erro.value)

    def test_arquivo_alterado_abre_mas_o_aviso_viaja_junto(self, projeto_com_banco):
        """
        Diagnóstico não bloqueia; mas fica escrito no documento que você leva
        para a reunião que o banco perfilado não é o que a ficha descreve.
        """
        raiz = projeto_com_banco()
        alvo = raiz / PASTA_DADOS / "00_redcap_2026-09-01_banco.csv"
        alvo.write_text(alvo.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        banco = abrir(raiz)
        assert banco.confere is False
        assert any("conteúdo diferente" in aviso for aviso in banco.avisos)

    def test_rapido_nao_confere_e_diz_que_nao_conferiu(self, projeto_com_banco):
        raiz = projeto_com_banco()
        assert abrir(raiz, conferir=False).confere is None

    def test_le_a_versao_de_dentro_de_versoes_antigas_se_for_a_vigente(
        self, projeto_com_banco
    ):
        raiz = projeto_com_banco()
        origem = raiz / PASTA_DADOS / "00_redcap_2026-09-01_banco.csv"
        origem.rename(raiz / PASTA_ANTIGAS / origem.name)
        assert abrir(raiz).linhas == len(bancos.completo())

    def test_o_banco_nao_conserta_nada(self, projeto_com_banco):
        """
        O número guardado como texto numa planilha continua texto: é o perfil que
        aponta, e o cliente que corrige. No `.xlsx` a célula `22,5` é texto de
        verdade — a exceção da vírgula decimal é a do `.csv` separado por `;`.
        """
        raiz = projeto_com_banco(
            bancos.com_virgula_decimal(), nome="00_redcap_2026-09-01_banco.xlsx"
        )
        banco = abrir(raiz)
        assert str(banco.quadro["imc"].iloc[0]) == "22,5"
        assert banco.leitura.virgula_decimal == ()

    def test_a_virgula_decimal_do_csv_com_ponto_e_virgula_e_numero(self, projeto_com_banco):
        raiz = projeto_com_banco(bancos.com_virgula_decimal())
        banco = abrir(raiz)
        assert banco.quadro["imc"].iloc[0] == 22.5
        assert banco.leitura.virgula_decimal == ("imc",)


# ── As casas decimais de uma variável ───────────────────────────────────────


class TestCasasDoResumo:
    """
    As duas casas de sempre enquanto elas mostram a variável; mais, quando a escala
    dela é pequena demais para elas. É o conserto do resumo que saía todo `0` numa
    concentração na casa de 0,003.
    """

    @pytest.mark.parametrize(
        ("resumo", "casas"),
        [
            ({"desvio": 10.5, "mediana": 70.0, "minimo": 41.0, "maximo": 98.0}, 2),  # peso
            ({"desvio": 0.08, "mediana": 1.70, "minimo": 1.5, "maximo": 1.9}, 2),  # altura
            ({"desvio": 0.0006, "mediana": 0.0031, "minimo": 0.002, "maximo": 0.0044}, 5),
            ({"desvio": 0.008, "mediana": 0.03, "minimo": 0.01, "maximo": 0.05}, 4),
            ({"desvio": 0.0, "mediana": 0.0, "minimo": 0.0, "maximo": 0.004}, 4),
            ({"desvio": 3e-17, "mediana": 0.3, "minimo": 0.3, "maximo": 0.3}, 2),  # resto
            ({"desvio": 0.0, "mediana": 0.0, "minimo": 0.0, "maximo": 0.0}, 2),
        ],
    )
    def test_as_casas_pela_escala(self, resumo, casas):
        assert casas_do_resumo(resumo) == casas

    def test_sem_resumo_sao_as_de_sempre(self):
        assert casas_do_resumo(None) == 2
        assert casas_do_resumo({}) == 2

    def test_o_teto(self):
        assert casas_do_resumo({"desvio": 1e-30, "mediana": 1e-30, "maximo": 1e-30}) == 12


# ── Formato de data ─────────────────────────────────────────────────────────


class TestFormatoDeData:
    """
    A Fase 4 usa isto para denunciar `data_como_texto`; a Fase 5, para converter.
    Duas listas de formatos seria como um comando lê `03/04` como 3 de abril e o
    outro como 4 de março.
    """

    @pytest.mark.parametrize(
        ("valores", "formato"),
        [
            (["01/02/2026", "15/03/2026", "28/12/2026"], "%d/%m/%Y"),
            (["2026-02-01", "2026-03-15", "2026-12-28"], "%Y-%m-%d"),
            (["01-02-2026", "15-03-2026", "28-12-2026"], "%d-%m-%Y"),
        ],
    )
    def test_reconhece_os_formatos_da_lista(self, valores, formato):
        assert formato_de_data(valores)[0] == formato

    def test_dois_formatos_misturados_e_indecidivel(self):
        """
        Coluna com dois formatos não é convertida por ninguém: é devolvida como
        indecidível, que é o que ela é.
        """
        assert formato_de_data(["01/02/2026", "2026-03-15", "15/04/2026"])[0] is None

    def test_texto_comum_nao_e_data(self):
        assert formato_de_data(["Feminino", "Masculino"])[0] is None

    def test_lista_vazia(self):
        assert formato_de_data([]) == (None, 0)

    def test_o_dia_e_o_mes_nao_se_invertem(self):
        """
        O palpite do `pandas` aceita formatos misturados e inverte dia com mês
        sem avisar. Aqui cada formato é testado explícito, um por vez.
        """
        formato, quantas = formato_de_data(["13/01/2026", "14/01/2026", "15/01/2026"])
        assert formato == "%d/%m/%Y"
        assert quantas == 3

    def test_a_lista_de_formatos_e_publica(self):
        assert "%d/%m/%Y" in FORMATOS_DATA


# ── O ano de dois dígitos e a data depois de hoje ───────────────────────────

REFERENCIA = date(2026, 12, 3)


def _diagnostico(valores: list, formato: str | None = "%d/%m/%y"):
    serie = pd.Series(valores, dtype="object")
    convertidas = (
        pd.to_datetime(serie) if formato is None
        else pd.to_datetime(serie, format=formato, errors="coerce")
    )
    return diagnosticar_datas(serie, convertidas, formato, REFERENCIA)


class TestDiagnosticoDeDatas:
    """
    A regra que o perfil e a descritiva chamam. Os anos esperados estão escritos à
    mão: `45` é 2045 e `71` é 1971 porque o `strptime` corta em 68.
    """

    def test_o_ano_de_dois_digitos_no_futuro_e_seculo_impossivel(self):
        diagnostico = _diagnostico(bancos.NASCIMENTOS_EM_DOIS_DIGITOS)
        assert diagnostico.dois_digitos
        assert diagnostico.primeira == date(1971, 2, 15)
        assert diagnostico.ultima == date(2060, 9, 11)
        assert diagnostico.no_futuro == 3
        assert diagnostico.exemplos_no_futuro == ("21/01/45", "03/07/52", "11/09/60")
        assert diagnostico.seculo_impossivel

    def test_o_ano_de_dois_digitos_no_passado_e_so_palpite(self):
        diagnostico = _diagnostico(bancos.COLETAS_EM_DOIS_DIGITOS)
        assert diagnostico.dois_digitos
        assert (diagnostico.primeira, diagnostico.ultima) == (date(2025, 1, 21), date(2026, 10, 2))
        assert diagnostico.no_futuro == 0
        assert diagnostico.exemplos_no_futuro == ()
        assert not diagnostico.seculo_impossivel

    def test_a_fronteira_do_seculo_e_a_da_referencia(self):
        """
        `68` é 2068 e `69` é 1969. A data igual à referência não é futuro.
        """
        diagnostico = _diagnostico(["31/12/68", "01/01/69", "03/12/26", "04/12/26"])
        assert diagnostico.primeira == date(1969, 1, 1)
        assert diagnostico.ultima == date(2068, 12, 31)
        assert diagnostico.no_futuro == 2
        assert diagnostico.exemplos_no_futuro == ("31/12/68", "04/12/26")

    def test_a_data_de_quatro_digitos_no_futuro_nao_e_seculo_impossivel(self):
        diagnostico = _diagnostico(["21/01/2045", "10/10/2020"], "%d/%m/%Y")
        assert not diagnostico.dois_digitos
        assert diagnostico.no_futuro == 1
        assert diagnostico.exemplos_no_futuro == ("21/01/2045",)
        assert not diagnostico.seculo_impossivel

    def test_a_celula_de_data_de_verdade_sai_como_se_le(self):
        """
        A data que já veio do `.xlsx` não tem texto escrito por ninguém: o exemplo
        sai `21/01/2045`, e não `2045-01-21 00:00:00`.
        """
        diagnostico = _diagnostico([pd.Timestamp(2045, 1, 21), pd.Timestamp(2020, 10, 10)], None)
        assert not diagnostico.dois_digitos
        assert diagnostico.exemplos_no_futuro == ("21/01/2045",)

    def test_os_exemplos_sao_cinco_distintos_como_foram_escritos(self):
        futuras = [f"0{dia}/01/45" for dia in range(1, 8)]
        diagnostico = _diagnostico(futuras + futuras + [None, "01/01/99"])
        assert diagnostico.no_futuro == 14
        assert diagnostico.exemplos_no_futuro == (
            "01/01/45", "02/01/45", "03/01/45", "04/01/45", "05/01/45"
        )

    def test_sem_nenhuma_data_valida(self):
        diagnostico = _diagnostico(["sem data", None])
        assert (diagnostico.primeira, diagnostico.ultima, diagnostico.no_futuro) == (None, None, 0)
        assert diagnostico.dois_digitos
