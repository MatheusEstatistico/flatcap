# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
A metodologia — o parágrafo da primeira página que o cliente leva para o artigo.

O relatório abre com a finalidade e os objetivos, que vieram do REDCap. Este módulo
escreve o que vem logo depois: um subtítulo — "Metodologia Estatística (texto padrão)" —
e um parágrafo curto, no registro de uma seção de métodos, dizendo como os números do
documento foram produzidos — para o cliente copiar, ajustar e levar para o artigo.

## O parágrafo sai das rodadas, e não de um texto fixo

Um texto fixo diria "qui-quadrado ou exato de Fisher, Pearson, Spearman ou Kendall,
t, ANOVA, Mann-Whitney, Kruskal-Wallis…" em todo relatório, e a seção de métodos de
um artigo que cita um teste que não aparece em resultado nenhum é a primeira coisa que
o parecerista marca. Então cada análise com rodada em `3. Análises/` contribui com uma
frase, e a frase nomeia **só os testes que rodaram** — lidos do manifesto, onde cada
análise já escreve o teste de cada par, de cada item e de cada delineamento.

É a mesma régua do resto do relatório: **nada aqui abre o banco.** O que o parágrafo
afirma está no `manifesto.json` da rodada — o teste de cada linha (`detalhes`), o alfa
e a correção para comparações múltiplas (`regras`), a versão do Python (`ambiente`).
Rodar a análise de novo reescreve o manifesto, e o parágrafo acompanha sem ninguém
lembrar de editá-lo.

## O que se edita, e onde

A redação mora no bloco emoldurado logo abaixo, como o `TEXTO_PADRAO` do
`relatorio.py`: o subtítulo, a frase de cada análise, o nome de cada teste. Mudar uma
palavra é mudar uma string. O que muda de projeto para projeto — quais testes, a versão
do Python, o alfa — vem do manifesto e não se escreve à mão.

O subtítulo sai separado do parágrafo, no `Metodologia.titulo`, e não colado na frente
dele: é o `documento.py` quem o escreve no estilo de subtítulo do modelo (o
`FlatCap Subtitulo`, o mesmo da linha `matrícula - nome`), que se ajusta no Word.

## Os nomes dos testes são os do manifesto

Este módulo não importa as análises: elas trazem o `pandas` e o `scipy`, e o
`relatorio.py` — que importa este — tem um teste em subprocesso que falha se o
`pandas` for carregado. Os nomes que o manifesto grava (`t de Welch`,
`Kruskal-Wallis`, `Qui-quadrado com correção de Yates`) estão escritos aqui como
texto, e o `test_metodologia.py` confere que são, letra por letra, as constantes das
análises. Um teste novo que entre numa análise sem entrar aqui aparece nesse teste,
e não num artigo.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from .manifesto import (
    ANALISE_ASSOCIACAO,
    ANALISE_CARACTERIZACAO,
    ANALISE_COMPARACAO,
    ANALISE_CORRELACAO,
    ANALISE_CRUZAMENTO,
    ANALISE_DESCRITIVA,
    ANALISE_NORMALIDADE,
    ANALISE_REGRESSAO,
    Manifesto,
)

# ─────────────────────────────────────────────────────────────────────────────
#  O TEXTO DA METODOLOGIA — é aqui que se escreve.
#
#  O parágrafo é a soma das frases das análises que têm rodada, na ordem da
#  `ORDEM` abaixo, mais a do nível de significância e a do Python. Cada frase
#  só nomeia o que rodou: os testes saem do manifesto, e os nomes deles, deste
#  bloco. Mudar a redação é mudar as strings; nada no resto do módulo depende do
#  que está escrito nelas.
#
#  Em `{}`, o que o manifesto preenche. Uma chave escrita errada aqui é um
#  `KeyError` no primeiro teste, e não um `{versao}` impresso no documento.
# ─────────────────────────────────────────────────────────────────────────────

# O subtítulo acima do parágrafo, no estilo de subtítulo do documento. `""` tira o
# subtítulo, e o parágrafo vem logo depois dos objetivos.
TITULO = "Metodologia Estatística (texto padrão)"

