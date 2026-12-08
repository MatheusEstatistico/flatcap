# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Os testes do `hipoteses.py` — a aritmética, sem projeto, banco nem ficha.

**Nenhum número daqui é conferido contra o próprio módulo.** As referências são três,
e independentes dele:

* o **R 4.3.3**: `t.test(x, mu = mu)`, `t.test(x, y, var.equal = TRUE)`,
  `t.test(x, y)`, `oneway.test(y ~ g, var.equal = TRUE)` e `oneway.test(y ~ g)` rodados
  sobre os mesmos números, com o resultado copiado para `REFERENCIAS_DO_R`,
  `REFERENCIAS_DO_R_STUDENT`, `REFERENCIAS_DO_R_WELCH`, `REFERENCIAS_DO_R_ANOVA` e
  `REFERENCIAS_DO_R_ANOVA_DE_WELCH` — e as medidas repetidas, com o F do
  `aov(y ~ t + Error(id / t))` e o ε de Greenhouse-Geisser do `anova.mlm`, em
  `REFERENCIAS_DO_R_REPETIDAS` — a estatística, os graus de
  liberdade, o p, os dois limites do intervalo e a estimativa, quando há. O
  `PlantGrowth` e o `InsectSprays` são os bancos dos exemplos da documentação do R.
  Os testes de postos, com `wilcox.test(x, mu = mu, conf.int = TRUE)`,
  `wilcox.test(x, y, conf.int = TRUE)`, `kruskal.test` e `friedman.test`, em
  `REFERENCIAS_DO_R_WILCOXON`, `REFERENCIAS_DO_R_MANN_WHITNEY`,
  `REFERENCIAS_DO_R_KRUSKAL` e `REFERENCIAS_DO_R_FRIEDMAN`, com dezessete algarismos —
  o intervalo e a estimativa inclusive, e o nível do intervalo quando o R o baixa. E o
  pareado, com `t.test(x, y, paired = TRUE)` e `wilcox.test(x, y, paired = TRUE,
  conf.int = TRUE)`, em `REFERENCIAS_DO_R_T_PAREADO` e
  `REFERENCIAS_DO_R_WILCOXON_PAREADO`. E o **R 4.5.0** no `p.adjust`, com `holm` e
  `BH`, em `REFERENCIAS_DO_R_P_ADJUST` e no exemplo da documentação dele — conferidos
  com `==`, até o último bit;
* o **exemplo da documentação do `t.test`**: os dados do sono de Student (1908), o
  `sleep` do R. O t pareado que a documentação imprime — t = 4,0621, 9 gl,
  p = 0,002833 — é o t de uma amostra sobre as diferenças, que é a razão de o motor
  morar fora da análise. E os exemplos das documentações do `wilcox.test`, do
  `kruskal.test` e do `friedman.test`, de Hollander e Wolfe (1973);
* as **fórmulas**, escritas aqui de novo com a biblioteca padrão: a média, o desvio e
  o erro-padrão pelo `statistics`, e só o quantil e a cauda da t pelo `scipy`. E a
  **força bruta**: as distribuições exatas dos postos contadas permutação por
  permutação, e a estimativa de Hodges-Lehmann pela definição;
* o **`scipy`**, como conferência: o `wilcoxon` e o `mannwhitneyu` dão o p do R quando
  recebem a escolha do R, e o `friedmanchisquare` dá o mesmo qui-quadrado.
