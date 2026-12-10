# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Abrir o banco de dados de um projeto.

Três fases diferentes precisam da mesma resposta para a mesma pergunta — *qual
arquivo é o banco deste projeto, agora?*. A Fase 4 diagnostica, a Fase 5 analisa
e a Fase 6 relata, e todas as três abrem o mesmo arquivo. Se cada uma decidisse
por conta própria, bastaria uma discordância para a descritiva ser feita sobre
uma versão e o relatório sobre outra — divergência que ninguém percebe, porque
os dois documentos saem bonitos.

Por isso a resposta mora aqui, sozinha, e as camadas de cima recebem um `Banco`
já aberto.

## O que este módulo decide

**Qual versão.** A vigente é a de maior número de sequência registrada em
`dados:` — a revisada quando existe, e o `00_redcap_*` enquanto ela não chegar.
A busca é pela ficha, não pela pasta: um arquivo largado à mão em
`1. Dados originais/` não vira banco por estar lá.

**Se dá para confiar nela.** A conferência reusa `dados.linha_do_tempo`, que é
onde a Fase 3 já respondia "este arquivo ainda é o que foi registrado?". Não há
uma segunda leitura de `sha256` neste módulo de propósito: duas implementações
da mesma conferência é como um comando passa a dizer "confere" enquanto o outro
diz "ALTERADO" sobre o mesmo arquivo.

    * **ausente** — a ficha registra e o disco não tem: recusa. Não há o que
      perfilar, e prosseguir produziria um relatório sobre um arquivo que não
      existe.
    * **alterado** — está lá com conteúdo diferente do registrado: abre, avisa
      e o aviso viaja dentro do `Banco` até o `perfil.md`. É diagnóstico, e
      diagnóstico não bloqueia; mas fica escrito no documento que você leva para
      a reunião que o banco perfilado não é o que a ficha descreve.

**Como ler.** `.xlsx` e `.csv`, que é o que o cliente manda. Formato fora dessa
lista é recusado com o que fazer — e não com o estouro do `pandas`.

## O que este módulo deliberadamente não faz

Não conserta nada. Vírgula decimal, número guardado como texto e data escrita à
mão continuam exatamente como estão no arquivo: quem lê passando `decimal=","`
não vê o problema, e o problema é justamente o produto da Fase 4. A leitura é
fiel ao que o cliente mandou, e é o `perfil.py` que aponta o que está torto.

**A exceção é o nome da coluna**, desde a 1.14.1. O espaço nas pontas (`Idade `) e
a quebra de linha do Alt+Enter do Excel (`Peso` e `(kg)` em duas linhas) não são
um dado que o cliente mandou: são acidentes do cabeçalho, invisíveis na tela, e
cada um quebrava uma coisa diferente. O espaço travava o projeto num laço entre o
`perfil` e a descritiva; a quebra de linha partia o comentário das tabelas, e o
relatório saía com tabelas de uma coluna só. O leitor tira o espaço das pontas e
troca a quebra por um espaço — `Idade`, `Peso (kg)` —, e o que ele trocou viaja na
`Leitura` até o `perfil.md`. Um nome que ficaria igual ao de outra coluna fica como
veio: renomear seria juntar duas variáveis, e o `perfil` já denuncia a colisão.