# A ordem das frases é a de uma seção de métodos — descrever, cruzar, testar —, e não
# a das seções do relatório, que é a da lista `analises:` da ficha. A caracterização
# vem primeiro: ela apresenta os participantes antes de qualquer outra descrição.
ORDEM: tuple[str, ...] = (
    ANALISE_CARACTERIZACAO,
    ANALISE_DESCRITIVA,
    ANALISE_CRUZAMENTO,
    ANALISE_ASSOCIACAO,
    ANALISE_NORMALIDADE,
    ANALISE_CORRELACAO,
    ANALISE_COMPARACAO,
    ANALISE_REGRESSAO,
)

# A caracterização dos participantes, a Tabela 1: como as características foram
# descritas e, quando a tabela saiu com o p, por quais testes foram comparadas. `{por}`
# são os grupos das tabelas — «por sexo», com o rótulo do dicionário começando em
# minúscula, menos a sigla: «por IMC categorizado» —, e some na tabela sem grupo. A
# explicação da forma entra só quando as duas aparecem, como a da correlação. Os testes
# das numéricas se escrevem como na comparação (`COMPARACOES`), e os das categóricas,
# como na associação: depois do primeiro, a palavra «teste» fica subentendida.
FRASE_CARACTERIZACAO = (
    "As características dos participantes foram descritas{por} {formas}{conforme}"
    "{comparadas}."
)
POR_GRUPOS = " por {grupos},"
FREQUENCIAS = "em frequências absolutas e relativas"
EM_FORMAS = "em {formas}"
MEDIAS = "média e desvio padrão"
MEDIANAS = "mediana e quartis"
CONFORME = ", conforme o teste de Shapiro-Wilk{onde}"
EM_CADA_GRUPO = " em cada grupo"
COMPARADAS = ", e comparadas {testes}"

# A descritiva: como cada tipo do dicionário foi resumido. Com mais de um tipo, o
# primeiro vira o sujeito da frase e os outros vêm depois dele, elípticos: «As
# variáveis categóricas foram descritas por …, e as numéricas, por …». Cada tipo traz
# as duas formas — a de sujeito e a elíptica — e o como.
DESCRICAO: dict[str, tuple[str, str, str]] = {
    "categorica": (
        "As variáveis categóricas", "as categóricas", "por frequências absolutas e relativas"
    ),
    "numerica": (
        "As variáveis numéricas",
        "as numéricas",
        "por média e desvio padrão, mediana e quartis",
    ),
    "data": ("As datas", "as datas", "pelo período e pela distribuição no tempo"),
}
FRASE_DESCRITIVA = "{sujeito} foram descritas {como}"

FRASE_CRUZAMENTO = "Pares de variáveis categóricas foram cruzados em tabelas de contingência."

FRASE_ASSOCIACAO = (
    "A associação entre variáveis categóricas foi avaliada {testes}, e a sua intensidade, "
    "pelo V de Cramér."
)
QUI_QUADRADO = "pelo teste qui-quadrado de Pearson"
YATES = ", com a correção de Yates nas tabelas 2×2"
FISHER = "pelo teste exato de Fisher"
# Quando os dois rodaram, a frase diz quando foi um e quando foi o outro: a regra de
# Cochran, como o `associacao.py` a aplica.
FISHER_PELA_REGRA = (
    " ou, quando alguma frequência esperada era menor que 1 ou mais de 20% delas eram "
    "menores que 5, pelo teste exato de Fisher"
)

FRASE_NORMALIDADE = (
    "A normalidade das variáveis numéricas foi avaliada pelo teste de Shapiro-Wilk{e_qq}."
)
E_QQ = " e pelo gráfico quantil-quantil"

FRASE_CORRELACAO = "As correlações foram estimadas {metodos}, com intervalos de confiança de 95%."
CORRELACOES: dict[str, str] = {
    "Pearson": "pelo coeficiente de Pearson",
    "Spearman": "pelo coeficiente de Spearman",
    "Kendall": "pelo tau-b de Kendall",
}
# Por que a regra escolheu cada um. Saem só quando mais de um método rodou e a ficha
# não escreveu nenhum: com um método só não há escolha a explicar, e com o método
# escrito na ficha a escolha não foi da regra.
POR_QUE: dict[str, str] = {
    "Spearman": "quando {ordinal}o teste de Shapiro-Wilk rejeitou a normalidade de alguma "
    "das variáveis",
    "Kendall": "quando alguma das variáveis tinha até 10 valores distintos",
}
ORDINAL = "uma das variáveis era ordinal ou "

