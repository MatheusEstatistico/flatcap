# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Interface de linha de comando do FlatCap.

Esta camada não contém regras de negócio:
    ela lê argumentos, chama as camadas de baixo,
    formata a saída e escolhe o código de saída do processo.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import typer
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from . import __version__
from .config import Config, ConfigError, aviso_do_git, carregar, criar_env_da_conta
from .dados import (
    ArquivoOrigemError,
    DadosError,
    LinhaDoTempo,
    PlanoDados,
    VersaoDuplicadaError,
    executar_adicao,
    linha_do_tempo,
    preparar_adicao,
)
from .dicionario import DicionarioError
from .ficha import IMPLEMENTACAO, FichaError, ProjetoNaoEncontradoError, localizar_projeto
from .manifesto import (
    ANALISE_ASSOCIACAO,
    ANALISE_CARACTERIZACAO,
    ANALISE_COMPARACAO,
    ANALISE_CORRELACAO,
    ANALISE_CRUZAMENTO,
    ANALISE_DESCRITIVA,
    ANALISE_NORMALIDADE,
    ANALISE_REGRESSAO,
)
from .modelo import (
    ALUNO,
    CAMPO_ANEXO,
    CAMPOS_REDCAP,
    INDEFINIDO,
    Cliente,
    mais_recentes,
    normalizar_varios,
)
from .nomes import caminho_do_projeto, projetos_do_cliente, rotulo_do_projeto
from .painel import (
    LinhaDoPainel,
    Painel,
    TrocaDeStatus,
    executar_troca,
    montar_painel,
    painel_do_projeto,
    preparar_troca,
)
from .projeto import (
    ARQUIVO_DESENHO,
    ARQUIVO_HISTORICO,
    ARQUIVO_PROJETO,
    PASTA_AMOSTRAGEM,
    PASTA_ANALISES,
    PASTA_ANTIGAS,
    PASTA_ANTIGAS_DA_AMOSTRAGEM,
    PASTA_DADOS,
    STATUS,
    STATUS_AGUARDANDO_BANCO,
    STATUS_CALCULO_AMOSTRAL,
    STATUS_EM_ANDAMENTO,
    STATUS_FINALIZADO,
    STATUS_NAO_INICIADO,
    STATUS_PRONTO,
    CaminhoLongoError,
    ClienteIncompletoError,
    LayoutAntigoError,
    Plano,
    ProjetoExistenteError,
    RegistroNaoEncontradoError,
    executar,
    preparar,
    tamanho_legivel,
)
from .redcap import RedcapError, exportar_projeto, exportar_registros, tem_arquivo

if TYPE_CHECKING:  # só para as anotações: ver o comentário em `perfil`
    from .amostragem import Amostragem, PlanoAmostragem
    from .analises import Etapa, Feita, PlanoAnalises
    from .associacao import Associacao, PlanoAssociacao
    from .caracterizacao import Caracterizacao, PlanoCaracterizacao
    from .comparacao import Comparacao, PlanoComparacao
    from .correlacao import Correlacao, PlanoCorrelacao
    from .cruzamento import ParCruzado, PlanoCruzamento
    from .descritiva import Descritiva, PlanoDescritiva
    from .normalidade import Normalidade, PlanoNormalidade
    from .perfil import Achado, Perfil, PlanoPerfil
    from .regressao import PlanoRegressao, Regressao
    from .relatorio import PlanoRelatorio, Relatorio

app = typer.Typer(
    name="flatcap",
    help="Orquestrador de fluxo para atendimento estatístico.",
    no_args_is_help=True,
    add_completion=False,
)

dados_app = typer.Typer(
    name="dados",
    help="Versões do banco de dados de um projeto.",
    no_args_is_help=True,
)
app.add_typer(dados_app, name="dados")

console = Console()
erro_console = Console(stderr = True)

OK = "[green]OK[/green]"
FALHA = "[red]FALHA[/red]"
# O que funciona mas não devia ficar assim: o `doctor` segue e sai com código 0.
AVISO = "[yellow]AVISO[/yellow]"

# O aviso que a GPL pede que um programa mostre, no formato dos programas GNU. O
# titular dos direitos autorais é o mesmo do `NOTICE.md` e dos cabeçalhos SPDX.
_AVISO_DE_LICENCA = (
    "Copyright (C) 2026 Matheus Fernandes.\n"
    "Licença GPL-3.0-or-later: GNU GPL, versão 3 ou posterior "
    "<https://www.gnu.org/licenses/gpl-3.0.html>.\n"
    "Este é um software livre: você pode alterá-lo e redistribuí-lo.\n"
    "NÃO HÁ GARANTIA, na extensão permitida pela lei."
)


def _versao(valor: bool) -> None:
    if valor:
        console.print(f"flatcap {__version__}", highlight = False)
        console.print(Text(_AVISO_DE_LICENCA))
        raise typer.Exit()

def _plural(quantidade: int, singular: str, plural: str) -> str:
    """
    Devolve o substantivo já concordado com o número.
    """
    return singular if quantidade == 1 else plural

def _abortar(titulo: str, mensagem: str) -> typer.Exit:
    """
    Imprime o erro em um painel e devolve a exceção que encerra o comando.

    `Text(...)` em vez de uma string crua:
        impede que colchetes vindos da mensagem
        de erro sejam interpretados como marcação do rich.
    """
    erro_console.print(Panel(Text(mensagem), title=titulo, border_style="red"))
    return typer.Exit(code=1)

def _falha_na_escrita(onde: Path, erro: OSError) -> typer.Exit:
    """
    O painel da escrita que falhou no meio, depois do desfazer do `executar_*`.

    Diz que tudo foi desfeito só quando foi. A etapa que o desfazer não conseguiu
    voltar vem presa ao erro, como nota (`ficha.desfazer`), e é ela que sai no lugar
    da promessa: até a 1.18.1 o painel dizia "foi desfeito" mesmo com a rodada
    anterior ainda em `2. Versões antigas/`.
    """
    desfeito = _notas(erro) or (
        "O que já tinha sido feito foi desfeito, e o que tinha sido arquivado voltou ao "
        "lugar."
    )
    return _abortar(
        "Escrita em disco",
        f"Falhei ao escrever em {onde}.\n"
        f"Detalhe técnico: {erro}\n"
        f"{desfeito}\n"
        "Confira a pasta antes de rodar de novo.",
    )

def _nada_a_fazer(mensagem: str) -> None:
    """
    Painel amarelo e saída com código 0: houve uma recusa, mas nada deu errado.
    """
    console.print(Panel(Text(mensagem), title = "Nada para fazer", border_style = "yellow"))

def _configuracao(env: str | None, criar_root: bool = False) -> Config:
    """
    Carrega a configuração ou encerra o comando com a mensagem do `config.py`.
    """
    try:
        cfg = carregar(env_file = env, criar_root = criar_root)
    except ConfigError as erro:
        raise _abortar("Configuração", str(erro)) from erro
    if cfg.git is not None:
        erro_console.print(Text(aviso_do_git(cfg.git), style = "yellow"))
    return cfg

def _rodada_escrita(frase: str, plano: Any, resultado: Any) -> None:
    """
    O que o comando de uma análise diz depois de escrevê-la.

    As seis análises diziam a mesma coisa com seis cópias das mesmas linhas, e o
    `analisar` diz o mesmo depois de cada uma do lote. Uma função só é o que impede
    a sétima cópia — e a primeira a divergir das outras.
    """
    for aviso in resultado.avisos:
        erro_console.print(Text(aviso, style = "yellow"))

    if resultado.arquivado is not None:
        console.print(
            Text(
                f"\nRodada anterior arquivada em {PASTA_ANTIGAS}/{resultado.arquivado[1].name}/",
                style = "dim",
            )
        )

    quantos = len(plano.arquivos)
    console.print(
        f"\n[green]{frase}[/green] {quantos} "
        f"{_plural(quantos, 'arquivo', 'arquivos')} em "
        f"{PASTA_ANALISES}/{plano.pasta.name}"
    )

@app.callback()
def principal(
    _: bool = typer.Option(
        False, "--version", "-V", callback = _versao, is_eager = True,
        help = "Mostra a versão e sai."
    ),
) -> None:
    """
    Ponto de entrada. Existe para hospedar as opções globais.
    """

@app.command()
def doctor(
    criar_root: bool = typer.Option(
        False, "--criar-root",
        help = "Cria a pasta FLATCAP_ROOT se ela ainda não existir."
    ),
    criar_env: bool = typer.Option(
        False, "--criar-env",
        help = "Cria o .env da sua conta, com as três chaves em branco, e sai."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Testar as credenciais, a conexão com o REDCap e a pasta de dados.
    Responde se o problema está na configuração, na rede ou no token.
    """
    if criar_env:
        # Como o `--criar-root`, não simula: criar é o pedido. E não sobrescreve
        # nunca — o arquivo guarda o token, e um token perdido se pede de novo.
        _criar_env_da_conta()
        return

    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("Verificação", no_wrap = True)
    tabela.add_column("Resultado")
    tabela.add_column("Detalhe", overflow = "fold")

    # 1. Configuração
    cfg = _configuracao(env, criar_root = criar_root)

    tabela.add_row("Arquivo .env", OK, cfg.origem_env or "(variáveis do ambiente do sistema)")
    tabela.add_row("REDCAP_API_URL", OK, cfg.api_url)
    tabela.add_row("REDCAP_TOKEN", OK, cfg.token_mascarado)
    tabela.add_row("FLATCAP_ROOT", OK, str(cfg.root))
    if cfg.git is None:
        tabela.add_row("Fora de repositório Git", OK, "nenhum .git no FLATCAP_ROOT nem acima")
    else:
        tabela.add_row(
            "Fora de repositório Git", AVISO,
            f"{cfg.git} — mova a pasta para fora do repositório",
        )
    tabela.add_row("Leitura do projeto.yaml", OK, IMPLEMENTACAO)

    instaladas, faltando = _bibliotecas()
    linha = " · ".join(f"{nome} {versao}" for nome, versao in instaladas)
    if faltando:
        quais = ", ".join(f"`{nome}`" for nome in faltando)
        tabela.add_row(
            "Leitura de bancos", FALHA, f"falta {quais} — instaladas: {linha or '(nenhuma)'}"
        )
    else:
        tabela.add_row("Leitura de bancos", OK, linha)

    # 2. Conexão com o REDCap
    try:
        projeto = exportar_projeto(cfg)
    except RedcapError as e:
        tabela.add_row("Conexão REDCap", FALHA, "ver detalhe abaixo")
        console.print(tabela)
        raise _abortar("Conexão com o REDCap", str(e)) from e

    titulo = projeto.get("project_title", "(sem título)")
    tabela.add_row("Conexão REDCap", OK, f"{titulo} (id {projeto.get('project_id', '?')})")

    console.print(tabela)

    # A instalação incompleta é diagnosticada **depois** da tabela inteira, e não
    # no lugar dela: saber que a rede está de pé faz parte do diagnóstico mesmo
    # quando falta biblioteca. O `doctor` é o comando que responde "o que está
    # errado?" — ele não pode morrer no meio do próprio diagnóstico.
    if faltando:
        # O `uv tool upgrade --reinstall` reinstala da origem guardada na instalação — o
        # repositório. O `uv tool install --reinstall flatcap` procura o nome no PyPI, onde
        # o FlatCap não está: falha, ou instala o pacote de quem registrar o nome. O
        # `pipx reinstall` já usa a origem guardada.
        quais = ", ".join(f"`{nome}`" for nome in faltando)
        raise _abortar(
            "Instalação incompleta",
            f"Falta {quais}. Sem isso o FlatCap não abre o banco, não desenha os "
            "gráficos ou não escreve o relatório. Reinstale do jeito que instalou:\n\n"
            "    pipx reinstall flatcap               (pelo pipx)\n"
            "    uv tool upgrade --reinstall flatcap  (pelo uv)\n"
            '    pip install -e ".[dev]"              (num clone, com o .venv ativado)'
        )

    console.print(f"\n[green]Tudo certo.[/green] Projeto conectado: [bold]{titulo}[/bold]")

def _criar_env_da_conta() -> None:
    """
    O `doctor --criar-env`: o `.env` de quem instalou o FlatCap por um pacote.
    """
    from .config import arquivo_env_da_conta

    try:
        caminho = criar_env_da_conta()
    except OSError as erro:
        raise _abortar(
            "Escrita em disco",
            f"Falhei ao criar {arquivo_env_da_conta()}.\nDetalhe técnico: {erro}",
        ) from erro

    if caminho is None:
        _nada_a_fazer(
            f"O .env da sua conta já existe:\n    {arquivo_env_da_conta()}\n"
            "Edite-o à mão; o FlatCap nunca o sobrescreve."
        )
        return

    console.print(f"[green].env criado.[/green] {caminho}")
    console.print(
        Text(
            "Abra o arquivo, preencha as três chaves e rode `flatcap doctor`. Ele vale "
            "para todo comando rodado de uma pasta sem .env próprio.",
            style = "dim",
        )
    )


# As bibliotecas que abrem o banco, calculam, desenham e escrevem o documento.
# A ordem é a do fluxo: ler, calcular, desenhar, entregar.
#
# O `scipy` entrou na Fase 7 e é a primeira dependência nova desde a Fase 6. Ele
# está aqui pelo mesmo motivo que os outros quatro: uma biblioteca que falta
# precisa sair como `FALHA` nesta tabela, e não como `ModuleNotFoundError` no meio
# de um comando — foi assim que o `matplotlib` derrubou o `doctor` na Fase 5, no
# comando que existe justamente para responder "o que está errado?".
_BIBLIOTECAS = ("pandas", "openpyxl", "scipy", "matplotlib", "docx")

# `import docx` é o pacote `python-docx`, e o nome de instalação não é o nome de
# import. Quem lê "falta `docx`" no terminal vai procurar por `docx` no pip e
# instalar outro pacote — que existe, e não é este.
_NOME_NO_PIP = {"docx": "python-docx"}


def _bibliotecas() -> tuple[list[tuple[str, str]], list[str]]:
    """
    Quais versões abrem o banco, desenham os gráficos e escrevem o documento hoje.

    Registrar isso no `doctor` é barato e evita a pergunta mais difícil de
    responder da Fase 5: um gráfico saiu diferente do que saía antes — mudaram os
    dados ou mudou a biblioteca? A resposta completa está no `manifesto.json` de
    cada rodada; esta linha é a de agora, para comparar com ela.

    Cada import é tentado por si, e a falta de uma não esconde as outras. Foi um
    defeito real: numa máquina sem `matplotlib` o comando estourava com
    `ModuleNotFoundError` em vez de dizer o que faltava — e escapou dos testes
    porque a máquina que os roda é a única em que ele nunca falha.
    """
    import importlib

    instaladas: list[tuple[str, str]] = []
    faltando: list[str] = []
    for nome in _BIBLIOTECAS:
        try:
            modulo = importlib.import_module(nome)
        except ImportError:
            faltando.append(_NOME_NO_PIP.get(nome, nome))
            continue
        instaladas.append(
            (_NOME_NO_PIP.get(nome, nome), getattr(modulo, "__version__", "?"))
        )
    return instaladas, faltando

@app.command()
def listar(
    ultimos: int | None = typer.Option(
        None, "-n", "--ultimos", min = 1, metavar = "N",
        help = "Mostra apenas as N solicitações mais recentes, isto é, "
                        "as de maior record_id. Sem esta opção mostra todas."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
    conferir_anexos: bool = typer.Option(
        False, "--conferir-anexos",
        help = "Confirma cada anexo na API. Mais lento, e só necessário se a "
               "coluna 'anexo' vier vazia para todo mundo."
    ),
) -> None:
    """
    Lista as solicitações no REDCap, e o que já foi para o disco.
        É o que coordena o fluxo diário de trabalho.
        Mostra o que chegou de novo de um lado e o que já virou pasta.
    """
    cfg = _configuracao(env)

    try:
        registros = exportar_registros(cfg, fields = CAMPOS_REDCAP)
    except RedcapError as erro:
        raise _abortar("Conexão com o REDCap", str(erro)) from erro

    clientes = normalizar_varios(registros)

    if not clientes:
        console.print("Nenhuma nova solicitação.")
        return

    total = len(clientes)
    if ultimos is not None:
        clientes = mais_recentes(clientes, ultimos)

    if conferir_anexos:
        clientes = _reconferir_anexos(cfg, clientes)

    # A busca no disco é feita **uma vez** por cliente e o resultado é passado
    # adiante. A tabela e o resumo faziam a mesma varredura em separado, o que já
    # era trabalho dobrado — e ficaria pior agora, que a busca desce dois níveis.
    pastas = {
        cliente.record_id: caminho_do_projeto(cfg.root, cliente.matricula, cliente.record_id)
        for cliente in clientes
    }

    console.print(_tabela_de_clientes(clientes, pastas))
    console.print(_resumo(clientes, pastas, total))

def _reconferir_anexos(cfg: Config, clientes: list[Cliente]) -> list[Cliente]:
    """
    Confirma na API os anexos que o export de registros não declarou.
    """
    suspeitos = [c for c in clientes if not c.tem_anexo and c.record_id]
    if not suspeitos:
        return clientes

    quantos = len(suspeitos)
    confirmados: set[str] = set()
    with console.status(
        f"Conferindo {quantos} {_plural(quantos, 'anexo', 'anexos')} na API do REDCap..."
    ):
        for cliente in suspeitos:
            try:
                if tem_arquivo(cfg, cliente.record_id, CAMPO_ANEXO):
                    confirmados.add(cliente.record_id)
            except RedcapError as erro:
                erro_console.print(
                    Text(
                        f"Não foi possível conferir o anexo do registro "
                        f"{cliente.record_id}: {erro}",
                        style = "yellow",
                    )
                )

    return [
        replace(c, tem_anexo = True) if c.record_id in confirmados else c
        for c in clientes
    ]


def _tabela_de_clientes(clientes: list[Cliente], pastas: dict[str, Path | None]) -> Table:
    """
    Monta a tabela que sai do comando `listar`.
    Valores que vêm do REDCap entram como `Text`, nunca como string crua:
        um nome com colchete viraria marcação do rich e sumiria da tela.

    A coluna "Pasta local" responde **pelo projeto**, e não pelo cliente. É a
    correção que a 1.1.0 obrigou e é o ponto em que ela se vê no dia a dia: até a
    1.0.0 a pergunta era "esta matrícula já tem pasta?", e com um cliente podendo
    ter vários trabalhos essa pergunta faria a segunda solicitação dele aparecer
    como já atendida — e ela nunca viraria pasta, porque o `listar` é o comando
    que diz o que ainda falta fazer.
    """
    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("id", justify = "right", no_wrap = True)
    tabela.add_column("Tipo", no_wrap = True)
    tabela.add_column("Matrícula", no_wrap = True)
    tabela.add_column("Nome", overflow = "fold")
    tabela.add_column("Anexo", justify = "center", no_wrap = True)
    tabela.add_column("Pasta local", overflow = "fold")

    for cliente in clientes:
        pasta = pastas.get(cliente.record_id)
        tabela.add_row(
            Text(cliente.record_id or "?"),
            Text(cliente.tipo, style = "yellow" if cliente.tipo == INDEFINIDO else ""),
            Text(cliente.matricula or "—", style = "" if cliente.matricula else "yellow"),
            Text(cliente.nome or "(sem nome)", style = "" if cliente.nome else "yellow"),
            Text("sim", style = "green") if cliente.tem_anexo else Text("não", style = "yellow"),
            # Só o nome do projeto: a matrícula e o nome do cliente já têm coluna
            # própria duas casas atrás, e repeti-los aqui espremeria a tabela inteira
            # para dizer o que já está dito.
            Text(pasta.name, style = "green") if pasta else Text("—", style = "dim"),
        )

    return tabela

def _resumo(
    clientes: list[Cliente], pastas: dict[str, Path | None], total: int | None = None
) -> str:
    """
    Uma linha com o que exige atenção, para não ter que contar a tabela na mão.
    """
    total = len(clientes) if total is None else total
    pendentes = [c for c in clientes if not pastas.get(c.record_id)]
    sem_anexo = [c for c in clientes if not c.tem_anexo]
    incompletos = [c for c in clientes if not c.identificado]
    alunos = [c for c in clientes if c.tipo == ALUNO]

    cortado = len(clientes) != total
    contagem = (
        f"[bold]{len(clientes)}[/bold] de {total} solicitações" if cortado
        else f"[bold]{total}[/bold] {_plural(total, 'solicitação', 'solicitações')}"
    )

    partes = [contagem, f"[bold]{len(pendentes)}[/bold] sem pasta local"]
    if sem_anexo:
        partes.append(f"[yellow]{len(sem_anexo)} sem anexo[/yellow]")
    if incompletos:
        partes.append(f"[yellow]{len(incompletos)} com cadastro incompleto[/yellow]")
    if alunos:
        partes.append(f"{len(alunos)} de alunos")

    resumo = "\n" + " · ".join(partes) + "."
    if cortado:
        resumo += (
            f"\n[dim]As {len(clientes)} mais recentes por record_id. "
            f"Rode sem `-n` para ver as {total}.[/dim]"
        )

    return resumo


# flatcap status

# A cor de cada status no `flatcap status`. O `finalizado` não tem cor porque só aparece
# no `--todos` e no painel de um projeto só (`flatcap status <id>`), e sai na cor do texto. A
# cor ajuda o olho a separar as linhas, e só: o nome do status vai sempre escrito,
# porque quem recebe a saída sem cor — um e-mail, uma interface que a lê — precisa dele.
#
# Contra o fundo preto, as cinco passam do mínimo de 4,5:1 de contraste: 21, 11,7, 15,7,
# 6,4 e 9,5. O azul pedido primeiro, #4461d5, dava 3,9:1, e foi trocado pelo #5f87ff, que
# além disso é uma das 256 cores do xterm — sai igual nos terminais que não têm 24 bits.
# O ciano do `cálculo amostral`, #00d7d7, também é uma delas; num terminal de 16 cores,
# vira o ciano do tema, que nenhuma outra cor do painel usa, e continua distinto das
# outras quatro para quem tem daltonismo.
CORES_DO_STATUS: dict[str, str] = {
    STATUS_NAO_INICIADO: "#ffffff",
    STATUS_CALCULO_AMOSTRAL: "#00d7d7",
    STATUS_AGUARDANDO_BANCO: "#dbe91c",
    STATUS_EM_ANDAMENTO: "#5f87ff",
    STATUS_PRONTO: "#1cca27",
}

# O status fora da lista. Era amarelo, a cor que a CLI usa para o que pede atenção,
# até o amarelo passar a ser o do `aguardando banco de dados`: os dois se confundiriam
# na mesma coluna.
COR_DO_STATUS_FORA_DA_LISTA = "magenta"

# O ATRASADO da coluna do prazo e a contagem dele no resumo. O #ff0000 dá 5,3:1 contra o
# fundo preto, e é uma das 256 cores do xterm, como o azul e o ciano dos status.
COR_DO_ATRASADO = "bold #ff0000"

# A opção que troca para cada status: o nome dele sem acento, com hífen no lugar do
# espaço. Mora num dicionário, e não só nos parâmetros do comando, porque as dicas do
# terminal — "para voltar" e "para trocar" — a escrevem, e porque um status novo que
# entrar no `projeto.STATUS` sem a sua opção quebra um teste, em vez de ficar sem jeito
# de ser escrito pelo terminal.
OPCOES_DO_STATUS: dict[str, str] = {
    STATUS_NAO_INICIADO: "--nao-iniciado",
    STATUS_CALCULO_AMOSTRAL: "--calculo-amostral",
    STATUS_AGUARDANDO_BANCO: "--aguardando-banco-de-dados",
    STATUS_EM_ANDAMENTO: "--em-andamento",
    STATUS_PRONTO: "--pronto",
    STATUS_FINALIZADO: "--finalizado",
}

# O `aguardando banco de dados` também se escreve só `--aguardando`: são 27 letras a
# menos para digitar, e nenhum outro status começa assim.
ATALHO_DO_AGUARDANDO = "--aguardando"

_TROCAR_O_STATUS = "Trocar o status"  # o título das seis opções na ajuda

# O nome da função não é o do comando, como no `dados_listar`: `status` é também o
# campo da ficha, e uma função com esse nome no módulo inteiro da CLI é um engano
# esperando para acontecer.
@app.command("status")
def status_dos_projetos(
    identificador: str | None = typer.Argument(
        None,
        help = "record_id ou matrícula do projeto, como aparece no painel. Sem ele, o painel "
               "de todos.",
        show_default = False,
    ),
    nao_iniciado: bool = typer.Option(
        False, OPCOES_DO_STATUS[STATUS_NAO_INICIADO],
        help = "Passa o projeto para `não iniciado`.",
        rich_help_panel = _TROCAR_O_STATUS,
    ),
    calculo_amostral: bool = typer.Option(
        False, OPCOES_DO_STATUS[STATUS_CALCULO_AMOSTRAL],
        help = "Passa para `cálculo amostral`.",
        rich_help_panel = _TROCAR_O_STATUS,
    ),
    aguardando_banco: bool = typer.Option(
        False, OPCOES_DO_STATUS[STATUS_AGUARDANDO_BANCO], ATALHO_DO_AGUARDANDO,
        help = "Passa para `aguardando banco de dados`.",
        rich_help_panel = _TROCAR_O_STATUS,
    ),
    em_andamento: bool = typer.Option(
        False, OPCOES_DO_STATUS[STATUS_EM_ANDAMENTO],
        help = "Passa para `em andamento`.",
        rich_help_panel = _TROCAR_O_STATUS,
    ),
    pronto: bool = typer.Option(
        False, OPCOES_DO_STATUS[STATUS_PRONTO],
        help = "Passa para `pronto` — o que o `flatcap relatorio` já faz quando escreve o "
               "documento.",
        rich_help_panel = _TROCAR_O_STATUS,
    ),
    finalizado: bool = typer.Option(
        False, OPCOES_DO_STATUS[STATUS_FINALIZADO],
        help = "Passa para `finalizado`, e o projeto sai do painel.",
        rich_help_panel = _TROCAR_O_STATUS,
    ),
    todos: bool = typer.Option(
        False, "--todos",
        help = "Mostra no painel também os projetos finalizados.",
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Mostra os projetos que já têm pasta, com o status e o prazo; ou troca o status de um.

    Sem <id>, o painel: lê o projeto.yaml de cada projeto do FLATCAP_ROOT, sem falar com o
    REDCap e sem escrever nada. O prazo que passou sem o projeto estar pronto sai como
    ATRASADO, e os projetos finalizados não aparecem — com --todos, aparecem.

    Com o <id> e uma das opções de status, troca o status: flatcap status 41 --finalizado.
    A troca é escrita na hora, sem --sim, e o historico.md a registra com o status de antes.
    Com o <id> e sem opção, mostra a linha do projeto — mesmo finalizado.
    """
    pedidos = [
        status
        for status, marcado in (
            (STATUS_NAO_INICIADO, nao_iniciado),
            (STATUS_CALCULO_AMOSTRAL, calculo_amostral),
            (STATUS_AGUARDANDO_BANCO, aguardando_banco),
            (STATUS_EM_ANDAMENTO, em_andamento),
            (STATUS_PRONTO, pronto),
            (STATUS_FINALIZADO, finalizado),
        )
        if marcado
    ]
    # As duas recusas de uso vêm antes da configuração: não dependem dela, e um `.env`
    # que falta não deve esconder que a linha de comando também estava errada.
    if len(pedidos) > 1:
        raise _abortar(
            "Status",
            f"Um status por vez: {' e '.join(OPCOES_DO_STATUS[s] for s in pedidos)} vieram "
            "juntos, e nada foi escrito.\n"
            f"Exemplo: flatcap status {identificador or '41'} "
            f"{OPCOES_DO_STATUS[STATUS_FINALIZADO]}",
        )
    if pedidos and identificador is None:
        raise _abortar(
            "Status",
            "Falta dizer de qual projeto, e nada foi escrito:\n"
            f"  flatcap status <id> {OPCOES_DO_STATUS[pedidos[0]]}\n"
            "O <id> é o record_id, a primeira coluna do painel, ou a matrícula.",
        )

    cfg = _configuracao(env)

    if identificador is None:
        _mostrar_o_painel(cfg, com_finalizados = todos)
    elif not pedidos:
        _mostrar_o_projeto(cfg, identificador)
    else:
        _trocar_o_status(cfg, identificador, pedidos[0])


def _mostrar_o_painel(cfg: Config, com_finalizados: bool = False) -> None:
    """
    `flatcap status`: a tabela de todos os projetos com pasta, o resumo e os avisos. Com
    `--todos`, os finalizados entram na tabela.
    """
    try:
        painel = montar_painel(cfg.root, com_finalizados = com_finalizados)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    if painel.com_prazo:
        console.print(_tabela_do_status(painel, painel.com_prazo))
    if painel.abertos_sem_prazo:
        console.print(_tabela_dos_sem_prazo(painel))
    console.print(_resumo_do_status(painel))
    for aviso in _avisos_do_status(painel):
        erro_console.print(aviso)


def _mostrar_o_projeto(cfg: Config, identificador: str) -> None:
    """
    `flatcap status 41`: a linha do projeto, na tabela do painel — o finalizado também —,
    e como trocar o status dele.
    """
    try:
        raiz = localizar_projeto(cfg.root, identificador)
        painel = painel_do_projeto(raiz)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    console.print(_tabela_do_status(painel))
    for aviso in _avisos_do_status(painel):
        erro_console.print(aviso)

    (linha,) = painel.linhas
    opcoes = ", ".join(
        f"{opcao} (ou {ATALHO_DO_AGUARDANDO})" if status == STATUS_AGUARDANDO_BANCO else opcao
        for status, opcao in OPCOES_DO_STATUS.items()
    )
    console.print(
        Text(
            f"\nPara trocar o status: flatcap status {linha.record_id or identificador} e "
            f"uma destas opções — {opcoes}.",
            style = "dim",
        )
    )


def _trocar_o_status(cfg: Config, identificador: str, novo: str) -> None:
    """
    `flatcap status 41 --finalizado`: escreve na hora, e diz como voltar.

    Sem simulação, ao contrário dos outros comandos que escrevem na pasta do projeto — o
    porquê está no docstring do `painel.py`. O que torna isso seguro está na tela: o
    status de antes e o comando que o devolve.
    """
    try:
        troca = preparar_troca(cfg.root, identificador, novo)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    console.print(_cabecalho_da_troca(troca))

    if not troca.muda:
        _nada_a_fazer(f"O projeto já está `{novo}`. Nada foi escrito.")
        return

    try:
        resultado = executar_troca(troca)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except OSError as erro:
        raise _abortar(
            "Escrita em disco",
            f"Não consegui escrever o status no {ARQUIVO_PROJETO}.\n"
            f"Detalhe técnico: {erro}\n"
            "A ficha ficou como estava. Confira se ela está aberta noutro programa, e rode "
            "o comando de novo.",
        ) from erro

    for aviso in resultado.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))

    anterior = troca.anterior_reconhecido
    console.print(
        Text.assemble(
            ("\nStatus trocado: ", "green"),
            _texto_do_status(anterior or troca.anterior, reconhecido = anterior is not None),
            " → ",
            _texto_do_status(novo),
            "." if novo != STATUS_FINALIZADO else ". O projeto sai do painel.",
        )
    )
    if anterior is not None:
        console.print(
            Text(
                f"Para voltar: flatcap status {troca.ficha.record_id or identificador} "
                f"{OPCOES_DO_STATUS[anterior]}",
                style = "dim",
            )
        )