"""

from __future__ import annotations

import itertools
import math
import statistics
import sys
from dataclasses import FrozenInstanceError

import pytest
from scipy import stats

import flatcap.hipoteses as hipoteses
from flatcap.hipoteses import (
    ANOVA,
    ANOVA_DE_MEDIDAS_REPETIDAS,
    ANOVA_DE_WELCH,
    BH,
    CONFIANCA,
    FRIEDMAN,
    HOLM,
    KRUSKAL_WALLIS,
    LIMITE_DO_EXATO,
    MANN_WHITNEY,
    MINIMO_STUDENT,
    MINIMO_T,
    T_DE_STUDENT,
    T_DE_WELCH,
    T_PAREADO,
    WILCOXON,
    WILCOXON_PAREADO,
    Resultado,
    ajustar_p,
    anova_de_medidas_repetidas,
    anova_de_um_fator,
    anova_de_welch,
    dois_a_dois,
    friedman,
    kruskal_wallis,
    mann_whitney,
    medidas_iguais_em_cada_caso,
    sem_variacao,
    sem_variacao_em_duas,
    sem_variacao_entre_medidas,
    sem_variacao_nas_diferencas,
    sem_variacao_nos_grupos,
    t_combinado_dois_a_dois,
    t_de_student,
    t_de_welch,
    t_pareado,
    t_uma_amostra,
    wilcoxon_pareado,
    wilcoxon_uma_amostra,
)

# O `sleep` do R: o sono a mais, em horas, de dez pacientes com dois soníferos.
SONO_1 = [0.7, -1.6, -0.2, -1.2, -0.1, 3.4, 3.7, 0.8, 0.0, 2.0]
SONO_2 = [1.9, 0.8, 1.1, 0.1, -0.1, 4.4, 5.5, 1.6, 4.6, 3.4]


def _dados(caso: str) -> list[float]:
    """
    Os vetores de `REFERENCIAS_DO_R`, gerados aqui como foram gerados no R.

    Nada sorteado: o `grande` e o `quarenta` são permutações de uma grade fixa —
    `(7919 i) mod 1000` e `(37 i) mod 41` —, que o R e o Python calculam em inteiros e
    produzem idênticas, casa por casa.
    """
    if caso == "sleep_dif":
        return [b - a for a, b in zip(SONO_1, SONO_2, strict=True)]
    if caso == "sleep_extra":
        return SONO_1 + SONO_2
    if caso == "grande":
        return [100 + ((i * 7919) % 1000) / 10 for i in range(1000)]
    if caso == "quarenta":
        return [50 + ((i * 37) % 41) / 4 for i in range(40)]
    fixos = {
        "dois": [24.0, 27.0],
        "abaixo": [-3.1, -2.2, -4.0, -1.5, -2.8, -3.3],
        "no_centro": [1.0, 2.0, 3.0, 4.0, 5.0],
        "imc15": [
            22.5, 27.1, 24.3, 31.2, 19.8, 28.4, 26.0, 23.7,
            30.1, 21.9, 25.5, 29.3, 22.1, 26.8, 24.9,
        ],
    }
    return fixos[caso]


# `t.test(x, mu = mu)` no R 4.3.3, sobre os números de `_dados(caso)`:
#
#     (caso, mu, t, gl, p, limite inferior, limite superior, média)
#
# Os casos cobrem n = 2 (o menor que o R aceita), a média abaixo da referência, a
# média exatamente na referência (t = 0, p = 1), n = 1000, e o mesmo vetor contra
# duas referências — o intervalo, que é da média, não muda.
REFERENCIAS_DO_R = [
    ("sleep_dif", 0, 4.0621276833820366, 9, 0.0028328901973842702,
     0.70011423672301754, 2.4598857632769824, 1.5800000000000001),
    ("sleep_extra", 0, 3.4129649952701091, 19, 0.0029176204041541161,
     0.59558449961960391, 2.484415500380396, 1.54),
    ("sleep_extra", 1, 1.1967539593804279, 19, 0.2461224180402265,
     0.59558449961960402, 2.484415500380396, 1.54),
    ("dois", 25, 0.33333333333333331, 1, 0.79516723530086653,
     6.4406928957379606, 44.559307104262047, 25.5),
    ("abaixo", 0, -7.8848095746652707, 5, 0.00052755903264713763,
     -3.7349478377985625, -1.8983854955347697, -2.8166666666666664),
    ("no_centro", 3, 0, 4, 1, 1.0367568385224428, 4.963243161477557, 3),
    ("imc15", 25, 0.67396735393805574, 14, 0.51130721720700434,
     23.748797331867163, 27.397869334799505, 25.573333333333334),
    ("grande", 148, 2.1350507156602876, 999, 0.032999634644297116,
     148.15774006858811, 151.74225993141187, 149.94999999999999),
    ("quarenta", 55, 0.21346522382300015, 39, 0.83207613965549476,
     54.152449441734852, 56.047550558265151, 55.100000000000001),
]


# Os pares de `REFERENCIAS_DO_R_STUDENT`. O `sleep` é o exemplo da documentação do
# `t.test` como dois grupos, e o `um_so` é o caso de canto que o R aceita no de
# Student: um grupo de um valor, com a variância combinada toda do outro.
DUAS_AMOSTRAS: dict[str, tuple[list[float], list[float]]] = {
    "grupos": (
        [24.1, 27.3, 22.8, 30.2, 25.5, 26.9, 23.4, 28.8, 25.0, 27.7],
        [26.5, 29.9, 31.2, 24.8, 33.0, 28.1, 30.4, 27.6, 35.2, 26.3, 29.8, 32.7],
    ),
    "sleep": (SONO_1, SONO_2),
    "um_so": (
        [30.0],
        [26.5, 29.9, 31.2, 24.8, 33.0, 28.1, 30.4, 27.6, 35.2, 26.3, 29.8, 32.7],
    ),
    "mesma_media": ([1.0, 2.0, 3.0], [1.5, 2.5]),
    "um_constante": ([5.0, 5.0, 5.0], [4.0, 6.0, 7.0]),
    "desiguais": (
        [10.2, 11.5, 9.8, 12.1],
        [20.5, 35.2, 18.9, 42.3, 25.6, 30.1, 22.2, 38.8],
    ),
}

# `t.test(x, y, var.equal = TRUE)` no R 4.3.3:
#
#     (caso, t, gl, p, limite inferior, limite superior, diferença das médias)
REFERENCIAS_DO_R_STUDENT = [
    ("grupos", -2.8701134295652397, 20, 0.0094640119779283785,
     -5.9660518755334566, -0.94394812446654075, -3.4549999999999983),
    ("sleep", -1.8608134674868528, 18, 0.079186714215938175,
     -3.3638740322875984, 0.20387403228759859, -1.5800000000000001),
    ("um_so", 0.1162591710745048, 11, 0.90954249918663643,
     -6.7243920514487918, 7.4743920514487909, 0.375),
    ("mesma_media", 0, 3, 1, -2.6520385877364232, 2.6520385877364232, 0),
    ("um_constante", -0.75592894601845484, 4, 0.4917670010221688,
     -3.1152610923919757, 1.7819277590586422, -0.66666666666666696),
    ("desiguais", -4.0375369892520725, 10, 0.0023705935415861629,
     -28.398964071386029, -8.2010359286139671, -18.299999999999997),
]


# `t.test(x, y)` no R 4.3.3 — o de Welch, o padrão —, sobre os mesmos pares; o
# `um_so` fica de fora, porque o R recusa (`not enough 'x' observations`):
#
#     (caso, t, gl, p, limite inferior, limite superior, diferença das médias)
REFERENCIAS_DO_R_WELCH = [
    ("grupos", -2.9378999464179807, 19.933726537810411, 0.0081540304894174315,
     -5.908637029243204, -1.0013629707567926, -3.4549999999999983),
    ("sleep", -1.8608134674868531, 17.776473516178498, 0.079394140187358173,
     -3.3654832307117104, 0.20548323071171018, -1.5800000000000001),
    ("mesma_media", 0, 2.8823529411764697, 1, -2.4877337982053822, 2.4877337982053822, 0),
    ("um_constante", -0.75592894601845484, 2, 0.5285954792089681,
     -4.4612497002634264, 3.1279163669300925, -0.66666666666666696),
    ("desiguais", -5.7835953376020939, 7.4108290451050332, 0.00054793544032704473,
     -25.698692720456485, -10.901307279543509, -18.299999999999997),
]


# Os grupos de `REFERENCIAS_DO_R_ANOVA`: o `PlantGrowth` e o `InsectSprays` do R,
# copiados, e três casos à mão — um grupo que não varia, e médias iguais.
VARIOS_GRUPOS: dict[str, list[list[float]]] = {
    "plantas": [
        [4.17, 5.58, 5.18, 6.11, 4.5, 4.61, 5.17, 4.53, 5.33, 5.14],
        [4.81, 4.17, 4.41, 3.59, 5.87, 3.83, 6.03, 4.89, 4.32, 4.69],
        [6.31, 5.12, 5.54, 5.5, 5.37, 5.29, 4.92, 6.15, 5.8, 5.26],
    ],
    "insetos": [
        [10, 7, 20, 14, 14, 12, 10, 23, 17, 20, 14, 13],
        [11, 17, 21, 11, 16, 14, 17, 17, 19, 21, 7, 13],
        [0, 1, 7, 2, 3, 1, 2, 1, 3, 0, 1, 4],
        [3, 5, 12, 6, 4, 3, 5, 5, 5, 5, 2, 4],
        [3, 5, 3, 5, 3, 6, 1, 1, 3, 2, 6, 4],
        [11, 9, 15, 22, 15, 16, 13, 10, 26, 26, 24, 13],
    ],
    "tres": [
        DUAS_AMOSTRAS["grupos"][0],
        DUAS_AMOSTRAS["grupos"][1],
        [28.2, 31.5, 30.0, 33.3, 29.1, 34.6, 27.9, 32.2],
    ],
    "um_constante": [[5.0, 5.0, 5.0], [4.0, 6.0, 7.0], [8.0, 9.0, 11.0]],
    "medias_iguais": [[1.0, 2.0, 3.0], [0.0, 2.0, 4.0], [1.5, 2.0, 2.5]],
}

# `oneway.test(y ~ g, var.equal = TRUE)` no R 4.3.3:
#
#     (caso, F, gl do numerador, gl do denominador, p)
REFERENCIAS_DO_R_ANOVA = [
    ("plantas", 4.8460878623801369, 2, 27, 0.015909958325622912),
    ("insetos", 34.702282055491708, 5, 66, 3.1825837261451404e-17),
    ("tres", 7.493179208968324, 2, 27, 0.0025789920123191904),
    ("um_constante", 10.500000000000002, 2, 6, 0.010973936899862832),
    ("medias_iguais", 0, 2, 6, 1),
]

# `oneway.test(y ~ g)` no R 4.3.3 — a ANOVA de Welch, o padrão —, sobre os mesmos
# grupos; o `um_constante` fica de fora, porque o R devolve `NaN`:
#
#     (caso, F, gl do numerador, gl do denominador, p)
REFERENCIAS_DO_R_ANOVA_DE_WELCH = [
    ("plantas", 5.1809724081131892, 2, 17.128418616644129, 0.017392821490170001),
    ("insetos", 36.065443893577253, 5, 30.04256050876738, 7.9993794556733478e-12),
    ("tres", 8.7738753291135048, 2, 17.341354929364982, 0.002330898076787043),
    ("medias_iguais", 0, 2, 3.2941176470588234, 1),
]


# As medidas de `REFERENCIAS_DO_R_REPETIDAS`, uma lista por medida, os casos na mesma
# ordem. O `vinte` é gerado como no R: `base = 50 + (7 i mod 20)` e três medidas a mais,
# cada uma com o seu passo.
def _medidas(caso: str) -> list[list[float]]:
    pas = [
        [132, 140, 128, 150, 138, 126, 145, 133, 129, 141],
        [128, 135, 127, 142, 131, 124, 139, 130, 126, 133],
        [125, 136, 121, 139, 128, 125, 132, 124, 123, 130],
    ]
    quarta = [120, 131, 119, 137, 127, 120, 130, 120, 121, 126]
    if caso == "pas":
        return pas
    if caso == "quatro":
        return [*pas, quarta]
    if caso == "dois_casos":
        return [medida[:2] for medida in pas]
    if caso == "tres_casos_quatro_medidas":
        return [medida[:3] for medida in (*pas, quarta)]
    base = [50 + (i * 7) % 20 for i in range(20)]
    return [
        base,
        [b + 2 + ((i * 3) % 5) / 2 for i, b in enumerate(base)],
        [b + 3 + ((i * 11) % 7) / 2 for i, b in enumerate(base)],
        [b + 5 + (i * 13) % 9 for i, b in enumerate(base)],
    ]


# O F do `aov(y ~ t + Error(id / t))`, o ε de Greenhouse-Geisser do `anova.mlm`, e o p
# da F com os graus de liberdade multiplicados pelo ε — no R 4.3.3:
#
#     (caso, F, ε, gl do numerador corrigido, p)
#
# O F vem do `aov`, e não do `anova.mlm`: o `anova.mlm` chega a ele por outro caminho, e
# no `pas` erra na décima casa — o do `aov` e o daqui batem com a conta em frações.
REFERENCIAS_DO_R_REPETIDAS = [
    ("pas", 35.438902743142577, 0.8080641757064535, 1.616128351412907,
     5.4960377561965596e-06),
    ("quatro", 61.873563218390821, 0.62401792513726873, 1.8720537754118061,
     2.3709405744829341e-08),
    ("dois_casos", 7.9230769230769331, 0.5, 1.0, 0.21731524321988152),
    ("tres_casos_quatro_medidas", 20.774193548386979, 0.48461926374180081,
     1.4538577912254025, 0.019901211578070056),
    ("vinte", 130.61587708066605, 0.48050003558028331, 1.4415001067408499,
     2.0847458777942073e-13),
]


# ── Os testes de postos: os dados ────────────────────────────────────────────

# O exemplo da documentação do `wilcox.test`: a escala de depressão de Hamilton antes e
# depois de um tranquilizante, em nove pacientes (Hollander e Wolfe, 1973, p. 29).
DEPRESSAO_X = [1.83, 0.50, 1.62, 2.48, 1.68, 1.88, 1.55, 3.06, 1.30]
DEPRESSAO_Y = [0.878, 0.647, 0.598, 2.05, 1.06, 1.29, 1.06, 3.14, 1.29]


def _irracionais(n: int, inicio: int = 1) -> list[float]:
    """
    Valores sem empate, gerados como no R: a parte fracionária de i vezes a razão áurea,
    vezes dez, com seis casas. A rotação irracional não repete valor — é o que deixa o
    caminho exato aberto até n = 49 e o fecha em 50 só pelo tamanho.
    """
    return [round((i * 0.6180339887498949) % 1 * 10, 6) for i in range(inicio, inicio + n)]


# Os vetores de `REFERENCIAS_DO_R_WILCOXON`, com a referência de cada um. O `sono` tem um
# zero e um empate; o `quarenta`, empates e um valor igual à referência; o `grande`, mil
# valores; o `quarenta_e_nove` e o `cinquenta` são o limite do caminho exato; o `quatro`
# não alcança o intervalo de 95%; os três de empates fazem o R dobrar o α do intervalo
# aproximado até ele caber — uma vez no `trinca`, duas no `empates_poucos`, até passar de
# 1 nos outros dois; o `zero_sem_empate` vai para a aproximação só pelo valor igual à
# referência; e o `no_centro` tem o V no centro da distribuição, onde a cauda dobrada
# passa de 1 e o R corta.
UMA_AMOSTRA_DE_POSTOS: dict[str, tuple[list[float], float]] = {
    "depressao": ([a - b for a, b in zip(DEPRESSAO_X, DEPRESSAO_Y, strict=True)], 0),
    "imc15": (_dados("imc15"), 25),
    "sono": (_dados("sleep_dif"), 0),
    "quarenta": (_dados("quarenta"), 55),
    "grande": (_dados("grande"), 148),
    "quarenta_e_nove": (_irracionais(49), 5),
    "cinquenta": (_irracionais(50), 5),
    "quatro": ([1.2, 3.4, 2.2, 5.1], 0),
    "cinco": ([1.2, 3.4, 2.2, 5.1, -0.7], 0),
    "empates_poucos": ([1.0, 2.0, 2.0, 3.0], 0),
    "empates_tres": ([1.0, 2.0, 2.0], 0),
    "zero_e_empate": ([0.0, 1.0, 2.0, 2.0], 0),
    "trinca": ([3.0, 3.0, 3.0, 4.0, 1.0], 0),
    "zero_sem_empate": ([25.0, 26.1, 23.4, 27.9, 28.3, 22.6, 29.9, 24.2], 25),
    "no_centro": ([1.0, 2.0, 3.0, 4.0, -5.0, -6.0, -7.0, 8.0], 0),
}

# `wilcox.test(x, mu = mu, conf.int = TRUE)` no R 4.3.3:
#
#     (caso, V, p, intervalo, pseudomediana, nível do intervalo, p exato)
REFERENCIAS_DO_R_WILCOXON = [
    ("depressao", 40, 0.0390625, (0.010000000000000009, 0.78600000000000003),
     0.46000000000000008, 0.94999999999999996, True),
    ("imc15", 70, 0.59948730468750011, (23.699999999999999, 27.5), 25.524999999999999,
     0.94999999999999996, True),
    ("sono", 45, 0.0090906980159250559, (1.0500179906645428, 2.9499207995407808),
     1.4000208422698908, 0.94999999999999996, False),
    ("quarenta", 405.5, 0.83415676157638485, (54.124971776907202, 56.125073797247353),
     55.124964247527465, 0.94999999999999996, False),
    ("grande", 268860, 0.036178756251472863, (148.14996384845051, 151.79994860273732),
     149.95009987422648, 0.94999999999999996, False),
    ("quarenta_e_nove", 590, 0.82830691812031543, (4.0576474999999999, 5.7952684999999997),
     4.8935690000000003, 0.94999999999999996, True),
    ("cinquenta", 635, 0.98459655289653825, (4.1234499896960068, 5.861089624506068),
     4.9594214090413296, 0.94999999999999996, False),
    ("quatro", 10, 0.125, (1.2, 5.0999999999999996), 2.9749999999999996, 0.88, True),
    ("cinco", 14, 0.125, (-0.69999999999999996, 5.0999999999999996), 2.2000000000000002,
     0.94999999999999996, True),
    ("empates_poucos", 10, 0.097512538178109592, (1.4999754447981466, 2.5000245552018527),
     2, 0.79999999999999982, False),
    ("empates_tres", 6, 0.17356816655592155, (2, 2), 1.5857864376269051, 0, False),
    ("zero_e_empate", 6, 0.17356816655592155, (2, 2), 1.5857864376269051, 0, False),
    ("trinca", 15, 0.054474035106195577, (1.9999422942695482, 3.5000494567817499),
     2.9999467856054207, 0.89999999999999991, False),
    ("zero_sem_empate", 20, 0.35254213749971297, (23.000031910335082, 29.099999499036411),
     26.069609142576144, 0.94999999999999996, False),
    ("no_centro", 18, 1, (-6, 5), 0, 0.94999999999999996, True),
]


# Os pares de `REFERENCIAS_DO_R_MANN_WHITNEY`. O `documentacao` é o exemplo do
# `wilcox.test`; o `sono` tem empates; o `um_so` e o `dois_e_tres` não alcançam o
# intervalo de 95%; o `um_contra_59` é o caso extremo que o código do R cita, em que o
# limite é o próprio extremo; o `quarenta_e_nove` e o `cinquenta`, o limite do exato; e o
# `no_centro` tem o W no centro, onde a cauda dobrada passa de 1 e o R corta.
DUAS_DE_POSTOS: dict[str, tuple[list[float], list[float]]] = {
    "documentacao": (
        [0.80, 0.83, 1.89, 1.04, 1.45, 1.38, 1.91, 1.64, 0.73, 1.46],
        [1.15, 0.88, 0.90, 0.74, 1.21],
    ),
    "grupos": DUAS_AMOSTRAS["grupos"],
    "sono": DUAS_AMOSTRAS["sleep"],
    "desiguais": DUAS_AMOSTRAS["desiguais"],
    "um_so": DUAS_AMOSTRAS["um_so"],
    "dois_e_tres": ([1.5, 2.7], [3.1, 4.4, 2.0]),
    "um_contra_59": ([1.0], [float(v) for v in range(2, 61)]),
    "quarenta_e_nove": (_irracionais(49), [v + 0.7 for v in _irracionais(49, 200)]),
    "cinquenta": (_irracionais(50), [v + 0.7 for v in _irracionais(49, 200)]),
    "no_centro": ([1.0, 4.0, 5.0, 8.0], [2.0, 3.0, 6.0, 7.0]),
}

# `wilcox.test(x, y, conf.int = TRUE)` no R 4.3.3:
#
#     (caso, W, p, intervalo, diferença de locação, nível do intervalo, p exato)
REFERENCIAS_DO_R_MANN_WHITNEY = [
    ("documentacao", 35, 0.2544122544122544, (-0.15000000000000002, 0.7599999999999999),
     0.30500000000000005, 0.94999999999999996, True),
    ("grupos", 24, 0.016899509159571079, (-6.1999999999999993, -0.80000000000000071),
     -3.3000000000000007, 0.94999999999999996, True),
    ("sono", 25.5, 0.069327575433626581, (-3.5999470910369937, 0.099953559880887527),
     -1.3463884924878704, 0.94999999999999996, False),
    ("desiguais", 0, 0.0040404040404040404, (-28.999999999999996, -9), -16.899999999999999,
     0.94999999999999996, True),
    ("um_so", 7, 0.92307692307692291, (-5.2000000000000028, 5.1999999999999993),
     0.15000000000000036, 0.84615384615384615, True),
    ("dois_e_tres", 1, 0.40000000000000002, (-2.9000000000000004, 0.70000000000000018),
     -1.05, 0.80000000000000004, True),
    ("um_contra_59", 0, 0.094022875902539105, (-59, -1), -30, 0.94999999999999996, False),
    ("quarenta_e_nove", 1050, 0.28791601404352413, (-1.833755, 0.65847999999999995),
     -0.58763799999999833, 0.94999999999999996, True),
    ("cinquenta", 1092, 0.35376724854756586, (-1.7022115387818326, 0.65853209440451477),
     -0.58761110383173853, 0.94999999999999996, False),
    ("no_centro", 8, 1, (-6, 6), 0, 0.94999999999999996, True),
]


# Os grupos de `REFERENCIAS_DO_R_KRUSKAL`: o exemplo da documentação do `kruskal.test` —
# a eficiência mucociliar de sujeitos normais, com doença obstrutiva e com asbestose
# (Hollander e Wolfe, 1973, p. 116) —, o `PlantGrowth` e o `InsectSprays`, com empates,
# um grupo de um valor só, que o R aceita, e dois grupos.
KRUSKAL: dict[str, list[list[float]]] = {
    "documentacao": [
        [2.9, 3.0, 2.5, 2.6, 3.2],
        [3.8, 2.7, 4.0, 2.4],
        [2.8, 3.4, 3.7, 2.2, 2.0],
    ],
    "plantas": VARIOS_GRUPOS["plantas"],
    "insetos": VARIOS_GRUPOS["insetos"],
    "um_valor": [[30.0], [1.0, 2.0], [3.0, 4.0]],
    "dois": [[24.1, 27.3, 22.8, 30.2, 25.5], [26.5, 29.9, 31.2, 24.8, 33.0, 28.1]],
}

# `kruskal.test(lista)` no R 4.3.3:
#
#     (caso, qui-quadrado, gl, p)
REFERENCIAS_DO_R_KRUSKAL = [
    ("documentacao", 0.77142857142857224, 2, 0.67996477357889362),
    ("plantas", 7.9882287494437154, 2, 0.01842375573147197),
    ("insetos", 54.691344622371446, 5, 1.5108444394185103e-10),
    ("um_valor", 3.6000000000000014, 2, 0.16529888822158642),
    ("dois", 2.1333333333333329, 1, 0.14412703481601624),
]


# O exemplo da documentação do `friedman.test`: o tempo de três métodos de contornar a
# base no beisebol, em 22 jogadores (Hollander e Wolfe, 1973, p. 140), com empates
# dentro dos casos. As linhas são os jogadores.
CONTORNO_DA_BASE = [
    [5.40, 5.50, 5.55], [5.85, 5.70, 5.75], [5.20, 5.60, 5.50], [5.55, 5.50, 5.40],
    [5.90, 5.85, 5.70], [5.45, 5.55, 5.60], [5.40, 5.40, 5.35], [5.45, 5.50, 5.35],
    [5.25, 5.15, 5.00], [5.85, 5.80, 5.70], [5.25, 5.20, 5.10], [5.65, 5.55, 5.45],
    [5.60, 5.35, 5.45], [5.05, 5.00, 4.95], [5.50, 5.50, 5.40], [5.45, 5.55, 5.50],
    [5.55, 5.55, 5.35], [5.45, 5.50, 5.55], [5.50, 5.45, 5.25], [5.65, 5.60, 5.40],
    [5.70, 5.65, 5.55], [6.30, 6.30, 6.25],
]

# Cada caso muda o mesmo tanto de uma medida para a seguinte: a ANOVA de medidas
# repetidas fica sem variação de erro, e o Friedman tem os mesmos postos em todo caso.
ADITIVAS = [[10.0, 12.0, 15.0, 11.0], [11.0, 13.0, 16.0, 12.0], [13.0, 15.0, 18.0, 14.0]]


def _friedman(caso: str) -> list[list[float]]:
    """As medidas de `REFERENCIAS_DO_R_FRIEDMAN`, uma lista por medida."""
    if caso == "contorno_da_base":
        return [[linha[j] for linha in CONTORNO_DA_BASE] for j in range(3)]
    if caso == "aditivas":
        return ADITIVAS
    if caso == "duas_medidas":
        return _medidas("pas")[:2]
    return _medidas(caso)


# `friedman.test(matriz)` no R 4.3.3, com os casos nas linhas:
#
#     (caso, qui-quadrado, gl, p)
REFERENCIAS_DO_R_FRIEDMAN = [
    ("pas", 16.800000000000001, 2, 0.00022486732417884819),
    ("quatro", 28.079999999999998, 3, 3.4942815908612314e-06),
    ("duas_medidas", 10, 1, 0.0015654022580025519),
    ("contorno_da_base", 11.142857142857142, 2, 0.003805040775511363),
    ("aditivas", 8, 2, 0.018315638888734179),
    ("vinte", 59.223350253807105, 3, 8.6130169000145924e-13),
]


# ── O pareado: os dados ─────────────────────────────────────────────────────


def _ganham_um_decimo() -> tuple[list[float], list[float]]:
    """
    Trinta casos de uma PAS em torno de 100, com uma casa, e a mesma PAS mais 0,1 —
    cada caso muda exatamente o mesmo tanto, a menos do arredondamento.
    """
    from statistics import NormalDist

    n = 30
    escores = [NormalDist().inv_cdf((j + 0.5) / n) for j in range(n)]
    antes = [round(100 + 10 * escores[(7 * i) % n], 1) for i in range(n)]
    return antes, [round(valor + 0.1, 1) for valor in antes]


def _quarenta_pares() -> tuple[list[float], list[float]]:
    """O `quarenta` de `_dados` e uma segunda medida dele, numa grade fixa: `(13 i) mod 9`."""
    base = _dados("quarenta")
    return base, [b - 1.5 + ((i * 13) % 9) / 4 for i, b in enumerate(base)]


# Os pares de `REFERENCIAS_DO_R_T_PAREADO` e `REFERENCIAS_DO_R_WILCOXON_PAREADO`, o i-ésimo
# de um com o i-ésimo do outro. O `sono` e a `depressao` são os exemplos das documentações
# do `t.test` e do `wilcox.test`, e o `invertido` é o sono na outra ordem, para o sinal; o
# `dois` é o menor que o t pareado aceita; o `sem_diferenca` tem a média das diferenças em
# zero; o `pas` são as duas primeiras medidas das repetidas; o `um_par` é o menor que o
# Wilcoxon aceita; o `quatro` não alcança o intervalo de 95%; o `com_zero` vai para a
# aproximação só pela diferença nula; o `quarenta_e_nove` e o `cinquenta` são o limite
# do exato, contado nas diferenças; e o `arredondamento` tem duas diferenças de 1,7 no
# papel que a subtração deixa diferentes no último bit — o posto as separa, como no R.
PAREADOS: dict[str, tuple[list[float], list[float]]] = {
    "sono": (SONO_1, SONO_2),
    "invertido": (SONO_2, SONO_1),
    "depressao": (DEPRESSAO_X, DEPRESSAO_Y),
    "dois": ([120.0, 135.0], [118.0, 130.0]),
    "sem_diferenca": ([1.0, 2.0, 3.0, 4.0], [2.0, 1.0, 4.0, 3.0]),
    "pas": (_medidas("pas")[0], _medidas("pas")[1]),
    "quarenta": _quarenta_pares(),
    "um_par": ([1.0], [2.0]),
    "quatro": ([3.2, 5.1, 4.4, 7.0], [2.0, 1.7, 2.2, 1.9]),
    "com_zero": ([10.0, 12.0, 15.0, 11.0, 14.0, 13.0], [10.0, 11.0, 12.0, 13.0, 10.0, 18.0]),
    "quarenta_e_nove": (
        _irracionais(49),
        [round(v * 0.5 + 2, 6) for v in _irracionais(49, 300)],
    ),
    "cinquenta": (
        _irracionais(50),
        [round(v * 0.5 + 2, 6) for v in _irracionais(50, 300)],
    ),
    "arredondamento": (
        [70.3, 80.5, 85.3, 90.1, 77.7, 66.6],
        [69.1, 79.3, 84.1, 88.0, 76.0, 64.9],
    ),
}

# `t.test(x, y, paired = TRUE)` no R 4.3.3; o `um_par` fica de fora, porque o R recusa
# (`not enough 'x' observations`):
#
#     (caso, t, gl, p, intervalo, diferença média)
REFERENCIAS_DO_R_T_PAREADO = [
    ("sono", -4.0621276833820366, 9, 0.0028328901973842702,
     (-2.4598857632769824, -0.70011423672301754), -1.5800000000000001),
    ("invertido", 4.0621276833820366, 9, 0.0028328901973842702,
     (0.70011423672301754, 2.4598857632769824), 1.5800000000000001),
    ("depressao", 3.0353754156485913, 8, 0.016176627434908095,
     (0.10377871227216852, 0.75999906550560925), 0.43188888888888888),
    ("dois", 2.3333333333333335, 1, 0.25776211681831307,
     (-15.559307104262039, 22.559307104262043), 3.5),
    ("sem_diferenca", 0, 3, 1, (-1.8373862310370785, 1.8373862310370785), 0),
    ("pas", 5.9530246659825625, 9, 0.00021453897703870372,
     (2.9139938498983695, 6.4860061501016322), 4.7000000000000002),
    ("quarenta", 4.8408975256961062, 39, 2.0664856421492897e-05,
     (0.29472160617774823, 0.71777839382225173), 0.50624999999999998),
    ("quatro", 3.5457939352911918, 3, 0.03820522418562889,
     (0.30485674548470149, 5.6451432545152977), 2.9749999999999996),
    ("com_zero", 0.12327841818038447, 5, 0.90668882375384485,
     (-3.3086399787551963, 3.6419733120885298), 0.16666666666666666),
    ("quarenta_e_nove", 1.0420231730591449, 48, 0.30262100688386828,
     (-0.44349613055225545, 1.3977140081032757), 0.47710893877551019),
    ("cinquenta", 1.1893095505227409, 49, 0.24004923668848879,
     (-0.37141703088885919, 1.4484578708888591), 0.53852042),
    ("arredondamento", 9.8703358307489548, 5, 0.00018198274509412764,
     (1.1216734414206941, 1.9116598919126373), 1.5166666666666657),
]

# `wilcox.test(x, y, paired = TRUE, conf.int = TRUE)` no R 4.3.3:
#
#     (caso, V, p, intervalo, pseudomediana das diferenças, nível do intervalo, p exato)
REFERENCIAS_DO_R_WILCOXON_PAREADO = [
    ("sono", 0, 0.0090906980159250559, (-2.9499207995407808, -1.0500179906645428),
     -1.4000306721873526, 0.94999999999999996, False),
    ("invertido", 45, 0.0090906980159250559, (1.0500179906645428, 2.9499207995407808),
     1.4000208422698908, 0.94999999999999996, False),
    ("depressao", 40, 0.0390625, (0.010000000000000009, 0.78600000000000003),
     0.46000000000000008, 0.94999999999999996, True),
    ("dois", 3, 0.5, (2, 5), 3.5, 0.5, True),
    ("sem_diferenca", 5, 1, (-1, 1), 0, 0.59999999999999964, False),
    ("pas", 55, 0.005857099085284128, (2.5000340108728558, 6.9999806632541386),
     4.5000222800660978, 0.94999999999999996, False),
    ("quarenta", 580.5, 9.6533845264712653e-05, (0.37496691287387324, 0.87493730082749821),
     0.59381014091281115, 0.94999999999999996, False),
    ("um_par", 0, 1, (-1, -1), -1, 0, True),
    ("quatro", 10, 0.125, (1.2000000000000002, 5.0999999999999996), 2.9749999999999996,
     0.88, True),
    ("com_zero", 8, 1, (-2.0000311525806223, 3.0000316898726593), 0.50002806594646798,
     0.79999999999999982, False),
    ("quarenta_e_nove", 780, 0.096928444163875596, (-0.87470899999999974, 1.9368205000000003),
     1.293436, 0.94999999999999996, True),
    ("cinquenta", 820, 0.078935415041154255, (-0.80887563759841608, 1.9697200590350459),
     1.3795163687084333, 0.94999999999999996, False),
    ("arredondamento", 21, 0.034006402864386984, (1.2000000000000028, 1.7000472504803261),
     1.450046190337611, 0.79999999999999982, False),
]


# ── O R ─────────────────────────────────────────────────────────────────────


class TestReferenciasDoR:
    @pytest.mark.parametrize(
        ("caso", "mu", "t", "gl", "p", "baixo", "alto", "media"),
        REFERENCIAS_DO_R,
        ids=[f"{caso}-mu{mu}" for caso, mu, *_ in REFERENCIAS_DO_R],
    )
    def test_o_t_test_do_r(self, caso, mu, t, gl, p, baixo, alto, media):
        resultado = t_uma_amostra(_dados(caso), mu)
        assert resultado.estatistica == pytest.approx(t, rel=1e-12, abs=1e-12)
        assert resultado.gl == (gl,)
        assert resultado.p == pytest.approx(p, rel=1e-10)
        assert resultado.ic == pytest.approx((baixo, alto), rel=1e-12)
        assert resultado.estimativa == pytest.approx(media, rel=1e-12)
        assert resultado.referencia == mu

    def test_o_exemplo_da_documentacao_e_o_pareado_de_student(self):
        """
        A documentação do `t.test` imprime o pareado do sono — t = −4,0621, 9 gl,
        p = 0,002833, com a diferença na ordem grupo 1 − grupo 2. O t de uma amostra
        sobre as diferenças é o mesmo teste, com o sinal da ordem em que se subtrai.
        """
        diferencas = [a - b for a, b in zip(SONO_1, SONO_2, strict=True)]
        resultado = t_uma_amostra(diferencas, 0)
        assert round(resultado.estatistica, 4) == -4.0621
        assert resultado.gl == (9.0,)
        assert round(resultado.p, 6) == 0.002833
        assert resultado.ic == pytest.approx((-2.4598858, -0.7001142), abs=1e-7)

    def test_o_intervalo_e_da_media_e_nao_muda_com_a_referencia(self):
        """
        O `conf.int` da uma amostra é o da média: o mesmo vetor contra 0 e contra 1
        dá o mesmo intervalo — é a linha `sleep_extra` duas vezes no R.
        """
        contra_zero = t_uma_amostra(_dados("sleep_extra"), 0)
        contra_um = t_uma_amostra(_dados("sleep_extra"), 1)
        assert contra_zero.ic == pytest.approx(contra_um.ic, rel=1e-14)
        assert contra_zero.p != contra_um.p


class TestStudentDoR:
    @pytest.mark.parametrize(
        ("caso", "t", "gl", "p", "baixo", "alto", "diferenca"),
        REFERENCIAS_DO_R_STUDENT,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_STUDENT],
    )
    def test_o_t_test_do_r_com_var_equal(self, caso, t, gl, p, baixo, alto, diferenca):
        x, y = DUAS_AMOSTRAS[caso]
        resultado = t_de_student(x, y)
        assert resultado.estatistica == pytest.approx(t, rel=1e-12, abs=1e-12)
        assert resultado.gl == (gl,)
        assert resultado.p == pytest.approx(p, rel=1e-10)
        assert resultado.ic == pytest.approx((baixo, alto), rel=1e-12)
        assert resultado.estimativa == pytest.approx(diferenca, rel=1e-12, abs=1e-12)
        assert resultado.referencia == 0.0

    def test_o_exemplo_da_documentacao(self):
        """
        `t.test(extra ~ group, data = sleep, var.equal = TRUE)`: t = −1,8608, 18 gl,
        p = 0,07919 — o sono como dois grupos, e não como pareado.
        """
        resultado = t_de_student(SONO_1, SONO_2)
        assert round(resultado.estatistica, 4) == -1.8608
        assert resultado.gl == (18.0,)
        assert round(resultado.p, 5) == 0.07919

    def test_trocar_a_ordem_troca_o_sinal_e_mais_nada(self):
        x, y = DUAS_AMOSTRAS["desiguais"]
        ida, volta = t_de_student(x, y), t_de_student(y, x)
        assert volta.estatistica == pytest.approx(-ida.estatistica, rel=1e-14)
        assert volta.p == pytest.approx(ida.p, rel=1e-14)
        assert volta.ic == pytest.approx((-ida.ic[1], -ida.ic[0]), rel=1e-14)


class TestWelchDoR:
    @pytest.mark.parametrize(
        ("caso", "t", "gl", "p", "baixo", "alto", "diferenca"),
        REFERENCIAS_DO_R_WELCH,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_WELCH],
    )
    def test_o_t_test_do_r(self, caso, t, gl, p, baixo, alto, diferenca):
        x, y = DUAS_AMOSTRAS[caso]
        resultado = t_de_welch(x, y)
        assert resultado.estatistica == pytest.approx(t, rel=1e-12, abs=1e-12)
        assert resultado.gl == pytest.approx((gl,), rel=1e-12)
        assert resultado.p == pytest.approx(p, rel=1e-10)
        assert resultado.ic == pytest.approx((baixo, alto), rel=1e-12)
        assert resultado.estimativa == pytest.approx(diferenca, rel=1e-12, abs=1e-12)

    def test_o_exemplo_da_documentacao(self):
        """
        `t.test(extra ~ group, data = sleep)`, o exemplo que a documentação imprime:
        t = −1,8608, 17,776 gl, p = 0,07939.
        """
        resultado = t_de_welch(SONO_1, SONO_2)
        assert round(resultado.estatistica, 4) == -1.8608
        assert round(resultado.gl[0], 3) == 17.776
        assert round(resultado.p, 5) == 0.07939

    def test_com_as_variancias_iguais_os_gl_do_welch_sao_os_do_student(self):
        """
        Mesmo n e mesma variância nos dois grupos: a fórmula de Welch-Satterthwaite dá
        n₁ + n₂ − 2, e os dois testes coincidem.
        """
        x = [1.0, 2.0, 3.0, 4.0, 5.0]
        y = [2.0, 3.0, 4.0, 5.0, 6.0]
        welch, student = t_de_welch(x, y), t_de_student(x, y)
        assert welch.gl == pytest.approx(student.gl, rel=1e-12)
        assert welch.p == pytest.approx(student.p, rel=1e-12)


class TestAnovaDoR:
    @pytest.mark.parametrize(
        ("caso", "f", "gl1", "gl2", "p"),
        REFERENCIAS_DO_R_ANOVA,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_ANOVA],
    )
    def test_o_oneway_test_do_r(self, caso, f, gl1, gl2, p):
        resultado = anova_de_um_fator(VARIOS_GRUPOS[caso])
        assert resultado.estatistica == pytest.approx(f, rel=1e-12, abs=1e-12)
        assert resultado.gl == (gl1, gl2)
        assert resultado.p == pytest.approx(p, rel=1e-10)

    def test_o_exemplo_da_documentacao(self):
        """`anova(lm(weight ~ group, PlantGrowth))`: F = 4,8461, 2 e 27 gl, p = 0,01591."""
        resultado = anova_de_um_fator(VARIOS_GRUPOS["plantas"])
        assert round(resultado.estatistica, 4) == 4.8461
        assert round(resultado.p, 5) == 0.01591

    def test_com_dois_grupos_o_f_e_o_t_de_student_ao_quadrado(self):
        """A mesma pergunta, o mesmo p: é por isso que a `anova` com dois grupos recusa."""
        x, y = DUAS_AMOSTRAS["grupos"]
        anova, student = anova_de_um_fator([x, y]), t_de_student(x, y)
        assert anova.estatistica == pytest.approx(student.estatistica**2, rel=1e-12)
        assert anova.gl == (1.0, student.gl[0])
        assert anova.p == pytest.approx(student.p, rel=1e-12)

    @pytest.mark.parametrize("caso", ["plantas", "insetos", "tres", "um_constante"])
    def test_o_f_oneway_do_scipy_confere(self, caso):
        """O `scipy` dá o mesmo F e o mesmo p — só não dá os graus de liberdade."""
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            esperado = stats.f_oneway(*VARIOS_GRUPOS[caso])
        resultado = anova_de_um_fator(VARIOS_GRUPOS[caso])
        assert resultado.estatistica == pytest.approx(float(esperado.statistic), rel=1e-12)
        assert resultado.p == pytest.approx(float(esperado.pvalue), rel=1e-10)


class TestAnovaDeWelchDoR:
    @pytest.mark.parametrize(
        ("caso", "f", "gl1", "gl2", "p"),
        REFERENCIAS_DO_R_ANOVA_DE_WELCH,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_ANOVA_DE_WELCH],
    )
    def test_o_oneway_test_do_r(self, caso, f, gl1, gl2, p):
        resultado = anova_de_welch(VARIOS_GRUPOS[caso])
        assert resultado.estatistica == pytest.approx(f, rel=1e-12, abs=1e-12)
        assert resultado.gl == pytest.approx((gl1, gl2), rel=1e-12)
        assert resultado.p == pytest.approx(p, rel=1e-10)

    def test_o_exemplo_da_documentacao(self):
        """`oneway.test(weight ~ group, PlantGrowth)`: F = 5,181, 2 e 17,128 gl, p = 0,01739."""
        resultado = anova_de_welch(VARIOS_GRUPOS["plantas"])
        assert round(resultado.estatistica, 3) == 5.181
        assert round(resultado.gl[1], 3) == 17.128
        assert round(resultado.p, 5) == 0.01739

    def test_com_dois_grupos_o_f_e_o_t_de_welch_ao_quadrado(self):
        """E com os mesmos graus de liberdade: 19,93 nos dois — o R dá os mesmos."""
        x, y = DUAS_AMOSTRAS["grupos"]
        anova, welch = anova_de_welch([x, y]), t_de_welch(x, y)
        assert anova.estatistica == pytest.approx(welch.estatistica**2, rel=1e-12)
        assert anova.gl[1] == pytest.approx(welch.gl[0], rel=1e-12)
        assert anova.p == pytest.approx(welch.p, rel=1e-12)

    @pytest.mark.parametrize("caso", ["plantas", "insetos", "tres"])
    def test_o_f_oneway_do_scipy_confere(self, caso):
        esperado = stats.f_oneway(*VARIOS_GRUPOS[caso], equal_var=False)
        resultado = anova_de_welch(VARIOS_GRUPOS[caso])
        assert resultado.estatistica == pytest.approx(float(esperado.statistic), rel=1e-12)
        assert resultado.p == pytest.approx(float(esperado.pvalue), rel=1e-10)


class TestRepetidasDoR:
    @pytest.mark.parametrize(
        ("caso", "f", "epsilon", "gl1", "p"),
        REFERENCIAS_DO_R_REPETIDAS,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_REPETIDAS],
    )
    def test_o_aov_e_o_anova_mlm_do_r(self, caso, f, epsilon, gl1, p):
        """
        O ε e o p com tolerância de 1e-9: o `sphericity` do R, que dá o ε, erra na
        décima segunda casa — a conta daqui bate com a em frações até a décima quinta.
        """
        medidas = _medidas(caso)
        n, k = len(medidas[0]), len(medidas)
        resultado = anova_de_medidas_repetidas(medidas)
        assert resultado.estatistica == pytest.approx(f, rel=1e-12)
        assert resultado.epsilon == pytest.approx(epsilon, rel=1e-9)
        assert resultado.gl == pytest.approx((gl1, gl1 * (n - 1)), rel=1e-9)
        assert resultado.gl[0] == pytest.approx(resultado.epsilon * (k - 1), rel=1e-14)
        assert resultado.p == pytest.approx(p, rel=1e-8)

    def test_com_duas_medidas_e_o_t_pareado_ao_quadrado(self):
        """
        Com duas medidas o ε é 1 — não há esfericidade a violar —, e o F é o t pareado
        ao quadrado: `t.test(pas_0, pas_1, paired = TRUE)`, t² = 35,4385, p = 0,0002145.
        """
        pas = _medidas("pas")[:2]
        resultado = anova_de_medidas_repetidas(pas)
        assert resultado.epsilon == pytest.approx(1.0, rel=1e-12)
        assert resultado.estatistica == pytest.approx(35.438502673796798, rel=1e-12)
        assert resultado.p == pytest.approx(0.00021453897703870372, rel=1e-9)
        diferencas = [a - b for a, b in zip(pas[0], pas[1], strict=True)]
        assert resultado.estatistica == pytest.approx(
            t_uma_amostra(diferencas, 0).estatistica ** 2, rel=1e-12
        )

    def test_o_epsilon_fica_entre_os_limites(self):
        """Entre 1/(k − 1) — o limite inferior de Greenhouse e Geisser — e 1."""
        for caso in ("pas", "quatro", "dois_casos", "vinte"):
            medidas = _medidas(caso)
            epsilon = anova_de_medidas_repetidas(medidas).epsilon
            assert 1 / (len(medidas) - 1) - 1e-12 <= epsilon <= 1 + 1e-12


class TestWilcoxonDoR:
    @pytest.mark.parametrize(
        ("caso", "v", "p", "ic", "estimativa", "nivel", "exato"),
        REFERENCIAS_DO_R_WILCOXON,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_WILCOXON],
    )
    def test_o_wilcox_test_do_r(self, caso, v, p, ic, estimativa, nivel, exato):
        """
        O V, o p, o caminho do p, a pseudomediana, o intervalo e o nível dele. No caminho
        exato, o intervalo e a estimativa são médias de Walsh, e saem iguais ao R até o
        último bit; no aproximado, a busca é o `uniroot` dele, e a diferença que sobra é
        a do quantil da normal do `scipy`, que difere do `qnorm` em um ou dois bits.
        """
        x, mu = UMA_AMOSTRA_DE_POSTOS[caso]
        resultado = wilcoxon_uma_amostra(x, mu)
        assert resultado.estatistica == v
        assert resultado.p == pytest.approx(p, rel=1e-12)
        assert resultado.exato is exato
        assert resultado.confianca_do_ic == pytest.approx(nivel, abs=1e-15)
        if exato:
            assert resultado.ic == ic
            assert resultado.estimativa == estimativa
        else:
            assert resultado.ic == pytest.approx(ic, rel=1e-12)
            assert resultado.estimativa == pytest.approx(estimativa, rel=1e-12)
        assert resultado.referencia == mu

    def test_o_exemplo_da_documentacao(self):
        """
        `wilcox.test(x, y, paired = TRUE, alternative = "greater")`: V = 40, p = 0,01953 —
        o de uma amostra sobre as diferenças, com metade do p bilateral.
        """
        diferencas = [a - b for a, b in zip(DEPRESSAO_X, DEPRESSAO_Y, strict=True)]
        resultado = wilcoxon_uma_amostra(diferencas, 0)
        assert resultado.estatistica == 40
        assert round(resultado.p / 2, 5) == 0.01953

    def test_os_valores_iguais_a_referencia_saem_do_intervalo_tambem(self):
        """
        `wilcox.test(c(25, 27, 27, 27), mu = 25, conf.int = TRUE)`: sem o 25, os valores
        são todos iguais, e o R devolve o p — V = 6, p = 0,1489 —, `NaN` no intervalo e o
        ponto médio no lugar da pseudomediana. Aqui o intervalo e a estimativa saem
        `None`: o ponto médio não é a pseudomediana, e não se imprime com o nome dela.
        """
        resultado = wilcoxon_uma_amostra([25.0, 27.0, 27.0, 27.0], 25)
        assert resultado.estatistica == 6
        assert resultado.p == pytest.approx(0.14891467317876567, rel=1e-12)
        assert (resultado.ic, resultado.estimativa, resultado.confianca_do_ic) == (
            None,
            None,
            None,
        )

    @pytest.mark.parametrize("caso", list(UMA_AMOSTRA_DE_POSTOS))
    def test_o_wilcoxon_do_scipy_confere_com_a_escolha_do_r(self, caso):
        """
        O `wilcoxon` do `scipy` dá o p do R quando recebe a escolha do R — e só então: o
        critério dele para o exato é outro, e ele não corrige a continuidade por padrão.
        """
        x, mu = UMA_AMOSTRA_DE_POSTOS[caso]
        resultado = wilcoxon_uma_amostra(x, mu)
        esperado = stats.wilcoxon(
            [valor - mu for valor in x],
            zero_method="wilcox",
            correction=not resultado.exato,
            method="exact" if resultado.exato else "approx",
        )
        assert resultado.p == pytest.approx(float(esperado.pvalue), rel=1e-10)


class TestMannWhitneyDoR:
    @pytest.mark.parametrize(
        ("caso", "w", "p", "ic", "estimativa", "nivel", "exato"),
        REFERENCIAS_DO_R_MANN_WHITNEY,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_MANN_WHITNEY],
    )
    def test_o_wilcox_test_do_r(self, caso, w, p, ic, estimativa, nivel, exato):
        x, y = DUAS_DE_POSTOS[caso]
        resultado = mann_whitney(x, y)
        assert resultado.estatistica == w
        assert resultado.p == pytest.approx(p, rel=1e-12)
        assert resultado.exato is exato
        assert resultado.confianca_do_ic == pytest.approx(nivel, abs=1e-15)
        if exato:
            assert resultado.ic == ic
            assert resultado.estimativa == estimativa
        else:
            assert resultado.ic == pytest.approx(ic, rel=1e-12)
            assert resultado.estimativa == pytest.approx(estimativa, rel=1e-12)
        assert resultado.referencia == 0.0

    def test_o_exemplo_da_documentacao(self):
        """`wilcox.test(x, y, alternative = "g")`: W = 35, p = 0,1272."""
        resultado = mann_whitney(*DUAS_DE_POSTOS["documentacao"])
        assert resultado.estatistica == 35
        assert round(resultado.p / 2, 4) == 0.1272

    def test_dois_grupos_que_nao_variam_por_dentro(self):
        """
        `wilcox.test(c(5, 5, 5), c(6, 6, 6))`: W = 0, p = 0,04685 — o R calcula o p; com
        `conf.int = TRUE` ele para com erro, porque todo valor empata com todo valor no
        extremo da busca. Aqui o p sai, e o intervalo e a estimativa saem `None`.
        """
        resultado = mann_whitney([5.0, 5.0, 5.0], [6.0, 6.0, 6.0])
        assert resultado.estatistica == 0
        assert resultado.p == pytest.approx(0.046854177603873753, rel=1e-12)
        assert (resultado.ic, resultado.estimativa, resultado.confianca_do_ic) == (
            None,
            None,
            None,
        )

    @pytest.mark.parametrize("caso", list(DUAS_DE_POSTOS))
    def test_o_mannwhitneyu_do_scipy_confere_com_a_escolha_do_r(self, caso):
        """O U do primeiro grupo é o W do R, e o p é o mesmo com a escolha do R."""
        x, y = DUAS_DE_POSTOS[caso]
        resultado = mann_whitney(x, y)
        esperado = stats.mannwhitneyu(
            x,
            y,
            use_continuity=not resultado.exato,
            method="exact" if resultado.exato else "asymptotic",
        )
        assert resultado.estatistica == float(esperado.statistic)
        assert resultado.p == pytest.approx(float(esperado.pvalue), rel=1e-10)


class TestKruskalWallisDoR:
    @pytest.mark.parametrize(
        ("caso", "qui", "gl", "p"),
        REFERENCIAS_DO_R_KRUSKAL,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_KRUSKAL],
    )
    def test_o_kruskal_test_do_r(self, caso, qui, gl, p):
        resultado = kruskal_wallis(KRUSKAL[caso])
        assert resultado.estatistica == pytest.approx(qui, rel=1e-13)
        assert resultado.gl == (gl,)
        assert resultado.p == pytest.approx(p, rel=1e-12)

    def test_o_exemplo_da_documentacao(self):
        """`kruskal.test(list(x, y, z))`: qui-quadrado = 0,77143, 2 gl, p = 0,68."""
        resultado = kruskal_wallis(KRUSKAL["documentacao"])
        assert round(resultado.estatistica, 5) == 0.77143
        assert round(resultado.p, 2) == 0.68


class TestFriedmanDoR:
    @pytest.mark.parametrize(
        ("caso", "qui", "gl", "p"),
        REFERENCIAS_DO_R_FRIEDMAN,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_FRIEDMAN],
    )
    def test_o_friedman_test_do_r(self, caso, qui, gl, p):
        resultado = friedman(_friedman(caso))
        assert resultado.estatistica == pytest.approx(qui, rel=1e-13)
        assert resultado.gl == (gl,)
        assert resultado.p == pytest.approx(p, rel=1e-12)

    def test_o_exemplo_da_documentacao(self):
        """`friedman.test(RoundingTimes)`: qui-quadrado = 11,143, 2 gl, p = 0,003805."""
        resultado = friedman(_friedman("contorno_da_base"))
        assert round(resultado.estatistica, 3) == 11.143
        assert round(resultado.p, 6) == 0.003805

    @pytest.mark.parametrize("caso", ["pas", "quatro", "contorno_da_base", "aditivas", "vinte"])
    def test_o_friedmanchisquare_do_scipy_confere(self, caso):
        """O mesmo qui-quadrado — o `scipy` só não aceita duas medidas, que o R aceita."""
        medidas = _friedman(caso)
        esperado = stats.friedmanchisquare(*medidas)
        resultado = friedman(medidas)
        assert resultado.estatistica == pytest.approx(float(esperado.statistic), rel=1e-12)
        assert resultado.p == pytest.approx(float(esperado.pvalue), rel=1e-10)

    def test_o_scipy_recusa_as_duas_medidas_que_o_r_aceita(self):
        """É a razão de o Friedman estar escrito aqui, e não importado."""
        with pytest.raises(ValueError):
            stats.friedmanchisquare(*_friedman("duas_medidas"))
        assert friedman(_friedman("duas_medidas")).gl == (1.0,)


class TestPareadoDoR:
    @pytest.mark.parametrize(
        ("caso", "t", "gl", "p", "ic", "diferenca"),
        REFERENCIAS_DO_R_T_PAREADO,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_T_PAREADO],
    )
    def test_o_t_test_pareado_do_r(self, caso, t, gl, p, ic, diferenca):
        """O t, os gl, o p, o intervalo e a diferença média — a `mean difference` do R."""
        resultado = t_pareado(*PAREADOS[caso])
        assert resultado.estatistica == pytest.approx(t, rel=1e-12, abs=1e-12)
        assert resultado.gl == (gl,)
        assert resultado.p == pytest.approx(p, rel=1e-10)
        assert resultado.ic == pytest.approx(ic, rel=1e-12)
        assert resultado.estimativa == pytest.approx(diferenca, rel=1e-12, abs=1e-15)
        assert resultado.referencia == 0.0

    @pytest.mark.parametrize(
        ("caso", "v", "p", "ic", "estimativa", "nivel", "exato"),
        REFERENCIAS_DO_R_WILCOXON_PAREADO,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_WILCOXON_PAREADO],
    )
    def test_o_wilcox_test_pareado_do_r(self, caso, v, p, ic, estimativa, nivel, exato):
        """
        O V, o p, o caminho dele, a pseudomediana das diferenças, o intervalo e o nível
        dele — com a régua do de uma amostra: no exato, iguais ao R até o último bit; no
        aproximado, a menos do quantil da normal do `scipy`.
        """
        resultado = wilcoxon_pareado(*PAREADOS[caso])
        assert resultado.estatistica == v
        assert resultado.p == pytest.approx(p, rel=1e-12)
        assert resultado.exato is exato
        assert resultado.confianca_do_ic == pytest.approx(nivel, abs=1e-15)
        if exato:
            assert resultado.ic == ic
            assert resultado.estimativa == estimativa
        else:
            assert resultado.ic == pytest.approx(ic, rel=1e-12, abs=1e-15)
            assert resultado.estimativa == pytest.approx(estimativa, rel=1e-12, abs=1e-15)
        assert resultado.referencia == 0.0

    @pytest.mark.parametrize("caso", list(PAREADOS))
    def test_o_pareado_e_a_uma_amostra_sobre_as_diferencas(self, caso):
        """
        O `paired = TRUE` do R troca `x` por `x − y` e segue pela uma amostra, com
        `mu = 0`: os números são, bit a bit, os da uma amostra sobre as diferenças. Mudam
        o nome do teste e o da estimativa.
        """
        x, y = PAREADOS[caso]
        diferencas = [a - b for a, b in zip(x, y, strict=True)]
        campos = ("estatistica", "gl", "p", "ic", "estimativa", "exato", "confianca_do_ic")
        if len(diferencas) >= MINIMO_T:
            pareado, uma = t_pareado(x, y), t_uma_amostra(diferencas, 0)
            assert [getattr(pareado, c) for c in campos] == [getattr(uma, c) for c in campos]
            assert (pareado.metodo, uma.metodo) == (T_PAREADO, T_DE_STUDENT)
        pareado, uma = wilcoxon_pareado(x, y), wilcoxon_uma_amostra(diferencas, 0)
        assert [getattr(pareado, c) for c in campos] == [getattr(uma, c) for c in campos]
        assert (pareado.metodo, uma.metodo) == (WILCOXON_PAREADO, WILCOXON)

    def test_a_ordem_dos_vetores_e_a_do_sinal(self):
        """`x − y`, como no R: na outra ordem, o t e o intervalo trocam de sinal, e o p fica."""
        sono, invertido = t_pareado(*PAREADOS["sono"]), t_pareado(*PAREADOS["invertido"])
        assert invertido.estatistica == -sono.estatistica
        assert invertido.ic == pytest.approx((-sono.ic[1], -sono.ic[0]), rel=1e-15)
        assert invertido.p == sono.p
        assert sono.estimativa < 0 < invertido.estimativa

    def test_o_arredondamento_separa_os_postos_como_o_r(self):
        """
        77,7 − 76,0 e 66,6 − 64,9 são 1,7 no papel, e 1,7000000000000028 e
        1,6999999999999886 na conta: o posto as separa (5 e 4, e não 4,5 e 4,5), como o
        `wilcox.test` do R com o `digits.rank = Inf`, o padrão dele. O p é o dele,
        0,034006; com `digits.rank = 7` — o padrão do R-devel, que arredonda antes de
        ordenar —, o R daria 0,033505.
        """
        x, y = PAREADOS["arredondamento"]
        diferencas = [a - b for a, b in zip(x, y, strict=True)]
        assert diferencas[4] == 1.7000000000000028
        assert diferencas[5] == 1.6999999999999886
        resultado = wilcoxon_pareado(x, y)
        assert resultado.p == pytest.approx(0.034006402864386984, rel=1e-12)
        assert resultado.p != pytest.approx(0.033505256790828199, rel=1e-6)
        assert resultado.calculo_do_p == (
            "aproximado pela normal, com correção de continuidade, porque há empates"
        )

    def test_o_exemplo_da_documentacao_do_wilcox_test(self):
        """
        `wilcox.test(x, y, paired = TRUE, alternative = "greater")`: V = 40, p = 0,01953 —
        a metade do p bilateral, que é o que o FlatCap calcula.
        """
        resultado = wilcoxon_pareado(DEPRESSAO_X, DEPRESSAO_Y)
        assert resultado.estatistica == 40
        assert round(resultado.p / 2, 5) == 0.01953

    @pytest.mark.parametrize("caso", list(PAREADOS))
    def test_o_wilcoxon_do_scipy_confere_com_a_escolha_do_r(self, caso):
        """O `wilcoxon(x, y)` do `scipy` dá o p do R quando recebe a escolha do R."""
        x, y = PAREADOS[caso]
        resultado = wilcoxon_pareado(x, y)
        esperado = stats.wilcoxon(
            x,
            y,
            zero_method="wilcox",
            correction=not resultado.exato,
            method="exact" if resultado.exato else "approx",
        )
        assert resultado.p == pytest.approx(float(esperado.pvalue), rel=1e-10)


class TestRaizDoR:
    """
    O `uniroot` do R transcrito, conferido sozinho: `uniroot(f, c(a, b), tol = tol)$root`
    no R 4.3.3, com dezessete algarismos, e a raiz daqui igual até o último bit — os
    mesmos passos, as mesmas comparações.
    """

    def test_o_exemplo_de_forsythe_malcolm_e_moler(self):
        """x³ − 2x − 5 entre 2 e 3, com a tolerância do `wilcox.test` e com uma apertada."""

        def f(x):
            return x * x * x - 2 * x - 5

        assert hipoteses._raiz(f, 2.0, 3.0, f(2.0), f(3.0)) == 2.0945512665841388
        assert (
            hipoteses._raiz(f, 2.0, 3.0, f(2.0), f(3.0), tolerancia=1e-10)
            == 2.0945514815361843
        )

    def test_o_cosseno(self):
        def f(x):
            return math.cos(x) - x

        assert hipoteses._raiz(f, 0.0, 1.0, f(0.0), f(1.0)) == 0.73909105828536981

    def test_a_raiz_num_extremo(self):
        """O `R_zeroin2` devolve o extremo em que a função já é zero, sem procurar."""
        assert hipoteses._raiz(lambda x: x, 0.0, 1.0, 0.0, 1.0) == 0.0
        assert hipoteses._raiz(lambda x: x - 1, 0.0, 1.0, -1.0, 0.0) == 1.0


# ── As fórmulas, escritas de novo ───────────────────────────────────────────


class TestFormula:
    @pytest.mark.parametrize("caso", ["sleep_extra", "abaixo", "imc15", "quarenta"])
    def test_o_t_o_p_e_o_intervalo_pela_formula(self, caso):
        valores = _dados(caso)
        mu = statistics.median(valores)
        n = len(valores)
        media = statistics.fmean(valores)
        erro = statistics.stdev(valores) / math.sqrt(n)
        t = (media - mu) / erro
        quantil = stats.t.ppf((1 + CONFIANCA) / 2, n - 1)

        resultado = t_uma_amostra(valores, mu)
        assert resultado.estatistica == pytest.approx(t, rel=1e-10, abs=1e-12)
        assert resultado.p == pytest.approx(2 * stats.t.sf(abs(t), n - 1), rel=1e-9)
        assert resultado.ic == pytest.approx(
            (media - quantil * erro, media + quantil * erro), rel=1e-12
        )

    @pytest.mark.parametrize("caso", ["pas", "quatro", "vinte"])
    def test_as_medidas_repetidas_em_fracoes(self, caso):
        """
        O F e o ε pela definição, em aritmética exata com `Fraction`: as somas de
        quadrados do modelo caso + medida, e o ε pela covariância centrada nas linhas e
        nas colunas.
        """
        from fractions import Fraction

        medidas = [[Fraction(valor) for valor in medida] for medida in _medidas(caso)]
        k, n = len(medidas), len(medidas[0])
        geral = sum(sum(medida) for medida in medidas) / (n * k)
        por_medida = [sum(medida) / n for medida in medidas]
        por_caso = [sum(medida[i] for medida in medidas) / k for i in range(n)]
        ss_medidas = n * sum((m - geral) ** 2 for m in por_medida)
        ss_erro = sum(
            (medidas[j][i] - por_caso[i] - por_medida[j] + geral) ** 2
            for i in range(n)
            for j in range(k)
        )
        f = (ss_medidas / (k - 1)) / (ss_erro / ((n - 1) * (k - 1)))
        desvios = [[valor - por_medida[j] for valor in medidas[j]] for j in range(k)]
        cov = [
            [sum(x * y for x, y in zip(desvios[a], desvios[b], strict=True)) / (n - 1)
             for b in range(k)]
            for a in range(k)
        ]
        linha = [sum(c) / k for c in cov]
        coluna = [sum(cov[a][b] for a in range(k)) / k for b in range(k)]
        media = sum(linha) / k
        centrada = [[cov[a][b] - linha[a] - coluna[b] + media for b in range(k)] for a in range(k)]
        traco = sum(centrada[a][a] for a in range(k))
        traco_quadrado = sum(centrada[a][b] * centrada[b][a] for a in range(k) for b in range(k))
        epsilon = traco**2 / ((k - 1) * traco_quadrado)

        resultado = anova_de_medidas_repetidas(_medidas(caso))
        assert resultado.estatistica == pytest.approx(float(f), rel=1e-13)
        assert resultado.epsilon == pytest.approx(float(epsilon), rel=1e-13)

    def test_a_referencia_na_media_da_t_zero_e_p_um(self):
        resultado = t_uma_amostra(_dados("no_centro"), 3)
        assert (resultado.estatistica, resultado.p) == (0.0, 1.0)

    @pytest.mark.parametrize("caso", ["grupos", "sleep", "desiguais"])
    def test_o_de_welch_pela_formula(self, caso):
        """As variâncias separadas e os gl de Welch-Satterthwaite, com o `statistics`."""
        x, y = DUAS_AMOSTRAS[caso]
        a = statistics.variance(x) / len(x)
        b = statistics.variance(y) / len(y)
        erro = math.sqrt(a + b)
        gl = (a + b) ** 2 / (a**2 / (len(x) - 1) + b**2 / (len(y) - 1))
        diferenca = statistics.fmean(x) - statistics.fmean(y)
        t = diferenca / erro
        quantil = stats.t.ppf((1 + CONFIANCA) / 2, gl)

        resultado = t_de_welch(x, y)
        assert resultado.estatistica == pytest.approx(t, rel=1e-10)
        assert resultado.gl == pytest.approx((gl,), rel=1e-10)
        assert resultado.p == pytest.approx(2 * stats.t.sf(abs(t), gl), rel=1e-9)
        assert resultado.ic == pytest.approx(
            (diferenca - quantil * erro, diferenca + quantil * erro), rel=1e-12
        )

    @pytest.mark.parametrize("caso", ["grupos", "sleep", "um_so", "desiguais"])
    def test_o_de_student_pela_formula(self, caso):
        """A variância combinada, escrita com o `statistics`; o `scipy` só na cauda."""
        x, y = DUAS_AMOSTRAS[caso]
        n1, n2 = len(x), len(y)
        soma = sum((n - 1) * statistics.variance(v) for n, v in ((n1, x), (n2, y)) if n > 1)
        combinada = soma / (n1 + n2 - 2)
        erro = math.sqrt(combinada * (1 / n1 + 1 / n2))
        diferenca = statistics.fmean(x) - statistics.fmean(y)
        t = diferenca / erro
        quantil = stats.t.ppf((1 + CONFIANCA) / 2, n1 + n2 - 2)

        resultado = t_de_student(x, y)
        assert resultado.estatistica == pytest.approx(t, rel=1e-10)
        assert resultado.p == pytest.approx(2 * stats.t.sf(abs(t), n1 + n2 - 2), rel=1e-9)
        assert resultado.ic == pytest.approx(
            (diferenca - quantil * erro, diferenca + quantil * erro), rel=1e-12
        )


class TestPostosPelaDefinicao:
    """
    As distribuições exatas e as estimativas pela definição, permutação por permutação,
    em inteiros — sem a recursão do módulo, sem o R e sem o `scipy`.
    """

    @pytest.mark.parametrize("n", range(1, 13))
    def test_a_distribuicao_do_posto_sinalizado(self, n):
        """Cada um dos 2ⁿ sinais, e a soma dos postos dos positivos."""
        contagens = [0] * (n * (n + 1) // 2 + 1)
        for sinais in itertools.product((0, 1), repeat=n):
            contagens[sum(posto * sinal for posto, sinal in enumerate(sinais, start=1))] += 1
        assert hipoteses._contagens_do_posto_sinalizado(n) == tuple(contagens)

    @pytest.mark.parametrize(("m", "n"), [(1, 1), (1, 4), (2, 3), (3, 3), (3, 5), (4, 6), (6, 6)])
    def test_a_distribuicao_da_soma_dos_postos(self, m, n):
        """Cada escolha dos m postos do primeiro grupo entre os m + n, e o W dela."""
        contagens = [0] * (m * n + 1)
        for escolhidos in itertools.combinations(range(1, m + n + 1), m):
            contagens[sum(escolhidos) - m * (m + 1) // 2] += 1
        assert hipoteses._contagens_da_soma_dos_postos(m, n) == tuple(contagens)
        assert sum(contagens) == math.comb(m + n, m)

    def test_o_quantil_e_o_menor_com_a_acumulada_ate_o_alvo_inclusive(self):
        """
        O `qsignrank` e o `qwilcox` do R: o menor q com P(S ≤ q) ≥ p — com o igual. Com
        dois postos, S vai de 0 a 3, um jeito cada, e P(S ≤ 1) é ½ exato: o quantil de ½
        é 1, e não 2. A folga de dez épsilons sai do p dentro da função — somada aqui, o
        alvo fica em ½ exato.
        """
        contagens = hipoteses._contagens_do_posto_sinalizado(2)
        assert contagens == (1, 1, 1, 1)
        meio = 0.5 + 10 * sys.float_info.epsilon
        assert hipoteses._quantil(contagens, 4, meio) == 1

    def test_o_quantil_com_a_folga_do_r(self):
        """
        `qwilcox((1 - 0.95)/2, 1, 39)` é 0 no R: P(W ≤ 0) é 1/40, que em `double` dá o
        próprio 0,025. Aqui a acumulada é a fração exata — um tico abaixo do `double`
        0,025 —, e é a folga de dez épsilons do R que deixa o quantil igual ao dele. No
        intervalo, o `qu == 0` vira 1 do mesmo jeito; o quantil é que precisa ser o do R.
        """
        contagens = hipoteses._contagens_da_soma_dos_postos(1, 39)
        assert hipoteses._quantil(contagens, 40, (1 - 0.95) / 2) == 0
        assert hipoteses._quantil(contagens, 40, 0.025) == 0

    def test_o_p_exato_do_wilcoxon_pela_permutacao(self):
        """
        Os 2⁹ sinais trocados nas diferenças da depressão: o p é a fração dos que dão um
        V tão longe do centro quanto o observado, dos dois lados.
        """
        diferencas = [a - b for a, b in zip(DEPRESSAO_X, DEPRESSAO_Y, strict=True)]
        ordem = sorted(range(9), key=lambda i: abs(diferencas[i]))
        postos = {i: posto for posto, i in enumerate(ordem, start=1)}
        observado = sum(postos[i] for i in range(9) if diferencas[i] > 0)
        centro = 9 * 10 / 4
        distancia = abs(observado - centro)
        extremos = sum(
            1
            for sinais in itertools.product((0, 1), repeat=9)
            if abs(sum(postos[i] for i in range(9) if sinais[i]) - centro) >= distancia
        )
        assert wilcoxon_uma_amostra(diferencas, 0).p == pytest.approx(extremos / 2**9, rel=1e-15)

    def test_a_pseudomediana_e_a_mediana_das_medias_de_walsh(self):
        x = _dados("imc15")
        walsh = [(a + b) / 2 for a, b in itertools.combinations_with_replacement(x, 2)]
        assert wilcoxon_uma_amostra(x, 25).estimativa == statistics.median(walsh)

    def test_a_diferenca_de_locacao_e_a_mediana_das_diferencas(self):
        """E não a diferença das medianas dos dois grupos — que aqui é outro número."""
        x, y = DUAS_DE_POSTOS["grupos"]
        diferencas = [a - b for a in x for b in y]
        resultado = mann_whitney(x, y)
        assert resultado.estimativa == statistics.median(diferencas)
        assert resultado.estimativa != statistics.median(x) - statistics.median(y)

    def test_o_intervalo_exato_contem_a_estimativa_e_cobre_95(self):
        """
        Os limites são dois valores da lista ordenada, e o p da referência num limite é
        o maior que o intervalo ainda deixa de fora: abaixo de 0,05, por pouco.
        """
        x = _dados("imc15")
        resultado = wilcoxon_uma_amostra(x, 25)
        baixo, alto = resultado.ic
        walsh = sorted((a + b) / 2 for a, b in itertools.combinations_with_replacement(x, 2))
        assert baixo in walsh and alto in walsh
        assert baixo < resultado.estimativa < alto

    def test_o_v_dos_dois_lados_soma_o_total(self):
        """V de x − mu mais V de mu − x é n(n + 1)/2, e o p é o mesmo."""
        x = _dados("imc15")
        ida = wilcoxon_uma_amostra(x, 25)
        volta = wilcoxon_uma_amostra([50 - valor for valor in x], 25)
        assert ida.estatistica + volta.estatistica == 15 * 16 / 2
        assert ida.p == pytest.approx(volta.p, rel=1e-15)

    def test_trocar_os_grupos_troca_o_w_e_o_sinal(self):
        """W vira n₁n₂ − W, a diferença troca de sinal, e o p não muda."""
        x, y = DUAS_DE_POSTOS["grupos"]
        ida, volta = mann_whitney(x, y), mann_whitney(y, x)
        assert ida.estatistica + volta.estatistica == len(x) * len(y)
        assert volta.estimativa == pytest.approx(-ida.estimativa, rel=1e-15)
        assert volta.ic == pytest.approx((-ida.ic[1], -ida.ic[0]), rel=1e-15)
        assert volta.p == pytest.approx(ida.p, rel=1e-15)

    def test_o_kruskal_wallis_com_dois_grupos_e_o_z_do_mann_whitney_ao_quadrado(self):
        """
        Com dois grupos, o qui-quadrado de Kruskal-Wallis é o z do Mann-Whitney sem a
        correção de continuidade, ao quadrado — conferido sem empates.
        """
        x, y = KRUSKAL["dois"]
        n1, n2 = len(x), len(y)
        w = mann_whitney(x, y).estatistica
        z = (w - n1 * n2 / 2) / math.sqrt(n1 * n2 * (n1 + n2 + 1) / 12)
        assert kruskal_wallis([x, y]).estatistica == pytest.approx(z**2, rel=1e-12)

    def test_o_friedman_das_aditivas_e_o_maior_que_existe(self):
        """
        Todos os casos com os mesmos postos: o qui-quadrado é n(k − 1), o máximo — onde a
        ANOVA de medidas repetidas fica sem variação de erro.
        """
        resultado = friedman(ADITIVAS)
        assert resultado.estatistica == 4 * (3 - 1)
        assert sem_variacao_entre_medidas(ADITIVAS)
        assert not medidas_iguais_em_cada_caso(ADITIVAS)


# ── O que ele recusa ────────────────────────────────────────────────────────


class TestRecusas:
    def test_um_valor_so_como_o_r(self):
        """O `not enough 'x' observations` do R."""
        with pytest.raises(ValueError, match="pelo menos 2 valores"):
            t_uma_amostra([5.0], 1)
        with pytest.raises(ValueError, match="pelo menos 2 valores"):
            t_uma_amostra([], 1)

    def test_valores_que_nao_variam_como_o_r(self):
        """O `data are essentially constant` do R."""
        with pytest.raises(ValueError, match="não variam"):
            t_uma_amostra([5.0, 5.0, 5.0], 1)

    def test_o_criterio_de_constante_e_o_do_r_e_nao_so_todos_iguais(self):
        """
        O R recusa o erro-padrão abaixo de 10 ε |média|: um vetor que varia só no
        último bit é constante para ele, e o t sairia enorme e sem sentido.
        """
        base = 1e6
        quase = [base, math.nextafter(base, math.inf), base]
        assert len(set(quase)) == 2
        assert sem_variacao(quase)
        assert not sem_variacao([base, base + 0.01, base])
        with pytest.raises(ValueError, match="não variam"):
            t_uma_amostra(quase, 0)

    def test_zeros_nao_variam(self):
        """Todos zero: o erro-padrão é 0 e a média também — o R devolveria `NaN`."""
        assert sem_variacao([0.0, 0.0, 0.0])

    def test_valor_ausente_ou_infinito(self):
        with pytest.raises(ValueError, match="ausente ou infinito"):
            t_uma_amostra([1.0, float("nan"), 3.0], 0)
        with pytest.raises(ValueError, match="ausente ou infinito"):
            t_uma_amostra([1.0, math.inf, 3.0], 0)

    def test_referencia_que_nao_e_numero_finito(self):
        with pytest.raises(ValueError, match="número finito"):
            t_uma_amostra([1.0, 2.0, 3.0], math.nan)

    def test_matriz_nao_e_vetor(self):
        with pytest.raises(ValueError, match="vetor"):
            t_uma_amostra([[1.0, 2.0], [3.0, 4.0]], 0)

    def test_o_de_student_com_um_grupo_vazio(self):
        with pytest.raises(ValueError, match="um valor em cada grupo"):
            t_de_student([], [1.0, 2.0, 3.0])

    def test_o_de_student_com_dois_valores_no_total(self):
        """O `not enough observations` do R: um em cada grupo não deixa grau de liberdade."""
        with pytest.raises(ValueError, match="pelo menos 3 valores"):
            t_de_student([1.0], [2.0])

    def test_dois_grupos_que_nao_variam_por_dentro(self):
        """
        Cada grupo com o seu valor: as médias diferem, e o R recusa assim mesmo — o
        erro-padrão combinado é zero, e o t seria infinito.
        """
        with pytest.raises(ValueError, match="não variam"):
            t_de_student([5.0, 5.0, 5.0], [6.0, 6.0, 6.0, 6.0])
        assert sem_variacao_em_duas([5.0, 5.0, 5.0], [6.0, 6.0, 6.0, 6.0])
        assert sem_variacao_em_duas([5.0, 5.0], [6.0, 6.0], variancias_iguais=False)

    def test_o_welch_com_um_valor_num_grupo_como_o_r(self):
        """O `not enough 'x' observations` do R — que o de Student aceitaria."""
        x, y = DUAS_AMOSTRAS["um_so"]
        with pytest.raises(ValueError, match="pelo menos 2 valores em cada grupo"):
            t_de_welch(x, y)
        with pytest.raises(ValueError, match="pelo menos 2 valores em cada grupo"):
            t_de_welch(y, x)
        assert t_de_student(x, y).gl == (11.0,)

    def test_o_criterio_de_constante_e_o_erro_padrao_do_proprio_teste(self):
        """
        Um grupo de dois valores que diferem por 1e-8 em torno de um milhão, contra mil
        valores iguais. No de Student a variância combinada dilui o grupo pequeno, o
        erro-padrão cai abaixo do critério e o R recusa; no de Welch cada grupo entra com
        a sua, e o R calcula: t = 1, 1 gl, p = 0,5 — conferido nos dois.
        """
        x, y = [1e6, 1e6 + 1e-8], [1e6] * 1000
        assert sem_variacao_em_duas(x, y, variancias_iguais=True)
        assert not sem_variacao_em_duas(x, y, variancias_iguais=False)
        with pytest.raises(ValueError, match="não variam"):
            t_de_student(x, y)
        resultado = t_de_welch(x, y)
        assert (resultado.gl[0], resultado.p) == pytest.approx((1.0, 0.5), rel=1e-9)

    def test_o_welch_de_dois_grupos_que_nao_variam(self):
        with pytest.raises(ValueError, match="não variam"):
            t_de_welch([5.0, 5.0, 5.0], [6.0, 6.0, 6.0, 6.0])

    def test_a_anova_com_um_grupo_so(self):
        with pytest.raises(ValueError, match="pelo menos 2 grupos"):
            anova_de_um_fator([[1.0, 2.0, 3.0]])

    def test_a_anova_com_um_valor_num_grupo_como_o_oneway_test(self):
        """O `not enough observations` do `oneway.test` — o `aov` aceitaria."""
        with pytest.raises(ValueError, match="pelo menos 2 valores em cada grupo"):
            anova_de_um_fator([[30.0], [1.0, 2.0], [3.0, 4.0]])

    def test_a_anova_de_grupos_que_nao_variam_por_dentro(self):
        """O R devolveria F infinito; aqui é recusa, como no t."""
        assert sem_variacao_nos_grupos([[5.0, 5.0], [6.0, 6.0], [7.0, 7.0]])
        with pytest.raises(ValueError, match="não variam dentro dos grupos"):
            anova_de_um_fator([[5.0, 5.0], [6.0, 6.0], [7.0, 7.0]])

    def test_a_de_welch_com_um_grupo_que_nao_varia(self):
        """Onde o R devolve `NaN`; a clássica, sobre os mesmos grupos, roda."""
        with pytest.raises(ValueError, match="um grupo não varia"):
            anova_de_welch(VARIOS_GRUPOS["um_constante"])
        assert anova_de_um_fator(VARIOS_GRUPOS["um_constante"]).gl == (2.0, 6.0)

    def test_a_de_welch_com_um_valor_num_grupo(self):
        with pytest.raises(ValueError, match="pelo menos 2 valores em cada grupo"):
            anova_de_welch([[30.0], [1.0, 2.0], [3.0, 4.0]])

    def test_o_criterio_dos_grupos_para_cada_anova(self):
        """
        Um grupo constante não barra a clássica — a variância combinada é a dos outros —
        e barra a de Welch, que divide por ela.
        """
        grupos = VARIOS_GRUPOS["um_constante"]
        assert not sem_variacao_nos_grupos(grupos, variancias_iguais=True)
        assert sem_variacao_nos_grupos(grupos, variancias_iguais=False)
        base = 1e6
        quase = [[base, math.nextafter(base, math.inf)], [base, base], [base, base]]
        assert sem_variacao_nos_grupos(quase)

    def test_as_repetidas_com_uma_medida(self):
        with pytest.raises(ValueError, match="pelo menos 2 medidas"):
            anova_de_medidas_repetidas([[1.0, 2.0, 3.0]])

    def test_as_repetidas_com_tamanhos_diferentes(self):
        """Medidas de casos diferentes não são repetidas — quem chama tira os faltantes."""
        with pytest.raises(ValueError, match="os mesmos casos"):
            anova_de_medidas_repetidas([[1.0, 2.0, 3.0], [1.0, 2.0], [4.0, 5.0, 6.0]])

    def test_as_repetidas_com_um_caso(self):
        with pytest.raises(ValueError, match="pelo menos 2 casos"):
            anova_de_medidas_repetidas([[1.0], [2.0], [3.0]])

    def test_medidas_que_nao_variam_dentro_dos_casos(self):
        """
        Cada caso muda o mesmo tanto — o F é uma divisão por zero. O R devolve um F de
        10²³ feito de arredondamento; aqui é recusa.
        """
        aditivas = [[10.0, 12.0, 15.0, 11.0], [11.0, 13.0, 16.0, 12.0], [13.0, 15.0, 18.0, 14.0]]
        assert sem_variacao_entre_medidas(aditivas)
        with pytest.raises(ValueError, match="não variam dentro dos casos"):
            anova_de_medidas_repetidas(aditivas)
        iguais = [[10.0, 12.0, 15.0]] * 3
        assert sem_variacao_entre_medidas(iguais)
        assert not sem_variacao_entre_medidas(_medidas("pas"))

    def test_as_repetidas_com_valor_ausente(self):
        with pytest.raises(ValueError, match="ausente ou infinito"):
            anova_de_medidas_repetidas([[1.0, math.nan, 3.0], [1.0, 2.0, 3.0], [4.0, 5.0, 7.0]])

    def test_um_grupo_que_nao_varia_nao_basta(self):
        """
        A variância combinada é a do outro grupo, e o t existe — o `um_constante` das
        referências. E sai calado: o «Precision loss» que o `scipy` emite para o grupo
        constante não vai para o terminal, porque ali a conta está certa.
        """
        import warnings

        assert not sem_variacao_em_duas([5.0, 5.0, 5.0], [4.0, 6.0, 7.0])
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            assert t_de_student([5.0, 5.0, 5.0], [4.0, 6.0, 7.0]).gl == (4.0,)

    def test_o_criterio_de_duas_amostras_e_o_do_r(self):
        """O último bit de diferença não é variação, nem com dois grupos."""
        base = 1e6
        quase = [base, math.nextafter(base, math.inf), base]
        assert sem_variacao_em_duas(quase, [base, base])
        assert not sem_variacao_em_duas([base, base + 0.01, base], [base, base])

    def test_abaixo_do_minimo_a_pergunta_da_constante_nao_se_faz(self):
        """O tamanho barra antes, com a frase dele."""
        assert not sem_variacao_em_duas([1.0], [1.0])
        assert not sem_variacao_em_duas([1.0], [1.0, 1.0], variancias_iguais=False)

    def test_o_wilcoxon_sem_valor(self):
        """O `not enough (non-missing) 'x' observations` do R."""
        with pytest.raises(ValueError, match="pelo menos 1 valor"):
            wilcoxon_uma_amostra([], 0)

    def test_o_wilcoxon_com_um_valor_so_roda_como_no_r(self):
        """`wilcox.test(30, mu = 25)`: V = 1, p = 1 — o R aceita, e aqui também."""
        resultado = wilcoxon_uma_amostra([30.0], 25)
        assert (resultado.estatistica, resultado.p, resultado.exato) == (1.0, 1.0, True)

    def test_o_wilcoxon_com_todos_iguais_a_referencia(self):
        """Sem diferença nenhuma, não há posto: o R devolve `NaN`, e aqui é recusa."""
        with pytest.raises(ValueError, match="iguais à referência"):
            wilcoxon_uma_amostra([25.0, 25.0, 25.0], 25)

    def test_o_wilcoxon_com_valor_ausente_ou_referencia_infinita(self):
        with pytest.raises(ValueError, match="ausente ou infinito"):
            wilcoxon_uma_amostra([1.0, math.nan, 3.0], 0)
        with pytest.raises(ValueError, match="número finito"):
            wilcoxon_uma_amostra([1.0, 2.0, 3.0], math.inf)

    def test_o_mann_whitney_com_um_grupo_vazio(self):
        with pytest.raises(ValueError, match="pelo menos 1 valor em cada grupo"):
            mann_whitney([], [1.0, 2.0])
        with pytest.raises(ValueError, match="pelo menos 1 valor em cada grupo"):
            mann_whitney([1.0, 2.0], [])

    def test_o_kruskal_wallis_com_um_grupo_so(self):
        """O `all observations are in the same group` do R."""
        with pytest.raises(ValueError, match="pelo menos 2 grupos"):
            kruskal_wallis([[1.0, 2.0, 3.0]])

    def test_o_kruskal_wallis_com_um_grupo_vazio(self):
        with pytest.raises(ValueError, match="pelo menos 1 valor em cada grupo"):
            kruskal_wallis([[1.0, 2.0], [], [3.0]])

    def test_o_kruskal_wallis_com_todos_os_valores_iguais(self):
        """O R devolve `NaN`: os postos são todos o mesmo, e a correção dos empates é zero."""
        with pytest.raises(ValueError, match="todos os valores são iguais"):
            kruskal_wallis([[5.0, 5.0], [5.0], [5.0, 5.0, 5.0]])

    def test_o_friedman_com_uma_medida(self):
        with pytest.raises(ValueError, match="o Friedman precisa de pelo menos 2 medidas"):
            friedman([[1.0, 2.0, 3.0]])

    def test_o_friedman_com_um_caso_como_o_r(self):
        """O `friedman.test` para com erro numa matriz de uma linha — aqui, com a frase."""
        with pytest.raises(ValueError, match="pelo menos 2 casos"):
            friedman([[1.0], [2.0], [3.0]])

    def test_o_friedman_com_tamanhos_diferentes(self):
        with pytest.raises(ValueError, match="os mesmos casos"):
            friedman([[1.0, 2.0, 3.0], [1.0, 2.0], [4.0, 5.0, 6.0]])

    def test_o_friedman_com_cada_caso_empatado_inteiro(self):
        """
        Cada caso com o mesmo valor nas três medidas — mesmo que os casos difiram entre
        si: não há o que ordenar, o denominador é zero, e o R devolve `NaN`.
        """
        iguais = [[1.0, 5.0, 9.0], [1.0, 5.0, 9.0], [1.0, 5.0, 9.0]]
        assert medidas_iguais_em_cada_caso(iguais)
        with pytest.raises(ValueError, match="o mesmo valor em todas as medidas"):
            friedman(iguais)

    def test_um_caso_empatado_nao_basta(self):
        """
        Um caso empatado não ordena nada, e os outros ordenam: o Friedman roda — o
        qui-quadrado é 4, como o do `friedman.test` sobre a mesma matriz.
        """
        medidas = [[1.0, 5.0, 2.0], [1.0, 6.0, 3.0], [1.0, 7.0, 4.0]]
        assert not medidas_iguais_em_cada_caso(medidas)
        assert friedman(medidas).estatistica == pytest.approx(4.0, rel=1e-15)

    def test_o_pareado_com_vetores_de_tamanhos_diferentes(self):
        """O `'x' and 'y' must have the same length` do R: o i-ésimo de um é o par do outro."""
        with pytest.raises(ValueError, match="do mesmo tamanho"):
            t_pareado([1.0, 2.0, 3.0], [1.0, 2.0])
        with pytest.raises(ValueError, match="do mesmo tamanho"):
            wilcoxon_pareado([1.0, 2.0], [1.0, 2.0, 3.0])

    def test_o_t_pareado_com_um_par_como_o_r(self):
        """O `not enough 'x' observations` do R — que o Wilcoxon pareado aceitaria."""
        with pytest.raises(ValueError, match="pelo menos 2 pares"):
            t_pareado([1.0], [2.0])
        assert wilcoxon_pareado([1.0], [2.0]).p == 1.0

    def test_o_t_pareado_com_as_diferencas_constantes_como_o_r(self):
        """
        Cada par muda exatamente o mesmo tanto: o `data are essentially constant` do R. As
        duas medidas iguais em todos os pares também — ali o R devolve `NaN`.
        """
        with pytest.raises(ValueError, match="as diferenças não variam"):
            t_pareado([1.0, 2.0, 3.0, 4.0], [2.0, 3.0, 4.0, 5.0])
        with pytest.raises(ValueError, match="as diferenças não variam"):
            t_pareado([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])

    def test_o_t_pareado_feito_de_arredondamento_nao_sai(self):
        """
        Trinta casos que ganham exatamente 0,1 numa PAS em torno de 100, com uma casa: as
        diferenças são −0,10000000000000853 e −0,09999999999999432. O critério do R não
        as vê — o erro-padrão, perto de 4 × 10⁻¹⁶, passa de dez épsilons vezes 0,1 —, e o
        `t.test(x, y, paired = TRUE)` do R devolve t = −76472248066499,234, com p = 0.
        Aqui a barreira mede o resto também contra a escala das medidas — o maior valor
        delas —, e não só contra a da diferença.
        """
        x, y = _ganham_um_decimo()
        diferencas = [a - b for a, b in zip(x, y, strict=True)]
        assert sorted(set(diferencas)) == [-0.10000000000000853, -0.09999999999999432]
        assert not sem_variacao(diferencas)
        assert sem_variacao_nas_diferencas(x, y)
        with pytest.raises(ValueError, match="as diferenças não variam"):
            t_pareado(x, y)

    def test_a_escala_e_o_maior_valor_e_nao_a_maior_media(self):
        """
        Oito pessoas que ganham 0,1 kg numa variação de peso em torno de zero: a média
        das medidas é 4 × 10⁻¹⁶ e 0,1, e o resto do arredondamento é o de valores em
        torno de 48. A régua da maior média — a das medidas repetidas — não o vê, nem a
        do R, e o `t.test` do R devolve t = −109228335053769,33 e p = 1,4 × 10⁻⁹⁶; a do
        maior valor vê.
        """
        x = [-48.3, 31.7, -12.9, 45.1, -27.4, 18.6, -36.2, 29.4]
        y = [round(valor + 0.1, 1) for valor in x]
        assert not sem_variacao([a - b for a, b in zip(x, y, strict=True)])
        assert not sem_variacao_entre_medidas([x, y])
        assert sem_variacao_nas_diferencas(x, y)
        with pytest.raises(ValueError, match="as diferenças não variam"):
            t_pareado(x, y)

    def test_o_criterio_do_r_vale_mesmo_quando_a_escala_nao_ve(self):
        """
        Diferenças em torno de 1 que variam no décimo quarto algarismo, com valores em
        torno de 2: o desvio passa de dez épsilons vezes 2, e o erro-padrão, com cem
        pares, não passa de dez épsilons vezes 1. O R para com `data are essentially
        constant`, e aqui também — sem o critério dele, o t seria calculado.
        """
        x = [2.0 + passo * 1e-14 for passo in [-2, -1, 0, 1, 2] * 20]
        y = [1.0] * len(x)
        assert sem_variacao([a - b for a, b in zip(x, y, strict=True)])
        assert sem_variacao_nas_diferencas(x, y)
        with pytest.raises(ValueError, match="as diferenças não variam"):
            t_pareado(x, y)

    def test_as_diferencas_que_nao_variam_pelos_dois_criterios(self):
        """
        Basta um dos dois: o do R pega a diferença constante longe do zero; o da escala,
        o resto do arredondamento. Diferenças que variam de verdade não param em nenhum,
        e com menos de dois pares a pergunta responde que não — a barreira do tamanho vem
        antes, com a frase dela.
        """
        assert sem_variacao_nas_diferencas([1.0, 2.0, 3.0, 4.0], [2.0, 3.0, 4.0, 5.0])
        assert sem_variacao_nas_diferencas([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
        assert not sem_variacao_nas_diferencas(*PAREADOS["pas"])
        assert not sem_variacao_nas_diferencas(*PAREADOS["sem_diferenca"])
        assert not sem_variacao_nas_diferencas(*PAREADOS["arredondamento"])
        assert not sem_variacao_nas_diferencas([1.0], [2.0])
        with pytest.raises(ValueError, match="do mesmo tamanho"):
            sem_variacao_nas_diferencas([1.0, 2.0, 3.0], [1.0, 2.0])

    def test_o_wilcoxon_pareado_com_as_diferencas_constantes_roda_como_o_r(self):
        """
        `wilcox.test(1:4, 2:5, paired = TRUE, conf.int = TRUE)`: V = 0, p = 0,07186 — o R
        calcula o p, e devolve `NaN` no intervalo; aqui o intervalo e a estimativa saem
        `None`, como na uma amostra.
        """
        resultado = wilcoxon_pareado([1.0, 2.0, 3.0, 4.0], [2.0, 3.0, 4.0, 5.0])
        assert resultado.estatistica == 0
        assert resultado.p == pytest.approx(0.071860638225851606, rel=1e-12)
        assert (resultado.ic, resultado.estimativa, resultado.confianca_do_ic) == (
            None,
            None,
            None,
        )

    def test_o_wilcoxon_pareado_sem_par_ou_sem_diferenca(self):
        """Sem par, ou só com diferenças nulas, não há posto a somar: o R devolve `NaN`."""
        with pytest.raises(ValueError, match="pelo menos 1 par"):
            wilcoxon_pareado([], [])
        with pytest.raises(ValueError, match="todas as diferenças são nulas"):
            wilcoxon_pareado([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])

    def test_o_pareado_com_valor_ausente(self):
        with pytest.raises(ValueError, match="ausente ou infinito"):
            t_pareado([1.0, math.nan, 3.0], [1.0, 2.0, 4.0])
        with pytest.raises(ValueError, match="ausente ou infinito"):
            wilcoxon_pareado([1.0, 2.0, 3.0], [1.0, math.inf, 4.0])

    def test_as_perguntas_das_barreiras_respondem_com_um_caso_so(self):
        """
        Quem recusa o caso único é o teste, com a frase dele; as perguntas que vêm antes
        respondem, para a barreira de quem chama ser a que o teste daria.
        """
        assert medidas_iguais_em_cada_caso([[5.0], [5.0], [5.0]])
        assert not medidas_iguais_em_cada_caso([[5.0], [6.0], [7.0]])
        assert not sem_variacao_entre_medidas([[5.0], [6.0], [7.0]])


# ── O contrato ──────────────────────────────────────────────────────────────


class TestContrato:
    def test_o_resultado_tem_a_forma_do_htest(self):
        resultado = t_uma_amostra(_dados("imc15"), 25)
        assert isinstance(resultado, Resultado)
        assert resultado.metodo == T_DE_STUDENT == "t de Student"
        assert resultado.nome_da_estatistica == "t"
        assert resultado.nome_da_estimativa == "média"
        assert resultado.calculo_do_p == "t de Student com n − 1 graus de liberdade"

    def test_o_resultado_e_imutavel(self):
        resultado = t_uma_amostra(_dados("dois"), 25)
        with pytest.raises(FrozenInstanceError):
            resultado.p = 0.0  # type: ignore[misc]

    def test_o_minimo_e_o_do_r(self):
        assert MINIMO_T == 2
        assert t_uma_amostra([24.0, 27.0], 25).gl == (1.0,)
        assert MINIMO_STUDENT == 3
        assert t_de_student([24.0], [27.0, 28.0]).gl == (1.0,)

    def test_a_anova_nao_estima_nada(self):
        """O `oneway.test` não tem `estimate` nem `conf.int`: com k grupos, não há uma diferença."""
        resultado = anova_de_um_fator(VARIOS_GRUPOS["plantas"])
        assert resultado.metodo == ANOVA == "ANOVA"
        assert resultado.nome_da_estatistica == "F"
        assert (resultado.estimativa, resultado.ic, resultado.referencia) == (None, None, None)
        assert resultado.calculo_do_p == "F com k − 1 e N − k graus de liberdade"

    def test_as_repetidas_devolvem_o_epsilon(self):
        """
        O único campo fora do `htest`: o ε que corrigiu os gl, que já saem corrigidos.
        Nos outros testes ele fica `None`.
        """
        resultado = anova_de_medidas_repetidas(_medidas("pas"))
        assert resultado.metodo == ANOVA_DE_MEDIDAS_REPETIDAS == "ANOVA de medidas repetidas"
        assert resultado.nome_da_estatistica == "F"
        assert (resultado.estimativa, resultado.ic) == (None, None)
        assert "Greenhouse-Geisser" in resultado.calculo_do_p
        assert 0 < resultado.epsilon < 1
        assert anova_de_welch(VARIOS_GRUPOS["plantas"]).epsilon is None
        assert t_uma_amostra(_dados("imc15"), 25).epsilon is None

    def test_a_de_welch_tambem_nao_estima_nada(self):
        resultado = anova_de_welch(VARIOS_GRUPOS["plantas"])
        assert resultado.metodo == ANOVA_DE_WELCH == "ANOVA de Welch"
        assert (resultado.estimativa, resultado.ic) == (None, None)
        assert "graus de liberdade do denominador de Welch" in resultado.calculo_do_p

    def test_o_de_welch_estima_a_diferenca(self):
        resultado = t_de_welch(*DUAS_AMOSTRAS["grupos"])
        assert resultado.metodo == T_DE_WELCH == "t de Welch"
        assert resultado.nome_da_estimativa == "diferença de médias"
        assert resultado.referencia == 0.0
        assert "Welch-Satterthwaite" in resultado.calculo_do_p

    def test_o_de_student_estima_a_diferenca(self):
        resultado = t_de_student(*DUAS_AMOSTRAS["grupos"])
        assert resultado.metodo == T_DE_STUDENT
        assert resultado.nome_da_estimativa == "diferença de médias"
        assert resultado.calculo_do_p == "t de Student com n₁ + n₂ − 2 graus de liberdade"

    def test_os_testes_de_postos_tem_a_forma_do_htest(self):
        """
        O nome da estatística é o do R — V, W, o qui-quadrado —, a estimativa tem o nome
        dela, e o caminho do p está em `exato` e escrito em `calculo_do_p`.
        """
        wilcoxon = wilcoxon_uma_amostra(_dados("imc15"), 25)
        assert (wilcoxon.metodo, wilcoxon.nome_da_estatistica) == (WILCOXON, "V")
        assert wilcoxon.nome_da_estimativa == "pseudomediana"
        assert (wilcoxon.exato, wilcoxon.calculo_do_p, wilcoxon.gl) == (True, "exato", ())
        mann = mann_whitney(*DUAS_DE_POSTOS["grupos"])
        assert (mann.metodo, mann.nome_da_estatistica) == (MANN_WHITNEY, "W")
        assert mann.nome_da_estimativa == "diferença de locação"
        for resultado, metodo in (
            (kruskal_wallis(KRUSKAL["plantas"]), KRUSKAL_WALLIS),
            (friedman(_friedman("pas")), FRIEDMAN),
        ):
            assert (resultado.metodo, resultado.nome_da_estatistica) == (metodo, "χ²")
            assert (resultado.estimativa, resultado.ic, resultado.exato) == (None, None, None)
            assert "correção para empates" in resultado.calculo_do_p

    def test_o_pareado_tem_a_forma_do_htest(self):
        """
        O `Resultado` da uma amostra com dois nomes trocados, como o R troca o `method` e o
        nome do `estimate`: `t pareado` e a diferença média, `Wilcoxon pareado` e a
        pseudomediana das diferenças.
        """
        t = t_pareado(*PAREADOS["pas"])
        assert (t.metodo, t.nome_da_estatistica) == (T_PAREADO, "t")
        assert T_PAREADO == "t pareado"
        assert t.nome_da_estimativa == "diferença média"
        assert t.calculo_do_p == "t de Student com n − 1 graus de liberdade, sobre as diferenças"
        assert (t.referencia, t.confianca_do_ic) == (0.0, CONFIANCA)
        wilcoxon = wilcoxon_pareado(*PAREADOS["depressao"])
        assert (wilcoxon.metodo, wilcoxon.nome_da_estatistica) == (WILCOXON_PAREADO, "V")
        assert WILCOXON_PAREADO == "Wilcoxon pareado"
        assert wilcoxon.nome_da_estimativa == "pseudomediana das diferenças"
        assert (wilcoxon.exato, wilcoxon.calculo_do_p, wilcoxon.gl) == (True, "exato", ())

    def test_o_calculo_do_p_do_pareado_fala_das_diferencas(self):
        """
        A frase do caminho é a da uma amostra com as diferenças no lugar dos valores: o
        zero que fecha o exato é a diferença nula, e não o valor igual à referência.
        """
        assert wilcoxon_pareado(*PAREADOS["sono"]).calculo_do_p == (
            "aproximado pela normal, com correção de continuidade, porque há empates e "
            "diferenças nulas"
        )
        assert wilcoxon_pareado(*PAREADOS["cinquenta"]).calculo_do_p == (
            "aproximado pela normal, com correção de continuidade, porque há 50 diferenças "
            "ou mais"
        )
        assert wilcoxon_pareado(*PAREADOS["com_zero"]).calculo_do_p == (
            "aproximado pela normal, com correção de continuidade, porque há diferenças "
            "nulas"
        )

    def test_o_calculo_do_p_diz_por_que_saiu_aproximado(self):
        """O R escolhe o caminho em silêncio; a frase daqui diz o que o fechou."""
        assert wilcoxon_uma_amostra(_dados("sleep_dif"), 0).calculo_do_p == (
            "aproximado pela normal, com correção de continuidade, porque há empates e "
            "valores iguais à referência"
        )
        assert wilcoxon_uma_amostra(_irracionais(50), 5).calculo_do_p == (
            "aproximado pela normal, com correção de continuidade, porque há 50 valores "
            "ou mais"
        )
        assert mann_whitney(*DUAS_DE_POSTOS["cinquenta"]).calculo_do_p == (
            "aproximado pela normal, com correção de continuidade, porque há 50 valores "
            "ou mais num grupo"
        )
        assert mann_whitney(*DUAS_DE_POSTOS["sono"]).calculo_do_p == (
            "aproximado pela normal, com correção de continuidade, porque há empates"
        )

    def test_o_limite_do_exato_e_o_do_r(self):
        """O `exact <- (n < 50)`: 49 valores sem empate são exatos, 50 não."""
        assert LIMITE_DO_EXATO == 50
        assert wilcoxon_uma_amostra(_irracionais(49), 5).exato is True
        assert wilcoxon_uma_amostra(_irracionais(50), 5).exato is False

    def test_o_nivel_do_intervalo(self):
        """
        O t dá sempre o de 95%. Os testes de postos também, quando a distribuição o
        alcança; com quatro valores, o mais largo tem 88% — o R escreve o α alcançado em
        dois algarismos, 0,12, e avisa.
        """
        assert t_uma_amostra(_dados("imc15"), 25).confianca_do_ic == CONFIANCA
        assert t_de_welch(*DUAS_AMOSTRAS["grupos"]).confianca_do_ic == CONFIANCA
        assert wilcoxon_uma_amostra(_dados("imc15"), 25).confianca_do_ic == CONFIANCA
        assert wilcoxon_uma_amostra([1.2, 3.4, 2.2, 5.1], 0).confianca_do_ic == 0.88
        assert anova_de_welch(VARIOS_GRUPOS["plantas"]).confianca_do_ic is None

    def test_nenhum_nome_publico_comeca_com_test(self):
        """
        O `pytest` coleta como caso de teste qualquer objeto `test*` importado num
        arquivo de teste — a armadilha do `testar` da normalidade.
        """
        publicos = [nome for nome in dir(hipoteses) if not nome.startswith("_")]
        assert not [nome for nome in publicos if nome.lower().startswith("test")]

    def test_nao_importa_o_pandas(self):
        """A aritmética recebe números; quem abre o banco é a análise."""
        import ast
        import inspect

        arvore = ast.parse(inspect.getsource(hipoteses))
        importados = {
            alias.name.split(".")[0]
            for no in ast.walk(arvore)
            if isinstance(no, ast.Import)
            for alias in no.names
        } | {
            no.module.split(".")[0]
            for no in ast.walk(arvore)
            if isinstance(no, ast.ImportFrom) and no.module
        }
        assert "pandas" not in importados


# `p.adjust(p, "holm")` e `p.adjust(p, "BH")` no R 4.5.0, com os p impressos com
# dezessete algarismos — `sprintf("%.17g", ...)` —, que voltam ao mesmo `double`:
#
#     casos <- list(empates = c(0.01, 0.02, 0.02, 0.04, 1, 0.5),
#                   cummax = c(0.04, 0.001, 0.03, 0.011), com_um = c(1, 1, 0.3),
#                   dois = c(0.03, 0.02),
#                   decimais = c(0.1, 0.2, 0.3, 0.7, 0.07, 0.0123456789),
#                   pequenos = c(1e-300, 2.5e-8, 0.049999, 0.05, 0.051))
#
#     (caso, p, Holm, BH)
REFERENCIAS_DO_R_P_ADJUST = [
    (
        "empates",
        [
            0.01, 0.02, 0.02, 0.04, 1.0, 0.5
        ],
        [
            0.06, 0.1, 0.1, 0.12, 1.0, 1.0
        ],
        [
            0.04, 0.04, 0.04, 0.06, 1.0, 0.6
        ],
    ),
    (
        "cummax",
        [
            0.04, 0.001, 0.03, 0.011
        ],
        [
            0.06, 0.004, 0.06, 0.033
        ],
        [
            0.04, 0.004, 0.039999999999999994, 0.022
        ],
    ),
    (
        "com_um",
        [
            1.0, 1.0, 0.3
        ],
        [
            1.0, 1.0, 0.8999999999999999
        ],
        [
            1.0, 1.0, 0.8999999999999999
        ],
    ),
    (
        "dois",
        [
            0.03, 0.02
        ],
        [
            0.04, 0.04
        ],
        [
            0.03, 0.03
        ],
    ),
    (
        "decimais",
        [
            0.1, 0.2, 0.3, 0.7, 0.07, 0.0123456789
        ],
        [
            0.4, 0.6000000000000001, 0.6000000000000001, 0.7, 0.35000000000000003, 0.0740740734
        ],
        [
            0.2, 0.30000000000000004, 0.36, 0.7, 0.2, 0.0740740734
        ],
    ),
    (
        "pequenos",
        [
            1e-300, 2.5e-08, 0.049999, 0.05, 0.051
        ],
        [
            5e-300, 1e-07, 0.149997, 0.149997, 0.149997
        ],
        [
            5e-300, 6.25e-08, 0.051, 0.051, 0.051
        ],
    ),
]

# O exemplo da documentação do `p.adjust`, no R 4.5.0: 50 p de uma normal com semente,
# copiados, porque o gerador do Python não é o do R.
#
#     set.seed(123)
#     x <- rnorm(50, mean = c(rep(0, 25), rep(3, 25)))
#     p <- 2 * pnorm(sort(-abs(x)))
P_DA_DOCUMENTACAO = [
    2.3540535079793408e-07, 2.101590240724286e-05, 2.5768418740401113e-05, 9.814783323607358e-05,
    0.00010526095883054314, 0.0001241480728928015, 0.00013259880192358452, 0.0001568503312556776,
    0.00022545573276267595, 0.00037953803092710003, 0.0006114943153409418, 0.0016139537290707732,
    0.0033024296231373793, 0.0035383417761100746, 0.005236996580574576, 0.006831908931433102,
    0.007059225658932608, 0.00880512860101142, 0.009401039839672774, 0.01129798083228886,
    0.021150168138838837, 0.04922736403042035, 0.06053297750530709, 0.06262239467360387,
    0.07395152893216843, 0.08281103282403875, 0.08633331278958697, 0.11906543306177111,
    0.18907962539672907, 0.20584937780834683, 0.220921371984431, 0.285600042559897,
    0.304889487308354, 0.46606820025984125, 0.483080935233713, 0.4921754604884912,
    0.5319452860627729, 0.5751550464079549, 0.5783194623457439, 0.6185894340952126,
    0.6363620047513514, 0.6448587242866547, 0.6558414392844387, 0.6885884000579943,
    0.7189863623042438, 0.8179538530560941, 0.8274486566907979, 0.897129975905795,
    0.9118679524340925, 0.9437890217837834
]
HOLM_DA_DOCUMENTACAO = [
    1.1770267539896705e-05, 0.0010297792179549, 0.0012368840995392533, 0.004612948162095458,
    0.0048420041062049845, 0.005586663280176068, 0.005834347284637719, 0.006744564243994137,
    0.00946914077603239, 0.015561059268011102, 0.024459772613637673, 0.06294419543376015,
    0.12549232567922042, 0.13091864571607276, 0.18853187690068474, 0.23911681260015857,
    0.24001367240370866, 0.29056924383337684, 0.30083327486952877, 0.3502374058009547,
    0.6345050441651651, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0,
    1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0
]
BH_DA_DOCUMENTACAO = [
    1.1770267539896705e-05, 0.0004294736456733519, 0.0004294736456733519, 0.0009471342994541752,
    0.0009471342994541752, 0.0009471342994541752, 0.0009471342994541752, 0.0009803145703479851,
    0.0012525318486815331, 0.0018976901546355002, 0.0027795196151860994, 0.0067248072044615555,
    0.012636934914678839, 0.012636934914678839, 0.017456655268581922, 0.020762428408625317,
    0.020762428408625317, 0.024458690558365054, 0.02473957852545467, 0.02824495208072215,
    0.05035754318771152, 0.11188037279640989, 0.13046332223667473, 0.13046332223667473,
    0.14790305786433686, 0.15925198620007452, 0.1598765051659018, 0.21261684475316273,
    0.3259993541322915, 0.34308229634724474, 0.3563247935232758, 0.4462500664998391,
    0.46195376864902127, 0.6835770284562378, 0.6835770284562378, 0.6835770284562378,
    0.7188449811659093, 0.7414352081355692, 0.7414352081355692, 0.7626063247493474,
    0.7626063247493474, 0.7626063247493474, 0.7626063247493474, 0.7824868182477208,
    0.7988737358936043, 0.8802645283944659, 0.8802645283944659, 0.9304775024837678,
    0.9304775024837678, 0.9437890217837834
]


class TestAjustarP:
    """
    O `p.adjust` do R, até o último bit: `==`, sem tolerância. É o que faz a fórmula
    transcrita na mesma ordem de operações valer a pena.
    """

    @pytest.mark.parametrize(
        ("caso", "ps", "holm", "bh"),
        REFERENCIAS_DO_R_P_ADJUST,
        ids=[caso for caso, *_ in REFERENCIAS_DO_R_P_ADJUST],
    )
    def test_igual_ao_r(self, caso, ps, holm, bh):
        assert ajustar_p(ps, HOLM) == tuple(holm)
        assert ajustar_p(ps, BH) == tuple(bh)

    def test_o_exemplo_da_documentacao(self):
        assert ajustar_p(P_DA_DOCUMENTACAO) == tuple(HOLM_DA_DOCUMENTACAO)
        assert ajustar_p(P_DA_DOCUMENTACAO, BH) == tuple(BH_DA_DOCUMENTACAO)

    def test_o_holm_e_o_padrao(self):
        assert ajustar_p([0.01, 0.04]) == ajustar_p([0.01, 0.04], HOLM)

    def test_o_holm_e_monotono_na_ordem_dos_p(self):
        """
        O máximo acumulado: um p maior nunca sai com o ajustado menor — no `cummax`,
        o 0,03 multiplicado por 2 daria 0,06, abaixo do 0,033 do 0,011, e não pode.
        """
        ps = REFERENCIAS_DO_R_P_ADJUST[1][1]
        ajustados = ajustar_p(ps)
        pares = sorted(zip(ps, ajustados, strict=True))
        assert all(a[1] <= b[1] for a, b in itertools.pairwise(pares))

    def test_um_p_so_volta_como_veio(self):
        assert ajustar_p([0.03]) == (0.03,)
        assert ajustar_p([0.03], BH) == (0.03,)

    @pytest.mark.parametrize(
        "ps", [[], [0.1, float("nan")], [0.1, 1.2], [-0.01, 0.5]], ids=str
    )
    def test_recusa_o_que_nao_e_p(self, ps):
        with pytest.raises(ValueError):
            ajustar_p(ps)

    def test_recusa_o_ajuste_desconhecido(self):
        with pytest.raises(ValueError, match="Holm"):
            ajustar_p([0.01, 0.02], "bonferroni")


# ── Os pós-testes ────────────────────────────────────────────────────────────────

# Os grupos dos pós-testes: três da ANOVA; o ozônio por mês do `airquality`, sem os
# faltantes — o exemplo da documentação do `pairwise.t.test` e do `pairwise.wilcox.test`,
# cinco grupos e dez pares —; um grupo com dois valores; e quatro grupos sem empate, em
# que o Mann-Whitney de cada par é exato.
GRUPOS_DOS_POS_TESTES: dict[str, list[list[float]]] = {
    "plantas": VARIOS_GRUPOS["plantas"],
    "insetos": VARIOS_GRUPOS["insetos"],
    "tres": VARIOS_GRUPOS["tres"],
    "ozonio": [
        [41, 36, 12, 18, 28, 23, 19, 8, 7, 16, 11, 14, 18, 14, 34, 6, 30, 11, 1, 11, 4, 32,
         23, 45, 115, 37],
        [29, 71, 39, 23, 21, 37, 20, 12, 13],
        [135, 49, 32, 64, 40, 77, 97, 97, 85, 10, 27, 7, 48, 35, 61, 79, 63, 16, 80, 108, 20,
         52, 82, 50, 64, 59],
        [39, 9, 16, 78, 35, 66, 122, 89, 110, 44, 28, 65, 22, 59, 23, 31, 44, 21, 9, 45, 168,
         73, 76, 118, 84, 85],
        [96, 78, 73, 91, 47, 32, 20, 23, 21, 24, 44, 21, 28, 9, 13, 46, 18, 13, 24, 16, 13, 23,
         36, 7, 14, 30, 14, 18, 20],
    ],
    "dois_valores": [[3.1, 4.7], [5.2, 6.0, 5.5, 7.1], [8.3, 7.7, 9.0, 8.8, 7.9]],
    "sem_empates": [
        [1.1, 2.3, 3.5, 4.2], [5.6, 6.1, 7.4], [8.2, 9.9, 10.5, 11.3, 12.8], [2.9, 6.6, 9.1],
    ],
}


# As medidas dos pós-testes das medidas repetidas: três das de `REFERENCIAS_DO_R_REPETIDAS`,
# e o `um_par_constante`, em que a segunda medida é a primeira menos 3 em todo caso — o
# t pareado desse par para, e o Holm ajusta sobre os outros dois.
def _medidas_dos_pos_testes(caso: str) -> list[list[float]]:
    if caso == "um_par_constante":
        pas = _medidas("pas")
        return [pas[0], [valor - 3 for valor in pas[0]], pas[2]]
    return _medidas(caso)


# Os pós-testes no R 4.5.0: cada par pelo teste de dois grupos — o `t.test`, o
# `wilcox.test(conf.int = TRUE)`, pareados ou não —, e o p ajustado pelo `p.adjust(p,
# "holm")` sobre os pares que têm teste. É o que o `pairwise.t.test` e o
# `pairwise.wilcox.test` fazem (`pairwise.table`), com a estatística, a estimativa e o
# intervalo que eles não devolvem; os p ajustados dos `pairwise.*` são os mesmos:
#
#     pares <- function(k) combn(k, 2, simplify = FALSE)  # (1, 2), (1, 3), ..., (2, 3)
#     um <- function(g, fun) {
#       r <- lapply(pares(length(g)), function(ij) tryCatch(fun(g, ij[1], ij[2]),
#                                                           error = function(e) NULL))
#       ok <- !vapply(r, is.null, TRUE)
#       p_ajustado <- rep(NA, length(r))
#       p_ajustado[ok] <- p.adjust(vapply(r[ok], function(x) x$p.value, 0), "holm")
#     }
#     welch <- function(g, i, j) t.test(g[[i]], g[[j]])
#     mann_whitney <- function(g, i, j) wilcox.test(g[[i]], g[[j]], conf.int = TRUE)
#     t_pareado <- function(g, i, j) t.test(g[[i]], g[[j]], paired = TRUE)
#     wilcoxon_pareado <- function(g, i, j)
#       wilcox.test(g[[i]], g[[j]], paired = TRUE, conf.int = TRUE)
#
# impressos com `sprintf("%.17g", ...)`. Os índices contam do zero, e a estimativa é a do
# primeiro menos o segundo, como no R com `x = g[[i]]` e `y = g[[j]]`:
#
#     (caso, [(i, j, estatística, p, p ajustado, estimativa, limite inferior, superior)])
REFERENCIAS_DO_R_POS_TESTE_WELCH = [
    ("plantas", [
        (
            0, 1, 1.191260381848704, 0.25038250858754757, 0.25038250858754757, 0.37100000000000044,
            -0.2875162213468102, 1.0295162213468112,
        ),
        (
            0, 2, -2.1340204531240614, 0.04789925560196932, 0.09579851120393865,
            -0.4939999999999998, -0.9828721300353587, -0.005127869964640844,
        ),
        (
            1, 2, -3.0100985421243616, 0.009298404717269832, 0.027895214151809497,
            -0.8650000000000002, -1.4809144387938207, -0.24908556120617978,
        ),
    ]),
    ("insetos", [
        (
            0, 1, -0.45352438521873684, 0.6546567127986798, 1, -0.8333333333333339,
            -4.646181551938994, 2.979514885272327,
        ),
        (
            0, 2, 8.407339499090465, 5.278476544001228e-07, 6.862019507201597e-06,
            12.416666666666666, 9.263900730375486, 15.569432602957846,
        ),
        (
            0, 3, 6.214359489959841, 1.0120912536546062e-05, 8.595001359835701e-05,
            9.583333333333332, 6.3257951725257415, 12.840871494140924,
        ),
        (
            0, 4, 7.57979138301787, 2.6545482137996017e-06, 2.920003035179562e-05, 11,
            7.885546422871733, 14.114453577128266,
        ),
        (
            0, 5, -0.9619438590966518, 0.347275723553677, 1, -2.166666666666668, -6.857396372628882,
            2.5240630392955468,
        ),
        (
            1, 2, 9.753917079412915, 5.170528364930002e-08, 7.755792547395003e-07, 13.25,
            10.36268146980881, 16.13731853019119,
        ),
        (
            1, 3, 7.289021195232187, 9.743926270059415e-07, 1.1692711524071298e-05,
            10.416666666666668, 7.4113306217270125, 13.422002711606323,
        ),
        (
            1, 4, 8.89397045271091, 2.940308585281651e-07, 4.116432019394311e-06,
            11.833333333333334, 8.989322487192478, 14.677344179474188,
        ),
        (
            1, 5, -0.6125900134023213, 0.5472263295998245, 1, -1.333333333333334,
            -5.881042371560633, 3.2143757048939645,
        ),
        (
            2, 3, -3.07821536544563, 0.005729734577249992, 0.03437840746349995, -2.8333333333333335,
            -4.748222991487033, -0.9184436751796342,
        ),
        (
            2, 4, -1.8680395871105284, 0.07536351761423872, 0.3768175880711936, -1.4166666666666665,
            -2.9909888345120352, 0.15765550117870233,
        ),
        (
            2, 5, -7.748439687475623, 2.8763125175013146e-06, 2.920003035179562e-05,
            -14.583333333333334, -18.64308248879889, -10.52358417786778,
        ),
        (
            3, 4, 1.6122487000489365, 0.12291874101260412, 0.4916749640504165, 1.416666666666667,
            -0.41883626600113594, 3.2521695993344695,
        ),
        (
            3, 5, -6.076375289078413, 2.4699681001484447e-05, 0.00017289776701039114, -11.75,
            -15.884587978032451, -7.6154120219675505,
        ),
        (
            4, 5, -7.07111931253599, 9.550001510928557e-06, 8.595001359835701e-05,
            -13.166666666666668, -17.199050737310124, -9.134282596023214,
        ),
    ]),
    ("tres", [
        (
            0, 1, -2.9378999464179807, 0.008154030489417432, 0.016308060978834863,
            -3.4549999999999983, -5.908637029243204, -1.0013629707567926,
        ),
        (
            0, 2, -4.0588933972877195, 0.00102137327925873, 0.00306411983777619, -4.68,
            -7.136816284515265, -2.2231837154847347,
        ),
        (
            1, 2, -0.9848629892245307, 0.33822173194419425, 0.33822173194419425,
            -1.2250000000000014, -3.845138606373137, 1.3951386063731337,
        ),
    ]),
    ("ozonio", [
        (
            0, 1, -0.7801008967375195, 0.4460967571366977, 1, -5.829059829059826,
            -21.59841890048207, 9.94029924236242,
        ),
        (
            0, 2, -4.6819892342728355, 2.6466786037185045e-05, 0.00026466786037185043, -35.5,
            -50.772906105683326, -20.227093894316663,
        ),
        (
            0, 3, -4.074879662210763, 0.0002168565591924231, 0.001951709032731808,
            -36.34615384615384, -54.383578186011725, -18.308729506295954,
        ),
        (
            0, 4, -1.2527469709286825, 0.21580155372038204, 0.8632062148815282, -7.832891246684348,
            -20.37420133809677, 4.708418844728074,
        ),
        (
            1, 2, -3.4185984607269617, 0.0021816849959111558, 0.01527179497137809,
            -29.67094017094017, -47.553829614640215, -11.788050727240119,
        ),
        (
            1, 3, -3.092205734481542, 0.0042693182825209895, 0.02134659141260495,
            -30.517094017094017, -50.672654603099765, -10.361533431088265,
        ),
        (
            1, 4, -0.2655679295791137, 0.7936554828526854, 1, -2.0038314176245215,
            -17.881265118646624, 13.873602283397583,
        ),
        (
            2, 3, -0.08501813732216372, 0.9326032925284883, 1, -0.8461538461538467,
            -20.861207488918055, 19.16889979661036,
        ),
        (
            2, 4, 3.6145064310503416, 0.0007361031956477294, 0.005888825565181835,
            27.66710875331565, 12.264669508205062, 43.06954799842624,
        ),
        (
            3, 4, 3.174830507726517, 0.0028682899210320722, 0.01720973952619243, 28.513262599469495,
            10.367175441255325, 46.65934975768367,
        ),
    ]),
    ("dois_valores", [
        (
            0, 1, -2.271941801552531, 0.18381019367621926, 0.18381019367621926, -2.05,
            -7.112931504886619, 3.0129315048866196,
        ),
        (
            0, 2, -5.296986881767702, 0.08880281494220922, 0.17760562988441844, -4.4399999999999995,
            -11.663440430190366, 2.783440430190368,
        ),
        (
            1, 2, -4.911765462127504, 0.004301003397194084, 0.012903010191582253,
            -2.3899999999999997, -3.636773121102942, -1.1432268788970574,
        ),
    ]),
    ("sem_empates", [
        (
            0, 1, -4.1379231016501565, 0.009041256214491119, 0.036165024857964474,
            -3.5916666666666663, -5.823809525309532, -1.3595238080238021,
        ),
        (
            0, 2, -7.598789549918826, 0.00012719826149971836, 0.0007631895689983101,
            -7.765000000000001, -10.18194741516934, -5.348052584830661,
        ),
        (
            0, 3, -1.7784210844652986, 0.18813023063946377, 0.37626046127892754,
            -3.4249999999999994, -10.158908738869876, 3.308908738869876,
        ),
        (
            1, 2, -4.483626444843961, 0.004176260917111965, 0.020881304585559823,
            -4.173333333333335, -6.450908015526062, -1.895758651140608,
        ),
        (
            1, 3, 0.08869375827221794, 0.936313970171829, 0.936313970171829, 0.16666666666666696,
            -6.8625065986576494, 7.195839931990984,
        ),
        (
            2, 3, 2.219975470983535, 0.12170159924135372, 0.3651047977240612, 4.340000000000002,
            -2.238876538130146, 10.91887653813015,
        ),
    ]),
]


# O `mann_whitney`, sobre os mesmos grupos: o `wilcox.test(x, y, conf.int = TRUE)` de
# cada par — exato no `sem_empates`, aproximado onde há empate. Mesma forma.
REFERENCIAS_DO_R_POS_TESTE_MANN_WHITNEY = [
    ("plantas", [
        (
            0, 1, 67.5, 0.19859575863321524, 0.19859575863321524, 0.42139482498962516,
            -0.289973138548358, 1.0100553543703945,
        ),
        (
            0, 2, 25, 0.06301283855463422, 0.12602567710926843, -0.48999999999999977, -1,
            0.040000000000000036,
        ),
        (
            1, 2, 16, 0.00893069778518695, 0.026792093355560848, -0.9449999999999998, -1.5,
            -0.3100000000000005,
        ),
    ]),
    ("insetos", [
        (
            0, 1, 62, 0.5812159883741732, 1, -1.0000053251857688, -5.000016311554786,
            3.0000568332623914,
        ),
        (
            0, 2, 143.5, 3.8362545441263766e-05, 0.0005092504001213223, 12.000030841148718,
            9.00004888047676, 15.999960655292718,
        ),
        (
            0, 3, 140.5, 7.78353653260237e-05, 0.0006224735516383267, 9.000048712885611,
            6.999994190942606, 12.99999199372268,
        ),
        (
            0, 4, 144, 3.395002667475482e-05, 0.0005092504001213223, 10.999982692543451,
            7.999982210101962, 14.000034442325246,
        ),
        (
            0, 5, 58, 0.4342281144906477, 1, -1.9999791771108353, -6.999948286857462,
            3.0000333768516643,
        ),
        (
            1, 2, 143.5, 3.8362545441263766e-05, 0.0005092504001213223, 13.999967426142495,
            10.000007803042369, 16.000022849902606,
        ),
        (
            1, 3, 141, 6.916372795981408e-05, 0.0006224735516383267, 11.000067472378934,
            7.000008725526241, 13.999958377865644,
        ),
        (
            1, 4, 144, 3.395002667475482e-05, 0.0005092504001213223, 12.000033922309687,
            8.99998259557249, 15.000042471685862,
        ),
        (
            1, 5, 69.5, 0.9077525631313458, 1, -0.5072642936643592, -6.000043976128492,
            4.000051624530291,
        ),
        (
            2, 3, 20, 0.0026510815599861586, 0.015906489359916953, -2.999922264470289,
            -4.000018195912645, -1.000008574064573,
        ),
        (
            2, 4, 38.5, 0.05257345989239178, 0.2628672994619589, -1.999954584566965,
            -3.0000009174903473, 1.2405719969892231e-05,
        ),
        (
            2, 5, 0, 3.435580118062776e-05, 0.0005092504001213223, -13.000058516607808,
            -20.999970086036342, -9.999955852812175,
        ),
        (
            3, 4, 95.5, 0.17444508859141689, 0.6977803543656675, 1.0000557799490357,
            -8.815275125342258e-05, 2.999925315442327,
        ),
        (
            3, 5, 3, 6.993114536049588e-05, 0.0006224735516383267, -10.000027386914065,
            -17.999958696071175, -7.000049103957223,
        ),
        (
            4, 5, 0, 3.435580118062776e-05, 0.0005092504001213223, -11.999941284807313,
            -19.00002994363284, -8.000025892070454,
        ),
    ]),
    ("tres", [
        (
            0, 1, 24, 0.01689950915957108, 0.03379901831914216, -3.3000000000000007,
            -6.199999999999999, -0.8000000000000007,
        ),
        (
            0, 2, 6, 0.0013711778417660769, 0.004113533525298231, -4.5500000000000025,
            -7.300000000000001, -2.0000000000000036,
        ),
        (
            1, 2, 35, 0.34314519329999205, 0.34314519329999205, -1.549999999999999,
            -4.100000000000001, 1.6999999999999993,
        ),
    ]),
    ("ozonio", [
        (
            0, 1, 82, 0.19250164772724618, 0.5775049431817385, -6.000006382788688,
            -18.0000040700928, 4.999972502620113,
        ),
        (
            0, 2, 109.5, 2.9963895856001755e-05, 0.00029963895856001757, -37.00004936800042,
            -50.9999821007899, -21.000037972939353,
        ),
        (
            0, 3, 127.5, 0.00012080783076877442, 0.0010872704769189698, -31.99995872193243,
            -52.99998541627045, -14.999978983025168,
        ),
        (
            0, 4, 284, 0.11859308339648632, 0.47437233358594527, -5.999966822018861,
            -12.999998159320054, 1.9999454354949657,
        ),
        (
            1, 2, 51.5, 0.014136246947796655, 0.08481748168677994, -28.999991027372698,
            -50.99999235329202, -8.000019615496637,
        ),
        (
            1, 3, 57.5, 0.025907760918474045, 0.12953880459237022, -23.99993293411618,
            -53.000046195278905, -2.0000063292637265,
        ),
        (
            1, 4, 132.5, 0.9588687673817642, 1, 4.385758256751163e-06, -10.000053174353598,
            12.999963104728298,
        ),
        (
            2, 3, 348, 0.8619511229403937, 1, 1.9999310430776966, -18.000034054376815,
            20.999987506523226,
        ),
        (
            2, 4, 577.5, 0.0007442604206567091, 0.0059540833652536726, 30.000004524984107,
            13.000043348796623, 43.99992506925957,
        ),
        (
            3, 4, 552, 0.0032479550475068377, 0.022735685332547863, 23.00000783853966,
            7.999958078660796, 45.00006068853264,
        ),
    ]),
    ("dois_valores", [
        (0, 1, 0, 0.13333333333333333, 0.19047619047619047, -2.25, -3.9999999999999996, -0.5),
        (0, 2, 0, 0.09523809523809523, 0.19047619047619047, -4.449999999999999, -5.9, -3),
        (
            1, 2, 0, 0.015873015873015872, 0.047619047619047616, -2.45, -3.6000000000000005,
            -0.8000000000000007,
        ),
    ]),
    ("sem_empates", [
        (
            0, 1, 0, 0.05714285714285714, 0.22857142857142856, -3.55, -6.300000000000001,
            -1.3999999999999995,
        ),
        (
            0, 2, 0, 0.015873015873015872, 0.09523809523809523, -7.700000000000001, -10.5,
            -4.699999999999999,
        ),
        (
            0, 3, 2, 0.22857142857142856, 0.45714285714285713, -3.6999999999999997, -8,
            1.3000000000000003,
        ),
        (
            1, 2, 0, 0.03571428571428571, 0.17857142857142855, -4.300000000000001,
            -7.200000000000001, -0.7999999999999989,
        ),
        (1, 3, 4, 1, 1, -0.5, -3.5, 4.5),
        (
            2, 3, 14, 0.07142857142857142, 0.22857142857142856, 3.9000000000000004,
            -0.9000000000000004, 9.9,
        ),
    ]),
]

# O `t_combinado_dois_a_dois` — o `pairwise.t.test` com o padrão dele, `pool.sd = TRUE`.
# O `pairwise.t.test` só devolve o p; a estatística, a diferença e o intervalo vêm do
# `lm` com o segundo grupo do par como referência, que tem o mesmo DP combinado e os
# mesmos N − k graus de liberdade:
#
#     y <- unlist(g); h <- factor(rep(seq_along(g), lengths(g)))
#     m <- lm(y ~ relevel(h, ref = j))
#     summary(m)$coefficients[i, ]   # a diferença, o t e o p
#     confint(m)[i, ]                # o intervalo
#
# e os p ajustados conferem com o `pairwise.t.test(y, h)$p.value`. Mesma forma.
REFERENCIAS_DO_R_POS_TESTE_COMBINADO = [
    ("plantas", [
        (
            0, 1, 1.3307908011646825, 0.19438788005430138, 0.19438788005430138, 0.37100000000000016,
            -0.20101261155996314, 0.9430126115599635,
        ),
        (
            0, 2, -1.7719963767529725, 0.08768167506268325, 0.1753633501253665,
            -0.49399999999999994, -1.0660126115599633, 0.07801261155996336,
        ),
        (
            1, 2, -3.1027871779176555, 0.004459235938205471, 0.013377707814616415, -0.865,
            -1.4370126115599633, -0.2929873884400368,
        ),
    ]),
    ("insetos", [
        (
            0, 1, -0.5204723616405134, 0.6044760650323391, 1, -0.833333333333333,
            -4.030051939516378, 2.3633852728497113,
        ),
        (
            0, 2, 7.755038188443634, 7.266892831632434e-11, 8.720271397958922e-10,
            12.41666666666665, 9.219948060483603, 15.613385272849698,
        ),
        (
            0, 3, 5.985432158865895, 9.816909609356503e-08, 6.871836726549552e-07,
            9.583333333333321, 6.386614727150276, 12.780051939516367,
        ),
        (
            0, 4, 6.870235173654765, 2.7539219634309504e-09, 2.4785297670878554e-08,
            10.999999999999988, 7.80328139381694, 14.196718606183035,
        ),
        (
            0, 5, -1.3532281402653386, 0.1805997602258763, 0.9029988011293815, -2.1666666666666705,
            -5.363385272849713, 1.0300519395163716,
        ),
        (
            1, 2, 8.275510550084153, 8.5097762746113e-12, 1.191368678445582e-10, 13.250000000000036,
            10.053281393816977, 16.446718606183094,
        ),
        (
            1, 3, 6.505904520506412, 1.2128033376861585e-08, 9.702426701489268e-08,
            10.416666666666693, 7.219948060483636, 13.613385272849749,
        ),
        (
            1, 4, 7.390707535295285, 3.257986021700195e-10, 3.5837846238702144e-09,
            11.833333333333366, 8.63661472715031, 15.030051939516422,
        ),
        (
            1, 5, -0.8327557786248277, 0.4079858360431362, 1, -1.3333333333333461,
            -4.530051939516398, 1.8633852728497058,
        ),
        (
            2, 3, -1.7696060295777487, 0.08141204756334777, 0.48847228538008663, -2.833333333333341,
            -6.030051939516389, 0.36338527284970734,
        ),
        (
            2, 4, -0.8848030147888764, 0.37947501914629445, 1, -1.4166666666666743,
            -4.613385272849724, 1.7800519395163754,
        ),
        (
            2, 5, -9.108266328708993, 2.794342508077441e-13, 4.1915137621161615e-12,
            -14.583333333333348, -17.780051939516394, -11.386614727150302,
        ),
        (
            3, 4, 0.8848030147888669, 0.37947501914629955, 1, 1.416666666666658, -1.780051939516389,
            4.613385272849705,
        ),
        (
            3, 5, -7.338660299131244, 4.0356103577538676e-10, 4.035610357753867e-09,
            -11.749999999999998, -14.94671860618304, -8.553281393816956,
        ),
        (
            4, 5, -8.223463313920119, 1.0543873271388519e-11, 1.3707035252805075e-10,
            -13.166666666666679, -16.363385272849722, -9.969948060483633,
        ),
    ]),
    ("tres", [
        (
            0, 1, -2.9655074362475733, 0.0062516099035387785, 0.012503219807077557,
            -3.4550000000000005, -5.8455097481089435, -1.064490251891057,
        ),
        (
            0, 2, -3.6259872870276655, 0.0011797677585763675, 0.0035393032757291025,
            -4.6800000000000015, -7.328262681858233, -2.0317373181417704,
        ),
        (
            1, 2, -0.9863439622686113, 0.3327214223759217, 0.3327214223759217, -1.2249999999999996,
            -3.7732919537594816, 1.3232919537594823,
        ),
    ]),
    ("ozonio", [
        (
            0, 1, -0.5132940419607546, 0.6087657893473498, 1, -5.829059829059836,
            -28.33208974567986, 16.673970087560186,
        ),
        (
            0, 2, -4.3590698978625495, 2.9311512492368863e-05, 0.00026380361243131975,
            -35.500000000000036, -51.637759091831235, -19.362240908168836,
        ),
        (
            0, 3, -4.462969722080292, 1.9490607128184747e-05, 0.00019490607128184746,
            -36.346153846153875, -52.48391293798507, -20.20839475432268,
        ),
        (
            0, 4, -0.9876890266793233, 0.32545307134041424, 1, -7.8328912466843645,
            -23.547753401624657, 7.881970908255927,
        ),
        (
            1, 2, -2.612756989247451, 0.010225482708500561, 0.0511274135425028, -29.67094017094026,
            -52.1739700875603, -7.167910254320219,
        ),
        (
            1, 3, -2.6872674146933666, 0.008312221875621535, 0.04987333125372921,
            -30.51709401709409, -53.020123933714125, -8.014064100474059,
        ),
        (
            1, 4, -0.1788477334538108, 0.8583832975601369, 1, -2.0038314176245797,
            -24.205542601024163, 20.197879765775006,
        ),
        (
            2, 3, -0.1038998242177385, 0.9174363428227696, 1, -0.8461538461538165,
            -16.983912937985018, 15.291605245677383,
        ),
        (
            2, 4, 3.488686214960606, 0.0006969711633866046, 0.004878798143706232,
            27.667108753315677, 11.952246598375378, 43.38197090825598,
        ),
        (
            3, 4, 3.5953820495392375, 0.00048476354515018723, 0.003878108361201498,
            28.51326259946947, 12.798400444529195, 44.22812475440975,
        ),
    ]),
    ("dois_valores", [
        (
            0, 1, -3.114248416422857, 0.014352965530458719, 0.014352965530458719,
            -2.0500000000000007, -3.567961268676989, -0.5320387313230124,
        ),
        (
            0, 2, -6.9817448449901445, 0.00011471178221684272, 0.0003441353466505282, -4.44,
            -5.906489908701462, -2.9735100912985386,
        ),
        (
            1, 2, -4.687288306356572, 0.0015670175468193068, 0.0031340350936386136,
            -2.3900000000000006, -3.5658077427547723, -1.2141922572452288,
        ),
    ]),
    ("sem_empates", [
        (
            0, 1, -2.5186799903925494, 0.028542453523560385, 0.08562736057068115, -3.59166666666667,
            -6.730296847349956, -0.4530364859833842,
        ),
        (
            0, 2, -6.199698476032226, 6.718881318054052e-05, 0.0004031328790832431,
            -7.765000000000005, -10.521690480058563, -5.008309519941447,
        ),
        (
            0, 3, -2.401803888750204, 0.035120278322931714, 0.08562736057068115, -3.425000000000003,
            -6.563630180683289, -0.2863698193167177,
        ),
        (
            1, 2, -3.0606881000301946, 0.010838635348456135, 0.04357861392709421,
            -4.173333333333333, -7.174437802191765, -1.1722288644749015,
        ),
        (
            1, 3, 0.10932758226185714, 0.914911618166044, 0.914911618166044, 0.16666666666666827,
            -3.188670133306258, 3.5220034666395947,
        ),
        (
            2, 3, 3.1829200529068005, 0.008715722785418841, 0.04357861392709421, 4.34,
            1.3388955311415693, 7.341104468858431,
        ),
    ]),
]

# O `t_pareado`, sobre as medidas de `_medidas_dos_pos_testes`: o `t.test(x, y, paired =
# TRUE)` de cada par. No `um_par_constante`, o do primeiro par para com o `data are
# essentially constant` do R, e o Holm ajusta os outros dois — a linha de `None`.
REFERENCIAS_DO_R_POS_TESTE_T_PAREADO = [
    ("pas", [
        (
            0, 1, 5.9530246659825625, 0.00021453897703870372, 0.00042907795407740745, 4.7,
            2.9139938498983695, 6.486006150101632,
        ),
        (
            0, 2, 6.873175268204037, 7.28189574415532e-05, 0.0002184568723246596, 7.9,
            5.299885658557412, 10.500114341442588,
        ),
        (
            1, 2, 3.7481702853265455, 0.00456754978544772, 0.00456754978544772, 3.2,
            1.268683552267265, 5.131316447732734,
        ),
    ]),
    ("quatro", [
        (
            0, 1, 5.9530246659825625, 0.00021453897703870372, 0.00042907795407740745, 4.7,
            2.9139938498983695, 6.486006150101632,
        ),
        (
            0, 2, 6.873175268204037, 7.28189574415532e-05, 0.0002912758297662128, 7.9,
            5.299885658557412, 10.500114341442588,
        ),
        (
            0, 3, 11.565568048925678, 1.0534766889959385e-06, 6.320860133975631e-06, 11.1,
            8.92890521236503, 13.271094787634969,
        ),
        (
            1, 2, 3.7481702853265455, 0.00456754978544772, 0.00456754978544772, 3.2,
            1.268683552267265, 5.131316447732734,
        ),
        (
            1, 3, 8.91337623249849, 9.240368318307187e-06, 4.6201841591535936e-05, 6.4,
            4.775721447825582, 8.024278552174419,
        ),
        (
            2, 3, 6.531972647421809, 0.00010738957086648256, 0.00032216871259944767, 3.2,
            2.091773846632461, 4.3082261533675394,
        ),
    ]),
    ("vinte", [
        (
            0, 1, -18.49324200890693, 1.316105290250197e-13, 6.580526451250984e-13, -3,
            -3.3395333365669866, -2.6604666634330134,
        ),
        (
            0, 2, -19.142324086394822, 7.054308100485359e-14, 4.2325848602912155e-13, -4.5,
            -4.992030549808294, -4.007969450191705,
        ),
        (
            0, 3, -14.75319642429151, 7.36656191345493e-12, 2.946624765381972e-11, -8.8,
            -10.048448888572135, -7.551551111427866,
        ),
        (
            1, 2, -5.090097337879788, 6.503606552912502e-05, 6.503606552912502e-05, -1.5,
            -2.1167929360109636, -0.8832070639890366,
        ),
        (
            1, 3, -9.652565030177604, 9.274240638936574e-09, 2.7822721916809722e-08, -5.8,
            -7.057649078521134, -4.5423509214788655,
        ),
        (
            2, 3, -7.2902853313022185, 6.472979128036186e-07, 1.2945958256072371e-06, -4.3,
            -5.534520053050943, -3.065479946949057,
        ),
    ]),
    ("um_par_constante", [
        (0, 1, None, None, None, None, None, None),
        (
            0, 2, 6.873175268204037, 7.28189574415532e-05, 0.0001456379148831064, 7.9,
            5.299885658557412, 10.500114341442588,
        ),
        (
            1, 2, 4.263108710658201, 0.002101510225569482, 0.002101510225569482, 4.9,
            2.2998856585574132, 7.500114341442588,
        ),
    ]),
]

# O `wilcoxon_pareado`: o `wilcox.test(x, y, paired = TRUE, conf.int = TRUE)` de cada
# par, sobre o `pas`, o `quatro` e o `vinte`. Mesma forma.
REFERENCIAS_DO_R_POS_TESTE_WILCOXON_PAREADO = [
    ("pas", [
        (
            0, 1, 55, 0.005857099085284128, 0.017571297255852384, 4.500022280066098,
            2.500034010872856, 6.999980663254139,
        ),
        (
            0, 2, 55, 0.005857099085284128, 0.017571297255852384, 8.00005779323229,
            5.0000183647974445, 10.999983823383227,
        ),
        (
            1, 2, 52, 0.013063960833068171, 0.017571297255852384, 3.000049378908051,
            1.0000366222955617, 5.000013415936997,
        ),
    ]),
    ("quatro", [
        (
            0, 1, 55, 0.005857099085284128, 0.03268580666223897, 4.500022280066098,
            2.500034010872856, 6.999980663254139,
        ),
        (
            0, 2, 55, 0.005857099085284128, 0.03268580666223897, 8.00005779323229,
            5.0000183647974445, 10.999983823383227,
        ),
        (
            0, 3, 55, 0.005825024199461524, 0.03268580666223897, 11.00000822303591,
            8.500012212389366, 13.500039311745411,
        ),
        (
            1, 2, 52, 0.013063960833068171, 0.03268580666223897, 3.000049378908051,
            1.0000366222955617, 5.000013415936997,
        ),
        (
            1, 3, 55, 0.005729376404626987, 0.03268580666223897, 6.499942637908977,
            4.499990299110956, 8.499971429626063,
        ),
        (
            2, 3, 55, 0.005447634443706495, 0.03268580666223897, 3.0000167183516036,
            1.9999867143005934, 4.500059993181763,
        ),
    ]),
    ("vinte", [
        (
            0, 1, 0, 8.91507627029505e-05, 0.000534904576217703, -3, -3.2500085293734875,
            -2.749991470626512,
        ),
        (
            0, 2, 0, 9.2377306023683e-05, 0.000534904576217703, -4.5, -5.000039402453385,
            -3.9999605975466137,
        ),
        (
            0, 3, 0, 9.369244640463606e-05, 0.000534904576217703, -8.999988248415795,
            -10.000012241987267, -7.499948955938441,
        ),
        (
            1, 2, 0, 0.00029922027415523047, 0.000534904576217703, -1.750080621973047,
            -2.2500085975083595, -0.999925893074032,
        ),
        (
            1, 3, 0, 9.502174388150637e-05, 0.000534904576217703, -5.75, -7.249948826514974,
            -4.499995064722417,
        ),
        (
            2, 3, 0, 9.502174388150637e-05, 0.000534904576217703, -4.0816715480537615,
            -5.500002159961272, -2.7500650498826125,
        ),
    ]),
]

def _confere_os_pares(pares, linhas):
    """Cada par contra a linha do R: a mesma ordem, os mesmos números."""
    assert [(par.primeiro, par.segundo) for par in pares] == [(i, j) for i, j, *_ in linhas]
    for par, (_, _, estatistica, p, p_ajustado, estimativa, baixo, alto) in zip(
        pares, linhas, strict=True
    ):
        if estatistica is None:
            assert par.resultado is None
            assert par.p_ajustado is None
            assert par.motivo
            continue
        resultado = par.resultado
        assert resultado.estatistica == pytest.approx(estatistica, rel=1e-12, abs=1e-12)
        assert resultado.p == pytest.approx(p, rel=1e-12)
        assert par.p_ajustado == pytest.approx(p_ajustado, rel=1e-12)
        assert resultado.estimativa == pytest.approx(estimativa, rel=1e-12, abs=1e-12)
        assert resultado.ic == pytest.approx((baixo, alto), rel=1e-12, abs=1e-12)
        assert not par.motivo


class TestDoisADois:
    """
    O `dois_a_dois`: o teste de dois grupos par a par, e o Holm sobre a família — o
    `pairwise.t.test` e o `pairwise.wilcox.test` do R.
    """

    @pytest.mark.parametrize(
        ("caso", "linhas"),
        REFERENCIAS_DO_R_POS_TESTE_WELCH,
        ids=[caso for caso, _ in REFERENCIAS_DO_R_POS_TESTE_WELCH],
    )
    def test_o_t_de_welch_do_r(self, caso, linhas):
        _confere_os_pares(dois_a_dois(t_de_welch, GRUPOS_DOS_POS_TESTES[caso]), linhas)

    @pytest.mark.parametrize(
        ("caso", "linhas"),
        REFERENCIAS_DO_R_POS_TESTE_MANN_WHITNEY,
        ids=[caso for caso, _ in REFERENCIAS_DO_R_POS_TESTE_MANN_WHITNEY],
    )
    def test_o_mann_whitney_do_r(self, caso, linhas):
        _confere_os_pares(dois_a_dois(mann_whitney, GRUPOS_DOS_POS_TESTES[caso]), linhas)

    def test_o_mann_whitney_segue_a_escolha_do_exato(self):
        """
        A mesma escolha de quando ele roda sozinho: sem empate e com menos de 50 em cada
        grupo, exato; o `insetos` tem empates em todo par.
        """
        exatos = dois_a_dois(mann_whitney, GRUPOS_DOS_POS_TESTES["sem_empates"])
        aproximados = dois_a_dois(mann_whitney, GRUPOS_DOS_POS_TESTES["insetos"])
        assert all(par.resultado.exato for par in exatos)
        assert not any(par.resultado.exato for par in aproximados)

    def test_o_p_ajustado_e_o_do_pairwise_wilcox_test(self):
        """
        `pairwise.wilcox.test(weight, group)$p.value` no `PlantGrowth`: 0,19860,
        0,12603 e 0,02679.
        """
        pares = dois_a_dois(mann_whitney, GRUPOS_DOS_POS_TESTES["plantas"])
        assert [round(par.p_ajustado, 5) for par in pares] == [0.1986, 0.12603, 0.02679]

    def test_o_p_ajustado_e_o_do_pairwise_t_test(self):
        """
        `pairwise.t.test(weight, group, pool.sd = FALSE)$p.value` no `PlantGrowth`:
        0,25038 (trt1 × ctrl), 0,09580 (trt2 × ctrl) e 0,02790 (trt2 × trt1).
        """
        pares = dois_a_dois(t_de_welch, GRUPOS_DOS_POS_TESTES["plantas"])
        assert [round(par.p_ajustado, 5) for par in pares] == [0.25038, 0.0958, 0.0279]

    def test_o_sinal_e_o_do_primeiro_menos_o_segundo(self):
        pares = dois_a_dois(t_de_welch, [[1.0, 2.0, 3.0], [11.0, 12.0, 14.0], [5.0, 6.0, 8.0]])
        assert [par.resultado.estimativa < 0 for par in pares] == [True, True, False]

    def test_os_pares_na_ordem(self):
        pares = dois_a_dois(t_de_welch, GRUPOS_DOS_POS_TESTES["insetos"])
        assert [(par.primeiro, par.segundo) for par in pares] == list(
            itertools.combinations(range(6), 2)
        )

    def test_o_holm_e_o_padrao_e_o_bh_tambem_vale(self):
        grupos = GRUPOS_DOS_POS_TESTES["insetos"]
        crus = [par.resultado.p for par in dois_a_dois(t_de_welch, grupos)]
        assert [par.p_ajustado for par in dois_a_dois(t_de_welch, grupos)] == list(
            ajustar_p(crus, HOLM)
        )
        assert [par.p_ajustado for par in dois_a_dois(t_de_welch, grupos, BH)] == list(
            ajustar_p(crus, BH)
        )

    def test_o_par_sem_teste_sai_com_o_motivo_e_fora_da_familia(self):
        """
        Um grupo de um valor só: o t de Welch daquele par recusa, e o Holm ajusta sobre
        o par que sobra — que, sozinho, volta como veio.
        """
        pares = dois_a_dois(t_de_welch, [[1.0], [2.0, 3.0, 4.5], [7.0, 9.0, 8.5]])
        assert [par.resultado is None for par in pares] == [True, True, False]
        assert "2 valores" in pares[0].motivo
        assert pares[2].p_ajustado == pares[2].resultado.p

    def test_um_grupo_so_nao_tem_par(self):
        with pytest.raises(ValueError, match="2 grupos"):
            dois_a_dois(t_de_welch, [[1.0, 2.0, 3.0]])

    def test_o_par_e_imutavel(self):
        par = dois_a_dois(t_de_welch, GRUPOS_DOS_POS_TESTES["plantas"])[0]
        with pytest.raises(FrozenInstanceError):
            par.p_ajustado = 0.0


class TestTCombinadoDoisADois:
    """O pós-teste da ANOVA clássica: o t de cada par com o DP de todos os grupos."""

    @pytest.mark.parametrize(
        ("caso", "linhas"),
        REFERENCIAS_DO_R_POS_TESTE_COMBINADO,
        ids=[caso for caso, _ in REFERENCIAS_DO_R_POS_TESTE_COMBINADO],
    )
    def test_o_lm_do_r(self, caso, linhas):
        _confere_os_pares(t_combinado_dois_a_dois(GRUPOS_DOS_POS_TESTES[caso]), linhas)

    def test_o_p_ajustado_e_o_do_pairwise_t_test(self):
        """
        `pairwise.t.test(weight, group)$p.value` no `PlantGrowth`: 0,19439, 0,17536 e
        0,01338.
        """
        pares = t_combinado_dois_a_dois(GRUPOS_DOS_POS_TESTES["plantas"])
        assert [round(par.p_ajustado, 5) for par in pares] == [0.19439, 0.17536, 0.01338]

    def test_os_graus_de_liberdade_sao_os_da_anova(self):
        grupos = GRUPOS_DOS_POS_TESTES["insetos"]
        anova = anova_de_um_fator(grupos)
        assert {par.resultado.gl for par in t_combinado_dois_a_dois(grupos)} == {
            (anova.gl[1],)
        }

    def test_com_dois_grupos_e_o_t_de_student(self):
        """Com dois grupos, o DP combinado de todos é o dos dois: o `t.test(var.equal = TRUE)`."""
        x, y = DUAS_AMOSTRAS["grupos"]
        (par,) = t_combinado_dois_a_dois([x, y])
        student = t_de_student(x, y)
        assert par.resultado.estatistica == pytest.approx(student.estatistica, rel=1e-13)
        assert par.resultado.p == pytest.approx(student.p, rel=1e-12)
        assert par.resultado.ic == pytest.approx(student.ic, rel=1e-13)

    @pytest.mark.parametrize(
        "grupos",
        [[[1.0, 2.0, 3.0]], [[1.0], [2.0, 3.0], [4.0, 5.0]], [[5.0, 5.0], [6.0, 6.0], [7.0, 7.0]]],
        ids=["um_grupo", "um_valor", "sem_variacao"],
    )
    def test_as_barreiras_da_anova(self, grupos):
        with pytest.raises(ValueError):
            t_combinado_dois_a_dois(grupos)


class TestDoisADoisPareado:
    """As medidas repetidas: o par é pareado, os mesmos casos nas duas medidas."""

    @pytest.mark.parametrize(
        ("caso", "linhas"),
        REFERENCIAS_DO_R_POS_TESTE_T_PAREADO,
        ids=[caso for caso, _ in REFERENCIAS_DO_R_POS_TESTE_T_PAREADO],
    )
    def test_o_t_pareado_do_r(self, caso, linhas):
        _confere_os_pares(dois_a_dois(t_pareado, _medidas_dos_pos_testes(caso)), linhas)

    def test_o_p_ajustado_e_o_do_pairwise_t_test_pareado(self):
        """
        `pairwise.t.test(y, medida, paired = TRUE)$p.value` no `pas`: 0,00043, 0,00022
        e 0,00457.
        """
        pares = dois_a_dois(t_pareado, _medidas_dos_pos_testes("pas"))
        assert [round(par.p_ajustado, 5) for par in pares] == [0.00043, 0.00022, 0.00457]

    def test_o_par_constante_sai_com_o_motivo(self):
        primeiro, *_ = dois_a_dois(t_pareado, _medidas_dos_pos_testes("um_par_constante"))
        assert primeiro.resultado is None
        assert "não variam" in primeiro.motivo

    @pytest.mark.parametrize(
        ("caso", "linhas"),
        REFERENCIAS_DO_R_POS_TESTE_WILCOXON_PAREADO,
        ids=[caso for caso, _ in REFERENCIAS_DO_R_POS_TESTE_WILCOXON_PAREADO],
    )
    def test_o_wilcoxon_pareado_do_r(self, caso, linhas):
        _confere_os_pares(dois_a_dois(wilcoxon_pareado, _medidas_dos_pos_testes(caso)), linhas)

    def test_o_par_de_medidas_identicas_sai_com_o_motivo(self):
        """Todas as diferenças nulas: o R devolve `NaN`, e o par sai sem teste."""
        pas = _medidas_dos_pos_testes("pas")
        primeiro, *_ = dois_a_dois(wilcoxon_pareado, [pas[0], list(pas[0]), pas[2]])
        assert primeiro.resultado is None
        assert "nulas" in primeiro.motivo