# A comparação: o que se comparou, e com quais testes. As chaves de dentro são os
# nomes que o manifesto grava; os valores, como eles se escrevem na frase.
DELINEAMENTOS: dict[str, str] = {
    "uma_amostra": "na comparação com um valor de referência",
    "dois_grupos": "entre dois grupos",
    "k_grupos": "entre três grupos ou mais",
    "pareado": "entre duas medidas pareadas",
    "repetidas": "entre medidas repetidas",
}
COMPARACOES: dict[str, dict[str, str]] = {
    "uma_amostra": {
        "t de Student": "o teste t de Student para uma amostra",
        "Wilcoxon": "o teste de Wilcoxon",
    },
    "dois_grupos": {
        "t de Welch": "o teste t de Welch",
        "t de Student": "o teste t de Student",
        "Mann-Whitney": "o teste de Mann-Whitney",
    },
    "k_grupos": {
        "ANOVA de Welch": "a ANOVA de Welch",
        "ANOVA": "a ANOVA de um fator",
        "Kruskal-Wallis": "o teste de Kruskal-Wallis",
    },
    "pareado": {
        "t pareado": "o teste t pareado",
        "Wilcoxon pareado": "o teste de Wilcoxon pareado",
    },
    "repetidas": {
        "ANOVA de medidas repetidas": (
            "a ANOVA de medidas repetidas, com a correção de Greenhouse-Geisser"
        ),
        "Friedman": "o teste de Friedman",
    },
}
# Sai quando a regra escolheu algum teste. Com algum escrito na ficha, a frase abre
# com a exceção, porque ali a escolha não foi da regra. No pareado, a normalidade que a
# regra olha é a das diferenças, e não a de cada medida: o `{pareado}` diz isso quando
# a regra escolheu também em algum pareado, e a frase do pareado sai sozinha quando ela
# só escolheu nele.
FRASE_REGRA_DA_COMPARACAO = (
    "o teste paramétrico foi usado quando o de Shapiro-Wilk não rejeitou a normalidade em "
    "nenhum grupo ou medida{pareado}, e o de postos nos demais casos."
)
NO_PAREADO = " — nas medidas pareadas, a das diferenças —"
FRASE_REGRA_DO_PAREADO = (
    "o teste paramétrico foi usado quando o de Shapiro-Wilk não rejeitou a normalidade das "
    "diferenças entre as medidas pareadas, e o de postos nos demais casos."
)
EXCECAO = "Exceto quando o teste foi definido de antemão, "
# Sai quando algum item de três grupos ou medidas ou mais saiu com pós-teste. As chaves
# são os nomes do teste do par que o manifesto grava, no `pos_teste` do item.
FRASE_POS_TESTE = (
    "Quando o teste entre três grupos ou mais, ou entre medidas repetidas, rejeitou a "
    "igualdade, os pares foram comparados dois a dois — {testes} —, com os valores-p "
    "ajustados pelo método de Holm."
)
POS_TESTES: dict[str, str] = {
    "t com o DP combinado": "pelo teste t com o desvio padrão combinado dos grupos",
    "t de Welch": "pelo teste t de Welch",
    "Mann-Whitney": "pelo teste de Mann-Whitney",
    "t pareado": "pelo teste t pareado",
    "Wilcoxon pareado": "pelo teste de Wilcoxon pareado",
}

# A regressão: os modelos que rodaram — as lineares juntas, «regressão linear simples e
# múltipla», e a logística depois. As chaves são os nomes que o manifesto grava.
FRASE_REGRESSAO = (
    "Os desfechos foram modelados por {modelos}, com intervalos de confiança de 95%{razoes}."
)
REGRESSAO_LINEAR = "regressão linear {tipos}"
LINEARES: dict[str, str] = {"Linear simples": "simples", "Linear múltipla": "múltipla"}
REGRESSAO_LOGISTICA = "regressão logística"
LOGISTICA = "Logística"
# Sai quando a logística rodou: o leitor do artigo precisa saber que o número da tabela é
# um OR, e que o intervalo é o de Wald, e não o de verossimilhança perfilada do R.
RAZOES = (
    "; os coeficientes da regressão logística são apresentados como razões de chances, "
    "com intervalos de Wald"
)
# Sai quando alguma linear rodou. O Q-Q entra quando a rodada desenhou.
FRASE_RESIDUOS = (
    "Nos modelos lineares, a normalidade dos resíduos foi avaliada pelo teste de "
    "Shapiro-Wilk{e_qq}."
)