def _cabecalho_da_troca(troca: TrocaDeStatus) -> Text:
    ficha = troca.ficha
    return Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
    )


def _texto_do_status(status: str, reconhecido: bool = True) -> Text:
    """
    O status na cor dele, como na coluna do painel; o que não é da lista, em magenta.
    """
    if reconhecido:
        return Text(status, style = CORES_DO_STATUS.get(status, ""))
    return Text(status or "(em branco)", style = COR_DO_STATUS_FORA_DA_LISTA)


def _tabela_do_status(
    painel: Painel, linhas: tuple[LinhaDoPainel, ...] | None = None,
) -> Table:
    """
    As quatro colunas do `listar` que dizem de quem é a pasta, e as duas que dizem
    como o projeto está. As `linhas` são as do painel inteiro quando não vêm: o
    `flatcap status` passa só as do `Painel.com_prazo`, e o de um projeto só, a dele.

    O significado vai escrito, e não só na cor: um painel copiado para um e-mail, ou
    lido por um programa que recebe a saída sem as cores, continua dizendo ATRASADO.

    Com uns 95 caracteres de largura, cada projeto cabe numa linha. Num terminal mais
    estreito, o nome e o status quebram entre palavras, e o resto não quebra; o
    `min_width` do nome impede que ele vire uma coluna de uma letra por linha.
    """
    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("id", justify = "right", no_wrap = True)
    tabela.add_column("Matrícula", no_wrap = True)
    tabela.add_column("Nome", overflow = "fold", min_width = 10)
    tabela.add_column("Pasta local", no_wrap = True)
    tabela.add_column("Status", overflow = "fold")
    tabela.add_column("Prazo", no_wrap = True)

    for linha in painel.linhas if linhas is None else linhas:
        tabela.add_row(
            Text(linha.record_id or "?", style = "" if linha.record_id else "yellow"),
            Text(linha.matricula or "—", style = "" if linha.matricula else "yellow"),
            Text(linha.nome or "(sem nome)", style = "" if linha.nome else "yellow"),
            Text(linha.pasta_local),
            _celula_do_status(linha),
            _celula_do_prazo(linha),
        )

    return tabela


def _tabela_dos_sem_prazo(painel: Painel) -> Table:
    """
    A segunda tabela do `flatcap status`: os projetos em aberto, de qualquer status, sem
    o `prazo:` escrito. As colunas da primeira menos a do prazo, que aqui seria um traço
    em toda linha; o título diz o que eles têm em comum e o que escrever.
    """
    tabela = Table(
        title = f"Sem prazo — escreva o `prazo:` no {ARQUIVO_PROJETO}",
        title_justify = "left",
        title_style = "bold",
        show_header = True,
        header_style = "bold",
    )
    tabela.add_column("id", justify = "right", no_wrap = True)
    tabela.add_column("Matrícula", no_wrap = True)
    tabela.add_column("Nome", overflow = "fold", min_width = 10)
    tabela.add_column("Pasta local", no_wrap = True)
    tabela.add_column("Status", overflow = "fold")

    for linha in painel.abertos_sem_prazo:
        tabela.add_row(
            Text(linha.record_id or "?", style = "" if linha.record_id else "yellow"),
            Text(linha.matricula or "—", style = "" if linha.matricula else "yellow"),
            Text(linha.nome or "(sem nome)", style = "" if linha.nome else "yellow"),
            Text(linha.pasta_local),
            _celula_do_status(linha),
        )

    return tabela


def _celula_do_status(linha: LinhaDoPainel) -> Text:
    """
    Um dos status do `projeto.STATUS`, na grafia de lá e na cor dele; o que não é
    nenhum deles, como está escrito na ficha, em magenta.
    """
    if linha.status_reconhecido:
        return Text(linha.status, style = CORES_DO_STATUS.get(linha.status, ""))
    return Text(linha.status or "(em branco)", style = COR_DO_STATUS_FORA_DA_LISTA)


def _celula_do_prazo(linha: LinhaDoPainel) -> Text:
    """
    A data final, ou ATRASADO quando ela passou sem o projeto estar pronto.
    """
    if linha.atrasado:
        return Text("ATRASADO", style = COR_DO_ATRASADO)
    if linha.prazo is not None:
        return Text(f"{linha.prazo:%d/%m/%Y}")
    if linha.prazo_escrito:
        return Text(linha.prazo_escrito, style = "yellow")
    return Text("—", style = "dim")


def _resumo_do_status(painel: Painel) -> str:
    """
    Uma linha com o que exige atenção, como a do `listar`.
    """
    finalizados = painel.finalizados
    fora = f"{finalizados} {_plural(finalizados, 'finalizado', 'finalizados')}"

    if not painel.linhas:
        if finalizados:
            return f"Nenhum projeto em aberto — {fora}, fora do painel."
        return (
            "Nenhum projeto com pasta no FLATCAP_ROOT. A pasta de um projeto nasce no "
            "`flatcap novo`."
        )

    quantos = len(painel.linhas)
    partes = [f"[bold]{quantos}[/bold] {_plural(quantos, 'projeto', 'projetos')}"]
    if painel.atrasados:
        atrasados = len(painel.atrasados)
        partes.append(
            f"[{COR_DO_ATRASADO}]{atrasados} "
            f"{_plural(atrasados, 'atrasado', 'atrasados')}[/{COR_DO_ATRASADO}]"
        )
    if painel.sem_prazo:
        partes.append(f"{len(painel.sem_prazo)} sem prazo")
    if finalizados:
        partes.append(f"[dim]{fora} fora do painel[/dim]")
    return "\n" + " · ".join(partes) + "."


def _avisos_do_status(painel: Painel) -> list[Text]:
    """
    O que está no painel sem poder ser lido, e o que ficou fora dele — cada um com o
    que fazer.

    Um status ou um prazo que não se lê não tira o projeto do painel: ele aparece como
    está escrito — o status em magenta, o prazo em amarelo —, e o aviso diz o que
    escrever no lugar. A ficha que não abre e a pasta no formato antigo não têm como
    aparecer na tabela, e aparecem aqui.
    """
    avisos: list[Text] = []

    if painel.status_fora_da_lista:
        quais = ", ".join(
            f"{linha.pasta_local} (`{linha.status}`)" if linha.status
            else f"{linha.pasta_local} (em branco)"
            for linha in painel.status_fora_da_lista
        )
        validos = ", ".join(STATUS[:-1]) + f" ou {STATUS[-1]}"
        avisos.append(
            Text(
                f"\nStatus fora da lista: {quais}. O `status:` do {ARQUIVO_PROJETO} "
                f"precisa ser um destes: {validos}.",
                style = "yellow",
            )
        )

    if painel.prazos_que_nao_sao_data:
        quais = ", ".join(
            f"{linha.pasta_local} (`{linha.prazo_escrito}`)"
            for linha in painel.prazos_que_nao_sao_data
        )
        avisos.append(
            Text(
                f"\nPrazo que não é data: {quais}. Escreva no `prazo:` do "
                f"{ARQUIVO_PROJETO} a data final, como 2026-11-04 ou 04/11/2026.",
                style = "yellow",
            )
        )

    if painel.ilegiveis:
        quantas = len(painel.ilegiveis)
        lista = "\n".join(f"  {rotulo_do_projeto(pasta)}" for pasta in painel.ilegiveis)
        avisos.append(
            Text(
                f"\n{quantas} {_plural(quantas, 'ficha não abre', 'fichas não abrem')}, e "
                f"{_plural(quantas, 'o projeto ficou', 'os projetos ficaram')} fora do "
                f"painel:\n{lista}\n"
                f"Qualquer comando {_plural(quantas, 'sobre ele', 'sobre um deles')} "
                "mostra o erro e o conserto.",
                style = "yellow",
            )
        )

    if painel.antigas:
        quantas = len(painel.antigas)
        lista = "\n".join(f"  {pasta.name}" for pasta in painel.antigas)
        avisos.append(
            Text(
                f"\n{quantas} {_plural(quantas, 'pasta', 'pastas')} de cliente no formato "
                f"anterior à 1.1.0, com o {ARQUIVO_PROJETO} fora de uma pasta "
                f"`Projeto NNN`, {_plural(quantas, 'ficou', 'ficaram')} fora do painel:\n"
                f"{lista}\n"
                f"Qualquer comando {_plural(quantas, 'sobre ela', 'sobre uma delas')} "
                "mostra o que mover.",
                style = "yellow",
            )
        )

    return avisos