**E a vírgula decimal de um `.csv` que não é separado por vírgula**, também desde a
1.14.1. É o formato que o Excel em português salva — `;` entre campos, `70,5` na
célula —, e nele a vírgula não é defeito: é a convenção do arquivo. Até a 1.14.0 o
leitor entregava a coluna como texto, o perfil mandava o cliente "corrigir" um
arquivo certo, e toda análise recusava a coluna. A razão é a mesma da exceção das
datas na descritiva: exigir do cliente o conserto de um formato que o Excel dele
sempre escreve é exigir o impossível. A conversão tem três condições que a mantêm
honesta. É **da coluna inteira ou de nada**: um valor que não seja número à
brasileira — `não sei`, `12.5`, `70,5 kg` — deixa a coluna como veio, e o perfil
aponta o que está torto como sempre apontou. Só vale **quando a vírgula não separa
campos**: num `.csv` com `,`, um `"70,5"` entre aspas é outra história, e fica
texto. E **fica escrita**: as colunas convertidas viajam na `Leitura` até o
cabeçalho do `perfil.md` e o manifesto de cada análise.
"""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from .dados import ItemDaLinha, linha_do_tempo
from .ficha import Versao, versao_vigente
from .projeto import (
    EXTENSOES_DE_BANCO,
    PASTA_ANTIGAS,
    PASTA_DADOS,
    tamanho_legivel,
)

# O nome por onde este módulo é conhecido desde a Fase 4. A lista desceu para o
# `projeto.py` porque o `dados.py` passou a precisar dela para saber o que, na
# pasta, é candidato a versão do banco — e ele não pode importar este módulo.
EXTENSOES_SUPORTADAS = EXTENSOES_DE_BANCO

# Formato que aparece na prática, que a gente reconhece e mesmo assim não abre.
# A mensagem diz o que fazer, porque "formato não suportado" sozinho não ajuda
# ninguém que acabou de receber o arquivo do cliente.
_CONVERSAO = {
    ".xls": "Excel antigo. Abra no Excel e salve como `.xlsx`.",
    ".xlsm": "Planilha com macros. Abra no Excel e salve como `.xlsx`.",
    ".xlsb": "Planilha binária. Abra no Excel e salve como `.xlsx`.",
    ".ods": "Planilha do LibreOffice. Salve como `.xlsx`.",
    ".sav": "Banco do SPSS. Exporte como `.xlsx` ou `.csv`.",
    ".zsav": "Banco do SPSS comprimido. Exporte como `.xlsx` ou `.csv`.",
    ".dta": "Banco do Stata. Exporte como `.xlsx` ou `.csv`.",
    ".rdata": "Objeto do R. Exporte com `write.csv()`.",
    ".rds": "Objeto do R. Exporte com `write.csv()`.",
    ".json": "Exporte como `.csv` a tabela que interessa.",
    ".txt": "Se for uma tabela, renomeie para `.csv`.",
    ".pdf": "PDF não é banco de dados. Peça o arquivo original ao cliente.",
    ".docx": "Documento de texto não é banco de dados. Peça o arquivo original.",
}

_AMOSTRA_BYTES = 64 * 1024
_SEPARADORES = (";", ",", "\t", "|")
_CODIFICACOES = ("utf-8", "cp1252", "latin-1")

# Os formatos de data escritos à mão, na ordem em que são testados. Moram aqui, e
# não em quem os usa, porque este é o módulo que sabe como o arquivo do cliente
# chega — e porque a Fase 4, que denuncia a data escrita como texto, e a Fase 5,
# que precisa convertê-la para descrever o período, têm de dar exatamente a mesma
# resposta. Duas listas de formatos é como um comando lê `03/04` como 3 de abril
# e o outro como 4 de março.
FORMATOS_DATA: tuple[str, ...] = (
    "%d/%m/%Y",
    "%d/%m/%y",
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%Y/%m/%d",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
)

PROPORCAO_PARA_AFIRMAR = 0.9  # a partir daqui dá para afirmar "a coluna é isto"


class BancoError(RuntimeError):
    """
    Falha ao abrir o banco, já traduzida para o usuário.

    Erro próprio pelo mesmo motivo de `ConfigError`, `RedcapError`, `ProjetoError`
    e `FichaError`: a CLI captura esta classe e transforma em painel. Qualquer
    outra exceção é bug de verdade e deve subir com o traceback inteiro.
    """


class BancoNaoRegistradoError(BancoError):
    """
    O projeto existe, mas nenhuma versão do banco foi registrada na ficha.
    """


class BancoAusenteError(BancoError):
    """
    A ficha registra a versão vigente e ela não está no disco.
    """


class FormatoNaoSuportadoError(BancoError):
    """
    O arquivo existe e o FlatCap não abre esse formato.
    """


class BancoIlegivelError(BancoError):
    """
    O formato é suportado, mas o arquivo não abriu — corrompido, protegido por
    senha, ou não é o que a extensão diz.
    """


class BancoVazioError(BancoError):
    """
    O arquivo abriu e não tem linha nenhuma, ou não tem coluna nenhuma.
    """


class AbaInexistenteError(BancoError):
    """
    A planilha pedida em `--aba` não existe na pasta de trabalho.
    """


@dataclass(frozen=True)
class Leitura:
    """
    Como o arquivo foi lido. Vai inteiro para o cabeçalho do `perfil.md`.

    Registrar a planilha, o separador e a codificação não é preciosismo: são as
    três decisões que o leitor tomou sozinho, e a única forma de descobrir que
    ele tomou a errada é vê-las escritas. Um `perfil.md` de 800 linhas gerado a
    partir da aba "Dicionário" em vez da aba "Dados" parece perfeitamente
    normal até alguém reparar no cabeçalho.
    """

    caminho: Path
    aba: str | None = None
    abas: tuple[str, ...] = ()
    separador: str | None = None
    codificacao: str | None = None
    avisos: tuple[str, ...] = ()  # o que o leitor teve de relevar para abrir
    # Os nomes de coluna que o leitor limpou, como `(antes, depois)`. Ver o fim da
    # docstring do módulo e o `nome_de_coluna`.
    nomes_ajustados: tuple[tuple[str, str], ...] = ()
    # As colunas lidas com vírgula decimal. Ver o fim da docstring do módulo.
    virgula_decimal: tuple[str, ...] = ()

    @property
    def formato(self) -> str:
        return self.caminho.suffix.lower()

    @property
    def outras_abas(self) -> tuple[str, ...]:
        return tuple(nome for nome in self.abas if nome != self.aba)

    def descrever(self) -> str:
        """
        Uma linha dizendo de onde os dados vieram, com o que for pertinente.
        """
        partes = [f"`{self.caminho.name}`"]
        if self.aba:
            partes.append(f'planilha "{self.aba}"')
        if self.separador:
            legivel = {"\t": "tabulação"}.get(self.separador, f"`{self.separador}`")
            partes.append(f"separador {legivel}")
        if self.codificacao:
            partes.append(f"codificação {self.codificacao}")
        if self.virgula_decimal:
            partes.append(f"vírgula decimal em {len(self.virgula_decimal)} coluna(s)")
        return " · ".join(partes)


@dataclass(frozen=True)
class Banco:
    """
    O banco aberto, com a procedência junto.

    O `quadro` é o único objeto mutável que circula pelo FlatCap, e é assim
    porque um `DataFrame` copiado a cada camada custa memória à toa. As camadas
    de cima leem e não escrevem.
    """

    quadro: pd.DataFrame
    versao: Versao
    leitura: Leitura
    confere: bool | None
    avisos: tuple[str, ...] = ()

    @property
    def linhas(self) -> int:
        return int(self.quadro.shape[0])

    @property
    def colunas(self) -> int:
        return int(self.quadro.shape[1])

    @property
    def tamanho_legivel(self) -> str:
        return tamanho_legivel(self.versao.tamanho_bytes)


def caminho_da_versao(raiz: Path, versao: Versao) -> Path | None:
    """
    Onde está, no disco, o arquivo de uma versão registrada.
    """
    for pasta in (Path(raiz) / PASTA_DADOS, Path(raiz) / PASTA_ANTIGAS):
        candidato = pasta / versao.arquivo
        if candidato.is_file():
            return candidato
    return None


# `versao_vigente` desceu para o `ficha.py` na Fase 6 e continua acessível daqui
# como `banco.versao_vigente`, porque é deste módulo que os chamadores a importam
# desde a Fase 4. O motivo da mudança de casa está na docstring dela: responder
# "qual versão vale?" é ler a ficha, e o `relatorio.py` precisa dessa resposta sem
# carregar o `pandas`. Mesma manobra que a Fase 5 fez com `formato_de_data`, na
# direção contrária.


def abrir(raiz: Path, aba: str | None = None, conferir: bool = True) -> Banco:
    """
    Abre a versão vigente do banco de um projeto.

    Args:
        raiz: a pasta do projeto (a que tem o `projeto.yaml`).
        aba: nome da planilha, para `.xlsx` com mais de uma. Sem isso, a primeira.
        conferir: reler o `sha256` e comparar com o registrado.

    Raises:
        FichaAusenteError, FichaInvalidaError: a ficha do projeto não abre.
        BancoNaoRegistradoError: nenhuma versão em `dados:`.
        BancoAusenteError: a versão vigente não está no disco.
        FormatoNaoSuportadoError, BancoIlegivelError, BancoVazioError,
        AbaInexistenteError.
    """
    raiz = Path(raiz)
    tempo = linha_do_tempo(raiz, conferir=conferir)
    versao = versao_vigente(tempo.ficha)

    if versao is None:
        raise BancoNaoRegistradoError(_mensagem_sem_versao(tempo.nao_registrados))

    item = _item_da_versao(tempo.itens, versao)
    caminho = item.caminho if item is not None else caminho_da_versao(raiz, versao)

    if caminho is None:
        raise BancoAusenteError(
            f"A versão vigente do banco está registrada na ficha e não está no disco:\n"
            f"  {versao.arquivo}\n\n"
            "Alguém apagou ou renomeou o arquivo. O registro continua valendo como prova "
            "de que a versão existiu — não apague a entrada da ficha.\n"
            "Rode `flatcap dados listar` para ver a divergência inteira."
        )

    quadro, leitura = abrir_arquivo(caminho, aba=aba)

    avisos: list[str] = list(leitura.avisos)
    confere = item.confere if item is not None else None
    if confere is False:
        avisos.append(
            f"O arquivo `{versao.arquivo}` está no disco com conteúdo diferente do que "
            "foi registrado na ficha. Alguém o abriu e salvou por cima depois do "
            "registro. O perfil descreve o arquivo que está lá, não o que a ficha "
            "descreve — trate o arquivo alterado como versão nova e rode "
            "`flatcap dados adicionar`."
        )
    if leitura.outras_abas:
        quais = ", ".join(f'"{nome}"' for nome in leitura.outras_abas)
        avisos.append(
            f'A pasta de trabalho tem mais de uma planilha. Foi lida "{leitura.aba}"; '
            f"as outras ({quais}) ficaram de fora. Use `--aba` para escolher."
        )

    return Banco(
        quadro=quadro,
        versao=versao,
        leitura=leitura,
        confere=confere,
        avisos=tuple(avisos),
    )


def abrir_arquivo(caminho: Path, aba: str | None = None) -> tuple[pd.DataFrame, Leitura]:
    """
    Lê um arquivo solto, sem passar pela ficha. Devolve o quadro e como ele foi lido.
    """
    caminho = Path(caminho)
    extensao = caminho.suffix.lower()

    if extensao not in EXTENSOES_SUPORTADAS:
        raise FormatoNaoSuportadoError(_mensagem_formato(caminho))

    if extensao == ".xlsx":
        quadro, leitura = _ler_xlsx(caminho, aba)
    else:
        quadro, leitura = _ler_csv(caminho)

    ajustados = _limpar_nomes(quadro)
    virgula = _ler_virgula_decimal(quadro, leitura.separador)
    if ajustados or virgula:
        leitura = replace(leitura, nomes_ajustados=ajustados, virgula_decimal=virgula)

    if quadro.shape[1] == 0:
        raise BancoVazioError(
            f"O arquivo `{caminho.name}` abriu sem nenhuma coluna.\n"
            "Isso costuma ser uma planilha vazia ou uma aba de rascunho."
        )
    if quadro.shape[0] == 0:
        raise BancoVazioError(
            f"O arquivo `{caminho.name}` tem cabeçalho e nenhuma linha de dados.\n"
            "Confira se o cliente mandou o arquivo certo, ou se os dados estão em "
            "outra planilha da mesma pasta de trabalho."
        )

    return quadro, leitura


# A quebra de linha dentro de um nome de coluna, com os espaços em volta dela: o
# `\n` do Alt+Enter, o `\r\n` que alguns exportadores deixam, e os separadores de
# linha que o `str.splitlines` também reconhece — os que chegam colando do Word.
_QUEBRA_NO_NOME = re.compile(r"\s*[\n\r\v\f\x1c\x1d\x1e\x85  ]+\s*")


def nome_de_coluna(nome: str) -> str:
    """
    O nome de uma coluna como o FlatCap o usa: numa linha só e sem espaço nas pontas.

    `"Idade "` vira `Idade`; `"Peso\\n(kg)"` vira `Peso (kg)`. O espaço de dentro do
    nome fica: `pressão sistólica` é o nome que o cliente escolheu.
    """
    return _QUEBRA_NO_NOME.sub(" ", nome).strip()


def _limpar_nomes(quadro: pd.DataFrame) -> tuple[tuple[str, str], ...]:
    """
    Aplica o `nome_de_coluna` ao cabeçalho, no lugar, e devolve o que mudou.

    Três casos ficam como vieram: o nome que não é texto (o `2023` de um cabeçalho
    do Excel), o que ficaria vazio (um cabeçalho que é só um espaço, que o `perfil`
    denuncia como coluna sem nome), e o que ficaria igual ao de outra coluna — `Sexo`
    e `Sexo ` são duas colunas no arquivo, e renomear a segunda juntaria as duas
    numa variável só. Essa colisão é o `cabecalho_repetido` do `perfil`.
    """
    nomes = list(quadro.columns)
    ocupados = {str(nome) for nome in nomes}
    ajustados: list[tuple[str, str]] = []

    for posicao, nome in enumerate(nomes):
        if not isinstance(nome, str):
            continue
        limpo = nome_de_coluna(nome)
        if not limpo or limpo == nome or limpo in ocupados:
            continue
        ocupados.discard(nome)
        ocupados.add(limpo)
        nomes[posicao] = limpo
        ajustados.append((nome, limpo))

    if ajustados:
        quadro.columns = nomes
    return tuple(ajustados)


# Um número escrito à brasileira, inteiro numa célula: `70,5`, `-0,25`, `1.234,56`,
# `1,5E-05` — e o inteiro `70`, que divide a coluna com eles. O ponto só vale como
# separador de milhar, em grupos de três: `12.5` não casa, e a coluna fica como veio.
_NUMERO_PT_BR = re.compile(r"[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?(?:[eE][+-]?\d+)?")


def _ler_virgula_decimal(quadro: pd.DataFrame, separador: str | None) -> tuple[str, ...]:
    """
    Converte, no lugar, as colunas de texto que são inteiras números com vírgula
    decimal, e devolve os nomes delas. Ver o fim da docstring do módulo.

    Só num `.csv` cujo separador não é a vírgula — no `.xlsx` o número já vem número,
    e um `"22,5"` lá é uma célula de texto, que o perfil denuncia. A coluna precisa
    ter pelo menos uma vírgula, e todo valor preenchido precisa casar com
    `_NUMERO_PT_BR`; se um só não casa, nada muda.
    """
    if not separador or separador == ",":
        return ()

    lidas: list[str] = []
    for posicao in range(quadro.shape[1]):
        serie = quadro.iloc[:, posicao]
        if (
            pd.api.types.is_numeric_dtype(serie)
            or pd.api.types.is_bool_dtype(serie)
            or pd.api.types.is_datetime64_any_dtype(serie)
        ):
            continue
        preenchidos = serie.dropna()
        if preenchidos.empty or not all(isinstance(valor, str) for valor in preenchidos):
            continue
        textos = [valor.strip() for valor in preenchidos]
        if not any("," in texto for texto in textos):
            continue
        if not all(_NUMERO_PT_BR.fullmatch(texto) for texto in textos):
            continue
        numeros = serie.map(
            lambda valor: _numero_pt_br(valor) if isinstance(valor, str) else valor
        )
        quadro.isetitem(posicao, pd.to_numeric(numeros).astype("float64"))
        lidas.append(str(quadro.columns[posicao]))
    return tuple(lidas)


def _numero_pt_br(texto: str) -> float:
    return float(texto.strip().replace(".", "").replace(",", "."))


# Leitura por formato


def _ler_xlsx(caminho: Path, aba: str | None) -> tuple[pd.DataFrame, Leitura]:
    """
    Lê uma planilha. Sem `--aba`, lê a primeira e diz quais ficaram de fora.

    Ler a primeira é uma escolha, não a única possível: dava para chutar a de
    mais células, ou a que se chama "dados". Ficou a primeira porque é
    determinística e explicável — o aviso sobre as outras abas é o que impede
    que a escolha passe despercebida, e isso vale mais do que acertar sozinho na
    maioria das vezes e errar em silêncio no resto.

    O `except Exception` aqui é deliberado, e é a única exceção à regra da casa de
    que exceção não prevista é bug e deve subir com o traceback. Um arquivo
    corrompido, protegido por senha ou com a extensão trocada estoura em lugares
    diferentes de duas bibliotecas de terceiros — `BadZipFile`, `KeyError`,
    `InvalidFileException`, `struct.error` —, e a lista não é fechada nem
    documentada. O que interessa a quem acabou de receber o arquivo do cliente é
    sempre a mesma frase, e não o nome da exceção. O `try` cobre só as duas
    chamadas de leitura, para que bug daqui de dentro continue subindo inteiro.
    """
    try:
        with pd.ExcelFile(caminho, engine="openpyxl") as planilha:
            abas = tuple(str(nome) for nome in planilha.sheet_names)
            if aba is not None and aba not in abas:
                raise AbaInexistenteError(
                    f'A pasta de trabalho não tem a planilha "{aba}".\n'
                    f"Planilhas deste arquivo: {', '.join(abas)}"
                )
            escolhida = aba if aba is not None else abas[0]
            quadro = pd.read_excel(planilha, sheet_name=escolhida)
    except AbaInexistenteError:
        raise
    except Exception as erro:  # noqa: BLE001 - ver a justificativa acima
        raise BancoIlegivelError(_mensagem_ilegivel(caminho, erro)) from erro

    return quadro, Leitura(caminho=caminho, aba=str(escolhida), abas=abas)


def _ler_csv(caminho: Path) -> tuple[pd.DataFrame, Leitura]:
    """
    Lê um `.csv` descobrindo a codificação e o separador.

    Um `.csv` exportado do Excel em português vem com `;` e em cp1252. Um `.csv`
    exportado do R ou do Python vem com `,` e em UTF-8. Os dois chegam aqui com a
    mesma extensão e nenhuma marca que os distinga, então ou o leitor descobre,
    ou metade dos arquivos abre como uma coluna só de texto — o que produziria um
    perfil perfeitamente formatado e completamente errado.

    A ordem das codificações importa: UTF-8 primeiro porque é a única que **falha**
    quando o palpite está errado (byte inválido estoura), o que a torna um teste de
    verdade. `latin-1` fica por último porque decodifica qualquer byte sem
    reclamar: tentada antes, aceitaria um arquivo UTF-8 e devolveria "JosÃ©".
    """
    conteudo = caminho.read_bytes()

    codificacao, amostra = _decodificar(conteudo[:_AMOSTRA_BYTES])
    codificacao = _confirmar_no_arquivo_inteiro(conteudo, codificacao)
    separador = _separador(amostra)

    avisos: list[str] = []
    cortadas: list[list[str]] = []
    try:
        largura = len(
            pd.read_csv(
                caminho, sep=separador, encoding=codificacao, engine="python", nrows=0
            ).columns
        )

        def cortar(campos: list[str]) -> list[str]:
            cortadas.append(campos)
            return campos[:largura]

        quadro = pd.read_csv(
            caminho,
            sep=separador,
            encoding=codificacao,
            engine="python",  # o único que aceita uma função no `on_bad_lines`
            skip_blank_lines=True,
            # Sem isto, uma linha com mais campos do que o cabeçalho faz o
            # `pandas` promover a primeira coluna a índice — e a tabela inteira
            # anda uma casa para a esquerda sem que nada avise. Melhor perder o
            # campo sobrando, que fica avisado, do que deslocar tudo em silêncio.
            index_col=False,
            # A linha com campo a mais é cortada na largura do cabeçalho, e não
            # recusada. Até o pandas 3.0 o `index_col=False` cortava sozinho, com um
            # `ParserWarning`; desde o 3.1 ele recusa o arquivo inteiro, e um `;`
            # digitado num campo de texto travava o banco do cliente com a mensagem
            # de arquivo corrompido. Cortar aqui não depende da versão.
            on_bad_lines=cortar,
        )
        if cortadas:
            avisos.append(
                f"O arquivo `{caminho.name}` tem linha com mais campos do que o "
                f"cabeçalho, e o que sobrou foi descartado. Quase sempre é um "
                f"`{separador}` digitado dentro de um campo de texto. Confira o "
                "arquivo antes de confiar nas colunas da direita."
            )
    except pd.errors.EmptyDataError as erro:
        raise BancoVazioError(
            f"O arquivo `{caminho.name}` não tem nem a linha de cabeçalho — são "
            f"{caminho.stat().st_size} bytes.\n"
            "Download interrompido ou exportação que não chegou a escrever nada."
        ) from erro
    except Exception as erro:  # noqa: BLE001 - mesma justificativa do `.xlsx`
        raise BancoIlegivelError(_mensagem_ilegivel(caminho, erro)) from erro

    return quadro, Leitura(
        caminho=caminho,
        separador=separador,
        codificacao=codificacao,
        avisos=tuple(avisos),
    )


def _decodificar(bruto: bytes) -> tuple[str, str]:
    """
    Descobre a codificação da amostra. Devolve o nome e o texto decodificado.

    A amostra é um prefixo de 64 KiB cortado num byte qualquer, e é aí que mora
    a armadilha: quando o corte cai **dentro** de um caractere de dois bytes, o
    UTF-8 estrito falha na sequência truncada — e a falha é justamente o teste
    que decide a codificação. O palpite caía em cp1252 e o arquivo inteiro era
    lido em cp1252, entregando `SÃ£o Paulo` à tabela, ao `dicionario.csv` e ao
    documento do cliente.

    Recuar até a última linha inteira remove a única fonte de falso negativo
    sem enfraquecer o teste: um `.csv` é feito de linhas, e nenhum caractere
    atravessa um `\\n`.
    """
    if bruto.startswith(b"\xef\xbb\xbf"):
        bruto = bruto[3:]
        return "utf-8-sig", _ate_a_ultima_linha(bruto).decode("utf-8", errors="replace")

    amostra = _ate_a_ultima_linha(bruto)
    for nome in _CODIFICACOES:
        try:
            # `strict` de propósito: o erro é o que descarta o palpite.
            return nome, amostra.decode(nome)
        except UnicodeDecodeError:
            continue

    return "latin-1", amostra.decode("latin-1", errors="replace")


def _confirmar_no_arquivo_inteiro(conteudo: bytes, codificacao: str) -> str:
    """
    Confirma no arquivo inteiro a codificação que a amostra escolheu.

    A amostra decide pelos primeiros 64 KiB. Num `.csv` do Excel em cp1252 cujo
    primeiro acento só aparece depois deles — um banco grande de códigos, com o
    `Não` numa coluna de observação lá embaixo —, o UTF-8 passa no teste da
    amostra sem ter sido testado de verdade, e o `pandas` estourava no meio da
    leitura: "não consegui abrir" sobre um arquivo que abre no Excel. O arquivo já
    está na memória, e decodificá-lo inteiro custa uma passada.

    Só o palpite que pode estar errado é conferido: com BOM, o arquivo se declarou
    UTF-8; `latin-1` aceita qualquer byte.
    """
    if codificacao not in _CODIFICACOES or codificacao == "latin-1":
        return codificacao
    for nome in _CODIFICACOES[_CODIFICACOES.index(codificacao):]:
        try:
            conteudo.decode(nome)
        except UnicodeDecodeError:
            continue
        return nome
    return "latin-1"


def _ate_a_ultima_linha(bruto: bytes) -> bytes:
    """
    O prefixo cortado no último `\\n`, ou ele inteiro se não houver nenhum.

    Arquivo de uma linha só — cabeçalho sem dados, ou um `.csv` menor que a
    amostra e sem quebra final — devolve o que veio: não há o que recuar, e
    encurtar até zero seria pior do que arriscar o corte.
    """
    fim = bruto.rfind(b"\n")
    return bruto[: fim + 1] if fim > 0 else bruto


def _separador(amostra: str) -> str:
    """
    Descobre o separador pela primeira linha não vazia.

    O `csv.Sniffer` tem a primeira palavra porque entende aspas. Quando ele se
    recusa a decidir, a contagem no cabeçalho resolve.

    O caso que sobra é o cabeçalho **sem separador nenhum** — um arquivo de uma
    coluna só. Cair em `,` ali é o que quebrava: um `.csv` de uma coluna com
    `peso` no cabeçalho e `70,5` nas linhas era partido em duas colunas, e o
    `pandas`, vendo mais campos do que nomes, promovia a primeira metade a índice
    em silêncio. O que chegava à análise era a coluna `peso` valendo 5, 2, 0 — e
    nada na saída denunciava. Então, quando o cabeçalho não tem separador, o
    escolhido é um que também não apareça no resto da amostra: o arquivo tem uma
    coluna, e é assim que ele é lido.
    """
    # Só no `\n`: o `splitlines` partiria o cabeçalho num U+2028 colado num nome.
    linhas = [linha for linha in amostra.split("\n") if linha.strip()]
    cabecalho = linhas[0] if linhas else ""

    try:
        dialeto = csv.Sniffer().sniff(cabecalho, delimiters="".join(_SEPARADORES))
    except csv.Error:
        pass
    else:
        if dialeto.delimiter in _SEPARADORES:
            return dialeto.delimiter

    contagens = {separador: cabecalho.count(separador) for separador in _SEPARADORES}
    melhor = max(contagens, key=lambda separador: contagens[separador])
    if contagens[melhor]:
        return melhor

    corpo = "\n".join(linhas[1:8])
    for separador in _SEPARADORES:
        if separador not in corpo:
            return separador
    return ","


# Mensagens


def _item_da_versao(itens: tuple[ItemDaLinha, ...], versao: Versao) -> ItemDaLinha | None:
    for item in itens:
        if item.versao.arquivo == versao.arquivo:
            return item
    return None


def _mensagem_sem_versao(nao_registrados: tuple[Path, ...]) -> str:
    """
    O projeto existe e o banco não. Duas situações diferentes, dois caminhos.
    """
    if nao_registrados:
        quais = "\n".join(f"  {p.parent.name}/{p.name}" for p in nao_registrados)
        return (
            "Este projeto não tem nenhuma versão do banco registrada na ficha, mas há "
            f"arquivo na pasta:\n{quais}\n\n"
            "O perfil é sempre de uma versão registrada — é o que permite escrever no "
            "`perfil.md` qual arquivo foi lido e com qual `sha256`. Para registrar, mova "
            "o arquivo para fora da pasta e rode `flatcap dados adicionar`."
        )
    return (
        "Este projeto ainda não tem banco.\n"
        "O registro no REDCap não trouxe anexo e nenhuma versão foi adicionada depois. "
        "Assim que o cliente mandar o arquivo, rode `flatcap dados adicionar`."
    )


def _mensagem_formato(caminho: Path) -> str:
    extensao = caminho.suffix.lower()
    suportados = " e ".join(f"`{e}`" for e in EXTENSOES_SUPORTADAS)
    linhas = [
        f"O FlatCap abre {suportados}, e este arquivo é `{extensao or 'sem extensão'}`:",
        f"  {caminho.name}",
        "",
    ]
    if extensao in _CONVERSAO:
        linhas.append(_CONVERSAO[extensao])
        linhas.append(
            "Depois de converter, registre a versão convertida com "
            "`flatcap dados adicionar` — assim a conversão fica na cronologia."
        )
    else:
        linhas.append(
            "Converta para `.xlsx` ou `.csv` e registre a versão convertida com "
            "`flatcap dados adicionar`."
        )
    return "\n".join(linhas)


def formato_de_data(
    textos: list[str], proporcao: float = PROPORCAO_PARA_AFIRMAR
) -> tuple[str | None, int]:
    """
    Descobre se uma coluna de texto é uma data escrita à mão, e em que formato.

    Devolve o formato e quantos valores ele explica; `(None, 0)` quando nenhum
    formato explica a coluna inteira.

    Testa um formato por vez, explícito, em vez de deixar o `pandas` adivinhar: o
    palpite dele aceita formatos misturados na mesma coluna e inverte dia com mês
    sem avisar. Para a Fase 4 isso é o detector `data_como_texto`; para a Fase 5 é
    a diferença entre converter uma coluna e inventar datas — e por isso a
    exigência é que **um único** formato explique a coluna quase toda. Coluna com
    dois formatos misturados não é convertida por ninguém: é devolvida como
    indecidível, que é o que ela é.
    """
    if not textos:
        return None, 0

    candidatos = [texto for texto in textos if any(s in texto for s in "/-.")]
    if len(candidatos) / len(textos) < proporcao:
        return None, 0

    serie = pd.Series(textos, dtype="object")
    for formato in FORMATOS_DATA:
        convertidas = pd.to_datetime(serie, format=formato, errors="coerce")
        quantas = int(convertidas.notna().sum())
        if quantas / len(textos) >= proporcao:
            return formato, quantas
    return None, 0


# O ano de dois dígitos, e a data depois de hoje
#
# O `%d/%m/%y` continua no `FORMATOS_DATA`: sem ele, `21/01/45` vira «formato não
# reconhecido», e o cliente não entende por quê. O que ele não pode mais é virar
# um nascimento em 2045 sem aviso — o `strptime` lê `00` a `68` como 2000 a 2068 e
# `69` a `99` como 1969 a 1999, e nada no arquivo diz que o século está certo. A
# regra mora aqui, ao lado do `formato_de_data`, pelo motivo do comentário do
# `FORMATOS_DATA`: o perfil, que denuncia a coluna, e a descritiva, que a converte,
# têm de dar a mesma resposta para a mesma coluna.

LIMITE_EXEMPLOS_DE_DATA = 5


@dataclass(frozen=True)
class DiagnosticoDeDatas:
    """
    O que as datas convertidas de uma coluna afirmam, e o que elas só supõem.

    `dois_digitos` diz que o século foi escolhido pelo leitor, e não escrito por
    ninguém. `no_futuro` conta as datas depois da referência, e
    `exemplos_no_futuro` traz até cinco delas, distintas e como foram escritas — é
    o que o cliente procura na planilha.
    """

    dois_digitos: bool
    primeira: date | None
    ultima: date | None
    no_futuro: int
    exemplos_no_futuro: tuple[str, ...] = ()

    @property
    def seculo_impossivel(self) -> bool:
        """
        O ano de dois dígitos que cai depois da referência.

        É a única combinação que se recusa: o século lido não pode ser o certo, e
        nenhum outro dá para afirmar. Sem data no futuro o século continua um
        palpite — provável, e por isso convertido com aviso. E a data futura de
        quatro dígitos pode ser legítima, como a data prevista de um retorno.
        """
        return self.dois_digitos and self.no_futuro > 0


def diagnosticar_datas(
    valores: pd.Series, convertidas: pd.Series, formato: str | None, referencia: date
) -> DiagnosticoDeDatas:
    """
    Diagnostica as datas de uma coluna contra a data de referência.

    `valores` e `convertidas` são a mesma coluna, linha a linha: antes e depois da
    conversão. `formato` é o que o `formato_de_data` achou, ou `None` para a coluna
    que já era data no arquivo. A referência entra como argumento, e nunca como
    `date.today()` aqui dentro: é a data da rodada, a mesma que o manifesto e o
    `perfil.md` registram, e é o que deixa o teste afirmar com o relógio parado.

    Uma data igual à referência não está no futuro; a do dia seguinte está.
    """
    dois_digitos = formato is not None and "%y" in formato
    validas = convertidas.dropna()
    if validas.empty:
        return DiagnosticoDeDatas(dois_digitos, None, None, 0)

    futuras = convertidas.dt.normalize() > pd.Timestamp(referencia)
    exemplos: list[str] = []
    for valor in valores[futuras]:
        texto = _data_como_escrita(valor)
        if texto not in exemplos:
            exemplos.append(texto)
        if len(exemplos) == LIMITE_EXEMPLOS_DE_DATA:
            break

    return DiagnosticoDeDatas(
        dois_digitos=dois_digitos,
        primeira=validas.min().date(),
        ultima=validas.max().date(),
        no_futuro=int(futuras.sum()),
        exemplos_no_futuro=tuple(exemplos),
    )


def _data_como_escrita(valor: object) -> str:
    # A célula de data de verdade não tem um texto escrito por alguém: sai como a
    # data se lê, e não como `2045-01-21 00:00:00`.
    if isinstance(valor, (datetime, date)):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


# Como um valor do banco se escreve como texto
#
# Mora aqui pelo mesmo motivo dos `FORMATOS_DATA`: o perfil, que propõe as
# categorias do `dicionario.csv`, e as análises, que as conferem contra o banco,
# têm de escrever o mesmo valor do mesmo jeito. Até a 1.13.0 a escrita das
# análises morava na descritiva e o perfil fazia a dele com `str()`: numa coluna
# de código com uma célula vazia — que o `pandas` lê como `float64` —, o perfil
# propunha `1.0|2.0`, a dica mandava escrever `1.0=Feminino`, e a descritiva, que
# escreve `1`, saía com `Feminino 0` e `1 15` na mesma tabela.


# As casas de sempre, e o teto das que uma variável de escala pequena pode ganhar.
CASAS_DECIMAIS = 2
CASAS_NO_MAXIMO = 12


def casas_do_resumo(resumo: Mapping[str, float] | None, minimo: int = CASAS_DECIMAIS) -> int:
    """
    Quantas casas decimais mostram uma variável numérica: as `minimo` de sempre, ou
    mais quando a escala dela é pequena demais para elas.

    Até a 1.14.0 as estatísticas saíam sempre com duas casas, e uma concentração na
    casa de 0,003 virava `0` no resumo inteiro — mínimo, quartis, média e desvio —,
    as faixas saíam `[0 a 0)`, e a comparação imprimia "média 0 (0)" nos dois grupos
    e "diferença 0,00 (0,00 a 0,00)" ao lado de um p < 0,001.

    A escala é o menor entre o desvio padrão e a mediana, em valor absoluto — os dois
    que precisam aparecer: o desvio, para os números da tabela não saírem todos
    iguais, e a mediana, para o valor típico não sair zero. Enquanto ela for de 0,01
    para cima, as duas casas de sempre já a mostram, e nada muda — idade, peso, IMC e
    altura em metros continuam como sempre saíram. Abaixo disso, a variável ganha as
    casas que mostram dois algarismos da escala: 0,0006 pede cinco.

    `resumo` é o do `descritiva.resumo_numerico` e do `perfil`, com `desvio`,
    `mediana`, `minimo` e `maximo`; com desvio e mediana zerados, vale o maior valor
    em módulo. Todas as estatísticas de uma variável saem com as mesmas casas, e por
    isso a conta é por variável, e não por número.
    """
    if not resumo:
        return minimo

    def modulo(chave: str) -> float:
        valor = resumo.get(chave)
        if valor is None:
            return 0.0
        valor = abs(float(valor))
        return valor if math.isfinite(valor) else 0.0

    maior = max(modulo("minimo"), modulo("maximo"))
    # Um desvio de 1e-17 numa coluna de valores iguais é resto de ponto flutuante, e
    # não escala: contado, ele pediria doze casas para mostrar `0,3`.
    desvio = modulo("desvio")
    if desvio <= 1e-9 * maior:
        desvio = 0.0

    candidatos = [valor for valor in (desvio, modulo("mediana")) if valor > 0]
    if not candidatos:
        candidatos = [maior] if maior > 0 else []
    if not candidatos:
        return minimo

    escala = min(candidatos)
    if escala >= 10.0**-minimo:
        return minimo
    return min(CASAS_NO_MAXIMO, max(minimo, 1 - math.floor(math.log10(escala))))


def texto_de_numero(valor: float | None, casas: int) -> str:
    """
    Número no formato brasileiro, sem separador de milhar e sem zero à toa.

    É a conta do `descritiva.numero`, que desceu para cá junto com a
    `serie_de_texto`: as duas escrevem o mesmo número, e uma conta só é o que
    impede o `0,5` da tabela de virar `0.5` no dicionário.
    """
    if valor is None:
        return "—"
    valor = float(valor)
    if not math.isfinite(valor):
        return "—"

    texto = f"{round(valor, casas):.{casas}f}"
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto.replace(".", ",")


def serie_de_texto(serie: pd.Series) -> pd.Series:
    """
    Os valores preenchidos como texto, do jeito que eles devem aparecer na tabela.

    Um código lido como número (`1`, `2`) viraria `"1.0"` e `"2.0"` num
    `astype(str)` cru — e código como categórica é justamente o que o perfil
    sugere para essas colunas. Lógico vira Sim/Não, e data vira `dd/mm/aaaa`:
    os dois são o que se escreve em uma tabela em português, e o dicionário é
    quem decidiu que a coluna é categórica.

    Pública desde a 1.4.0, quando morava no `descritiva.py`, que continua a
    exportá-la com o mesmo nome. O `cruzamento.py` escreve a mesma categoria na
    tabela dele, e uma segunda conversão é como o `1` da tabela de frequência
    vira `1.0` no cruzamento da página seguinte — o `1.0` que o `pd.crosstab`
    imprime quando a coluna de código tem uma célula vazia. Desceu para cá na
    1.13.1, para o perfil propor as categorias com a mesma escrita.
    """
    preenchidos = serie.dropna()
    if preenchidos.empty:
        return preenchidos.astype("object")

    if pd.api.types.is_bool_dtype(preenchidos):
        return preenchidos.map(lambda valor: "Sim" if valor else "Não")

    if pd.api.types.is_datetime64_any_dtype(preenchidos):
        return preenchidos.dt.strftime("%d/%m/%Y")

    if pd.api.types.is_numeric_dtype(preenchidos):
        valores = preenchidos.astype("float64")
        if bool((valores % 1 == 0).all()):
            return valores.astype("int64").astype(str)
        return valores.map(lambda valor: texto_de_numero(valor, 4))

    return preenchidos.astype(str)


def _mensagem_ilegivel(caminho: Path, erro: Exception) -> str:
    return (
        f"Não consegui abrir `{caminho.name}`.\n\n"
        "As causas comuns são arquivo protegido por senha, download interrompido pela "
        "metade e arquivo com a extensão trocada (um `.csv` renomeado para `.xlsx` não "
        "vira planilha).\n"
        "Abra o arquivo no Excel para confirmar que ele abre lá.\n\n"
        f"Detalhe técnico: {type(erro).__name__}: {erro}"
    )