FRASE_SIGNIFICANCIA = "Adotou-se o nível de significância de {alfa}%{multiplas}."
SEM_CORRECAO = ", sem correção para comparações múltiplas"
# Quando algum pós-teste saiu: o Holm já foi dito na frase dele, e o «sem correção» vale
# para o resto.
SEM_CORRECAO_FORA_DOS_POS_TESTES = (
    "; fora dos pós-testes, não houve correção para comparações múltiplas"
)

# A última frase. `{versao}` é o `VERSAO` com a versão do Python das rodadas — o
# `VERSOES`, quando elas rodaram em Pythons diferentes —, e some quando o manifesto
# não registra o Python.
FRASE_PROGRAMAS = "As análises foram feitas usando a linguagem Python{versao}."
VERSAO = " versão {python}"
VERSOES = " versões {python}"

# ─────────────────────────────────────────────────────────────────────────────

# As análises que testam hipótese, e por isso pedem a frase do nível de significância. A
# caracterização, só quando saiu com o p: sem ele, ela descreve e não testa.
_TESTAM = (
    ANALISE_CARACTERIZACAO,
    ANALISE_ASSOCIACAO,
    ANALISE_NORMALIDADE,
    ANALISE_CORRELACAO,
    ANALISE_COMPARACAO,
    ANALISE_REGRESSAO,
)

# O alfa de quem não o registra: a associação só relata o p. É o das outras análises.
_ALFA_PADRAO = 0.05

_QUI_QUADRADOS = frozenset({"Qui-quadrado", "Qui-quadrado com correção de Yates"})
_YATES = "Qui-quadrado com correção de Yates"
_FISHER = "Exato de Fisher"

# A forma das numéricas na caracterização, como o manifesto dela a grava: os cabeçalhos
# do resumo da comparação.
_FORMA_DA_MEDIA = "média (DP)"
_FORMA_DA_MEDIANA = "mediana [Q1 a Q3]"


@dataclass(frozen=True)
class Metodologia:
    """
    O subtítulo, o parágrafo, e o que ficou sem frase.

    `paragrafos` é o que vai para a primeira página — um parágrafo, ou nenhum —, e
    `titulo` o subtítulo que vem acima dele, vazio quando não há parágrafo. `sem_frase`
    são as análises com rodada que não deram frase porque o manifesto delas não diz o que
    rodou: um aviso de terminal, e não um texto inventado no documento.
    """

    paragrafos: tuple[str, ...] = ()
    titulo: str = ""
    sem_frase: tuple[str, ...] = ()

    @property
    def texto(self) -> str:
        return "\n".join(self.paragrafos)


def montar_metodologia(manifestos: Iterable[Manifesto]) -> Metodologia:
    """
    O parágrafo de metodologia das rodadas, na ordem de uma seção de métodos.

    Recebe os manifestos — e não o banco, nem a ficha: o que o parágrafo afirma é o que
    as rodadas registraram. Uma análise fora da `ORDEM` (uma que venha depois desta
    versão) não quebra nada: ela fica sem frase e aparece em `sem_frase`.
    """
    por_analise: dict[str, Manifesto] = {}
    for manifesto in manifestos:
        por_analise.setdefault(manifesto.analise, manifesto)

    frases: list[str] = []
    com_frase: list[str] = []
    sem_frase: list[str] = []
    for analise in (*ORDEM, *sorted(set(por_analise) - set(ORDEM))):
        manifesto = por_analise.get(analise)
        if manifesto is None:
            continue
        escrever = _FRASES.get(analise)
        frase = escrever(manifesto) if escrever else ""
        if frase:
            frases.append(frase)
            com_frase.append(analise)
        elif escrever is None or not _nada_testado(manifesto):
            sem_frase.append(analise)

    if not frases:
        return Metodologia(sem_frase=tuple(sem_frase))

    # O nível de significância só quando alguma frase nomeou um teste: uma comparação
    # em que toda linha saiu "não testado" não tem p a ler contra ele. A frase da
    # caracterização existe também sem o p, e aí ela não testou nada.
    testam = [
        por_analise[nome]
        for nome in _TESTAM
        if nome in com_frase
        and (nome != ANALISE_CARACTERIZACAO or _testados(por_analise[nome]))
    ]
    if testam:
        frases.append(_significancia(testam))
    frases.append(_programas(list(por_analise.values())))

    return Metodologia(
        paragrafos=(" ".join(frases),), titulo=TITULO, sem_frase=tuple(sem_frase)
    )


