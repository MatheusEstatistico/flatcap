# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Os bancos de mentira.

Um lugar só para eles, pela mesma razão que o `servidor_falso.py` existe: um
banco montado dentro do arquivo de teste que precisa dele vira quatro bancos
quase iguais em quatro arquivos, e no dia em que o formato mudar três deles
ficam para trás.

## A regra dos bancos daqui

**Eles são feios de propósito.** Um banco limpo não exercita nada: os dezessete
detectores da Fase 4 existem porque o arquivo que o cliente manda tem vírgula
decimal, quatro grafias de "Feminino", uma observação escrita no meio de uma
coluna de número e um `999` que quer dizer "não sei". Um fixture bem-comportado
é um fixture que passa em código quebrado.

**Cada esquisitice tem nome.** `com_virgula_decimal()` não é "o banco 2": é o
arquivo que faz `virgula_decimal` disparar, e o teste que o usa diz isso na
primeira linha.

**Nenhum deles é aleatório.** Nada aqui sorteia; um banco que muda entre duas
execuções é um teste que falha uma vez por semana e ninguém descobre por quê.
"""

from __future__ import annotations

import pandas as pd

N = 24


def _repetir(valores: list, tamanho: int = N) -> list:
    return [valores[i % len(valores)] for i in range(tamanho)]


# ── O banco de referência ───────────────────────────────────────────────────


def completo() -> pd.DataFrame:
    """
    Um banco bem-comportado, com um exemplar de cada tipo do dicionário.

    É o único banco limpo da casa, e serve para o caminho feliz: uma
    categórica nominal, uma categórica ordinal, uma numérica inteira, uma
    numérica decimal, uma data escrita como texto (que é como ela chega num
    `.csv`), um identificador e uma coluna de texto livre.
    """
    return pd.DataFrame(
        {
            "id_paciente": [f"P{i:03d}" for i in range(1, N + 1)],
            "sexo": _repetir(["Feminino", "Masculino"]),
            "escolaridade": _repetir(["Fundamental", "Médio", "Superior", "Médio"]),
            "idade": [
                23, 45, 31, 62, 28, 55, 39, 47, 33, 51, 29, 60,
                41, 36, 58, 27, 44, 49, 34, 53, 30, 46, 38, 57,
            ],
            "imc": [
                22.5, 27.1, 24.3, 31.2, 19.8, 28.4, 26.0, 23.7,
                30.1, 21.9, 25.5, 29.3, 22.1, 26.8, 24.9, 27.7,
                23.2, 28.9, 25.1, 30.8, 21.4, 26.3, 24.6, 29.9,
            ],
            "data_coleta": [f"{(i % 28) + 1:02d}/{(i % 6) + 1:02d}/2026" for i in range(N)],
            "observacoes": [f"anotação livre número {i}" for i in range(N)],
        }
    )


# ── Um defeito por banco ────────────────────────────────────────────────────


def com_virgula_decimal() -> pd.DataFrame:
    """
    `imc` com vírgula decimal, guardada como texto. Dispara `virgula_decimal`.

    É o caso que faz a Fase 5 **recusar** a rodada inteira, e a recusa é a
    decisão central daquela fase: converter em silêncio é como uma média sai de
    80% dos casos sem que nada na tabela diga que os outros 20% não entraram.

    Gravado num `.csv` separado por `;`, ele **não** chega como texto desde a
    1.14.1: a vírgula ali é a convenção do arquivo, e o `banco.py` a lê como
    decimal. O teste que precisa da recusa o grava em `.xlsx`, onde `22,5` é uma
    célula de texto de verdade.
    """
    quadro = completo()
    quadro["imc"] = [f"{valor:.1f}".replace(".", ",") for valor in quadro["imc"]]
    return quadro


def com_numero_como_texto() -> pd.DataFrame:
    """
    `idade` toda numérica e guardada como texto. Dispara `numero_como_texto`.
    """
    quadro = completo()
    quadro["idade"] = [f" {valor} " for valor in quadro["idade"]]
    return quadro


def com_tipos_misturados() -> pd.DataFrame:
    """
    `imc` com uma observação escrita no meio dos números.

    O caso que o `_achados_mistos` procura, e o que separa "a coluna é texto"
    de "a coluna tem duas naturezas": aqui há `float` e `str` convivendo, e
    nenhum dos dois some quando o `pandas` novo passa a ler texto como `str`.
    """
    quadro = completo()
    valores: list = list(quadro["imc"])
    valores[3] = "não realizado"
    valores[7] = "<0,5"
    valores[11] = "12 (repetido)"
    quadro["imc"] = valores
    return quadro


def com_variacao_de_grafia() -> pd.DataFrame:
    """
    `sexo` com quatro grafias da mesma coisa. Dispara `variacao_de_grafia`.

    As quatro diferem só por acento, caixa e espaço — que é exatamente o que
    ninguém vê olhando a planilha e o que faz cada grafia virar uma linha
    própria na tabela de frequência.
    """
    quadro = completo()
    quadro["sexo"] = _repetir(["Feminino", "feminino", "FEMININO ", "Masculino"])
    return quadro


def com_sentinela_numerica() -> pd.DataFrame:
    """
    `idade` com `999` como código de faltante.

    Repare que o resto da coluna vai até 62: o detector só denuncia quando o
    valor **destoa**. Um `999` numa coluna de valores da mesma ordem de
    grandeza é um valor como outro, e um detector que dispara em banco limpo é
    pior do que detector nenhum.
    """
    quadro = completo()
    idades = list(quadro["idade"])
    idades[2] = 999
    idades[9] = 999
    quadro["idade"] = idades
    return quadro


def com_sentinela_textual() -> pd.DataFrame:
    """
    `escolaridade` com "não informado" escrito à mão como se fosse categoria.
    """
    quadro = completo()
    valores = list(quadro["escolaridade"])
    valores[1] = "não informado"
    valores[5] = "ignorado"
    quadro["escolaridade"] = valores
    return quadro


def com_muitos_faltantes(proporcao: float = 0.25) -> pd.DataFrame:
    """
    `escolaridade` acima do limite de 20% de faltantes.
    """
    quadro = completo()
    quantos = int(N * proporcao)
    valores = list(quadro["escolaridade"])
    for posicao in range(quantos):
        valores[posicao] = None
    quadro["escolaridade"] = valores
    return quadro


def com_coluna_vazia() -> pd.DataFrame:
    """
    Uma coluna que não chegou a ser coletada.
    """
    quadro = completo()
    quadro["peso_anterior"] = [None] * N
    return quadro


def com_coluna_constante() -> pd.DataFrame:
    """
    Uma variável que não varia — costuma ser critério de inclusão do estudo.
    """
    quadro = completo()
    quadro["servico"] = ["Ambulatório"] * N
    return quadro


def com_linhas_duplicadas() -> pd.DataFrame:
    """
    Duas linhas idênticas de ponta a ponta.
    """
    quadro = completo()
    return pd.concat([quadro, quadro.iloc[[0, 1]]], ignore_index=True)


def com_cabecalho_repetido() -> pd.DataFrame:
    """
    Duas colunas com o mesmo nome, diferindo só por caixa.

    O dicionário usa o nome como chave, então duas colunas que se leem iguais
    não podem ser distinguidas — e o leitor renomeia a segunda para `sexo.1`
    sem que nada na tabela diga o que ela era.
    """
    quadro = completo()
    quadro["Sexo"] = quadro["sexo"]
    return quadro


def com_datas_misturadas() -> pd.DataFrame:
    """
    `data_coleta` com dois formatos convivendo.

    É o caso indecidível: nenhum formato único explica a coluna, então a Fase 4
    não a denuncia como `data_como_texto` e a Fase 5 a recusa em vez de
    inventar datas. Os exemplos da mensagem precisam ser valores **distintos**,
    senão os cinco primeiros são cinco vezes o mesmo formato.
    """
    quadro = completo()
    valores = [f"{(i % 28) + 1:02d}/{(i % 6) + 1:02d}/2026" for i in range(N)]
    for posicao in range(0, N, 2):
        dia = (posicao % 28) + 1
        mes = (posicao % 6) + 1
        valores[posicao] = f"2026-{mes:02d}-{dia:02d}"
    quadro["data_coleta"] = valores
    return quadro


def com_categoria_com_barra() -> pd.DataFrame:
    """
    Uma categoria contendo `|`, que é o separador da lista no dicionário.
    """
    quadro = completo()
    quadro["escolaridade"] = _repetir(["Fundamental", "Médio | técnico", "Superior"])
    return quadro


def com_categoria_com_igual() -> pd.DataFrame:
    """
    Uma faixa etária escrita como comparação, `<60` e `>=60`: o `=` é o sinal do
    rótulo no dicionário, e o `>=60` seria lido como o código `>`.
    """
    quadro = completo()
    quadro["faixa_etaria"] = _repetir(["<60", ">=60"])
    return quadro


def com_categoria_com_ponto_e_virgula() -> pd.DataFrame:
    """
    Uma variável de **uma categoria só**, contendo `;` no valor.

    Uma categoria só é o detalhe que importa: com duas ou mais, o `|` que junta
    a lista protege o campo na volta. Com uma, não há `|` no campo, e a leitura
    tolerante do `;` parte o valor em dois.
    """
    quadro = completo()
    quadro["desfecho"] = ["Alta; a pedido"] * N
    return quadro


def com_codigos_numericos() -> pd.DataFrame:
    """
    `sexo` como `1`/`2` e `fumante` como `0`/`1`.

    A heurística "inteiro pequeno com poucos valores distintos é código" precisa
    de trava dupla: os valores têm de **se repetir** e de ser **pequenos**.
    `idade` continua no banco justamente para não ser classificada como código.
    """
    quadro = completo()
    quadro["sexo_cod"] = _repetir([1, 2])
    quadro["fumante"] = _repetir([0, 1, 1, 0])
    return quadro


def para_cruzar() -> pd.DataFrame:
    """
    `sexo` em código e `escolaridade` em texto, com quatro linhas sem uma das duas
    respostas — o exemplo do `cruzamento-o-que-construir.md`, que o `cruz()` feito à
    mão imprimia com três defeitos.

    Sessenta linhas: 56 com as duas respostas, em seis combinações de tamanhos
    diferentes, e quatro com uma só. As três esquisitices estão aqui de propósito:

    * a coluna de código tem célula vazia, então ela chega **decimal** — é o `1.0`
      que o `pd.crosstab` imprime no lugar de `1`;
    * `Masculino · Fundamental` é a menor combinação, com 3 casos — a que o `cruz()`
      apagava com o `drop` da última linha;
    * as quatro linhas incompletas são as que o `pd.crosstab` descarta em silêncio,
      e que fazem o total dele dar 56 num banco de 60.
    """
    combinacoes = [
        (1, "Superior", 15),
        (1, "Médio", 12),
        (2, "Médio", 11),
        (2, "Superior", 9),
        (1, "Fundamental", 6),
        (2, "Fundamental", 3),
    ]
    linhas: list[tuple] = [
        (sexo, escolaridade)
        for sexo, escolaridade, quantos in combinacoes
        for _ in range(quantos)
    ]
    linhas += [(None, "Médio"), (None, "Superior"), (1, None), (2, None)]
    return pd.DataFrame(linhas, columns=["sexo", "escolaridade"])


def para_associar() -> pd.DataFrame:
    """
    Dois grupos de 40 e uma variável para cada caminho da regra de Cochran.

    Cruzada com `grupo`, cada coluna cai num teste diferente — é o banco da forma
    "uma contra várias", `grupo: [desfecho, complicacao, escolaridade,
    faixa_etaria]`:

    * `desfecho` — código `0`/`1` com **uma célula vazia**, que chega decimal da
      leitura; 2×2 com todas as esperadas acima de 5: **qui-quadrado com Yates**,
      sobre 79 casos e não 80;
    * `complicacao` — evento raro, 1 e 5 casos: esperada 3 em duas das quatro
      caselas, **exato de Fisher 2×2**;
    * `escolaridade` — `Pós-graduação` com 1 e 2 casos: 2×4 com duas caselas de
      oito (25%) abaixo de 5, **exato de Fisher maior que 2×2**;
    * `faixa_etaria` — três faixas equilibradas: 2×3 com tudo acima de 5,
      **qui-quadrado sem Yates**;
    * `servico` — uma categoria só: **não há teste**.

    As contagens de cada grupo estão escritas por extenso, em blocos, e não
    sorteadas: o teste confere o p contra uma conta independente feita sobre estes
    mesmos números.
    """
    controle = {
        "desfecho": [1] * 12 + [0] * 27 + [None],
        "complicacao": ["Sim"] * 1 + ["Não"] * 39,
        "escolaridade": ["Fundamental"] * 10 + ["Médio"] * 20 + ["Superior"] * 9
        + ["Pós-graduação"] * 1,
        "faixa_etaria": ["18 a 39"] * 15 + ["40 a 59"] * 15 + ["60 ou mais"] * 10,
    }
    intervencao = {
        "desfecho": [1] * 24 + [0] * 16,
        "complicacao": ["Sim"] * 5 + ["Não"] * 35,
        "escolaridade": ["Fundamental"] * 8 + ["Médio"] * 15 + ["Superior"] * 15
        + ["Pós-graduação"] * 2,
        "faixa_etaria": ["18 a 39"] * 12 + ["40 a 59"] * 14 + ["60 ou mais"] * 14,
    }
    quadro = pd.DataFrame(
        {
            "grupo": ["Controle"] * 40 + ["Intervenção"] * 40,
            **{
                coluna: controle[coluna] + intervencao[coluna]
                for coluna in ("desfecho", "complicacao", "escolaridade", "faixa_etaria")
            },
            "servico": ["Ambulatório"] * 80,
        }
    )
    return quadro


def para_correlacionar() -> pd.DataFrame:
    """
    Sessenta casos e uma variável para cada caminho da regra dos pressupostos.

    Correlacionada com `idade`, cada coluna cai num método diferente:

    * `imc` — soma de duas colunas de escores normais, com **três células vazias**:
      as duas contínuas e nenhuma com a normal rejeitada, **Pearson**, sobre 57
      casos e não 60;
    * `renda` — a exponencial de escores normais, assimétrica à direita: o
      Shapiro-Wilk rejeita, **Spearman**;
    * `dor` — escala de 0 a 5, **categórica com código numérico**: seis valores
      distintos, com repetição, **Kendall**;
    * `escolaridade` — categórica **em texto**: não tem ordem que se possa ler, e o
      par é recusado;
    * `servico` — código `1` em todas as linhas, um valor só: **não há
      correlação**.

    Nada é sorteado. Os escores normais são os quantis da normal em posições
    igualmente espaçadas, e o "ruído" é a mesma lista embaralhada por uma
    permutação fixa — `(7 i) mod 60`. Os p do teste são conferidos contra o R sobre
    estes mesmos números.
    """
    from statistics import NormalDist

    n = 60
    normal = NormalDist()
    escores = [normal.inv_cdf((i + 0.5) / n) for i in range(n)]
    ruido = [escores[(7 * i) % n] for i in range(n)]
    outro = [escores[(13 * i + 5) % n] for i in range(n)]

    idade = [round(45 + 12 * z, 1) for z in escores]
    imc: list[float | None] = [
        round(26 + 2.4 * (0.6 * z + 0.8 * r), 2) for z, r in zip(escores, ruido, strict=True)
    ]
    for posicao in (4, 31, 50):
        imc[posicao] = None
    renda = [round(2500 * 2.718281828459045 ** (0.9 * (0.5 * z + 0.87 * o)), 2)
             for z, o in zip(escores, outro, strict=True)]
    dor = [
        min(5, max(0, round(2.5 + 1.1 * z + 0.9 * r)))
        for z, r in zip(escores, ruido, strict=True)
    ]
    return pd.DataFrame(
        {
            "idade": idade,
            "imc": imc,
            "renda": renda,
            "dor": dor,
            "escolaridade": _repetir(["Fundamental", "Médio", "Superior"], n),
            "servico": [1] * n,
        }
    )


def para_comparar() -> pd.DataFrame:
    """
    Sessenta casos e uma variável para cada caminho da regra da comparação com um
    valor de referência.

    Comparada com a referência da ficha, cada coluna cai num caminho diferente:

    * `imc` — escores normais, com **três células vazias**: o Shapiro-Wilk não
      rejeita, **t de Student**, sobre 57 valores e não 60;
    * `renda` — a exponencial de escores normais, assimétrica à direita: o
      Shapiro-Wilk rejeita, a regra escolhe o **Wilcoxon**, que ainda não existe, e a
      linha sai **sem teste**;
    * `pas` — medida em doze casos só: **t com menos de 20 valores**, e o aviso;
    * `dor` — escala de 0 a 5 marcada `numerica`: seis valores distintos, o
      Shapiro-Wilk rejeita, e o **aviso de variável discreta**;
    * `servico` — `1` em todas as linhas: **um valor só**, sem teste;
    * `sexo` — código `1`/`2`, marcada `categorica`: **recusada** — a média de um
      código não é uma média.

    Nada é sorteado: os escores normais são os quantis da normal em posições
    igualmente espaçadas, e a ordem é embaralhada por uma permutação fixa — `(7 i)
    mod 60` —, como no `para_correlacionar`. Os p do teste são conferidos contra o R
    sobre estes mesmos números.
    """
    from statistics import NormalDist

    n = 60
    normal = NormalDist()
    escores = [normal.inv_cdf((i + 0.5) / n) for i in range(n)]
    embaralhados = [escores[(7 * i) % n] for i in range(n)]

    imc: list[float | None] = [round(26 + 3.2 * z, 1) for z in embaralhados]
    for posicao in (4, 31, 50):
        imc[posicao] = None
    renda = [round(2500 * 2.718281828459045 ** (0.8 * z), 2) for z in embaralhados]
    pas: list[float | None] = [None] * n
    for ordem, posicao in enumerate(range(0, n, 5)):
        pas[posicao] = float(round(128 + 14 * normal.inv_cdf((ordem + 0.5) / 12)))
    dor = [min(5, max(0, round(2.5 + 1.2 * z))) for z in embaralhados]
    return pd.DataFrame(
        {
            "imc": imc,
            "renda": renda,
            "pas": pas,
            "dor": dor,
            "servico": [1] * n,
            "sexo": _repetir([1, 2], n),
        }
    )


def para_comparar_grupos() -> pd.DataFrame:
    """
    Sessenta casos para a comparação entre grupos, com cada coluna num caminho da regra.

    `sexo` é o código `1`/`2`, alternando linha a linha, com **duas células vazias** no
    segundo grupo: 30 casos no primeiro e 28 no segundo. Entre os grupos de `sexo`:

    * `imc` — normal nos dois grupos, com a média do segundo 2,4 acima e o desvio 4
      contra 3, e **uma célula vazia** no primeiro: o Shapiro-Wilk não rejeita em
      nenhum, e a regra escolhe o **t de Welch**; com n de 29 e 28 e desvios
      diferentes, o de Student e o de Welch dão números diferentes;
    * `renda` — a exponencial de escores normais, assimétrica nos dois: o Shapiro-Wilk
      rejeita, e a regra escolhe o **Mann-Whitney**;
    * `pas` — normal nos dois, com o desvio do segundo **três vezes** o do primeiro: o
      aviso das variâncias quando o t de Student é escrito no item;

    e mais duas categóricas para os caminhos que não comparam dois grupos:
    `escolaridade`, com **três** categorias, e `unico`, com `Sim` em todas as linhas —
    **um grupo só**. Entre os grupos de `escolaridade`, `nota` é normal em cada um, com
    as médias 6, 7 e 8 e os desvios 1, 1,5 e 2,5: a ANOVA rejeita a igualdade das
    médias, e a de Welch dá outros graus de liberdade que a clássica.

    Nada é sorteado: dentro de cada grupo, os escores são os quantis da normal em
    posições igualmente espaçadas, na ordem da permutação fixa `(7 j) mod 30`, como no
    `para_comparar`. Os números são conferidos contra o R sobre estes mesmos valores.
    """
    from statistics import NormalDist

    n = 60
    metade = n // 2
    normal = NormalDist()
    escores = [normal.inv_cdf((j + 0.5) / metade) for j in range(metade)]

    def z(i: int) -> float:
        return escores[(7 * (i // 2)) % metade]

    def segundo(i: int) -> bool:
        return i % 2 == 1

    sexo: list[float | None] = [2 if segundo(i) else 1 for i in range(n)]
    for posicao in (3, 7):
        sexo[posicao] = None
    imc: list[float | None] = [
        round((27.4 + 4.0 * z(i)) if segundo(i) else (25.0 + 3.0 * z(i)), 1) for i in range(n)
    ]
    imc[10] = None
    renda = [
        round(2.718281828459045 ** ((8.3 if segundo(i) else 8.0) + 0.8 * z(i)), 2)
        for i in range(n)
    ]
    pas = [
        float(round((125 + 15 * z(i)) if segundo(i) else (120 + 5 * z(i)))) for i in range(n)
    ]

    # Dentro de cada escolaridade — a linha `i` é da categoria `i mod 3` —, os escores
    # de vinte posições na ordem `(7 j) mod 20`.
    terco = n // 3
    escores_20 = [normal.inv_cdf((j + 0.5) / terco) for j in range(terco)]
    media_e_desvio = ((6.0, 1.0), (7.0, 1.5), (8.0, 2.5))
    nota = [
        round(
            media_e_desvio[i % 3][0]
            + media_e_desvio[i % 3][1] * escores_20[(7 * (i // 3)) % terco],
            1,
        )
        for i in range(n)
    ]
    return pd.DataFrame(
        {
            "imc": imc,
            "renda": renda,
            "pas": pas,
            "nota": nota,
            "sexo": sexo,
            "escolaridade": _repetir(["Fundamental", "Médio", "Superior"], n),
            "unico": ["Sim"] * n,
        }
    )


def para_comparar_repetidas() -> pd.DataFrame:
    """
    Quarenta casos medidos três vezes, para a comparação entre medidas repetidas.

    * `pas_0`, `pas_1`, `pas_2` — a PAS de cada caso em torno de um nível próprio, que
      cai três e seis pontos nas medidas seguintes, com um ruído de cada medida: normal
      nas três, e a regra escolhe a **ANOVA de medidas repetidas**. `pas_1` tem uma
      célula vazia, e `pas_2` outra, em casos diferentes: **38 casos completos**;
    * `dor_0`, `dor_1`, `dor_2` — uma escala de 0 a 4 com muitos zeros: o Shapiro-Wilk
      rejeita, a regra escolhe o **Friedman**, que ainda não existe, e o aviso de
      variável discreta;
    * `peso_0`, `peso_1`, `peso_2` — cada caso ganha exatamente um quilo por medida:
      **as medidas não variam dentro dos casos**, e o F seria uma divisão por zero;
    * `sexo` — código `1`/`2`, para as recusas de tipo.

    Nada é sorteado: os escores são os quantis da normal em quarenta posições, em
    permutações fixas — `(7 i)`, `(11 i)`, `(13 i)` e `(17 i) mod 40`.
    """
    from statistics import NormalDist

    n = 40
    normal = NormalDist()
    escores = [normal.inv_cdf((j + 0.5) / n) for j in range(n)]

    def z(passo: int, i: int) -> float:
        return escores[(passo * i) % n]

    nivel = [130 + 12 * z(7, i) for i in range(n)]
    pas_0: list[float | None] = [float(round(nivel[i] + 3 * z(11, i))) for i in range(n)]
    pas_1: list[float | None] = [float(round(nivel[i] - 3 + 3 * z(13, i))) for i in range(n)]
    pas_2: list[float | None] = [float(round(nivel[i] - 6 + 4 * z(17, i))) for i in range(n)]
    pas_1[5] = None
    pas_2[12] = None

    def escala(deslocamento: float, passo: int) -> list[int]:
        return [min(4, max(0, round(deslocamento + 1.3 * z(passo, i)))) for i in range(n)]

    peso_0 = [round(70 + 9 * z(7, i), 1) for i in range(n)]
    return pd.DataFrame(
        {
            "pas_0": pas_0,
            "pas_1": pas_1,
            "pas_2": pas_2,
            "dor_0": escala(0.6, 11),
            "dor_1": escala(0.3, 13),
            "dor_2": escala(0.0, 17),
            "peso_0": peso_0,
            "peso_1": [round(valor + 1, 1) for valor in peso_0],
            "peso_2": [round(valor + 2, 1) for valor in peso_0],
            "sexo": _repetir([1, 2], n),
        }
    )


def para_regredir() -> pd.DataFrame:
    """
    Sessenta casos para os três modelos da regressão, cada coluna com um papel.

    * `pas` — o desfecho numérico: uma soma da idade, do IMC, do sexo e da
      escolaridade, mais um ruído, com **uma célula vazia** — a linear simples pela
      idade roda sobre 59 casos;
    * `idade` — escores normais, sem faltante: o preditor de todo modelo;
    * `imc` — com **três células vazias**, em outras linhas que a da `pas`: a múltipla
      com o IMC roda sobre 56 casos, os que responderam tudo;
    * `sexo` — código `1`/`2`, categórica com rótulo: entra como **uma indicadora**,
      com o `Feminino` de referência;
    * `escolaridade` — categórica **em texto**, de três categorias: **duas
      indicadoras**, com o `Fundamental` de referência — texto não precisa de ordem
      para virar indicadora;
    * `obito` — código `0`/`1`, categórica de duas categorias: o desfecho da
      **logística**, com o `Sim` de evento — a segunda categoria do dicionário;
    * `servico` — `1` em todas as linhas: **um valor só**, e o modelo não sai.

    Nada é sorteado: os escores normais são os quantis da normal em posições
    igualmente espaçadas, embaralhados por permutações fixas, como no
    `para_correlacionar`. O óbito sai de uma probabilidade logística comparada a uma
    "uniforme" que também é uma permutação fixa — e por isso há óbito nos dois sexos
    e em toda faixa de idade, sem a separação que tornaria o OR infinito. Os números
    dos testes são conferidos contra o `lm` e o `glm` do R sobre estes mesmos casos.
    """
    import math
    from statistics import NormalDist

    n = 60
    normal = NormalDist()
    escores = [normal.inv_cdf((i + 0.5) / n) for i in range(n)]

    def z(passo: int, i: int) -> float:
        return escores[(passo * i + 3) % n]

    idade = [round(50 + 12 * z(7, i), 1) for i in range(n)]
    imc: list[float | None] = [
        round(26 + 2.4 * (0.5 * z(7, i) + 0.85 * z(11, i)), 2) for i in range(n)
    ]
    for posicao in (4, 31, 50):
        imc[posicao] = None
    sexo = [1 if (i * 17) % n < 31 else 2 for i in range(n)]
    niveis = ["Fundamental", "Médio", "Superior"]
    escolaridade = [niveis[((i * 13) % n) % 3] for i in range(n)]

    pas: list[float | None] = [
        round(
            70
            + 0.6 * idade[i]
            + 1.1 * (imc[i] if imc[i] is not None else 26)
            + 5 * (sexo[i] == 2)
            - 3 * niveis.index(escolaridade[i])
            + 7 * z(19, i),
            1,
        )
        for i in range(n)
    ]
    pas[10] = None

    obito = []
    for i in range(n):
        linear = -5.5 + 0.09 * idade[i] + 0.9 * (sexo[i] == 2) + 0.6 * z(23, i)
        probabilidade = 1 / (1 + math.exp(-linear))
        uniforme = ((i * 49) % n + 0.5) / n
        obito.append(1 if uniforme < probabilidade else 0)

    return pd.DataFrame(
        {
            "pas": pas,
            "idade": idade,
            "imc": imc,
            "sexo": sexo,
            "escolaridade": escolaridade,
            "obito": obito,
            "servico": [1] * n,
        }
    )


def para_caracterizar() -> pd.DataFrame:
    """
    Cento e vinte casos para a Tabela 1, com uma variável para cada caminho dela.

    `sexo` é o código `1`/`2`, alternando linha a linha, com **três células vazias** — os
    casos que ficam fora da tabela inteira: 59 no primeiro grupo e 58 no segundo. Entre os
    grupos de `sexo`:

    * `idade` — normal nos dois grupos, com a média do segundo quatro anos acima: **t de
      Welch**;
    * `pas` — normal nos dois, com o segundo onze pontos acima: o t de Welch com p abaixo
      de 0,001, e a **mesma letra** da idade;
    * `imc` — dezoito mais a exponencial de escores normais, assimétrica nos dois, com
      **três células vazias**: **Mann-Whitney**, e a linha `(sem informação)`;
    * `escolaridade` — texto, três categorias com casos e uma declarada sem nenhum
      (`Pós-graduação`), com **três células vazias**: **qui-quadrado** 2×3;
    * `tabagismo` — `Sim` e `Não`, com as esperadas acima de 5: **qui-quadrado com
      Yates**;
    * `avc` — código `0`/`1`, evento raro: esperada abaixo de 5, **exato de Fisher**;

    e mais três: `grupo`, com **três** categorias e nenhuma vazia — a tabela de página em
    paisagem —, `data_inclusao`, uma data, que fica fora da tabela, e `obs`, texto livre,
    que o dicionário marca `ignorar`.

    Nada é sorteado: dentro de cada sexo, os escores são os quantis da normal em sessenta
    posições, em permutações fixas — `(7 k)`, `(11 k)` e `(13 k) mod 60` —, e as
    categóricas são listas com as contagens escritas por extenso, embaralhadas do mesmo
    jeito. Os p são conferidos contra o R sobre estes mesmos números.
    """
    import math
    from statistics import NormalDist

    n = 120
    metade = n // 2
    normal = NormalDist()
    escores = [normal.inv_cdf((j + 0.5) / metade) for j in range(metade)]

    def z(passo: int, i: int) -> float:
        return escores[(passo * (i // 2)) % metade]

    def por_sexo(primeiro: list, segundo: list, passo: int) -> list:
        """O k-ésimo caso de cada sexo recebe o elemento `(passo k) mod 60` da lista dele."""
        return [(segundo if i % 2 else primeiro)[(passo * (i // 2)) % metade] for i in range(n)]

    sexo: list[int | None] = [2 if i % 2 else 1 for i in range(n)]
    for posicao in (7, 40, 93):
        sexo[posicao] = None
    imc: list[float | None] = [
        round(18 + math.exp(2.0 + 0.6 * z(13, i) - (0.15 if i % 2 else 0.0)), 1)
        for i in range(n)
    ]
    for posicao in (10, 22, 51):
        imc[posicao] = None
    escolaridade: list[str | None] = por_sexo(
        ["Fundamental"] * 25 + ["Médio"] * 21 + ["Superior"] * 14,
        ["Fundamental"] * 16 + ["Médio"] * 22 + ["Superior"] * 22,
        17,
    )
    for posicao in (4, 33, 70):
        escolaridade[posicao] = None
    return pd.DataFrame(
        {
            "sexo": sexo,
            "grupo": _repetir(["Controle", "Dose baixa", "Dose alta"], n),
            "idade": [round(52 + 9 * z(7, i) + (4 if i % 2 else 0), 1) for i in range(n)],
            "pas": [float(round(122 + 9 * z(11, i) + (11 if i % 2 else 0))) for i in range(n)],
            "imc": imc,
            "escolaridade": escolaridade,
            "tabagismo": por_sexo(["Sim"] * 7 + ["Não"] * 53, ["Sim"] * 15 + ["Não"] * 45, 19),
            "avc": por_sexo([1] * 2 + [0] * 58, [1] * 7 + [0] * 53, 23),
            "data_inclusao": [f"{(i % 28) + 1:02d}/{(i % 6) + 1:02d}/2026" for i in range(n)],
            "obs": [f"anotação {i}" for i in range(n)],
        }
    )


# O ano de dois dígitos: três dos cinco anos depois de 03/12/2026, e lidos como 2045,
# 2052 e 2060. Os outros dois, `71` e `88`, caem no século certo por sorte.
NASCIMENTOS_EM_DOIS_DIGITOS = ["21/01/45", "03/07/52", "11/09/60", "15/02/71", "08/12/88"]
COLETAS_EM_DOIS_DIGITOS = ["21/01/25", "15/03/25", "02/10/26"]


def com_ano_de_dois_digitos(linhas: int = 60) -> pd.DataFrame:
    """
    `nascimento` com o ano em dois dígitos e parte dele no futuro; `data_coleta`
    também em dois dígitos, mas toda no passado.

    O banco do achado 2 da auditoria de 02/12, com as 60 linhas do defeito
    reproduzido: o `strptime` lê `00` a `68` como 2000 a 2068, e o relatório saía
    com nascimentos em 2045. A `data_coleta` é o outro lado da regra: nenhuma data
    no futuro, e o século continua sendo um palpite.
    """
    return pd.DataFrame(
        {
            "id_paciente": list(range(1, linhas + 1)),
            "sexo": _repetir(["Feminino", "Masculino"], linhas),
            "nascimento": _repetir(NASCIMENTOS_EM_DOIS_DIGITOS, linhas),
            "data_coleta": _repetir(COLETAS_EM_DOIS_DIGITOS, linhas),
        }
    )


def minusculo(linhas: int = 3) -> pd.DataFrame:
    """
    Um banco de três linhas: abaixo do mínimo em que proporção quer dizer algo.
    """
    return completo().head(linhas).reset_index(drop=True)


# ── Arquivos no disco, com as esquisitices que só existem em bytes ──────────


def csv_do_excel_ptbr(caminho, quadro: pd.DataFrame | None = None):
    """
    `;` entre campos, vírgula decimal e cp1252 — o que sai do Excel em português.
    """
    quadro = completo() if quadro is None else quadro
    caminho.write_bytes(
        quadro.to_csv(sep=";", decimal=",", index=False, lineterminator="\r\n").encode(
            "cp1252"
        )
    )
    return caminho


def csv_do_r(caminho, quadro: pd.DataFrame | None = None):
    """
    `,` entre campos e UTF-8 — o que sai do R ou do Python.

    Chega com a mesma extensão do de cima e sem marca nenhuma que os distinga:
    ou o leitor descobre, ou metade dos arquivos abre como uma coluna só.
    """
    quadro = completo() if quadro is None else quadro
    caminho.write_bytes(quadro.to_csv(sep=",", index=False).encode("utf-8"))
    return caminho


def csv_de_uma_coluna(caminho):
    """
    Uma coluna só, com vírgula decimal nos valores.

    O defeito que a Fase 5 consertou: o cabeçalho `peso` não tem separador,
    `70,5` virava dois campos, e o `pandas` promovia a primeira metade a índice.
    O que chegava à análise era `peso` valendo 5, 2, 0 — e nada denunciava.
    """
    caminho.write_text("peso\n70,5\n82,3\n61,0\n", encoding="utf-8", newline="\n")
    return caminho


def csv_utf8_com_acento_no_corte(caminho, tamanho_amostra: int = 64 * 1024):
    """
    Um `.csv` UTF-8 grande, com um caractere de dois bytes **partido** no byte
    em que a amostra do detector de codificação termina.

    Não é uma curiosidade: é a forma de um arquivo de cliente em português,
    maior que a amostra, ser lido inteiro em cp1252 — e `São Paulo` chegar à
    tabela, ao dicionário e ao documento como `SÃ£o Paulo`.
    """
    cabecalho = b"nome;cidade\n"
    enchimento = b"A" * (tamanho_amostra - len(cabecalho) - 1)
    caminho.write_bytes(
        cabecalho
        + enchimento
        + "ção;Belo Horizonte\n".encode()
        + ("Ana;São Paulo\n" * 40).encode()
    )
    return caminho


def xlsx_com_duas_abas(caminho, quadro: pd.DataFrame | None = None):
    """
    `Dados` primeiro e `Dicionário` depois.

    A escolha da primeira aba é determinística e explicável, e o aviso sobre as
    outras é o que impede que ela passe despercebida — um `perfil.md` de 800
    linhas gerado a partir da aba errada parece normal até alguém ler o
    cabeçalho.
    """
    quadro = completo() if quadro is None else quadro
    with pd.ExcelWriter(caminho) as escritor:
        quadro.to_excel(escritor, sheet_name="Dados", index=False)
        pd.DataFrame({"campo": ["sexo"], "descrição": ["Sexo"]}).to_excel(
            escritor, sheet_name="Dicionário", index=False
        )
    return caminho


def arquivo_corrompido(caminho):
    """
    Um `.xlsx` que não é um `.xlsx` — o `.csv` renomeado do dia a dia.
    """
    caminho.write_bytes(b"nome;idade\nAna;30\n")
    return caminho