@app.command()
def abrir(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto: flatcap abrir 123 abre a pasta Projeto 123.",
        show_default = False,
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Abre a pasta do projeto no gerenciador de arquivos: o Explorer, o Finder ou o do Linux.

    Só lê: não escreve nada e não fala com o REDCap. O caminho também sai na tela, para
    quando não há gerenciador de arquivos que o abra — numa sessão por SSH, por exemplo.
    """
    cfg = _configuracao(env)
    try:
        pasta = localizar_projeto(cfg.root, identificador)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    console.print(Text(f"Abrindo {pasta}"))
    try:
        _abrir_no_gerenciador(pasta)
    except (OSError, subprocess.CalledProcessError) as erro:
        raise _abortar(
            "Abrir a pasta",
            "Não consegui abrir o gerenciador de arquivos.\n"
            f"Detalhe técnico: {erro}\n"
            f"A pasta é: {pasta}",
        ) from erro


def _abrir_no_gerenciador(pasta: Path) -> None:
    """
    Entrega a pasta ao programa do sistema que abre pastas.

    A saída do `xdg-open` vai para o nada, e não para um cano: o gerenciador de arquivos
    que ele lança herda o cano, e o `subprocess.run` esperaria a janela fechar.
    """
    if sys.platform == "win32":
        os.startfile(pasta)  # type: ignore[attr-defined]  # só existe no Windows
        return
    programa = "open" if sys.platform == "darwin" else "xdg-open"
    subprocess.run(
        [programa, str(pasta)],
        check = True,
        stdout = subprocess.DEVNULL,
        stderr = subprocess.DEVNULL,
    )


@app.command()
def novo(
    record_id: str = typer.Argument(
        ...,
        help = "record_id da solicitação no REDCap, como aparece no `flatcap listar`."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Cria a pasta do projeto a partir de uma solicitação do REDCap.
    POR PADRÃO APENAS SIMULA:
        Desenha a árvore que seria criada e não escreve nada.
        Repita com --sim para executar.
    """
    cfg = _configuracao(env)

    try:
        plano = preparar(cfg, record_id)
    except ProjetoExistenteError as erro:
        _nada_a_fazer(str(erro))
        return
    except LayoutAntigoError as erro:
        raise _abortar("Pasta no formato antigo", str(erro)) from erro
    except CaminhoLongoError as erro:
        raise _abortar("Caminho longo demais", str(erro)) from erro
    except (RegistroNaoEncontradoError, ClienteIncompletoError) as erro:
        raise _abortar("Solicitação", str(erro)) from erro
    except RedcapError as erro:
        raise _abortar("Conexão com o REDCap", str(erro)) from erro

    console.print(_cabecalho_do_plano(plano))
    console.print(_arvore_do_plano(cfg, plano))

    if not plano.tem_anexo:
        console.print(
            Text(
                f"Este registro não tem anexo no campo '{CAMPO_ANEXO}'. "
                "A pasta é criada assim mesmo — o banco entra depois, pelo "
                "`flatcap dados adicionar`.",
                style = "yellow",
            )
        )

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi criado.\n"
            "Repita com [bold]--sim[/bold] para executar."
        )
        return

    try:
        resultado = executar(plano)
    except ProjetoExistenteError as erro:
        _nada_a_fazer(str(erro))
        return
    except OSError as erro:
        raise _abortar(
            "Escrita em disco",
            f"Falhei ao escrever em {plano.raiz}.\n"
            f"Detalhe técnico: {erro}\n"
            "A pasta pode ter ficado pela metade — confira antes de rodar de novo."
        ) from erro

    for aviso in resultado.avisos:
        erro_console.print(Text(aviso, style = "yellow"))

    quantos = len(resultado.criados)
    console.print(
        f"\n[green]Pasta criada.[/green] {quantos} "
        f"{_plural(quantos, 'item', 'itens')} em {plano.raiz}"
    )

def _cabecalho_do_plano(plano: Plano) -> Text:
    """
    Uma linha identificando de quem é a solicitação, antes de desenhar a árvore.
    Confirma que o `record_id` digitado é mesmo o cliente que você tinha em mente.
    """
    cliente = plano.cliente
    return Text.assemble(
        ("Registro ", "dim"), (cliente.record_id or "?", "bold"),
        ("  ·  ", "dim"), (cliente.tipo, "yellow" if cliente.tipo == INDEFINIDO else ""),
        ("  ·  ", "dim"), ("matrícula ", "dim"), (cliente.matricula, "bold"),
        ("  ·  ", "dim"), (cliente.nome, "bold"),
    )

def _arvore_do_plano(cfg: Config, plano: Plano) -> Tree:
    """
    Desenha exatamente o que `executar` criaria, lendo o próprio `Plano`.

    Três níveis desde a 1.1.0, e a linha do cliente diz se ela é nova ou se já
    estava lá. É a informação que a simulação passou a dever: "vou criar uma
    pasta" e "vou acrescentar um projeto ao cliente que já tem dois" são coisas
    diferentes, e só uma delas pede conferência antes do `--sim`.
    """
    arvore = Tree(Text(str(cfg.root), style = "dim"))

    if plano.cliente_novo:
        cliente = arvore.add(
            Text.assemble((plano.pasta_do_cliente.name, "bold green"), ("   novo", "dim"))
        )
    else:
        quantos = len(projetos_do_cliente(plano.pasta_do_cliente))
        cliente = arvore.add(
            Text.assemble(
                (plano.pasta_do_cliente.name, "bold"),
                (
                    f"   já existe · {quantos} "
                    f"{_plural(quantos, 'projeto', 'projetos')} nela",
                    "dim",
                ),
            )
        )

    raiz = cliente.add(Text(plano.raiz.name, style = "bold green"))

    for subpasta in plano.subpastas:
        ramo = raiz.add(Text(f"{subpasta.name}/"))
        if plano.banco is not None and plano.banco.caminho.parent == subpasta:
            ramo.add(
                Text.assemble(
                    (plano.banco.caminho.name, "green"),
                    (f"   {plano.banco.tamanho_legivel} · somente leitura", "dim"),
                )
            )
        elif subpasta.name.startswith("1.") and plano.banco is None:
            ramo.add(Text("(sem anexo no REDCap)", style = "yellow"))

    raiz.add(Text(ARQUIVO_HISTORICO))
    raiz.add(Text(ARQUIVO_PROJETO))
    return arvore


# flatcap amostragem