# As frases


def _caracterizacao(manifesto: Manifesto) -> str:
    """
    «As características dos participantes foram descritas por sexo, em frequências
    absolutas e relativas e em média e desvio padrão ou mediana e quartis, conforme o
    teste de Shapiro-Wilk em cada grupo, e comparadas pelo teste t de Welch ou pelo de
    Mann-Whitney e pelo qui-quadrado de Pearson, com a correção de Yates nas tabelas
    2×2, ou pelo exato de Fisher.»

    Cada pedaço sai só quando aparece em alguma tabela: as categóricas, as duas formas
    das numéricas, os grupos, e os testes que deram p.
    """
    tabelas = _linhas(manifesto, "tabelas")
    linhas = [
        (tabela, linha)
        for tabela in tabelas
        for linha in tabela.get("linhas") or ()
        if isinstance(linha, dict)
    ]
    if not linhas:
        return ""

    grupos: list[str] = []
    for tabela in tabelas:
        rotulo = _minuscula(str(tabela.get("rotulo_do_grupo") or ""))
        if rotulo and rotulo not in grupos:
            grupos.append(rotulo)
    por = POR_GRUPOS.format(grupos=" e por ".join(grupos)) if grupos else ""

    numericas = [linha for tabela, linha in linhas if linha.get("tipo") == "numerica"]
    formas_das_numericas = [
        texto
        for forma, texto in ((_FORMA_DA_MEDIA, MEDIAS), (_FORMA_DA_MEDIANA, MEDIANAS))
        if any(linha.get("forma") == forma for linha in numericas)
    ]
    formas = []
    if any(linha.get("tipo") == "categorica" for _, linha in linhas):
        formas.append(FREQUENCIAS)
    if formas_das_numericas:
        formas.append(EM_FORMAS.format(formas=" ou ".join(formas_das_numericas)))
    conforme = ""
    if len(formas_das_numericas) > 1:
        em_cada_grupo = all(
            tabela.get("grupo") for tabela, linha in linhas if linha.get("tipo") == "numerica"
        )
        conforme = CONFORME.format(onde=EM_CADA_GRUPO if em_cada_grupo else "")

    testes = {
        str(linha.get("teste"))
        for _, linha in linhas
        if linha.get("teste") and linha.get("p") is not None
    }
    pelos = [
        _pelo(nome)
        for delineamento in ("dois_grupos", "k_grupos")
        for teste, nome in COMPARACOES[delineamento].items()
        if teste in testes
    ]
    categoricas = []
    if testes & _QUI_QUADRADOS:
        categoricas.append(QUI_QUADRADO + (YATES if _YATES in testes else ""))
    if _FISHER in testes:
        categoricas.append(FISHER)
    juntos = _sem_repetir_pelo_teste([*pelos, *categoricas])
    numericos, categoricos = juntos[: len(pelos)], juntos[len(pelos) :]
    partes = []
    if numericos:
        partes.append(_ou(numericos))
    if categoricos:
        partes.append((", ou " if YATES in categoricos[0] else " ou ").join(categoricos))
    comparadas = COMPARADAS.format(testes=" e ".join(partes)) if partes else ""

    return FRASE_CARACTERIZACAO.format(
        por=por, formas=" e ".join(formas), conforme=conforme, comparadas=comparadas
    )


def _descritiva(manifesto: Manifesto) -> str:
    tipos = [tipo for tipo in DESCRICAO if any(item.tipo == tipo for item in manifesto.itens)]
    if not tipos:
        return ""
    sujeito, _, como = DESCRICAO[tipos[0]]
    abertura = FRASE_DESCRITIVA.format(sujeito=sujeito, como=como)
    resto = [f"{elipse}, {como}" for _, elipse, como in (DESCRICAO[t] for t in tipos[1:])]
    if not resto:
        return f"{abertura}."
    if len(resto) == 1:
        return f"{abertura}, e {resto[0]}."
    return f"{abertura}; " + "; ".join(resto[:-1]) + f"; e {resto[-1]}."


def _cruzamento(manifesto: Manifesto) -> str:
    return FRASE_CRUZAMENTO if manifesto.itens else ""


def _associacao(manifesto: Manifesto) -> str:
    testes = {str(par.get("teste") or "") for par in _linhas(manifesto, "pares")}
    qui = bool(testes & _QUI_QUADRADOS)
    yates = YATES if _YATES in testes else ""
    fisher = _FISHER in testes
    if qui and fisher:
        trecho = QUI_QUADRADO + yates + FISHER_PELA_REGRA
    elif qui:
        trecho = QUI_QUADRADO + yates
    elif fisher:
        trecho = FISHER
    else:
        return ""
    return FRASE_ASSOCIACAO.format(testes=trecho)


def _normalidade(manifesto: Manifesto) -> str:
    if not manifesto.itens or _nada_testado(manifesto):
        return ""
    graficos = bool(manifesto.regras.get("graficos"))
    return FRASE_NORMALIDADE.format(e_qq=E_QQ if graficos else "")


def _correlacao(manifesto: Manifesto) -> str:
    pares = [par for par in _linhas(manifesto, "pares") if par.get("metodo") in CORRELACOES]
    if not pares:
        return ""
    metodos = [nome for nome in CORRELACOES if any(par["metodo"] == nome for par in pares)]
    pela_regra = len(metodos) > 1 and not any(par.get("escrito_na_ficha") for par in pares)
    if not pela_regra:
        return FRASE_CORRELACAO.format(metodos=_lista([CORRELACOES[m] for m in metodos]))

    # «pelo coeficiente de Pearson ou, quando …, pelo de Spearman»: o primeiro é o da
    # regra quando nada a desvia; os outros vêm com o porquê, e sem repetir o nome.
    ordinal = any(
        "categorica" in (par.get("tipo_1"), par.get("tipo_2"))
        for par in pares
        if par["metodo"] == "Spearman"
    )
    texto = CORRELACOES[metodos[0]]
    for metodo in metodos[1:]:
        porque = POR_QUE[metodo].format(ordinal=ORDINAL if ordinal else "")
        nome = CORRELACOES[metodo].replace("pelo coeficiente de", "pelo de")
        texto += f" ou, {porque}, {nome}"
    return FRASE_CORRELACAO.format(metodos=texto)


def _comparacao(manifesto: Manifesto) -> str:
    detalhes = _detalhes(manifesto)
    partes: list[tuple[str, list[str]]] = []
    testadas: list[tuple[str, dict[str, Any]]] = []
    for delineamento, nomes in COMPARACOES.items():
        linhas = [
            linha
            for linha in detalhes.get(delineamento) or ()
            if isinstance(linha, dict) and linha.get("teste") in nomes
        ]
        if not linhas:
            continue
        testadas += [(delineamento, linha) for linha in linhas]
        usados = [nome for nome in nomes if any(linha["teste"] == nome for linha in linhas)]
        partes.append((delineamento, [nomes[nome] for nome in usados]))
    if not partes:
        return ""

    # O verbo concorda com os testes do primeiro delineamento, que é o sujeito dele; nos
    # outros ele fica subentendido: «usou-se o t para uma amostra; entre dois grupos, …».
    verbo = "usou-se" if len(partes[0][1]) == 1 else "usaram-se"
    blocos = []
    for posicao, (delineamento, testes) in enumerate(partes):
        onde = DELINEAMENTOS[delineamento]
        quais = _lista(_sem_repetir_teste(testes))
        blocos.append(
            f"{_maiuscula(onde)}, {verbo} {quais}" if posicao == 0 else f"{onde}, {quais}"
        )
    if len(blocos) == 1:
        frase = blocos[0] + "."
    else:
        frase = "; ".join(blocos[:-1]) + f"; e {blocos[-1]}."

    pela_regra = [onde for onde, linha in testadas if not linha.get("escrito_na_ficha")]
    if pela_regra:
        if set(pela_regra) == {"pareado"}:
            regra = FRASE_REGRA_DO_PAREADO
        else:
            regra = FRASE_REGRA_DA_COMPARACAO.format(
                pareado=NO_PAREADO if "pareado" in pela_regra else ""
            )
        if len(pela_regra) < len(testadas):
            frase = f"{frase} {EXCECAO}{regra}"
        else:
            frase = f"{frase} {_maiuscula(regra)}"
    return frase + _pos_teste(linha for _, linha in testadas)