@app.command()
def amostragem(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    titulo: str | None = typer.Option(
        None, "--titulo", metavar = "TEXTO",
        help = "O título na primeira linha do relatório da amostra."
    ),
    template: Path | None = typer.Option(
        None, "--template", metavar = "ARQUIVO",
        help = "Um .docx para herdar estilos, cabeçalho e capa. Sem isso, o "
               "template.docx da pasta do projeto, da do cliente ou do FLATCAP_ROOT."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Calcula o tamanho da amostra e escreve o relatório da amostra.

    Vem depois do `flatcap novo`: o projeto precisa existir. Tudo da amostra mora
    em `4. Amostragem/`, dentro da pasta do projeto.

    A primeira rodada cria a pasta e o `desenho.yaml` — o plano da amostra, para
    preencher à mão — e para. O modelo já vem com 95% de confiança, margem de 5
    pontos e proporção esperada de 50%: o caso mais comum é preencher só a
    `populacao` e rodar de novo.

    As rodadas seguintes leem o `desenho.yaml`, fazem a conta e escrevem o
    `tamanho.csv`, o `manifesto.json` e o relatório da amostra,
    `Amostragem_<matrícula>_AAAA-MM-DD.docx`. Rodar de novo arquiva a rodada
    anterior em `4. Amostragem/Versões antigas/`, com o `desenho.yaml` de então. O
    `desenho.yaml` é seu: o FlatCap nunca o reescreve.

    Por enquanto, um desenho: a aleatória simples, sem reposição. Não abre banco
    e não fala com o REDCap.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # O `python-docx` entra só na execução, dentro do `executar_amostragem`. O
    # `pandas` não entra nunca: a amostragem da v1 não abre banco.
    from .amostragem import (
        TITULO_DA_AMOSTRA,
        AmostragemError,
        executar_amostragem,
        preparar_amostragem,
        resumo_do_tamanho,
    )
    from .relatorio import RelatorioError

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_amostragem(
            raiz, titulo = titulo or TITULO_DA_AMOSTRA, template = template
        )
    except ProjetoNaoEncontradoError as erro:
        raise _abortar(
            "Projeto",
            f"{erro}\n\n"
            "A amostragem não cria projeto: ela vem depois do `flatcap novo "
            "<record_id>`, que cria a pasta a partir da solicitação do REDCap.",
        ) from erro
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except AmostragemError as erro:
        raise _abortar("Desenho da amostra", str(erro)) from erro
    except RelatorioError as erro:
        raise _abortar("Relatório", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    console.print(_cabecalho_da_amostragem(plano))
    if plano.amostragem is None:
        console.print(_modelo_do_desenho(plano))
    else:
        console.print(_tabela_da_amostragem(plano.amostragem))
        for aviso in plano.amostragem.avisos:
            erro_console.print(Text(f"\n{aviso}", style = "yellow"))
        if plano.relatorio is not None:
            for bloco in _alertas_no_terminal(plano.relatorio):
                console.print(bloco)
    console.print(_arvore_da_amostragem(plano))

    if not sim:
        if plano.amostragem is None:
            console.print(
                "\n[yellow]Simulação.[/yellow] Nada foi escrito.\n"
                "Repita com [bold]--sim[/bold] para escrever o desenho.yaml."
            )
        else:
            console.print(
                "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
                "Repita com [bold]--sim[/bold] para escrever a conta e o relatório da "
                "amostra."
            )
        return

    try:
        resultado = executar_amostragem(plano)
    except AmostragemError as erro:
        raise _abortar("Desenho da amostra", str(erro)) from erro
    except RelatorioError as erro:
        raise _abortar("Relatório", str(erro)) from erro
    except OSError as erro:
        raise _falha_na_escrita(plano.pasta, erro) from erro

    for aviso in resultado.avisos:
        erro_console.print(Text(aviso, style = "yellow"))

    if plano.amostragem is None:
        console.print(
            Text.assemble(
                ("\nDesenho escrito. ", "green"),
                (f"{PASTA_AMOSTRAGEM}/{ARQUIVO_DESENHO}", "bold"),
                (f" em {plano.raiz}", ""),
            )
        )
        console.print(
            Text(
                f"Preencha o {ARQUIVO_DESENHO} — o caso mais comum é só a `populacao` — "
                f"e rode `flatcap amostragem {plano.ficha.record_id or identificador}` "
                "de novo.",
                style = "yellow",
            )
        )
        return

    if resultado.arquivado is not None:
        console.print(
            Text(
                "\nRodada anterior arquivada em "
                f"{PASTA_AMOSTRAGEM}/{PASTA_ANTIGAS_DA_AMOSTRAGEM}/{resultado.arquivado.name}/",
                style = "dim",
            )
        )

    console.print(
        Text.assemble(
            ("\nAmostragem escrita. ", "green"),
            ("Tamanho da amostra: ", ""),
            (resumo_do_tamanho(plano.amostragem.tamanho), "bold"),
            (f" · {plano.destino.name if plano.destino else ''} em {PASTA_AMOSTRAGEM}/", ""),
        )
    )
    if plano.relatorio is not None and plano.relatorio.alertas:
        console.print(
            Text(
                f"O documento saiu com {len(plano.relatorio.alertas)} aviso(s) dentro dele. "
                "Leia antes de enviar.",
                style = "yellow",
            )
        )


def _cabecalho_da_amostragem(plano: PlanoAmostragem) -> Text:
    """
    Quem, e o que esta rodada faz: escrever o modelo, ou fazer a conta.

    Na rodada da conta, o desenho, o modelo `.docx` e o título entram aqui pelo
    motivo do `_cabecalho_do_relatorio`: sem eles, `--titulo` e `--template` só se
    confeririam depois de executar.
    """
    ficha = plano.ficha
    cabecalho = Text.assemble(
        (rotulo_do_projeto(plano.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
    )

    if plano.amostragem is None:
        cabecalho.append_text(
            Text.assemble(
                ("Primeira rodada: ", "dim"),
                (f"{PASTA_AMOSTRAGEM}/{ARQUIVO_DESENHO}", "bold"),
                (" ainda não existe. Este é o modelo que será escrito, para preencher.", ""),
            )
        )
        return cabecalho

    relatorio = plano.relatorio
    cabecalho.append_text(
        Text.assemble(
            ("Desenho ", "dim"), (plano.amostragem.desenho.titulo, "bold"),
            ("  ·  ", "dim"), ("modelo ", "dim"),
            (
                str(plano.template) if plano.template else "(nenhum — estilos padrão)",
                "" if plano.template else "dim",
            ),
            "\n",
            ("Título ", "dim"), (relatorio.titulo if relatorio else "?", "bold"),
        )
    )
    return cabecalho


def _modelo_do_desenho(plano: PlanoAmostragem) -> Panel:
    """
    O `desenho.yaml` que a primeira rodada escreve, inteiro.

    Inteiro, e não resumido: é um arquivo que você vai abrir e preencher, e a
    simulação existe para mostrar o que seria gravado.
    """
    return Panel(
        Text(plano.modelo.rstrip("\n")),
        title = f"{PASTA_AMOSTRAGEM}/{ARQUIVO_DESENHO}",
        border_style = "dim",
    )


def _tabela_da_amostragem(amostragem: Amostragem) -> Table:
    """
    A conta, linha por linha, como sai no `tamanho.csv` e no documento.

    A última linha é a resposta, e sai em destaque: quem procura o número procura
    no fim.
    """
    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("Parâmetro", overflow = "fold")
    tabela.add_column("Valor", overflow = "fold")

    linhas = amostragem.calculo.linhas
    for posicao, (parametro, valor) in enumerate(linhas, start = 1):
        resposta = posicao == len(linhas)
        tabela.add_row(
            Text(parametro, style = "bold" if resposta else ""),
            Text(valor, style = "bold green" if resposta else ""),
        )
    return tabela


def _arvore_da_amostragem(plano: PlanoAmostragem) -> Tree:
    """
    Desenha o que `executar_amostragem` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.amostragem is None:
        pasta = arvore.add(
            Text.assemble(
                (f"{PASTA_AMOSTRAGEM}/", "bold green" if plano.criar_pasta else "bold"),
                ("   nova" if plano.criar_pasta else "   já existe", "dim"),
            )
        )
        pasta.add(
            Text.assemble((ARQUIVO_DESENHO, "bold green"), ("   novo · para preencher", "dim"))
        )
        arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
        return arvore

    pasta = arvore.add(Text(f"{PASTA_AMOSTRAGEM}/", style = "bold"))
    pasta.add(Text.assemble((ARQUIVO_DESENHO, ""), ("   lido · não muda", "dim")))

    arquivados: set[str] = set()
    if plano.arquivamento is not None:
        arquivados = {arquivo.name for arquivo in plano.arquivamento.arquivos}
        antigas = pasta.add(Text(f"{PASTA_ANTIGAS_DA_AMOSTRAGEM}/"))
        destino = antigas.add(
            Text.assemble(
                (f"{plano.arquivamento.destino.name}/", "yellow"),
                ("   recebe a rodada anterior", "dim"),
            )
        )
        for nome in sorted(arquivados):
            destino.add(Text(nome, style = "dim"))
        if plano.arquivamento.desenho is not None:
            destino.add(Text.assemble((ARQUIVO_DESENHO, "dim"), ("   o de então", "dim")))

    for nome in plano.arquivos:
        pasta.add(
            Text.assemble(
                (nome, "bold green"), ("   refeito" if nome in arquivados else "   novo", "dim")
            )
        )

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap dados

@dados_app.command("adicionar")
def dados_adicionar(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    caminho: Path = typer.Argument(
        ...,
        help = "O arquivo revisado que o cliente mandou."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Registra uma nova versão do banco na pasta do projeto.

    Copia o arquivo para `1. Dados originais/` com o próximo número da série,
    manda a versão de trabalho anterior para `2. Versões antigas/` e acrescenta a
    entrada em `dados:` no projeto.yaml. O `00_redcap_*` nunca é tocado.

    POR PADRÃO APENAS SIMULA. Repita com --sim para executar.
    """
    cfg = _configuracao(env)

    try:
        plano = preparar_adicao(cfg.root, identificador, caminho)
    except VersaoDuplicadaError as erro:
        _nada_a_fazer(str(erro))
        return
    except ArquivoOrigemError as erro:
        raise _abortar("Arquivo de origem", str(erro)) from erro
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except DadosError as erro:
        raise _abortar("Versionamento", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", f"Falhei ao ler {caminho}.\n{erro}") from erro

    console.print(_cabecalho_dos_dados(plano))
    console.print(_arvore_da_adicao(plano))

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi copiado nem movido.\n"
            "Repita com [bold]--sim[/bold] para executar."
        )
        return

    try:
        resultado = executar_adicao(plano)
    except (DadosError, FichaError) as erro:
        raise _abortar("Versionamento", str(erro)) from erro
    except OSError as erro:
        raise _falha_na_escrita(plano.raiz, erro) from erro

    for aviso in resultado.avisos:
        erro_console.print(Text(aviso, style = "yellow"))

    console.print(
        f"\n[green]Versão {plano.sequencia:02d} registrada.[/green] "
        f"{plano.destino.name} ({plano.tamanho_legivel})"
    )
    for de, para in resultado.movidos:
        console.print(Text(f"  {de.name} → {para.parent.name}/", style = "dim"))


@dados_app.command("listar")
def dados_listar(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Mostra a linha do tempo das versões do banco de um projeto.

    Além do que está registrado em `dados:`, confronta a ficha com o disco: aponta
    versão registrada que sumiu, arquivo alterado depois do registro e arquivo
    presente na pasta que a ficha desconhece.
    """
    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        tempo = linha_do_tempo(raiz, conferir = not rapido)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    console.print(_cabecalho_da_ficha(tempo))

    if not tempo.itens:
        console.print(
            Text(
                "\nNenhuma versão registrada ainda. Assim que o cliente mandar o banco, "
                "use `flatcap dados adicionar`.",
                style = "yellow",
            )
        )
    else:
        console.print(_tabela_da_linha_do_tempo(tempo))

    for linha in _divergencias(tempo):
        console.print(linha)


def _cabecalho_dos_dados(plano: PlanoDados) -> Text:
    ficha = plano.ficha
    return Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
    )


def _cabecalho_da_ficha(tempo: LinhaDoTempo) -> Text:
    ficha = tempo.ficha
    return Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), (ficha.tipo or "?", ""),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
    )


def _arvore_da_adicao(plano: PlanoDados) -> Tree:
    """
    Desenha o que `executar_adicao` faria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))
    saindo = {de for de, _ in plano.rotacoes}

    originais = arvore.add(Text(f"{PASTA_DADOS}/"))
    pasta = plano.raiz / PASTA_DADOS
    if pasta.is_dir():
        for arquivo in sorted(p for p in pasta.iterdir() if p.is_file()):
            if arquivo in saindo:
                originais.add(
                    Text.assemble(
                        (arquivo.name, "yellow"), ("   → vai para ", "dim"),
                        (f"{PASTA_ANTIGAS}/", "dim"),
                    )
                )
            elif arquivo.name.startswith("00_"):
                originais.add(
                    Text.assemble((arquivo.name, ""), ("   intocado", "dim"))
                )
            else:
                originais.add(Text(arquivo.name, style = "dim"))
    originais.add(
        Text.assemble(
            (plano.destino.name, "bold green"),
            (f"   {plano.tamanho_legivel} · novo", "dim"),
        )
    )

    antigas = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
    if plano.rotacoes:
        for _, para in plano.rotacoes:
            antigas.add(Text.assemble((para.name, "yellow"), ("   recebe", "dim")))
    else:
        antigas.add(Text("(nada muda aqui)", style = "dim"))

    arvore.add(
        Text.assemble(
            (ARQUIVO_PROJETO, ""), ("   + 1 entrada em ", "dim"), ("dados:", "dim"),
        )
    )
    arvore.add(
        Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim"))
    )
    return arvore


def _tabela_da_linha_do_tempo(tempo: LinhaDoTempo) -> Table:
    """
    A cronologia. Nomes de arquivo entram como `Text` pelo mesmo motivo de sempre.
    """
    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("#", justify = "right", no_wrap = True)
    tabela.add_column("Arquivo", overflow = "fold")
    tabela.add_column("Origem", no_wrap = True)
    tabela.add_column("Data", no_wrap = True)
    tabela.add_column("Tamanho", justify = "right", no_wrap = True)
    tabela.add_column("Onde está", overflow = "fold")
    tabela.add_column("Integridade", no_wrap = True)

    for item in tempo.itens:
        versao = item.versao
        numero = versao.sequencia
        if item.caminho is None:
            onde = Text("ausente", style = "red")
        elif item.local == PASTA_DADOS:
            onde = Text("em uso", style = "green")
        else:
            onde = Text("arquivada", style = "dim")

        if not tempo.conferido:
            integridade = Text("—", style = "dim")
        elif item.confere is None:
            integridade = Text("—", style = "dim")
        elif item.confere:
            integridade = Text("confere", style = "green")
        else:
            integridade = Text("ALTERADO", style = "red bold")

        tabela.add_row(
            Text(f"{numero:02d}" if numero is not None else "?"),
            Text(versao.arquivo),
            Text(versao.origem or "—", style = "" if versao.origem else "yellow"),
            Text(f"{versao.data:%d/%m/%Y}" if versao.data else "—"),
            Text(tamanho_legivel(versao.tamanho_bytes)),
            onde,
            integridade,
        )
    return tabela


def _divergencias(tempo: LinhaDoTempo) -> list[Text]:
    """
    As três formas de a ficha e o disco discordarem, cada uma com o que fazer.
    """
    linhas: list[Text] = []

    for item in tempo.ausentes:
        linhas.append(
            Text(
                f"\nAusente: `{item.versao.arquivo}` está registrado na ficha e não está "
                "no disco.\n"
                "Alguém apagou ou renomeou o arquivo. O registro continua valendo como "
                "prova de que a versão existiu — não apague a entrada da ficha.",
                style = "red",
            )
        )

    for item in tempo.alterados:
        linhas.append(
            Text(
                f"\nAlterado: `{item.versao.arquivo}` está no disco com conteúdo "
                "diferente do que foi registrado.\n"
                "O arquivo foi aberto e salvo por cima depois de entrar na ficha. O "
                "sha256 gravado deixou de descrever o que está lá.\n"
                "O caminho correto é tratar o arquivo alterado como uma versão nova: "
                "copie-o para fora da pasta e rode `flatcap dados adicionar`.",
                style = "red",
            )
        )

    if tempo.nao_registrados:
        quais = "\n".join(f"  {p.parent.name}/{p.name}" for p in tempo.nao_registrados)
        linhas.append(
            Text(
                f"\nNão registrados: {len(tempo.nao_registrados)} arquivo(s) na pasta que "
                f"a ficha desconhece:\n{quais}\n"
                "Arquivo copiado à mão não entra na cronologia. Para registrar, mova-o "
                "para fora da pasta e rode `flatcap dados adicionar`.",
                style = "yellow",
            )
        )

    if tempo.itens and tempo.integra and tempo.conferido:
        linhas.append(
            Text("\nFicha e disco conferem.", style = "green")
        )
    elif tempo.itens and tempo.integra:
        linhas.append(
            Text(
                "\nTodos os arquivos registrados estão no lugar. O conteúdo não foi "
                "conferido (--rapido).",
                style = "dim",
            )
        )

    return linhas


# flatcap perfil

@app.command()
def perfil(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Descreve o banco e prepara a reunião com o cliente.

    Abre a versão vigente registrada na ficha, mede cada variável, aponta os
    problemas conhecidos e escreve dois arquivos na pasta do projeto: o `perfil.md`,
    que é o documento que você leva para a conversa, e o `dicionario.csv`, que dirige
    a descritiva daqui em diante.

    O dicionário que já existir não é sobrescrito: as linhas que você preencheu
    ficam intactas, e só entram as variáveis novas.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # O `pandas` sai de dentro deste import e não do topo do arquivo: ele custa uns
    # 0,4 s para carregar, contra 0,08 s do typer com o rich. O `listar`, que roda
    # várias vezes por dia e não abre banco nenhum, não deve pagar por isso.
    from .banco import BancoError
    from .perfil import executar_perfil, preparar_perfil

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_perfil(raiz, aba = aba, conferir = not rapido)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    console.print(_cabecalho_do_perfil(plano.perfil))
    console.print(_tabela_do_perfil(plano.perfil))
    for bloco in _achados_no_terminal(plano.perfil):
        console.print(bloco)
    console.print(_arvore_do_perfil(plano))

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito.\n"
            "Repita com [bold]--sim[/bold] para gravar os dois arquivos."
        )
        return

    try:
        resultado = executar_perfil(plano)
    except OSError as erro:
        raise _abortar(
            "Escrita em disco",
            f"Falhei ao escrever em {plano.raiz}.\n"
            f"Detalhe técnico: {erro}\n"
            "Os dois arquivos são regeráveis: rode o comando de novo depois de resolver."
        ) from erro

    for aviso in resultado.avisos:
        erro_console.print(Text(aviso, style = "yellow"))

    console.print(
        f"\n[green]Perfil escrito.[/green] {plano.caminho_perfil.name} e "
        f"{plano.caminho_dicionario.name} em {plano.raiz}"
    )
    if not plano.fusao.existia:
        console.print(
            Text(
                "Revise a coluna `tipo` do dicionário antes das análises — a sugestão é palpite.",
                style = "yellow",
            )
        )


def _cabecalho_do_perfil(perfil: Perfil) -> Text:
    """
    Quem, qual arquivo, e se dá para confiar nele. Nessa ordem.
    """
    ficha = perfil.ficha
    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (perfil.versao_arquivo, "bold"),
        ("  ·  ", "dim"), (perfil.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{perfil.linhas} linhas × {perfil.total_colunas} colunas", ""),
    )

    if perfil.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{perfil.leitura.aba}"', "")))
    if perfil.leitura.separador:
        legivel = {"\t": "tabulação"}.get(perfil.leitura.separador, perfil.leitura.separador)
        cabecalho.append(
            Text.assemble(("  ·  ", "dim"), (f"separador {legivel}", "dim"),
                                        ("  ·  ", "dim"), (str(perfil.leitura.codificacao), "dim"))
        )
    if perfil.leitura.virgula_decimal:
        # As colunas que o leitor converteu: é uma decisão dele, e decisão do leitor
        # sai escrita, como o separador e a codificação. Ver o `banco.py`.
        quantas = len(perfil.leitura.virgula_decimal)
        cabecalho.append(
            Text.assemble(("  ·  ", "dim"), (f"vírgula decimal em {quantas} coluna(s)", "dim"))
        )

    cabecalho.append("\n")
    if perfil.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif perfil.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    return cabecalho


def _tabela_do_perfil(perfil: Perfil) -> Table:
    """
    Uma linha por variável. Valores do banco entram como `Text`, nunca como string
    crua, pelo mesmo motivo do `listar`.
    """
    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("#", justify = "right", no_wrap = True)
    tabela.add_column("Variável", overflow = "fold")
    tabela.add_column("Lido como", no_wrap = True)
    tabela.add_column("Faltantes", justify = "right", no_wrap = True)
    tabela.add_column("Únicos", justify = "right", no_wrap = True)
    tabela.add_column("Sugestão", no_wrap = True)
    tabela.add_column("Exemplos", overflow = "fold")

    for coluna in perfil.colunas:
        proporcao = coluna.proporcao_faltante
        faltantes = Text("—", style = "dim")
        if coluna.faltantes:
            faltantes = Text(
                f"{coluna.faltantes} ({proporcao * 100:.0f}%)",
                style = "yellow" if proporcao >= 0.2 else "",
            )

        tabela.add_row(
            Text(str(coluna.posicao)),
            Text(coluna.nome),
            Text(coluna.tipo_lido, style = "red" if coluna.tipo_lido == "misto" else ""),
            faltantes,
            Text(str(coluna.unicos)),
            Text(coluna.sugestao, style = "dim" if coluna.sugestao == "ignorar" else ""),
            Text(" · ".join(coluna.exemplos)),
        )

    return tabela


def _achados_no_terminal(perfil: Perfil) -> list[Panel | Text]:
    """
    Os achados agrupados pelo que fazer com eles, do mais urgente para o menos.
    """
    from .perfil import CONFIRMAR, CORRIGIR, NOTA

    if not perfil.achados:
        return [
            Text(
                "\nNenhum problema encontrado pelos detectores. Isso não quer dizer que o "
                "banco está certo — quer dizer que ele passa nos testes que o FlatCap sabe fazer.",
                style = "green",
            )
        ]

    estilos = {CORRIGIR: "red", CONFIRMAR: "yellow", NOTA: "dim"}
    titulos = {
        CORRIGIR: "Corrigir antes de começar",
        CONFIRMAR: "Confirmar com o cliente",
        NOTA: "Notas",
    }

    blocos: list[Panel | Text] = []
    for gravidade in (CORRIGIR, CONFIRMAR, NOTA):
        achados = perfil.por_gravidade(gravidade)
        if not achados:
            continue
        blocos.append(
            Panel(
                _lista_de_achados(achados),
                title = f"{titulos[gravidade]} ({len(achados)})",
                border_style = estilos[gravidade],
            )
        )
    return blocos


def _lista_de_achados(achados: tuple[Achado, ...]) -> Text:
    corpo = Text()
    for posicao, achado in enumerate(achados):
        if posicao:
            corpo.append("\n")
        if achado.variavel:
            corpo.append(achado.variavel, style = "bold")
            corpo.append(" — ")
        corpo.append(achado.titulo)
        if achado.exemplos:
            corpo.append("\n    ")
            corpo.append(" · ".join(achado.exemplos), style = "dim")
    return corpo


def _arvore_do_perfil(plano: PlanoPerfil) -> Tree:
    """
    Desenha o que `executar_perfil` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))
    fusao = plano.fusao

    if plano.perfil_anterior is None:
        nota = "novo"
    else:
        nota = f"substitui o de {plano.perfil_anterior:%d/%m/%Y %H:%M}"
    arvore.add(
        Text.assemble((plano.caminho_perfil.name, "bold green"), (f"   {nota}", "dim"))
    )

    if not fusao.existia:
        detalhe = f"novo · {fusao.total} variáveis"
    else:
        detalhe = (
            f"{len(fusao.preservadas)} linha(s) preservada(s) · "
            f"{len(fusao.novas)} nova(s) · {len(fusao.ausentes)} fora do banco"
        )
    ramo = arvore.add(
        Text.assemble((plano.caminho_dicionario.name, "bold green"), (f"   {detalhe}", "dim"))
    )
    for nome in fusao.novas[:10]:
        ramo.add(Text.assemble(("+ ", "green"), (nome, "")))
    if len(fusao.novas) > 10:
        ramo.add(Text(f"+ … mais {len(fusao.novas) - 10}", style = "dim"))
    for nome in fusao.ausentes[:10]:
        ramo.add(Text.assemble(("~ ", "yellow"), (nome, ""), ("   fora do banco", "dim")))

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap descritiva

@app.command()
def descritiva(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira."
    ),
    sem_graficos: bool = typer.Option(
        False, "--sem-graficos",
        help = "Escreve só as tabelas. Mais rápido, e o matplotlib nem é carregado."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Gera a análise descritiva obedecendo ao dicionario.csv.

    Uma tabela de frequência e um gráfico de barras por categórica; resumo, tabela
    por faixas e histograma por numérica; período e distribuição no tempo por data.
    Tudo em `3. Análises/descritiva/`, com um `manifesto.json` que diz de qual
    variável saiu cada arquivo.

    Sem `faixas` preenchida no dicionário, as faixas saem pelos quartis da própria
    variável. Numérica que chegou como texto faz o comando recusar: o caminho é
    pedir a correção ao cliente e registrar a versão nova com `dados adicionar`.

    Rodar de novo arquiva a rodada anterior inteira em `2. Versões antigas/`.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # Mesmo motivo do `perfil`: o `pandas` custa perto de meio segundo para
    # carregar e o `matplotlib` outro tanto. O `listar`, que roda várias vezes por
    # dia, não deve pagar por um comando que ele não usa.
    from .banco import BancoError
    from .descritiva import (
        DescritivaError,
        executar_descritiva,
        preparar_descritiva,
    )

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_descritiva(
            raiz, aba = aba, conferir = not rapido, com_graficos = not sem_graficos
        )
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except DescritivaError as erro:
        raise _abortar("Descritiva", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    _mostrar_descritiva(plano)

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            "Repita com [bold]--sim[/bold] para gerar a pasta."
        )
        return

    try:
        resultado = executar_descritiva(plano)
    except OSError as erro:
        raise _falha_na_escrita(plano.pasta, erro) from erro

    _rodada_escrita("Descritiva escrita.", plano, resultado)


def _mostrar_descritiva(plano: PlanoDescritiva) -> None:
    """
    O que a descritiva mostra antes de escrever — no comando dela e no `analisar`.

    Uma função, e não as mesmas linhas nos dois comandos: a simulação do lote é a
    soma das simulações das análises, e duas cópias da mesma sequência é como uma
    delas esquece o painel `Fora da descritiva` na próxima mudança. As cinco
    análises seguintes têm a sua `_mostrar_*` pelo mesmo motivo.
    """
    console.print(_cabecalho_da_descritiva(plano))
    console.print(_tabela_da_descritiva(plano.descritiva))
    for bloco in _fora_da_descritiva(plano.descritiva):
        console.print(bloco)
    for aviso in plano.descritiva.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_da_descritiva(plano))


def _cabecalho_da_descritiva(plano: PlanoDescritiva) -> Text:
    """
    Quem, qual banco, se dá para confiar nele, e quanto do dicionário entra.
    """
    descritiva = plano.descritiva
    ficha = descritiva.ficha
    banco = descritiva.banco
    dicionario = plano.manifesto.dicionario

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (banco.versao.arquivo, "bold"),
        ("  ·  ", "dim"), (banco.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{banco.linhas} linhas × {banco.colunas} colunas", ""),
    )
    if banco.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{banco.leitura.aba}"', "")))

    cabecalho.append("\n")
    if banco.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif banco.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    cabecalho.append(
        Text.assemble(
            ("  ·  ", "dim"),
            ("Dicionário ", "dim"),
            (f"{dicionario['variaveis']} variáveis", ""),
            (f", {len(descritiva.variaveis)} na descritiva", ""),
            (f", {len(descritiva.fora)} fora", "dim"),
        )
    )
    return cabecalho


def _tabela_da_descritiva(descritiva: Descritiva) -> Table:
    """
    Uma linha por variável, com os arquivos que ela gera.

    A coluna dos arquivos é a que importa: é o `manifesto.json` na tela, e é o que
    responde "de qual variável saiu este .csv?" antes de o .csv existir.
    """
    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("#", justify = "right", no_wrap = True)
    tabela.add_column("Variável", overflow = "fold")
    tabela.add_column("Tipo", no_wrap = True)
    tabela.add_column("n", justify = "right", no_wrap = True)
    tabela.add_column("Faltantes", justify = "right", no_wrap = True)
    tabela.add_column("Arquivos", overflow = "fold")

    for posicao, variavel in enumerate(descritiva.variaveis, start = 1):
        proporcao = variavel.faltantes / variavel.n if variavel.n else 0.0
        faltantes = Text("—", style = "dim")
        if variavel.faltantes:
            faltantes = Text(
                f"{variavel.faltantes} ({proporcao * 100:.0f}%)",
                style = "yellow" if proporcao >= 0.2 else "",
            )

        nomes = [t.nome for t in variavel.tabelas] + [g.nome for g in variavel.graficos]
        tabela.add_row(
            Text(str(posicao)),
            Text(variavel.variavel),
            Text(variavel.tipo),
            Text(str(variavel.preenchidos)),
            faltantes,
            Text(" · ".join(nomes), style = "dim"),
        )

    return tabela


def _fora_da_descritiva(descritiva: Descritiva) -> list[Panel]:
    """
    As variáveis que não geraram artefato, e por quê.

    Aparecem na tela pelo mesmo motivo que aparecem no manifesto: "não está no
    relatório" e "ninguém reparou que ela existia" são coisas diferentes.
    """
    if not descritiva.fora:
        return []

    corpo = Text()
    for posicao, item in enumerate(descritiva.fora):
        if posicao:
            corpo.append("\n")
        corpo.append(item.variavel, style = "bold")
        corpo.append(" — ")
        corpo.append(item.motivo)
    return [
        Panel(
            corpo,
            title = f"Fora da descritiva ({len(descritiva.fora)})",
            border_style = "dim",
        )
    ]


def _arvore_da_descritiva(plano: PlanoDescritiva) -> Tree:
    """
    Desenha o que `executar_descritiva` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.arquivamento is not None:
        de, para = plano.arquivamento
        quantos = len([p for p in de.iterdir()])
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        ramo.add(
            Text.assemble(
                (f"{para.name}/", "yellow"),
                (f"   recebe a rodada anterior ({quantos} arquivo(s))", "dim"),
            )
        )

    ramo = arvore.add(
        Text.assemble(
            (f"{PASTA_ANALISES}/{plano.pasta.name}/", "bold green"),
            ("   novo" if plano.arquivamento is None else "   refeito", "dim"),
        )
    )
    for tabela in plano.tabelas[:12]:
        ramo.add(Text.assemble(("+ ", "green"), (tabela.nome, "")))
    if len(plano.tabelas) > 12:
        ramo.add(Text(f"+ … mais {len(plano.tabelas) - 12} tabela(s)", style = "dim"))

    if plano.com_graficos:
        ramo.add(
            Text.assemble(
                ("+ ", "green"), (f"{len(plano.graficos)} gráfico(s) .png", ""),
            )
        )
    else:
        ramo.add(Text("(sem gráficos: --sem-graficos)", style = "yellow"))

    ramo.add(
        Text.assemble(
            ("+ ", "green"), ("manifesto.json", "bold"),
            (
                f"   índice de {len(plano.descritiva.variaveis)} variável(is) e "
                f"{plano.manifesto.total_artefatos} artefato(s)",
                "dim",
            ),
        )
    )

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap normalidade

@app.command()
def normalidade(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira."
    ),
    sem_graficos: bool = typer.Option(
        False, "--sem-graficos",
        help = "Escreve só a tabela. Mais rápido, e o matplotlib nem é carregado."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Testa a normalidade das variáveis numéricas do dicionario.csv.

    Para cada `numerica`: o teste de Shapiro-Wilk, a assimetria, a curtose e um
    gráfico Q-Q. Tudo em `3. Análises/normalidade/`, com um `manifesto.json`.

    Sai uma tabela só, com uma linha por variável — é como uma tabela de
    pressupostos se lê. O valor-p **depende do tamanho da amostra**: com poucos
    casos o teste quase não rejeita, e com muitos rejeita desvios irrelevantes. Por
    isso a assimetria, a curtose e o Q-Q saem ao lado dele, e não no lugar dele.

    Por padrão entram todas as numéricas. Uma lista `normalidade:` no projeto.yaml
    restringe às variáveis que você escrever nela.

    Rodar de novo arquiva a rodada anterior inteira em `2. Versões antigas/`.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # Mesmo motivo do `perfil` e da `descritiva`: `pandas`, `scipy` e `matplotlib`
    # custam perto de um segundo somados, e o `listar`, que roda várias vezes por
    # dia, não deve pagar por um comando que ele não usa.
    from .banco import BancoError
    from .normalidade import (
        NormalidadeError,
        executar_normalidade,
        preparar_normalidade,
    )

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_normalidade(
            raiz, aba = aba, conferir = not rapido, com_graficos = not sem_graficos
        )
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except NormalidadeError as erro:
        raise _abortar("Normalidade", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    _mostrar_normalidade(plano)

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            "Repita com [bold]--sim[/bold] para gerar a pasta."
        )
        return

    try:
        resultado = executar_normalidade(plano)
    except OSError as erro:
        raise _falha_na_escrita(plano.pasta, erro) from erro

    _rodada_escrita("Normalidade escrita.", plano, resultado)


def _mostrar_normalidade(plano: PlanoNormalidade) -> None:
    """
    O que a normalidade mostra antes de escrever — no comando dela e no `analisar`.
    """
    console.print(_cabecalho_da_normalidade(plano))
    console.print(_tabela_da_normalidade(plano.normalidade))
    console.print(_nota_da_normalidade(plano.normalidade))
    for bloco in _fora_da_normalidade(plano.normalidade):
        console.print(bloco)
    for aviso in plano.normalidade.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_da_normalidade(plano))


def _cabecalho_da_normalidade(plano: PlanoNormalidade) -> Text:
    """
    Quem, qual banco, se dá para confiar nele, e quantas variáveis entram.
    """
    normalidade = plano.normalidade
    ficha = normalidade.ficha
    banco = normalidade.banco

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (banco.versao.arquivo, "bold"),
        ("  ·  ", "dim"), (banco.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{banco.linhas} linhas × {banco.colunas} colunas", ""),
    )
    if banco.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{banco.leitura.aba}"', "")))

    cabecalho.append("\n")
    if banco.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif banco.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    quantas = len(normalidade.variaveis)
    cabecalho.append(
        Text.assemble(
            ("  ·  ", "dim"),
            ("Shapiro-Wilk em ", "dim"),
            (f"{quantas} numérica(s)", ""),
            (
                ", restrita à lista do projeto.yaml" if normalidade.pedidas else "",
                "yellow" if normalidade.pedidas else "",
            ),
        )
    )
    return cabecalho


def _tabela_da_normalidade(normalidade: Normalidade) -> Table:
    """
    Uma linha por variável, na mesma ordem e com os mesmos números do `.csv`.

    O `n` vem antes de tudo de propósito: ele é o que calibra a leitura do valor-p,
    e uma tabela que o escondesse deixaria a coluna `p` parecer uma resposta. Pelo
    mesmo motivo a assimetria e a curtose vêm **antes** do W e do p, e não depois:
    elas medem o tamanho do desvio e não mudam com o tamanho da amostra.
    """
    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("Variável", overflow = "fold")
    tabela.add_column("n", justify = "right", no_wrap = True)
    tabela.add_column("Faltantes", justify = "right", no_wrap = True)
    tabela.add_column("Assimetria", justify = "right", no_wrap = True)
    tabela.add_column("Curtose", justify = "right", no_wrap = True)
    tabela.add_column("W", justify = "right", no_wrap = True)
    tabela.add_column("p", justify = "right", no_wrap = True)
    tabela.add_column("Leitura", overflow = "fold")

    for posicao, variavel in enumerate(normalidade.variaveis):
        # A tabela do terminal lê as mesmas células do `.csv` que vai para o disco, e
        # não reformata número nenhum: dois formatadores para a mesma grandeza é como
        # o terminal passa a dizer `0.05` enquanto o arquivo diz `0,05`.
        celulas = normalidade.tabela.linhas[posicao]

        if not variavel.testada:
            estilo_p = "dim"
        elif variavel.rejeita:
            estilo_p = "yellow"
        else:
            estilo_p = "green"

        tabela.add_row(
            Text(celulas[0]),
            Text(celulas[1]),
            Text(
                celulas[2] if variavel.faltantes else "—",
                style = "" if variavel.faltantes else "dim",
            ),
            Text(celulas[3]),
            Text(celulas[4]),
            Text(celulas[5], style = "dim" if not variavel.testada else ""),
            Text(celulas[6], style = estilo_p),
            Text(celulas[7], style = "dim" if not variavel.testada else ""),
        )

    return tabela


def _nota_da_normalidade(normalidade: Normalidade) -> Text:
    """
    A frase que impede a tabela de ser lida como um veredito.

    Ela sai sempre, inclusive quando nada foi rejeitado, e é a mesma coisa que a nota
    do `.csv` diz. O terminal é onde você olha a tabela pela primeira vez, e é aí que
    a advertência serve para alguma coisa — depois de o documento estar pronto, ela
    vira leitura de conferência.
    """
    from .normalidade import ALFA, MINIMO_CONFIAVEL

    rejeitadas = len(normalidade.rejeitadas)
    testadas = sum(1 for v in normalidade.variaveis if v.testada)
    pequenas = [v for v in normalidade.variaveis if v.testada and v.n < MINIMO_CONFIAVEL]

    partes = [
        Text.assemble(
            ("\n", ""),
            (f"{rejeitadas} de {testadas} ", "bold"),
            ("com a normal rejeitada ao nível de ", ""),
            (f"{ALFA:.2f}".replace(".", ","), ""),
            (".", ""),
        )
    ]
    if pequenas:
        partes.append(
            Text(
                f"{len(pequenas)} variável(is) com menos de {MINIMO_CONFIAVEL} casos: aí o "
                "teste quase não rejeita, e «não rejeitou» não é evidência de normalidade.",
                style = "yellow",
            )
        )
    partes.append(
        Text(
            "O valor-p depende do n. Leia a assimetria, a curtose e o Q-Q antes de "
            "decidir qualquer coisa a partir desta tabela.",
            style = "dim",
        )
    )

    corpo = Text()
    for posicao, parte in enumerate(partes):
        if posicao:
            corpo.append("\n")
        corpo.append(parte)
    return corpo


def _fora_da_normalidade(normalidade: Normalidade) -> list[Panel]:
    """
    As variáveis que não entraram, e por quê.

    Aparecem pelo mesmo motivo da Fase 5, e aqui elas são quase todo o dicionário:
    categórica, data e `ignorar` não têm normalidade a testar. Um painel `dim` com a
    lista é o que impede a pergunta "por que `sexo` não está na tabela?".
    """
    if not normalidade.fora:
        return []

    corpo = Text()
    for posicao, item in enumerate(normalidade.fora):
        if posicao:
            corpo.append("\n")
        corpo.append(item.variavel, style = "bold")
        corpo.append(" — ")
        corpo.append(item.motivo)
    return [
        Panel(
            corpo,
            title = f"Fora da normalidade ({len(normalidade.fora)})",
            border_style = "dim",
        )
    ]


def _arvore_da_normalidade(plano: PlanoNormalidade) -> Tree:
    """
    Desenha o que `executar_normalidade` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.arquivamento is not None:
        de, para = plano.arquivamento
        quantos = len([p for p in de.iterdir()])
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        ramo.add(
            Text.assemble(
                (f"{para.name}/", "yellow"),
                (f"   recebe a rodada anterior ({quantos} arquivo(s))", "dim"),
            )
        )

    ramo = arvore.add(
        Text.assemble(
            (f"{PASTA_ANALISES}/{plano.pasta.name}/", "bold green"),
            ("   novo" if plano.arquivamento is None else "   refeito", "dim"),
        )
    )
    ramo.add(
        Text.assemble(
            ("+ ", "green"), (plano.tabela.nome, ""),
            (f"   {len(plano.normalidade.variaveis)} variável(is), uma por linha", "dim"),
        )
    )

    if plano.com_graficos:
        ramo.add(
            Text.assemble(
                ("+ ", "green"), (f"{len(plano.graficos)} gráfico(s) Q-Q .png", ""),
            )
        )
        sem_figura = len(plano.normalidade.variaveis) - len(plano.graficos)
        if sem_figura:
            ramo.add(
                Text(
                    f"({sem_figura} sem figura: não há reta de referência possível)",
                    style = "yellow",
                )
            )
    else:
        ramo.add(Text("(sem gráficos: --sem-graficos)", style = "yellow"))

    ramo.add(
        Text.assemble(
            ("+ ", "green"), ("manifesto.json", "bold"),
            (f"   índice de {plano.manifesto.total_artefatos} artefato(s)", "dim"),
        )
    )

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap cruzamento

@app.command()
def cruzamento(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Cruza pares de variáveis categóricas: uma tabela por par.

    Para cada par da lista `cruzamento:` do projeto.yaml, uma tabela com cada
    combinação de categorias, quantos casos e o percentual sobre quem respondeu as
    duas. Quem não respondeu uma delas sai numa linha própria, e o Total é o do
    banco — o mesmo das tabelas de frequência. Tudo em `3. Análises/cruzamento/`,
    com um `manifesto.json`.

    Os pares se escrevem na ficha, um por linha:

        cruzamento:
          - \\[sexo, escolaridade]

    As duas variáveis precisam estar marcadas `categorica` no dicionario.csv —
    inclusive uma numérica de poucos valores, como uma escala de 0 a 5.

    Rodar de novo arquiva a rodada anterior inteira em `2. Versões antigas/`.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # O `pandas` entra aqui dentro, como em todo comando que abre o banco: o
    # `listar`, que roda várias vezes por dia, não deve pagar por ele.
    from .banco import BancoError
    from .cruzamento import CruzamentoError, executar_cruzamento, preparar_cruzamento

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_cruzamento(raiz, aba = aba, conferir = not rapido)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except CruzamentoError as erro:
        raise _abortar("Cruzamento", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    _mostrar_cruzamento(plano)

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            "Repita com [bold]--sim[/bold] para gerar a pasta."
        )
        return

    try:
        resultado = executar_cruzamento(plano)
    except OSError as erro:
        raise _falha_na_escrita(plano.pasta, erro) from erro

    _rodada_escrita("Cruzamento escrito.", plano, resultado)


def _mostrar_cruzamento(plano: PlanoCruzamento) -> None:
    """
    O que o cruzamento mostra antes de escrever — no comando dele e no `analisar`.
    """
    console.print(_cabecalho_do_cruzamento(plano))
    for par in plano.cruzamento.pares:
        console.print(_tabela_do_cruzamento(par))
    for aviso in plano.cruzamento.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_do_cruzamento(plano))


def _cabecalho_do_cruzamento(plano: PlanoCruzamento) -> Text:
    """
    Quem, qual banco, se dá para confiar nele, e quantos pares entram.
    """
    cruzamento = plano.cruzamento
    ficha = cruzamento.ficha
    banco = cruzamento.banco

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (banco.versao.arquivo, "bold"),
        ("  ·  ", "dim"), (banco.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{banco.linhas} linhas × {banco.colunas} colunas", ""),
    )
    if banco.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{banco.leitura.aba}"', "")))

    cabecalho.append("\n")
    if banco.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif banco.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    quantos = len(cruzamento.pares)
    cabecalho.append(
        Text.assemble(
            ("  ·  ", "dim"),
            (f"{quantos} {_plural(quantos, 'par', 'pares')}", ""),
            (" da lista `cruzamento:` do projeto.yaml", "dim"),
        )
    )
    return cabecalho


def _tabela_do_cruzamento(par: ParCruzado) -> Table:
    """
    A tabela de um par, com as mesmas células do `.csv`.

    Inteira, e não um resumo por par como o da descritiva: a tabela é o produto
    deste comando, e a simulação existe para você ler o que vai para o documento
    antes de escrevê-lo. A linha do `Total` em negrito e a `(sem informação)`
    apagada são as mesmas marcas que o `.docx` vai dar a elas.
    """
    from .descritiva import ROTULO_FALTANTE, ROTULO_TOTAL

    # `Text` no título e nos cabeçalhos, e não a string: são rótulos do
    # dicionário, e um `Idade [anos]` perderia o colchete como marcação do rich —
    # o cuidado que o `_abortar` já toma com as mensagens de erro.
    tabela = Table(
        title = Text(par.rotulo, style = "bold"), title_justify = "left",
        show_header = True, header_style = "bold",
    )
    for posicao, nome in enumerate(par.tabela.colunas):
        if posicao < 2:
            tabela.add_column(Text(nome), overflow = "fold")
        else:
            tabela.add_column(Text(nome), justify = "right", no_wrap = True)

    ultima = len(par.tabela.linhas) - 1
    for posicao, celulas in enumerate(par.tabela.linhas):
        # A soma é a última linha; uma categoria `Total` no meio não é ela.
        estilo = (
            "bold" if posicao == ultima and celulas[0] == ROTULO_TOTAL
            else "dim" if celulas[0] == ROTULO_FALTANTE
            else ""
        )
        tabela.add_row(*(Text(celula, style = estilo) for celula in celulas))
    return tabela


def _arvore_do_cruzamento(plano: PlanoCruzamento) -> Tree:
    """
    Desenha o que `executar_cruzamento` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.arquivamento is not None:
        de, para = plano.arquivamento
        quantos = len([p for p in de.iterdir()])
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        ramo.add(
            Text.assemble(
                (f"{para.name}/", "yellow"),
                (f"   recebe a rodada anterior ({quantos} arquivo(s))", "dim"),
            )
        )

    ramo = arvore.add(
        Text.assemble(
            (f"{PASTA_ANALISES}/{plano.pasta.name}/", "bold green"),
            ("   novo" if plano.arquivamento is None else "   refeito", "dim"),
        )
    )
    for par in plano.cruzamento.pares:
        ramo.add(
            Text.assemble(
                ("+ ", "green"), (par.tabela.nome, ""),
                (f"   {len(par.combinacoes)} combinação(ões)", "dim"),
            )
        )
    ramo.add(
        Text.assemble(
            ("+ ", "green"), ("manifesto.json", "bold"),
            (f"   índice de {plano.manifesto.total_artefatos} artefato(s)", "dim"),
        )
    )

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap associacao

@app.command()
def associacao(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Testa a associação entre pares de variáveis categóricas.

    Para cada par da lista `associacao:` do projeto.yaml, o teste que a regra de
    Cochran escolhe: qui-quadrado quando nenhuma frequência esperada é menor que 1
    e no máximo 20% das caselas têm esperada menor que 5 — com a correção de Yates
    nas tabelas 2×2 —, e exato de Fisher nos outros casos. Os dois como o R faz.
    Sai uma tabela só, com variável 1, variável 2, n, teste, p-valor e o V de
    Cramér — o tamanho da associação, de 0 a 1 —, em `3. Análises/associacao/`,
    com um `manifesto.json`.

    Os pares se escrevem na ficha — um par, ou uma variável contra várias:

        associacao:
          - \\[sexo, desfecho]
          - desfecho: \\[sexo, escolaridade, tabagismo]

    As variáveis precisam estar marcadas `categorica` no dicionario.csv —
    inclusive uma numérica de poucos valores, como uma escala de 0 a 5.

    Rodar de novo arquiva a rodada anterior inteira em `2. Versões antigas/`.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # O `pandas` e o `scipy` entram aqui dentro, como em todo comando que abre o
    # banco: o `listar`, que roda várias vezes por dia, não deve pagar por eles.
    from .associacao import AssociacaoError, executar_associacao, preparar_associacao
    from .banco import BancoError

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_associacao(raiz, aba = aba, conferir = not rapido)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except AssociacaoError as erro:
        raise _abortar("Associação", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    _mostrar_associacao(plano)

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            "Repita com [bold]--sim[/bold] para gerar a pasta."
        )
        return

    try:
        resultado = executar_associacao(plano)
    except OSError as erro:
        raise _falha_na_escrita(plano.pasta, erro) from erro

    _rodada_escrita("Associação escrita.", plano, resultado)


def _mostrar_associacao(plano: PlanoAssociacao) -> None:
    """
    O que a associação mostra antes de escrever — no comando dela e no `analisar`.
    """
    console.print(_cabecalho_da_associacao(plano))
    console.print(_tabela_da_associacao(plano.associacao))
    console.print(_nota_da_associacao(plano.associacao))
    for aviso in plano.associacao.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_da_associacao(plano))


def _cabecalho_da_associacao(plano: PlanoAssociacao) -> Text:
    """
    Quem, qual banco, se dá para confiar nele, e quantos pares entram.
    """
    associacao = plano.associacao
    ficha = associacao.ficha
    banco = associacao.banco

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (banco.versao.arquivo, "bold"),
        ("  ·  ", "dim"), (banco.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{banco.linhas} linhas × {banco.colunas} colunas", ""),
    )
    if banco.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{banco.leitura.aba}"', "")))

    cabecalho.append("\n")
    if banco.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif banco.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    quantos = len(associacao.pares)
    cabecalho.append(
        Text.assemble(
            ("  ·  ", "dim"),
            (f"{quantos} {_plural(quantos, 'par', 'pares')}", ""),
            (" da lista `associacao:` do projeto.yaml", "dim"),
        )
    )
    return cabecalho


def _tabela_da_associacao(associacao: Associacao) -> Table:
    """
    Uma linha por par, com as mesmas células do `.csv`.

    A tabela do terminal lê as células que vão para o disco e não reformata nada —
    dois formatadores para o mesmo p é como o terminal diz `0.042` enquanto o
    arquivo diz `0,042`. O p abaixo de 0,05 sai em negrito: é o destaque de quem
    lê a simulação, e ele fica no terminal — o documento não marca nada.
    """
    from .normalidade import ALFA

    tabela = Table(show_header = True, header_style = "bold")
    for posicao, nome in enumerate(associacao.tabela.colunas):
        if posicao in (2, 4, 5):  # n, p-valor e V: números, à direita
            tabela.add_column(Text(nome), justify = "right", no_wrap = True)
        else:
            tabela.add_column(Text(nome), overflow = "fold")

    for par, celulas in zip(associacao.pares, associacao.tabela.linhas, strict=True):
        if not par.testado:
            estilo_p = "dim"
        elif par.p is not None and par.p < ALFA:
            estilo_p = "bold"
        else:
            estilo_p = ""
        tabela.add_row(
            Text(celulas[0]),
            Text(celulas[1]),
            Text(celulas[2]),
            Text(celulas[3], style = "" if par.testado else "yellow"),
            Text(celulas[4], style = estilo_p),
            Text(celulas[5], style = "" if par.v_de_cramer is not None else "dim"),
        )
    return tabela


def _nota_da_associacao(associacao: Associacao) -> Text:
    """
    Por que cada par foi para o teste em que foi, e quantos testes são.

    As frases são as mesmas das notas do `.csv` — uma por par, montadas num lugar
    só —, e saem na simulação porque é nela que se confere a escolha antes de ela
    ir para o documento.
    """
    from .associacao import TESTE_FISHER, TESTE_QUI_QUADRADO, TESTE_YATES

    corpo = Text("\nEscolha do teste (regra de Cochran):", style = "bold")
    for par in associacao.pares:
        corpo.append("\n")
        corpo.append(Text(par.justificativa, style = "dim"))

    testados = len(associacao.testados)
    contagem = [
        (associacao.quantos(TESTE_QUI_QUADRADO), "qui-quadrado"),
        (associacao.quantos(TESTE_YATES), "qui-quadrado com Yates"),
        (associacao.quantos(TESTE_FISHER), "exato de Fisher"),
    ]
    resumo = ", ".join(f"{quantos} {nome}" for quantos, nome in contagem if quantos)
    corpo.append("\n\n")
    corpo.append(
        Text.assemble(
            (f"{testados} {_plural(testados, 'teste', 'testes')}", "bold"),
            (f" ({resumo})" if resumo else "", ""),
            (
                ". Cada linha é um teste, sem correção para comparações múltiplas."
                if testados > 1 else ".",
                "dim",
            ),
        )
    )
    return corpo


def _arvore_da_associacao(plano: PlanoAssociacao) -> Tree:
    """
    Desenha o que `executar_associacao` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.arquivamento is not None:
        de, para = plano.arquivamento
        quantos = len([p for p in de.iterdir()])
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        ramo.add(
            Text.assemble(
                (f"{para.name}/", "yellow"),
                (f"   recebe a rodada anterior ({quantos} arquivo(s))", "dim"),
            )
        )

    ramo = arvore.add(
        Text.assemble(
            (f"{PASTA_ANALISES}/{plano.pasta.name}/", "bold green"),
            ("   novo" if plano.arquivamento is None else "   refeito", "dim"),
        )
    )
    ramo.add(
        Text.assemble(
            ("+ ", "green"), (plano.tabela.nome, ""),
            (f"   {len(plano.associacao.pares)} par(es), um por linha", "dim"),
        )
    )
    ramo.add(
        Text.assemble(
            ("+ ", "green"), ("manifesto.json", "bold"),
            (f"   índice de {plano.manifesto.total_artefatos} artefato(s)", "dim"),
        )
    )

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap correlacao

@app.command()
def correlacao(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira."
    ),
    sem_graficos: bool = typer.Option(
        False, "--sem-graficos",
        help = "Escreve só a tabela. Mais rápido, e o matplotlib nem é carregado."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Correlaciona pares de variáveis: Pearson, Spearman ou Kendall.

    Para cada par da lista `correlacao:` do projeto.yaml, o método que a regra dos
    pressupostos escolhe: Kendall quando alguma das duas tem até 10 valores
    distintos, com repetição (escala ou código); Spearman quando alguma é
    categórica ou quando o Shapiro-Wilk rejeita a normal em alguma das duas; e
    Pearson nos outros casos. Os três como o cor.test do R. Sai uma tabela só, com
    variável 1, variável 2, n, método, coeficiente, IC 95% e p-valor, e uma
    dispersão por par, em `3. Análises/correlacao/`, com um `manifesto.json`.

    Os pares se escrevem na ficha — um par, um par com o método, ou uma variável
    contra várias:

        correlacao:
          - \\[idade, imc]
          - idade: \\[pressao, colesterol]
          - \\[dor, ansiedade, kendall]

    O terceiro nome do par, quando vem, manda no método: pearson, spearman ou
    kendall. Uma escala marcada `categorica` entra se o código for número — pela
    ordem dos códigos, e só por Spearman ou Kendall.

    Rodar de novo arquiva a rodada anterior inteira em `2. Versões antigas/`.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # O `pandas`, o `scipy` e o `matplotlib` entram aqui dentro, como em todo
    # comando que abre o banco: o `listar`, que roda várias vezes por dia, não deve
    # pagar por eles.
    from .banco import BancoError
    from .correlacao import CorrelacaoError, executar_correlacao, preparar_correlacao

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_correlacao(
            raiz, aba = aba, conferir = not rapido, com_graficos = not sem_graficos
        )
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except CorrelacaoError as erro:
        raise _abortar("Correlação", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    _mostrar_correlacao(plano)

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            "Repita com [bold]--sim[/bold] para gerar a pasta."
        )
        return

    try:
        resultado = executar_correlacao(plano)
    except OSError as erro:
        raise _falha_na_escrita(plano.pasta, erro) from erro

    _rodada_escrita("Correlação escrita.", plano, resultado)


def _mostrar_correlacao(plano: PlanoCorrelacao) -> None:
    """
    O que a correlação mostra antes de escrever — no comando dela e no `analisar`.
    """
    console.print(_cabecalho_da_correlacao(plano))
    console.print(_tabela_da_correlacao(plano.correlacao))
    console.print(_nota_da_correlacao(plano.correlacao))
    for aviso in plano.correlacao.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_da_correlacao(plano))


def _cabecalho_da_correlacao(plano: PlanoCorrelacao) -> Text:
    """
    Quem, qual banco, se dá para confiar nele, e quantos pares entram.
    """
    correlacao = plano.correlacao
    ficha = correlacao.ficha
    banco = correlacao.banco

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (banco.versao.arquivo, "bold"),
        ("  ·  ", "dim"), (banco.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{banco.linhas} linhas × {banco.colunas} colunas", ""),
    )
    if banco.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{banco.leitura.aba}"', "")))

    cabecalho.append("\n")
    if banco.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif banco.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    quantos = len(correlacao.pares)
    cabecalho.append(
        Text.assemble(
            ("  ·  ", "dim"),
            (f"{quantos} {_plural(quantos, 'par', 'pares')}", ""),
            (" da lista `correlacao:` do projeto.yaml", "dim"),
        )
    )
    return cabecalho


def _tabela_da_correlacao(correlacao: Correlacao) -> Table:
    """
    Uma linha por par, com as mesmas células do `.csv`.

    A tabela do terminal lê as células que vão para o disco e não reformata nada —
    dois formatadores para o mesmo coeficiente é como o terminal diz `0.31` enquanto
    o arquivo diz `0,31`. O p abaixo de 0,05 sai em negrito, e o método escrito na
    ficha contra a regra sai em amarelo: são destaques de quem lê a simulação, e
    ficam no terminal — o documento não marca nada.
    """
    from .normalidade import ALFA

    tabela = Table(show_header = True, header_style = "bold")
    for posicao, nome in enumerate(correlacao.tabela.colunas):
        if posicao in (2, 4, 5, 6):  # n, coeficiente, IC e p-valor: números, à direita
            tabela.add_column(Text(nome), justify = "right", no_wrap = True)
        else:
            tabela.add_column(Text(nome), overflow = "fold")

    for par, celulas in zip(correlacao.pares, correlacao.tabela.linhas, strict=True):
        if not par.testado:
            estilo_metodo, estilo_p = "yellow", "dim"
        else:
            contra = par.escolha is not None and par.escolha.contra_a_regra
            estilo_metodo = "yellow" if contra else ""
            coeficiente = par.coeficiente
            estilo_p = "bold" if coeficiente is not None and coeficiente.p < ALFA else ""
        tabela.add_row(
            Text(celulas[0]),
            Text(celulas[1]),
            Text(celulas[2]),
            Text(celulas[3], style = estilo_metodo),
            Text(celulas[4], style = "" if par.testado else "dim"),
            Text(celulas[5], style = "" if par.testado else "dim"),
            Text(celulas[6], style = estilo_p),
        )
    return tabela


def _nota_da_correlacao(correlacao: Correlacao) -> Text:
    """
    Por que cada par foi para o método em que foi, e quantos testes são.

    As frases são as mesmas das notas do `.csv` — uma por par, montadas num lugar
    só —, e saem na simulação porque é nela que se confere a escolha antes de ela
    ir para o documento. Quando a ficha escolheu contra a regra, a frase diz o que
    a regra teria escolhido.
    """
    from .correlacao import KENDALL, PEARSON, SPEARMAN

    corpo = Text("\nEscolha do método (regra dos pressupostos):", style = "bold")
    for par in correlacao.pares:
        corpo.append("\n")
        contra = par.escolha is not None and par.escolha.contra_a_regra
        corpo.append(Text(par.justificativa, style = "yellow" if contra else "dim"))

    testados = len(correlacao.testados)
    contagem = [
        (correlacao.quantos(PEARSON), PEARSON),
        (correlacao.quantos(SPEARMAN), SPEARMAN),
        (correlacao.quantos(KENDALL), KENDALL),
    ]
    resumo = ", ".join(f"{quantos} {nome}" for quantos, nome in contagem if quantos)
    na_ficha = len(correlacao.pela_ficha)
    corpo.append("\n\n")
    corpo.append(
        Text.assemble(
            (f"{testados} {_plural(testados, 'teste', 'testes')}", "bold"),
            (f" ({resumo})" if resumo else "", ""),
            (
                f"; {na_ficha} com o método escrito na ficha" if na_ficha else "",
                "",
            ),
            (
                ". Cada linha é um teste, sem correção para comparações múltiplas."
                if testados > 1 else ".",
                "dim",
            ),
        )
    )
    return corpo


def _arvore_da_correlacao(plano: PlanoCorrelacao) -> Tree:
    """
    Desenha o que `executar_correlacao` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.arquivamento is not None:
        de, para = plano.arquivamento
        quantos = len([p for p in de.iterdir()])
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        ramo.add(
            Text.assemble(
                (f"{para.name}/", "yellow"),
                (f"   recebe a rodada anterior ({quantos} arquivo(s))", "dim"),
            )
        )

    ramo = arvore.add(
        Text.assemble(
            (f"{PASTA_ANALISES}/{plano.pasta.name}/", "bold green"),
            ("   novo" if plano.arquivamento is None else "   refeito", "dim"),
        )
    )
    ramo.add(
        Text.assemble(
            ("+ ", "green"), (plano.tabela.nome, ""),
            (f"   {len(plano.correlacao.pares)} par(es), um por linha", "dim"),
        )
    )

    if plano.com_graficos:
        ramo.add(
            Text.assemble(
                ("+ ", "green"), (f"{len(plano.graficos)} dispersão(ões) .png", ""),
            )
        )
        sem_figura = len(plano.correlacao.pares) - len(plano.graficos)
        if sem_figura:
            ramo.add(
                Text(f"({sem_figura} sem figura: o par não foi testado)", style = "yellow")
            )
    else:
        ramo.add(Text("(sem gráficos: --sem-graficos)", style = "yellow"))

    ramo.add(
        Text.assemble(
            ("+ ", "green"), ("manifesto.json", "bold"),
            (f"   índice de {plano.manifesto.total_artefatos} artefato(s)", "dim"),
        )
    )

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap comparacao

@app.command()
def comparacao(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Compara: contra um valor de referência, entre grupos ou entre medidas.

    Para cada item da lista `comparacao:` do projeto.yaml, o teste que a regra dos
    pressupostos escolhe: o paramétrico quando o Shapiro-Wilk não rejeita a normal, e o
    de postos quando rejeita. Contra um valor de referência, o t de Student para uma
    amostra, ou o Wilcoxon. Entre os dois grupos de uma variável categórica, o t de
    Welch — o padrão do t.test —, ou o Mann-Whitney; o t de Student roda quando está
    escrito no item. Entre três grupos ou mais, a ANOVA de Welch — o padrão do
    oneway.test —, ou o Kruskal-Wallis; a clássica roda quando está escrita no item.
    Entre duas medidas nos mesmos casos — antes e depois, ou dois métodos —, o t pareado,
    ou o Wilcoxon pareado, com a normalidade olhada nas diferenças. Nas medidas repetidas
    — a mesma medida, três vezes ou mais, nos mesmos casos —, a ANOVA de medidas
    repetidas, sempre com a correção de Greenhouse-Geisser, ou o Friedman. Todos como o R
    os calcula; os dois Wilcoxon e o Mann-Whitney com o intervalo de Hodges-Lehmann. Sai
    uma tabela por delineamento em `3. Análises/comparacao/`, com um `manifesto.json`.

    Os itens se escrevem na ficha — a variável e a referência, com ponto decimal; a
    variável e a de grupo; ou as medidas nos mesmos casos, com a marca — `pareado:` para
    duas, `repetidas:` para três ou mais:

        comparacao:
          - \\[imc, 25]
          - \\[pas, 120, t]
          - \\[imc, sexo]
          - pareado: \\[pas_0, pas_1]
          - repetidas: \\[pas_0, pas_1, pas_2]

    O terceiro nome, quando vem, manda no teste: `t` roda o t mesmo contra a regra, e
    `wilcoxon`, `mannwhitney` ou `kruskal`, o de postos. Nas medidas nos mesmos casos, o
    método vem na chave `metodo:`, na linha de baixo — `t` ou `wilcoxon` com duas
    medidas, `anova` ou `friedman` com três ou mais.

    Rodar de novo arquiva a rodada anterior inteira em `2. Versões antigas/`.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # O `pandas` e o `scipy` entram aqui dentro, como em todo comando que abre o
    # banco: o `listar`, que roda várias vezes por dia, não deve pagar por eles.
    from .banco import BancoError
    from .comparacao import ComparacaoError, executar_comparacao, preparar_comparacao

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_comparacao(raiz, aba = aba, conferir = not rapido)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except ComparacaoError as erro:
        raise _abortar("Comparação", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    _mostrar_comparacao(plano)

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            "Repita com [bold]--sim[/bold] para gerar a pasta."
        )
        return

    try:
        resultado = executar_comparacao(plano)
    except OSError as erro:
        raise _falha_na_escrita(plano.pasta, erro) from erro

    _rodada_escrita("Comparação escrita.", plano, resultado)


def _mostrar_comparacao(plano: PlanoComparacao) -> None:
    """
    O que a comparação mostra antes de escrever — no comando dela e no `analisar`.
    """
    console.print(_cabecalho_da_comparacao(plano))
    for tabela in _tabelas_da_comparacao(plano.comparacao):
        console.print(tabela)
    console.print(_nota_da_comparacao(plano.comparacao))
    for aviso in plano.comparacao.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_da_comparacao(plano))


def _cabecalho_da_comparacao(plano: PlanoComparacao) -> Text:
    """
    Quem, qual banco, se dá para confiar nele, e quantos itens entram.
    """
    comparacao = plano.comparacao
    ficha = comparacao.ficha
    banco = comparacao.banco

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (banco.versao.arquivo, "bold"),
        ("  ·  ", "dim"), (banco.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{banco.linhas} linhas × {banco.colunas} colunas", ""),
    )
    if banco.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{banco.leitura.aba}"', "")))

    cabecalho.append("\n")
    if banco.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif banco.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    quantos = len(comparacao.variaveis)
    cabecalho.append(
        Text.assemble(
            ("  ·  ", "dim"),
            (f"{quantos} {_plural(quantos, 'item', 'itens')}", ""),
            (" da lista `comparacao:` do projeto.yaml", "dim"),
        )
    )
    return cabecalho


def _tabelas_da_comparacao(comparacao: Comparacao) -> list[Table]:
    """
    Uma tabela por delineamento, com as mesmas células do `.csv`.

    A tabela do terminal lê as células que vão para o disco e não reformata nada —
    dois formatadores para a mesma média é como o terminal diz `25.93` enquanto o
    arquivo diz `25,93`. As linhas de cada item saem da mesma `linhas_da_tabela` que
    monta o arquivo: uma na uma amostra, o bloco da comparação e dos grupos entre
    grupos.

    O p abaixo de 0,05 sai em negrito, e a linha sem teste ou com o método escrito
    contra a regra sai com a coluna `teste` em amarelo: são destaques de quem lê a
    simulação, e ficam no terminal — o documento não marca nada.
    """
    from .comparacao import ESPECIE_POS_TESTE, linhas_da_tabela
    from .normalidade import ALFA

    # n, referência e p-valor: números, à direita. Pelo nome, e não pela posição —
    # cada delineamento tem as suas colunas.
    a_direita = {"n", "referência", "p-valor"}
    tabelas: list[Table] = []
    # O pós-teste fica no `.csv` e no documento; aqui, uma frase por item, na nota.
    for csv in (t for t in comparacao.tabelas if t.especie != ESPECIE_POS_TESTE):
        tabela = Table(
            show_header = True, header_style = "bold", title = csv.titulo,
            title_style = "bold", title_justify = "left",
        )
        for nome in csv.colunas:
            if nome in a_direita:
                tabela.add_column(Text(nome), justify = "right", no_wrap = True)
            else:
                tabela.add_column(Text(nome), overflow = "fold")

        teste = csv.colunas.index("teste")
        valor = csv.colunas.index("p-valor")
        for variavel in comparacao.do_delineamento(csv.especie):
            contra = variavel.escolha is not None and variavel.escolha.contra_a_regra
            resultado = variavel.resultado
            if resultado is None:
                estilo_teste, estilo_p = "yellow", "dim"
            else:
                estilo_teste = "yellow" if contra else ""
                estilo_p = "bold" if resultado.p < ALFA else ""
            for ordem, celulas in enumerate(linhas_da_tabela(variavel)):
                estilos = [""] * len(celulas)
                if ordem == 0:
                    estilos[teste], estilos[valor] = estilo_teste, estilo_p
                    if not variavel.testada:
                        estilos = [
                            "dim" if celula == "—" and posicao != teste else estilo
                            for posicao, (celula, estilo) in enumerate(
                                zip(celulas, estilos, strict=True)
                            )
                        ]
                tabela.add_row(
                    *(Text(celula, style = estilo)
                      for celula, estilo in zip(celulas, estilos, strict=True))
                )
        tabelas.append(tabela)
    return tabelas


def _nota_da_comparacao(comparacao: Comparacao) -> Text:
    """
    Por que cada item foi para o teste em que foi, e quantos testes são.

    As frases são as mesmas das notas do `.csv` — uma por item, montadas num lugar
    só —, e saem na simulação porque é nela que se confere a escolha antes de ela ir
    para o documento. Quando a ficha escolheu contra a regra, ou quando a regra
    escolheu um teste que ainda não existe, a frase sai em amarelo.
    """
    corpo = Text("\nEscolha do teste (regra dos pressupostos):", style = "bold")
    for variavel in comparacao.variaveis:
        corpo.append("\n")
        destaque = not variavel.testada or (
            variavel.escolha is not None and variavel.escolha.contra_a_regra
        )
        corpo.append(Text(variavel.justificativa, style = "yellow" if destaque else "dim"))

    frases = [frase for variavel in comparacao.variaveis if (frase := variavel.frase_do_pos_teste)]
    if frases:
        corpo.append(Text("\n\nPós-teste (três grupos ou medidas ou mais):", style = "bold"))
        for frase in frases:
            corpo.append("\n")
            corpo.append(Text(frase, style = "dim"))

    testadas = len(comparacao.testadas)
    sem_teste = len(comparacao.sem_teste)
    na_ficha = len(comparacao.pela_ficha)
    corpo.append("\n\n")
    corpo.append(
        Text.assemble(
            (f"{testadas} {_plural(testadas, 'teste', 'testes')}", "bold"),
            (f"; {sem_teste} {_plural(sem_teste, 'item', 'itens')} sem teste"
             if sem_teste else "", ""),
            (
                f"; {na_ficha} com o método escrito na ficha" if na_ficha else "",
                "",
            ),
            (
                ". Cada item é um teste, sem correção para comparações múltiplas"
                + ("; os pós-testes ajustam os p dos pares de cada item." if frases else ".")
                if testadas > 1 else ".",
                "dim",
            ),
        )
    )
    return corpo


def _arvore_da_comparacao(plano: PlanoComparacao) -> Tree:
    """
    Desenha o que `executar_comparacao` escreveria, lendo o próprio plano.
    """
    from .comparacao import ESPECIE_POS_TESTE, UMA_AMOSTRA

    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.arquivamento is not None:
        de, para = plano.arquivamento
        quantos = len([p for p in de.iterdir()])
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        ramo.add(
            Text.assemble(
                (f"{para.name}/", "yellow"),
                (f"   recebe a rodada anterior ({quantos} arquivo(s))", "dim"),
            )
        )

    ramo = arvore.add(
        Text.assemble(
            (f"{PASTA_ANALISES}/{plano.pasta.name}/", "bold green"),
            ("   novo" if plano.arquivamento is None else "   refeito", "dim"),
        )
    )
    for tabela in plano.tabelas:
        if tabela.especie == ESPECIE_POS_TESTE:
            ramo.add(
                Text.assemble(
                    ("+ ", "green"), (tabela.nome, ""),
                    (f"   pós-teste, {len(tabela.linhas)} pares", "dim"),
                )
            )
            continue
        itens = len(plano.comparacao.do_delineamento(tabela.especie))
        forma = "um por linha" if tabela.especie == UMA_AMOSTRA else "um bloco por item"
        ramo.add(
            Text.assemble(
                ("+ ", "green"), (tabela.nome, ""),
                (f"   {itens} item(ns), {forma}", "dim"),
            )
        )
    ramo.add(
        Text.assemble(
            ("+ ", "green"), ("manifesto.json", "bold"),
            (f"   índice de {plano.manifesto.total_artefatos} artefato(s)", "dim"),
        )
    )

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap regressao

@app.command()
def regressao(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira."
    ),
    sem_graficos: bool = typer.Option(
        False, "--sem-graficos",
        help = "Escreve só as tabelas. Mais rápido, e o matplotlib nem é carregado."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Ajusta modelos de regressão: linear simples, linear múltipla ou logística.

    Para cada modelo da lista `regressao:` do projeto.yaml, o tipo do desfecho no
    dicionário escolhe a regressão: desfecho numérico, a linear — simples com um
    preditor, múltipla com dois ou mais —; categórico de duas categorias, a
    logística. Os números são os do lm e do glm do R. Sai um resumo com uma linha
    por modelo, uma tabela de coeficientes por modelo — o OR, na logística — e, nas
    lineares, as figuras dos resíduos, em `3. Análises/regressao/`, com um
    `manifesto.json`.

    Os modelos se escrevem na ficha, o desfecho antes dos dois-pontos:

        regressao:
          - pas: \\[idade]
          - pas: \\[idade, imc, sexo]
          - obito: \\[idade, sexo]
            evento: Sim

    Uma categórica entre os preditores entra contra a primeira categoria do
    dicionário. O evento da logística é a segunda categoria do desfecho no
    dicionário, ou a da chave `evento:`.

    Rodar de novo arquiva a rodada anterior inteira em `2. Versões antigas/`.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    from .banco import BancoError
    from .regressao import RegressaoError, executar_regressao, preparar_regressao

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_regressao(
            raiz, aba = aba, conferir = not rapido, com_graficos = not sem_graficos
        )
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except RegressaoError as erro:
        raise _abortar("Regressão", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    _mostrar_regressao(plano)

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            "Repita com [bold]--sim[/bold] para gerar a pasta."
        )
        return

    try:
        resultado = executar_regressao(plano)
    except OSError as erro:
        raise _falha_na_escrita(plano.pasta, erro) from erro

    _rodada_escrita("Regressão escrita.", plano, resultado)


def _mostrar_regressao(plano: PlanoRegressao) -> None:
    """
    O que a regressão mostra antes de escrever — no comando dela e no `analisar`.
    """
    console.print(_cabecalho_da_regressao(plano))
    console.print(_tabela_da_regressao(plano.regressao))
    for tabela in _tabelas_dos_coeficientes(plano.regressao):
        console.print(tabela)
    console.print(_nota_da_regressao(plano.regressao))
    for aviso in plano.regressao.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_da_regressao(plano))


def _cabecalho_da_regressao(plano: PlanoRegressao) -> Text:
    """
    Quem, qual banco, se dá para confiar nele, e quantos modelos entram.
    """
    regressao = plano.regressao
    ficha = regressao.ficha
    banco = regressao.banco

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (banco.versao.arquivo, "bold"),
        ("  ·  ", "dim"), (banco.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{banco.linhas} linhas × {banco.colunas} colunas", ""),
    )
    if banco.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{banco.leitura.aba}"', "")))

    cabecalho.append("\n")
    if banco.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif banco.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    quantos = len(regressao.modelos)
    cabecalho.append(
        Text.assemble(
            ("  ·  ", "dim"),
            (f"{quantos} {_plural(quantos, 'modelo', 'modelos')}", ""),
            (" da lista `regressao:` do projeto.yaml", "dim"),
        )
    )
    return cabecalho


def _tabela_da_regressao(regressao: Regressao) -> Table:
    """
    O resumo, uma linha por modelo, com as mesmas células do `regressao.csv`. O p
    do modelo abaixo de 0,05 sai em negrito, e o modelo que não saiu, em amarelo.
    """
    from .normalidade import ALFA

    tabela = Table(show_header = True, header_style = "bold")
    for posicao, nome in enumerate(regressao.tabela.colunas):
        if posicao in (3, 6):  # n e p-valor: números, à direita
            tabela.add_column(Text(nome), justify = "right", no_wrap = True)
        else:
            tabela.add_column(Text(nome), overflow = "fold")

    for modelo, celulas in zip(regressao.modelos, regressao.tabela.linhas, strict=True):
        ajuste = modelo.ajuste
        estilo_teste = "" if ajuste is not None else "yellow"
        estilo_p = "bold" if ajuste is not None and ajuste.p_do_teste < ALFA else ""
        tabela.add_row(
            *(Text(celula) for celula in celulas[:5]),
            Text(celulas[5], style = estilo_teste),
            Text(celulas[6], style = estilo_p),
        )
    return tabela


def _tabelas_dos_coeficientes(regressao: Regressao) -> list[Table]:
    """
    Uma tabela por modelo ajustado, com as células do `coef_*.csv` dele e o título
    dele em cima. A linha da categoria de referência sai apagada.
    """
    from .regressao import REFERENCIA

    tabelas = []
    for dados in regressao.coeficientes:
        tabela = Table(
            title = Text(dados.titulo, style = "bold"),
            title_justify = "left",
            show_header = True,
            header_style = "bold",
        )
        for posicao, nome in enumerate(dados.colunas):
            if posicao == 0:
                tabela.add_column(Text(nome), overflow = "fold")
            else:
                tabela.add_column(Text(nome), justify = "right", no_wrap = True)
        for celulas in dados.linhas:
            estilo = "dim" if celulas[1] == REFERENCIA else ""
            tabela.add_row(*(Text(celula, style = estilo) for celula in celulas))
        tabelas.append(tabela)
    return tabelas


def _nota_da_regressao(regressao: Regressao) -> Text:
    """
    Por que cada modelo é o que é — as mesmas frases das notas do `.csv` —, e
    quantos saíram.
    """
    from .regressao import MODELOS

    corpo = Text("\nModelos (pelo tipo do desfecho no dicionário):", style = "bold")
    for modelo in regressao.modelos:
        corpo.append("\n")
        corpo.append(Text(modelo.justificativa, style = "dim" if modelo.ajustado else "yellow"))

    ajustados = len(regressao.ajustados)
    contagem = ", ".join(
        f"{regressao.quantos(nome)} {nome.lower()}" for nome in MODELOS if regressao.quantos(nome)
    )
    corpo.append("\n\n")
    corpo.append(
        Text.assemble(
            (f"{ajustados} {_plural(ajustados, 'modelo ajustado', 'modelos ajustados')}", "bold"),
            (f" ({contagem})" if contagem else "", ""),
            (
                ". Cada modelo é ajustado à parte, sem correção para comparações múltiplas."
                if ajustados > 1 else ".",
                "dim",
            ),
        )
    )
    return corpo


def _arvore_da_regressao(plano: PlanoRegressao) -> Tree:
    """
    Desenha o que `executar_regressao` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.arquivamento is not None:
        de, para = plano.arquivamento
        quantos = len([p for p in de.iterdir()])
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        ramo.add(
            Text.assemble(
                (f"{para.name}/", "yellow"),
                (f"   recebe a rodada anterior ({quantos} arquivo(s))", "dim"),
            )
        )

    ramo = arvore.add(
        Text.assemble(
            (f"{PASTA_ANALISES}/{plano.pasta.name}/", "bold green"),
            ("   novo" if plano.arquivamento is None else "   refeito", "dim"),
        )
    )
    ramo.add(
        Text.assemble(
            ("+ ", "green"), (plano.tabela.nome, ""),
            (f"   {len(plano.regressao.modelos)} modelo(s), um por linha", "dim"),
        )
    )
    coeficientes = len(plano.regressao.coeficientes)
    if coeficientes:
        ramo.add(
            Text.assemble(
                ("+ ", "green"), (f"{coeficientes} tabela(s) de coeficientes .csv", ""),
                ("   uma por modelo ajustado", "dim"),
            )
        )
    if plano.com_graficos:
        if plano.graficos:
            ramo.add(
                Text.assemble(
                    ("+ ", "green"), (f"{len(plano.graficos)} figura(s) .png", ""),
                    ("   resíduos e Q-Q de cada linear", "dim"),
                )
            )
    else:
        ramo.add(Text("(sem gráficos: --sem-graficos)", style = "yellow"))

    ramo.add(
        Text.assemble(
            ("+ ", "green"), ("manifesto.json", "bold"),
            (f"   índice de {plano.manifesto.total_artefatos} artefato(s)", "dim"),
        )
    )

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap caracterizacao

@app.command()
def caracterizacao(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Monta a Tabela 1: a caracterização dos participantes, por grupo.

    Para cada item da lista `caracterizacao:` do projeto.yaml, uma tabela: as variáveis
    nas linhas, uma coluna por categoria do grupo, o Total e o p. A numérica sai em média
    (DP) ou em mediana [Q1 a Q3], pela regra da comparação entre grupos — o Shapiro-Wilk
    em cada grupo —, com o t de Welch ou o Mann-Whitney, e com a ANOVA de Welch ou o
    Kruskal-Wallis entre três grupos ou mais; a categórica, em n (%), com o qui-quadrado
    ou o exato de Fisher, pela regra de Cochran da associação. O p sai com a letra do
    teste, e a legenda embaixo da tabela. Quem não tem o grupo fica fora da tabela.

    Os itens se escrevem na ficha — o grupo antes dos dois-pontos; `por:` e o grupo, para
    todas as variáveis do dicionário; ou só a lista, sem grupo, para a tabela só com o
    Total:

        caracterizacao:
          - sexo: \\[idade, imc, escolaridade]
          - por: sexo
            p: nao
          - \\[idade, imc, sexo]

    `p: nao`, na linha de baixo do item, tira a coluna do p — num ensaio randomizado, em
    que não se testa a linha de base. Sai um .csv por item em
    `3. Análises/caracterizacao/`, com um `manifesto.json`.

    Rodar de novo arquiva a rodada anterior inteira em `2. Versões antigas/`.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # O `pandas` e o `scipy` entram aqui dentro, como em todo comando que abre o
    # banco: o `listar`, que roda várias vezes por dia, não deve pagar por eles.
    from .banco import BancoError
    from .caracterizacao import (
        CaracterizacaoError,
        executar_caracterizacao,
        preparar_caracterizacao,
    )

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_caracterizacao(raiz, aba = aba, conferir = not rapido)
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except CaracterizacaoError as erro:
        raise _abortar("Caracterização", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    _mostrar_caracterizacao(plano)

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            "Repita com [bold]--sim[/bold] para gerar a pasta."
        )
        return

    try:
        resultado = executar_caracterizacao(plano)
    except OSError as erro:
        raise _falha_na_escrita(plano.pasta, erro) from erro

    _rodada_escrita("Caracterização escrita.", plano, resultado)


def _mostrar_caracterizacao(plano: PlanoCaracterizacao) -> None:
    """
    O que a caracterização mostra antes de escrever — no comando dela e no `analisar`.
    """
    console.print(_cabecalho_da_caracterizacao(plano))
    for tabela in _tabelas_da_caracterizacao(plano.caracterizacao):
        console.print(tabela)
    console.print(_nota_da_caracterizacao(plano.caracterizacao))
    for aviso in plano.caracterizacao.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_da_caracterizacao(plano))


def _cabecalho_da_caracterizacao(plano: PlanoCaracterizacao) -> Text:
    """
    Quem, qual banco, se dá para confiar nele, e quantas tabelas entram.
    """
    caracterizacao = plano.caracterizacao
    ficha = caracterizacao.ficha
    banco = caracterizacao.banco

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (banco.versao.arquivo, "bold"),
        ("  ·  ", "dim"), (banco.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{banco.linhas} linhas × {banco.colunas} colunas", ""),
    )
    if banco.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{banco.leitura.aba}"', "")))

    cabecalho.append("\n")
    if banco.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif banco.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    quantas = len(caracterizacao.tabelas)
    cabecalho.append(
        Text.assemble(
            ("  ·  ", "dim"),
            (f"{quantas} {_plural(quantas, 'tabela', 'tabelas')}", ""),
            (" da lista `caracterizacao:` do projeto.yaml", "dim"),
        )
    )
    return cabecalho


def _tabelas_da_caracterizacao(caracterizacao: Caracterizacao) -> list[Table]:
    """
    Uma tabela por item, com as mesmas células do `.csv`, e o rodapé dela embaixo.

    A tabela do terminal lê as células que vão para o disco e não reformata nada. O
    recuo das categorias, que o `.csv` não tem — ele é apresentação —, sai aqui como no
    documento. O p abaixo de 0,05 sai em negrito, e a linha sem teste numa tabela que
    leva o p sai com o traço apagado: são destaques de quem lê a simulação, e ficam no
    terminal.
    """
    from .normalidade import ALFA

    tabelas: list[Table] = []
    for csv in caracterizacao.tabelas:
        tabela = Table(
            show_header = True, header_style = "bold", title = csv.titulo,
            title_style = "bold", title_justify = "left",
            caption = "\n".join(csv.rodape) or None, caption_justify = "left",
        )
        for posicao, nome in enumerate(csv.cabecalho):
            if csv.com_p and posicao == len(csv.cabecalho) - 1:  # o p: número, à direita
                tabela.add_column(Text(nome), justify = "right", no_wrap = True)
            else:
                tabela.add_column(Text(nome), overflow = "fold")

        for caracteristica in csv.caracteristicas:
            if not caracteristica.testada:
                estilo_p = "dim"
            elif caracteristica.p is not None and caracteristica.p < ALFA:
                estilo_p = "bold"
            else:
                estilo_p = ""
            for ordem, celulas in enumerate(csv.linhas_de(caracteristica)):
                primeira = Text(("  " if ordem else "") + celulas[0])
                resto = [Text(celula) for celula in celulas[1:]]
                if csv.com_p and ordem == 0:
                    resto[-1].stylize(estilo_p)
                tabela.add_row(primeira, *resto)
        tabelas.append(tabela)
    return tabelas


def _nota_da_caracterizacao(caracterizacao: Caracterizacao) -> Text:
    """
    Por que cada linha saiu na forma e no teste em que saiu, e quantos testes são.

    As frases são as mesmas das notas do `.csv` — as da comparação e as da associação —, e
    saem na simulação porque é nela que se confere a escolha antes de ela ir para o
    documento. A linha sem teste numa tabela que leva o p sai em amarelo.
    """
    corpo = Text("\nEscolha da forma e do teste:", style = "bold")
    for tabela in caracterizacao.tabelas:
        for caracteristica in tabela.caracteristicas:
            if not caracteristica.escolha:
                continue
            destaque = tabela.com_p and not caracteristica.testada
            corpo.append("\n")
            corpo.append(Text(caracteristica.escolha, style = "yellow" if destaque else "dim"))

    testadas = len(caracterizacao.testadas)
    sem_teste = len(caracterizacao.sem_teste)
    corpo.append("\n\n")
    corpo.append(
        Text.assemble(
            (f"{testadas} {_plural(testadas, 'teste', 'testes')}", "bold"),
            (f"; {sem_teste} {_plural(sem_teste, 'linha', 'linhas')} sem teste"
             if sem_teste else "", ""),
            (
                ". Cada linha é um teste, sem correção para comparações múltiplas."
                if testadas > 1 else ".",
                "dim",
            ),
        )
    )
    return corpo


def _arvore_da_caracterizacao(plano: PlanoCaracterizacao) -> Tree:
    """
    Desenha o que `executar_caracterizacao` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.arquivamento is not None:
        de, para = plano.arquivamento
        quantos = len([p for p in de.iterdir()])
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        ramo.add(
            Text.assemble(
                (f"{para.name}/", "yellow"),
                (f"   recebe a rodada anterior ({quantos} arquivo(s))", "dim"),
            )
        )

    ramo = arvore.add(
        Text.assemble(
            (f"{PASTA_ANALISES}/{plano.pasta.name}/", "bold green"),
            ("   novo" if plano.arquivamento is None else "   refeito", "dim"),
        )
    )
    for tabela in plano.caracterizacao.tabelas:
        quantas = len(tabela.caracteristicas)
        grupo = f", por {tabela.rotulo_do_grupo}" if tabela.grupo is not None else ", sem grupo"
        ramo.add(
            Text.assemble(
                ("+ ", "green"), (tabela.arquivo, ""),
                (f"   {quantas} {_plural(quantas, 'variável', 'variáveis')}{grupo}", "dim"),
            )
        )
    ramo.add(
        Text.assemble(
            ("+ ", "green"), ("manifesto.json", "bold"),
            (f"   índice de {plano.manifesto.total_artefatos} artefato(s)", "dim"),
        )
    )

    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    return arvore


# flatcap analisar

@dataclass(frozen=True)
class _Tela:
    """
    O que o terminal sabe de uma análise: como mostrá-la antes de escrever, a frase
    de depois de escrita e a linha dela na tabela do lote.
    """

    mostrar: Callable[[Any], None]
    escrita: str
    resumo: Callable[[Any], str]


def _sem_teste(quantos: int) -> str:
    return f", {quantos} sem teste" if quantos else ""


def _resumo_da_descritiva(plano: PlanoDescritiva) -> str:
    descritiva = plano.descritiva
    quantas = len(descritiva.variaveis)
    texto = f"{quantas} {_plural(quantas, 'variável', 'variáveis')}"
    return texto + (f", {len(descritiva.fora)} fora" if descritiva.fora else "")


def _resumo_da_normalidade(plano: PlanoNormalidade) -> str:
    normalidade = plano.normalidade
    quantas = len(normalidade.variaveis)
    return f"{quantas} {_plural(quantas, 'numérica', 'numéricas')}" + _sem_teste(
        len(normalidade.nao_testadas)
    )


def _resumo_do_cruzamento(plano: PlanoCruzamento) -> str:
    quantos = len(plano.cruzamento.pares)
    return f"{quantos} {_plural(quantos, 'par', 'pares')}"


def _resumo_da_associacao(plano: PlanoAssociacao) -> str:
    associacao = plano.associacao
    quantos = len(associacao.pares)
    return f"{quantos} {_plural(quantos, 'par', 'pares')}" + _sem_teste(
        quantos - len(associacao.testados)
    )


def _resumo_da_correlacao(plano: PlanoCorrelacao) -> str:
    correlacao = plano.correlacao
    quantos = len(correlacao.pares)
    return f"{quantos} {_plural(quantos, 'par', 'pares')}" + _sem_teste(
        quantos - len(correlacao.testados)
    )


def _resumo_da_regressao(plano: PlanoRegressao) -> str:
    regressao = plano.regressao
    quantos = len(regressao.modelos)
    sem_modelo = quantos - len(regressao.ajustados)
    return f"{quantos} {_plural(quantos, 'modelo', 'modelos')}" + (
        f", {sem_modelo} sem modelo" if sem_modelo else ""
    )


def _resumo_da_comparacao(plano: PlanoComparacao) -> str:
    comparacao = plano.comparacao
    quantos = len(comparacao.variaveis)
    return f"{quantos} {_plural(quantos, 'item', 'itens')}" + _sem_teste(
        len(comparacao.sem_teste)
    )


def _resumo_da_caracterizacao(plano: PlanoCaracterizacao) -> str:
    caracterizacao = plano.caracterizacao
    quantas = len(caracterizacao.tabelas)
    return f"{quantas} {_plural(quantas, 'tabela', 'tabelas')}" + _sem_teste(
        len(caracterizacao.sem_teste)
    )


# Pelo nome da análise, o mesmo do `analises.REGISTRO` — e há teste que exige os dois
# iguais: uma análise que o lote rodasse sem estar aqui seria uma análise que ele não
# saberia mostrar. As funções `_mostrar_*` são as que o comando de cada análise chama,
# e a frase é a mesma que ele diz: o lote é a soma dos comandos também na tela.
_NA_TELA: dict[str, _Tela] = {
    ANALISE_CARACTERIZACAO: _Tela(
        _mostrar_caracterizacao, "Caracterização escrita.", _resumo_da_caracterizacao
    ),
    ANALISE_DESCRITIVA: _Tela(
        _mostrar_descritiva, "Descritiva escrita.", _resumo_da_descritiva
    ),
    ANALISE_CRUZAMENTO: _Tela(
        _mostrar_cruzamento, "Cruzamento escrito.", _resumo_do_cruzamento
    ),
    ANALISE_ASSOCIACAO: _Tela(
        _mostrar_associacao, "Associação escrita.", _resumo_da_associacao
    ),
    ANALISE_NORMALIDADE: _Tela(
        _mostrar_normalidade, "Normalidade escrita.", _resumo_da_normalidade
    ),
    ANALISE_CORRELACAO: _Tela(
        _mostrar_correlacao, "Correlação escrita.", _resumo_da_correlacao
    ),
    ANALISE_COMPARACAO: _Tela(
        _mostrar_comparacao, "Comparação escrita.", _resumo_da_comparacao
    ),
    ANALISE_REGRESSAO: _Tela(
        _mostrar_regressao, "Regressão escrita.", _resumo_da_regressao
    ),
}


@app.command()
def analisar(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    aba: str | None = typer.Option(
        None, "--aba", metavar = "NOME",
        help = "Planilha a ler, quando o .xlsx tiver mais de uma. Sem isso, a primeira. "
               "Vale para todas as análises."
    ),
    sem_graficos: bool = typer.Option(
        False, "--sem-graficos",
        help = "Escreve só as tabelas. Mais rápido, e o matplotlib nem é carregado."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 dos arquivos. Útil com bancos muito grandes."
    ),
    resumo: bool = typer.Option(
        False, "--resumo",
        help = "Mostra só a tabela do lote, sem a saída de cada análise."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Roda, de uma vez, as análises da lista `analises:` do projeto.yaml.

    Na ordem da lista, que é também a ordem das seções do relatório. Cada análise
    roda como o comando dela: a mesma saída no terminal, os mesmos arquivos em
    `3. Análises/`, a mesma linha no `historico.md`. No fim, uma tabela com uma
    linha por análise.

    A lista se escreve na ficha, com os nomes das análises:

        analises: \\[descritiva, normalidade, correlacao, comparacao]

    Os pares, os itens e os modelos continuam nos blocos de cada análise —
    `correlacao:`, `comparacao:`, `regressao:`. Lista vazia faz o comando recusar:
    ele obedece à ficha, e não escolhe análise nenhuma.

    Todas são preparadas antes de qualquer uma ser escrita. Se uma recusar, nada é
    escrito nem arquivado, e as recusas saem todas juntas. O relatório fica de
    fora: leia as tabelas e rode `flatcap relatorio` depois.

    Para rodar uma análise só, o comando dela continua valendo.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # O `analises.py` não traz o `pandas`; quem traz é cada análise, no `preparar_*`
    # dela. O import fica aqui dentro pelo mesmo motivo dos outros comandos.
    from .analises import (
        AnalisesError,
        AnalisesRecusadasError,
        DicionarioDoLoteError,
        executar_analises,
        preparar_analises,
    )
    from .banco import BancoError

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_analises(
            raiz, aba = aba, conferir = not rapido, com_graficos = not sem_graficos
        )
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except BancoError as erro:
        raise _abortar("Banco de dados", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except DicionarioDoLoteError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except AnalisesRecusadasError as erro:
        # Um painel por recusa, com o título da análise — o mesmo painel que o
        # comando dela abriria —, e o fecho do lote por último.
        for recusa in erro.recusas:
            erro_console.print(
                Panel(Text(recusa.mensagem), title = recusa.titulo, border_style = "red")
            )
        raise _abortar("Análises", erro.resumo) from erro
    except AnalisesError as erro:
        raise _abortar("Análises", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    total = len(plano.etapas)
    if not resumo:
        for posicao, etapa in enumerate(plano.etapas, start = 1):
            if posicao > 1:
                console.print()
            console.print(_regua_da_etapa(posicao, total, etapa))
            _NA_TELA[etapa.nome].mostrar(etapa.plano)
        console.print()
        console.print(Rule(Text("O lote", style = "bold"), align = "left"))

    console.print(_cabecalho_do_lote(plano))
    console.print(_tabela_do_lote(plano))
    if resumo:
        for aviso in _avisos_das_etapas(plano):
            erro_console.print(aviso)
    for aviso in plano.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_do_lote(plano))

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            f"Repita com [bold]--sim[/bold] para escrever "
            f"{'a análise' if total == 1 else f'as {total} análises'}."
        )
        return

    def ao_escrever(feita: Feita) -> None:
        _rodada_escrita(_NA_TELA[feita.nome].escrita, feita.etapa.plano, feita.resultado)

    try:
        resultado = executar_analises(plano, ao_escrever = ao_escrever)
    except OSError as erro:
        raise _abortar(
            "Escrita em disco",
            f"Detalhe técnico: {erro}\n\n{_notas(erro)}\n\n"
            "Confira as pastas antes de rodar de novo."
        ) from erro
    except KeyboardInterrupt as erro:
        # Ctrl+C no meio do lote. O `click` diria só «Aborted!», e aqui a pergunta
        # que sobra é qual análise ficou escrita e qual ficou pela metade — a mesma
        # frase que acabou de ir para o `historico.md`.
        erro_console.print(
            Panel(Text(_notas(erro)), title = "Interrompido", border_style = "yellow")
        )
        raise typer.Exit(code = 130) from None

    for aviso in resultado.avisos:
        erro_console.print(Text(aviso, style = "yellow"))

    console.print(
        f"\n[green]Lote escrito.[/green] {total} "
        f"{_plural(total, 'análise', 'análises')} da lista em {PASTA_ANALISES}/"
    )
    console.print(
        Text(
            "Leia as tabelas antes do documento: "
            f"`flatcap relatorio {plano.ficha.record_id} --sim` monta o .docx com as "
            "rodadas de agora.",
            style = "dim",
        )
    )


def _notas(erro: BaseException) -> str:
    """
    As notas que o `executar_analises` prende ao erro: onde o lote parou.
    """
    return "\n".join(getattr(erro, "__notes__", ()))


def _regua_da_etapa(posicao: int, total: int, etapa: Etapa) -> Rule:
    """
    A linha que abre a saída de cada análise, com a posição dela no lote.
    """
    return Rule(
        Text.assemble((f"{posicao}/{total}  ", "dim"), (etapa.nome, "bold")),
        align = "left",
        style = "dim",
    )


def _cabecalho_do_lote(plano: PlanoAnalises) -> Text:
    """
    Quem, qual banco, se dá para confiar nele, e quantas análises a lista pede.

    O banco é o de todas: cada análise o abriu por conta própria, e todas abriram a
    versão vigente da ficha.
    """
    ficha = plano.ficha
    banco = plano.banco

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Banco ", "dim"), (banco.versao.arquivo, "bold"),
        ("  ·  ", "dim"), (banco.tamanho_legivel, "dim"),
        ("  ·  ", "dim"),
        (f"{banco.linhas} linhas × {banco.colunas} colunas", ""),
    )
    if banco.leitura.aba:
        cabecalho.append(Text.assemble(("  ·  ", "dim"), (f'planilha "{banco.leitura.aba}"', "")))

    cabecalho.append("\n")
    if banco.confere is True:
        cabecalho.append(Text("Integridade confere com a ficha", style = "green"))
    elif banco.confere is False:
        cabecalho.append(
            Text("ALTERADO: o arquivo não confere com o sha256 da ficha", style = "red bold")
        )
    else:
        cabecalho.append(Text("Integridade não conferida (--rapido)", style = "dim"))

    quantas = len(plano.etapas)
    cabecalho.append(
        Text.assemble(
            ("  ·  ", "dim"),
            (f"{quantas} {_plural(quantas, 'análise', 'análises')}", ""),
            (" da lista `analises:` do projeto.yaml", "dim"),
        )
    )
    return cabecalho


def _tabela_do_lote(plano: PlanoAnalises) -> Table:
    """
    Uma linha por análise, na ordem da lista: o que entra nela, quantos arquivos, e
    se a rodada é a primeira ou refaz uma anterior.

    «Sem teste» aparece aqui porque é o que se procura primeiro depois de uma
    simulação longa: a linha que a regra escolheu e o FlatCap ainda não calcula, ou o
    par que não tinha casos para o teste.
    """
    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("#", justify = "right", no_wrap = True)
    tabela.add_column("Análise", no_wrap = True)
    tabela.add_column("O que entra", overflow = "fold")
    tabela.add_column("Arquivos", justify = "right", no_wrap = True)
    tabela.add_column("Rodada", no_wrap = True)

    for posicao, etapa in enumerate(plano.etapas, start = 1):
        entra = _NA_TELA[etapa.nome].resumo(etapa.plano)
        tabela.add_row(
            Text(str(posicao)),
            Text(etapa.nome),
            Text(entra, style = "yellow" if "sem teste" in entra else ""),
            Text(str(len(etapa.arquivos))),
            Text("nova", style = "dim") if etapa.arquivamento is None else Text("refeita"),
        )
    return tabela


def _avisos_das_etapas(plano: PlanoAnalises) -> list[Text]:
    """
    Os avisos de cada análise, para o `--resumo`, que não mostra a saída delas.

    Os do banco saem uma vez só: toda análise os repete no começo da lista dela, e
    sete cópias do mesmo aviso de leitura esconderiam o que é de cada uma.
    """
    do_banco = tuple(plano.banco.avisos)
    textos = [Text(f"\n{aviso}", style = "yellow") for aviso in do_banco]
    for etapa in plano.etapas:
        for aviso in etapa.conteudo.avisos:
            if aviso in do_banco:
                continue
            textos.append(
                Text.assemble(
                    ("\n", ""), (f"{etapa.nome}: ", "bold yellow"), (aviso, "yellow")
                )
            )
    return textos


def _arvore_do_lote(plano: PlanoAnalises) -> Tree:
    """
    Desenha o que `executar_analises` escreveria, lendo o próprio plano.

    As pastas, e não os arquivos: os arquivos de cada análise estão na árvore dela,
    logo acima. Aqui é o lote inteiro de uma vez — o que vai para
    `2. Versões antigas/` e o que nasce ou se refaz em `3. Análises/`.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    arquivadas = [etapa for etapa in plano.etapas if etapa.arquivamento is not None]
    if arquivadas:
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        for etapa in arquivadas:
            de, para = etapa.arquivamento
            quantos = len([p for p in de.iterdir()])
            ramo.add(
                Text.assemble(
                    (f"{para.name}/", "yellow"),
                    (f"   recebe a rodada anterior ({quantos} arquivo(s))", "dim"),
                )
            )

    ramo = arvore.add(Text(f"{PASTA_ANALISES}/"))
    for etapa in plano.etapas:
        ramo.add(
            Text.assemble(
                (f"{etapa.pasta.name}/", "bold green"),
                ("   novo" if etapa.arquivamento is None else "   refeito", "dim"),
                (f" · {len(etapa.arquivos)} arquivo(s)", "dim"),
            )
        )

    linhas = len(plano.etapas) + 1
    arvore.add(
        Text.assemble(
            (ARQUIVO_HISTORICO, ""),
            (f"   + {linhas} linhas — uma de cada análise e a do lote", "dim"),
        )
    )
    return arvore


# flatcap relatorio

@app.command()
def relatorio(
    identificador: str = typer.Argument(
        ...,
        help = "record_id ou matrícula do projeto, como aparece no `flatcap listar`."
    ),
    template: Path | None = typer.Option(
        None, "--template", metavar = "ARQUIVO",
        help = "Um .docx para herdar estilos, cabeçalho e capa. Sem isso, o "
               "template.docx da pasta do projeto, da do cliente ou do FLATCAP_ROOT."
    ),
    titulo: str | None = typer.Option(
        None, "--titulo", metavar = "TEXTO",
        help = "O título na primeira linha do documento."
    ),
    rapido: bool = typer.Option(
        False, "--rapido",
        help = "Não reconfere o sha256 do banco. Útil com bancos muito grandes."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Monta o relatório .docx a partir das análises já rodadas.

    Varre `3. Análises/`, lê o `manifesto.json` de cada rodada que estiver lá e
    monta um documento com as seções de todas elas, cada uma com as tabelas e as
    figuras que a análise escreveu. A descritiva dá uma seção por variável, na
    ordem do dicionário; o cruzamento, uma seção por par; a normalidade, a
    tabela de pressupostos e os Q-Q. As notas dos `.csv` ficam nos `.csv`.

    A ordem das análises é a da lista `analises:` do `projeto.yaml` — o que foi
    combinado na reunião. O que não estiver na lista entra depois, e o que
    estiver na lista sem rodada no disco vira um aviso aqui no terminal.

    Com uma rodada de `caracterizacao`, a Tabela 1 vem na segunda página, logo
    depois da primeira, qualquer que seja a posição dela na lista, e as seções das
    outras análises começam na página seguinte. A tabela de três grupos ou mais
    sai numa página deitada.

    Não abre o banco e não recalcula nada: os números do documento são, letra
    por letra, os dos `.csv` que estão em `3. Análises/`.

    O documento sai na raiz da pasta do projeto como
    `Relatorio_<matrícula>_AAAA-MM-DD.docx`, e o relatório anterior vai para
    `2. Versões antigas/`.

    Quando uma rodada já não descreve o que está na pasta — banco novo, arquivo
    alterado, dicionário mexido — o documento é gerado assim mesmo, com o aviso
    escrito dentro dele.

    Escrito o documento, o `status:` do projeto.yaml passa para `pronto`.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    # Nem `pandas` nem `matplotlib` entram neste comando: o relatório lê os
    # manifestos e os `.csv` das rodadas, e é só isso. O `python-docx` entra só
    # na execução, dentro do `executar_relatorio`.
    from .manifesto import ManifestoError
    from .relatorio import (
        TITULO_PADRAO,
        RelatorioError,
        executar_relatorio,
        preparar_relatorio,
    )

    cfg = _configuracao(env)

    try:
        raiz = localizar_projeto(cfg.root, identificador)
        plano = preparar_relatorio(
            raiz,
            template = template,
            conferir = not rapido,
            titulo = titulo or TITULO_PADRAO,
        )
    except FichaError as erro:
        raise _abortar("Projeto", str(erro)) from erro
    except DicionarioError as erro:
        raise _abortar("Dicionário", str(erro)) from erro
    except ManifestoError as erro:
        raise _abortar("Manifesto da análise", str(erro)) from erro
    except RelatorioError as erro:
        raise _abortar("Relatório", str(erro)) from erro
    except OSError as erro:
        raise _abortar("Leitura em disco", str(erro)) from erro

    console.print(_cabecalho_do_relatorio(plano))
    console.print(_tabela_do_relatorio(plano.relatorio))
    for bloco in _alertas_no_terminal(plano.relatorio):
        console.print(bloco)
    for bloco in _fora_do_relatorio(plano.relatorio):
        console.print(bloco)
    for aviso in plano.relatorio.avisos:
        erro_console.print(Text(f"\n{aviso}", style = "yellow"))
    console.print(_arvore_do_relatorio(plano))

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito nem arquivado.\n"
            "Repita com [bold]--sim[/bold] para gerar o documento."
        )
        return

    try:
        resultado = executar_relatorio(plano)
    except RelatorioError as erro:
        raise _abortar("Relatório", str(erro)) from erro
    except OSError as erro:
        raise _falha_na_escrita(plano.raiz, erro) from erro

    for aviso in resultado.avisos:
        erro_console.print(Text(aviso, style = "yellow"))

    for _, para in resultado.arquivados:
        console.print(
            Text(f"\nRelatório anterior arquivado em {PASTA_ANTIGAS}/{para.name}", style = "dim")
        )

    console.print(f"\n[green]Relatório escrito.[/green] {resultado.caminho.name}")
    if resultado.status_trocado:
        console.print(
            Text(f"O projeto passou para `{STATUS_PRONTO}` no {ARQUIVO_PROJETO}.", style = "dim")
        )
    if plano.relatorio.alertas:
        console.print(
            Text(
                f"O documento saiu com {len(plano.relatorio.alertas)} aviso(s) dentro dele. "
                "Leia antes de enviar.",
                style = "yellow",
            )
        )


@app.command()
def template(
    saida: Path | None = typer.Option(
        None, "--saida", metavar = "ARQUIVO",
        help = "Onde escrever. Sem isso, template.docx na raiz do FLATCAP_ROOT."
    ),
    sim: bool = typer.Option(
        False, "--sim",
        help = "Executa de fato. Sem esta opção o comando apenas simula."
    ),
    env: str | None = typer.Option(
        None, "--env",
        help = "Caminho de um .env alternativo."
    ),
) -> None:
    """
    Escreve o modelo .docx que o relatório usa, para você ajustar no Word.

    O modelo sai com o corpo vazio e com os seis estilos `FlatCap Titulo`,
    `FlatCap Subtitulo`, `FlatCap Secao`, `FlatCap Corpo`, `FlatCap Legenda` e
    `FlatCap Tabela` já definidos. Ajuste-os no Word — fonte, cor, tamanho —,
    ponha o logotipo no cabeçalho e salve. Todo relatório gerado daí em diante
    sai com essa cara, sem uma linha de Python.

    Tudo o que você escrever no corpo do modelo aparece **antes** do relatório, em
    todo relatório. É assim que uma capa institucional continua sendo a capa.

    POR PADRÃO APENAS SIMULA. Repita com --sim para escrever.
    """
    from .documento import ARQUIVO_TEMPLATE, escrever_template

    cfg = _configuracao(env)
    destino = Path(saida) if saida is not None else cfg.root / ARQUIVO_TEMPLATE

    existe = destino.exists()
    console.print(
        Text.assemble(
            ("Modelo ", "dim"), (str(destino), "bold"),
            ("\n", ""),
            (
                "Existe e será substituído — os seus ajustes no Word se perdem."
                if existe
                else "Novo.",
                "yellow" if existe else "dim",
            ),
        )
    )

    if not sim:
        console.print(
            "\n[yellow]Simulação.[/yellow] Nada foi escrito.\n"
            "Repita com [bold]--sim[/bold] para gravar o modelo."
        )
        return

    try:
        escrever_template(destino)
    except OSError as erro:
        raise _abortar(
            "Escrita em disco", f"Falhei ao escrever {destino}.\nDetalhe técnico: {erro}"
        ) from erro

    console.print(f"\n[green]Modelo escrito.[/green] {destino}")
    console.print(
        Text(
            "Abra no Word, ajuste os estilos `FlatCap *` e o cabeçalho, e salve. O "
            "relatório procura o template.docx na pasta do projeto, depois na do "
            "cliente e por fim no FLATCAP_ROOT.",
            style = "dim",
        )
    )


def _cabecalho_do_relatorio(plano: PlanoRelatorio) -> Text:
    """
    Quem, de quais análises, sobre qual banco, com qual modelo e qual título.

    As análises entram nomeadas e na ordem em que saem no documento, porque é
    aqui que se descobre — antes de abrir o `.docx` — que a normalidade não
    entrou porque ninguém a rodou.

    O título entra pelo mesmo motivo: sem ele, `--titulo` só se conferia depois
    de executar, que é exatamente o que a simulação existe para evitar.
    """
    relatorio = plano.relatorio
    ficha = relatorio.ficha
    manifesto = relatorio.manifesto
    analises = " · ".join(relatorio.analises) or "(nenhuma)"

    cabecalho = Text.assemble(
        (rotulo_do_projeto(ficha.raiz), "bold"),
        ("  ·  ", "dim"), ("registro ", "dim"), (ficha.record_id or "?", "bold"),
        ("  ·  ", "dim"), ("status ", "dim"), (ficha.status or "?", ""),
        "\n",
        ("Análises ", "dim"), (analises, "bold"),
        ("  ·  ", "dim"), ("rodada ", "dim"),
        (f"{manifesto.gerado_em:%d/%m/%Y %H:%M}", ""),
        ("  ·  ", "dim"), ("banco ", "dim"),
        (str(manifesto.banco.get("arquivo", "?")), ""),
        "\n",
        (f"{len(relatorio.secoes)} seção(ões)", ""),
        ("  ·  ", "dim"),
        (f"{plano.total_tabelas} tabela(s) e {plano.total_figuras} figura(s)", ""),
        ("  ·  ", "dim"), ("modelo ", "dim"),
        (
            str(plano.template) if plano.template else "(nenhum — estilos padrão)",
            "" if plano.template else "dim",
        ),
        "\n",
        ("Título ", "dim"), (relatorio.titulo, "bold"),
    )
    return cabecalho


def _tabela_do_relatorio(relatorio: Relatorio) -> Table:
    """
    Uma linha por seção do documento, com os arquivos que entram nela.

    É a mesma coluna de arquivos da descritiva, e serve para a mesma conferência:
    saber de qual variável saiu cada tabela **antes** de abrir o documento.

    A coluna `Análise` entrou quando a pasta passou a ter mais de uma rodada: a
    pergunta deixou de ser «o que entrou?» e passou a ser «o que entrou, e de
    qual rodada?». O nome aparece uma vez por bloco, e não repetido em toda
    linha — o que se lê na tela é onde uma análise acaba e a outra começa.
    """
    tabela = Table(show_header = True, header_style = "bold")
    tabela.add_column("#", justify = "right", no_wrap = True)
    tabela.add_column("Análise", no_wrap = True)
    tabela.add_column("Seção", overflow = "fold")
    tabela.add_column("Tipo", no_wrap = True)
    tabela.add_column("n", justify = "right", no_wrap = True)
    tabela.add_column("Faltantes", justify = "right", no_wrap = True)
    tabela.add_column("No documento", overflow = "fold")

    # `rodadas` vazio é o `Relatorio` montado à mão — em teste, ou por uma
    # camada de cima que não passou pela varredura. A tabela continua saindo,
    # sem o nome da análise, em vez de sair vazia.
    if relatorio.rodadas:
        pares = [
            (rodada.analise, secao)
            for rodada in relatorio.rodadas
            for secao in rodada.secoes
        ]
    else:
        pares = [("", secao) for secao in relatorio.secoes]

    anterior = ""
    for posicao, (analise, secao) in enumerate(pares, start = 1):
        proporcao = secao.faltantes / secao.n if secao.n else 0.0
        faltantes = Text("—", style = "dim")
        if secao.faltantes:
            faltantes = Text(
                f"{secao.faltantes} ({proporcao * 100:.0f}%)",
                style = "yellow" if proporcao >= 0.2 else "",
            )

        nomes = [t.arquivo for t in secao.tabelas] + [f.arquivo for f in secao.figuras]
        tabela.add_row(
            Text(str(posicao)),
            Text(analise if analise != anterior else "", style = "dim"),
            Text(secao.rotulo),
            Text(secao.tipo),
            Text(str(secao.preenchidos)),
            faltantes,
            Text(" · ".join(nomes), style = "dim"),
        )
        anterior = analise

    return tabela


def _alertas_no_terminal(relatorio: Relatorio) -> list[Panel]:
    """
    Os avisos que também vão para dentro do documento.

    Aparecem aqui **e** lá de propósito: o terminal você vê agora, o documento é o
    que sobra depois de o arquivo ser anexado a um e-mail.
    """
    if not relatorio.alertas:
        return []

    corpo = Text()
    for posicao, alerta in enumerate(relatorio.alertas):
        if posicao:
            corpo.append("\n\n")
        corpo.append(alerta.titulo, style = "bold")
        if alerta.detalhe:
            corpo.append("\n")
            corpo.append(alerta.detalhe, style = "")
    return [
        Panel(
            corpo,
            title = f"Vai escrito no documento ({len(relatorio.alertas)})",
            border_style = "yellow",
        )
    ]


def _fora_do_relatorio(relatorio: Relatorio) -> list[Panel]:
    """
    As variáveis que **nenhuma** análise descreveu, e por quê.

    Nenhuma, e não «a descritiva»: a lista `fora` da normalidade tem toda
    categórica do banco, e imprimi-la aqui diria que `sexo` ficou de fora do
    documento logo acima da linha da seção `Sexo`. Quem faz essa conta é o
    `relatorio._variaveis_de_fora`.

    Não entram no `.docx` — são diagnóstico seu, não conteúdo do cliente —, mas
    aparecem aqui pelo mesmo motivo da Fase 5: "não está no relatório" e "ninguém
    reparou que ela existia" são coisas diferentes.
    """
    if not relatorio.fora:
        return []

    corpo = Text()
    for posicao, item in enumerate(relatorio.fora):
        if posicao:
            corpo.append("\n")
        corpo.append(item.variavel, style = "bold")
        corpo.append(" — ")
        corpo.append(item.motivo)
    return [
        Panel(
            corpo,
            title = f"Fora do documento ({len(relatorio.fora)})",
            border_style = "dim",
        )
    ]


def _arvore_do_relatorio(plano: PlanoRelatorio) -> Tree:
    """
    Desenha o que `executar_relatorio` escreveria, lendo o próprio plano.
    """
    arvore = Tree(Text(str(plano.raiz), style = "dim"))

    if plano.arquivamentos:
        ramo = arvore.add(Text(f"{PASTA_ANTIGAS}/"))
        for _, para in plano.arquivamentos:
            ramo.add(Text.assemble((para.name, "yellow"), ("   recebe o anterior", "dim")))

    arvore.add(
        Text.assemble(
            (plano.destino.name, "bold green"),
            (
                "   novo" if not plano.arquivamentos else "   refeito",
                "dim",
            ),
        )
    )
    arvore.add(Text.assemble((ARQUIVO_HISTORICO, ""), ("   + 1 linha", "dim")))
    if plano.muda_o_status:
        anterior = plano.relatorio.ficha.status or "(em branco)"
        arvore.add(
            Text.assemble(
                (ARQUIVO_PROJETO, ""),
                (f"   status: {anterior} → {STATUS_PRONTO}", "dim"),
            )
        )
    return arvore


if __name__ == "__main__":
    app()