def _pos_teste(linhas: Iterable[dict[str, Any]]) -> str:
    """
    A frase do pós-teste, com o espaço da frente, ou vazio: os testes dos pares que
    rodaram, na ordem do `POS_TESTES`, como o resto do parágrafo nomeia só o que rodou.
    """
    rodaram = {
        pos_teste.get("teste")
        for linha in linhas
        if isinstance(pos_teste := linha.get("pos_teste"), dict)
    }
    testes = [nome for teste, nome in POS_TESTES.items() if teste in rodaram]
    if not testes:
        return ""
    if len(testes) > 1:
        testes = [testes[0], *(t.replace("pelo teste ", "pelo ", 1) for t in testes[1:])]
    return " " + FRASE_POS_TESTE.format(testes=_lista(testes))


def _regressao(manifesto: Manifesto) -> str:
    modelos = [
        modelo
        for modelo in _linhas(manifesto, "modelos")
        if (modelo.get("modelo") in LINEARES or modelo.get("modelo") == LOGISTICA)
        and modelo.get("coeficientes")
    ]
    if not modelos:
        return ""
    rodaram = {modelo["modelo"] for modelo in modelos}
    partes = []
    tipos = [tipo for nome, tipo in LINEARES.items() if nome in rodaram]
    if tipos:
        partes.append(REGRESSAO_LINEAR.format(tipos=_lista(tipos)))
    if LOGISTICA in rodaram:
        partes.append(REGRESSAO_LOGISTICA)
    frase = FRASE_REGRESSAO.format(
        modelos=" e por ".join(partes), razoes=RAZOES if LOGISTICA in rodaram else ""
    )
    if tipos:
        graficos = bool(manifesto.regras.get("graficos"))
        frase += " " + FRASE_RESIDUOS.format(e_qq=E_QQ if graficos else "")
    return frase


_FRASES = {
    ANALISE_CARACTERIZACAO: _caracterizacao,
    ANALISE_DESCRITIVA: _descritiva,
    ANALISE_CRUZAMENTO: _cruzamento,
    ANALISE_ASSOCIACAO: _associacao,
    ANALISE_NORMALIDADE: _normalidade,
    ANALISE_CORRELACAO: _correlacao,
    ANALISE_COMPARACAO: _comparacao,
    ANALISE_REGRESSAO: _regressao,
}


def _significancia(manifestos: Sequence[Manifesto]) -> str:
    alfas = {
        float(manifesto.regras["alfa"])
        for manifesto in manifestos
        if isinstance(manifesto.regras.get("alfa"), int | float)
    }
    alfa = alfas.pop() if len(alfas) == 1 else _ALFA_PADRAO
    quantos = sum(_testados(manifesto) for manifesto in manifestos)
    sem_correcao = quantos > 1 and any(
        str(manifesto.regras.get("comparacoes_multiplas", "")).startswith("nenhuma")
        for manifesto in manifestos
    )
    multiplas = ""
    if sem_correcao:
        multiplas = (
            SEM_CORRECAO_FORA_DOS_POS_TESTES if _com_pos_teste(manifestos) else SEM_CORRECAO
        )
    return FRASE_SIGNIFICANCIA.format(alfa=_numero(alfa * 100), multiplas=multiplas)


def _com_pos_teste(manifestos: Sequence[Manifesto]) -> bool:
    """Algum item de alguma rodada da comparação saiu com pós-teste."""
    return any(
        isinstance(linha, dict) and isinstance(linha.get("pos_teste"), dict)
        for manifesto in manifestos
        if manifesto.analise == ANALISE_COMPARACAO
        for linhas in _detalhes(manifesto).values()
        if isinstance(linhas, list)
        for linha in linhas
    )


def _programas(manifestos: Sequence[Manifesto]) -> str:
    """
    "As análises foram feitas usando a linguagem Python versão 3.11."

    A versão vem do `ambiente` de cada rodada, sem o último número: o 3.11.15 de uma
    máquina e o 3.11.9 de outra são o mesmo Python para quem lê o artigo.
    """
    versoes = sorted(
        {
            ".".join(str(manifesto.ambiente["python"]).split(".")[:2])
            for manifesto in manifestos
            if manifesto.ambiente.get("python")
        },
        key=_chave_de_versao,
    )
    if not versoes:
        versao = ""
    elif len(versoes) == 1:
        versao = VERSAO.format(python=versoes[0])
    else:
        versao = VERSOES.format(python=_lista(versoes))
    return FRASE_PROGRAMAS.format(versao=versao)


# Miúdos


def _detalhes(manifesto: Manifesto) -> dict[str, Any]:
    """
    Os `detalhes` do item da rodada. As análises que testam escrevem um item só, com
    todos os pares, linhas e delineamentos dentro dele.
    """
    for item in manifesto.itens:
        if isinstance(item.detalhes, dict) and item.detalhes:
            return item.detalhes
    return {}


def _linhas(manifesto: Manifesto, chave: str) -> list[dict[str, Any]]:
    valor = _detalhes(manifesto).get(chave)
    if not isinstance(valor, list):
        return []
    return [linha for linha in valor if isinstance(linha, dict)]


def _testados(manifesto: Manifesto) -> int:
    """
    Quantos testes de hipótese a rodada fez — para a frase das comparações múltiplas.

    A normalidade não conta: o Shapiro-Wilk ali é pressuposto, e não resultado.
    """
    if manifesto.analise == ANALISE_NORMALIDADE:
        return 0
    detalhes = _detalhes(manifesto)
    for chave in ("testados", "testadas"):
        if isinstance(detalhes.get(chave), int):
            return int(detalhes[chave])
    return 0


def _nada_testado(manifesto: Manifesto) -> bool:
    """
    A rodada não deu frase porque não testou nada — e o manifesto diz isso.

    É o caso da comparação em que toda linha saiu "não testado": a tabela está no
    documento com o motivo, e o parágrafo não tem teste a nomear. Diferente de um
    manifesto que não registra o que rodou, que vira aviso.
    """
    detalhes = _detalhes(manifesto)
    return any(detalhes.get(chave) == 0 for chave in ("testados", "testadas"))


def _sem_repetir_teste(testes: list[str]) -> list[str]:
    """«o teste t de Welch e o de Mann-Whitney»: o segundo «teste» fica subentendido."""
    saida: list[str] = []
    for posicao, teste in enumerate(testes):
        anterior = testes[posicao - 1] if posicao else ""
        if anterior.startswith("o teste ") and teste.startswith("o teste de "):
            teste = "o " + teste.removeprefix("o teste ")
        saida.append(teste)
    return saida


def _maiuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def _minuscula(rotulo: str) -> str:
    """«Sexo» → «sexo», para o meio da frase; a sigla fica como está: «IMC», «pH»."""
    if len(rotulo) > 1 and rotulo[1].isupper():
        return rotulo
    return rotulo[:1].lower() + rotulo[1:]


def _pelo(teste: str) -> str:
    """«o teste t de Welch» → «pelo teste t de Welch»; «a ANOVA de Welch» → «pela …»."""
    artigo, resto = teste.split(" ", 1)
    return f"{'pela' if artigo == 'a' else 'pelo'} {resto}"


def _sem_repetir_pelo_teste(testes: list[str]) -> list[str]:
    """Depois do primeiro «pelo teste», os outros ficam «pelo de Mann-Whitney»."""
    saida: list[str] = []
    disse = False
    for teste in testes:
        if disse:
            teste = teste.replace("pelo teste ", "pelo ", 1)
        disse = disse or "teste " in teste
        saida.append(teste)
    return saida


def _ou(itens: Sequence[str]) -> str:
    """`["a"]` → «a»; `["a", "b", "c"]` → «a, b ou c»."""
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + f" ou {itens[-1]}"


def _lista(itens: Sequence[str]) -> str:
    """`["a"]` → «a»; `["a", "b", "c"]` → «a, b e c»."""
    itens = [item for item in itens if item]
    if len(itens) <= 1:
        return itens[0] if itens else ""
    return ", ".join(itens[:-1]) + f" e {itens[-1]}"


def _numero(valor: float) -> str:
    """5.0 → «5»; 2.5 → «2,5». O alfa em percentual, sem zero sobrando."""
    return f"{valor:.4f}".rstrip("0").rstrip(".").replace(".", ",")


def _chave_de_versao(versao: str) -> tuple[int, ...]:
    return tuple(int(parte) for parte in re.findall(r"\d+", versao))


__all__ = [
    "COMPARACOES",
    "FRASE_POS_TESTE",
    "POS_TESTES",
    "SEM_CORRECAO_FORA_DOS_POS_TESTES",
    "CORRELACOES",
    "DELINEAMENTOS",
    "LINEARES",
    "LOGISTICA",
    "Metodologia",
    "ORDEM",
    "TITULO",
    "montar_metodologia",
]
