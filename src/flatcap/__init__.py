# SPDX-FileCopyrightText: 2026 Matheus Fernandes
# SPDX-License-Identifier: GPL-3.0-or-later
"""
FlatCap — o pacote é organizado em camadas finas, cada uma com uma responsabilidade:

    config.py      lê e valida credenciais e caminhos (.env)
    redcap.py      conversa com a API do REDCap
    modelo.py      traduz o questionário para o domínio (Cliente)
    nomes.py       regra de nomenclatura das pastas (cliente e projeto) e busca no disco
    projeto.py     monta a pasta do projeto: decide um Plano e depois o escreve
    ficha.py       lê e escreve o projeto.yaml; encontra o projeto a partir de um id
    dados.py       versiona os bancos: adiciona, roda a anterior, confere o disco
    painel.py      o `flatcap status`: o status e o prazo de cada projeto, e a troca
    banco.py       abre a versão vigente do banco como um quadro do pandas
    dicionario.py  lê, funde e escreve o dicionario.csv
    perfil.py      diagnostica o banco e escreve o perfil.md
    manifesto.py   o formato do manifesto.json e o contrato de saída das análises
    graficos.py    desenha os .png a partir das tabelas já calculadas
    descritiva.py  obedece ao dicionário: conta, resume e monta as tabelas
    normalidade.py testa a normalidade das numéricas (Shapiro-Wilk, forma, Q-Q)
    cruzamento.py  cruza pares de categóricas: uma tabela por par
    associacao.py  testa a associação entre pares de categóricas (qui-quadrado ou Fisher)
    correlacao.py  correlaciona pares de numéricas (Pearson, Spearman ou Kendall)
    hipoteses.py   a aritmética dos testes de comparação, como o R (sem pandas)
    comparacao.py  compara contra uma referência, entre grupos e entre medidas repetidas
    regressao.py   ajusta modelos: linear simples, linear múltipla e logística
    caracterizacao.py a Tabela 1: as variáveis por grupo, pela comparação e pela associação
    analises.py    o lote: roda as análises da lista `analises:` da ficha, em ordem
    formulas.py    o que uma fórmula do documento é, antes de virar equação do Word
    metodologia.py o parágrafo de metodologia da primeira página, a partir dos manifestos
    relatorio.py   lê o manifesto e monta o conteúdo do documento
    documento.py   escreve o .docx a partir do conteúdo já montado
    amostral.py    a aritmética do tamanho da amostra, só com a biblioteca padrão
    amostragem.py  o desenho.yaml, a conta e o relatório da amostra, em 4. Amostragem/

    cli.py         expõe os comandos no terminal

A dependência anda sempre para cima nessa lista: `dados` conhece `ficha`, `ficha` conhece
`projeto`, `painel` conhece só `ficha` e `projeto`, `perfil` conhece `banco` e `dicionario`,
`descritiva` conhece `banco`, `dicionario` e `manifesto`, `formulas` não conhece ninguém,
`metodologia` conhece só o `manifesto`, `relatorio` conhece `manifesto`, `metodologia`,
`formulas`, `dicionario`, `dados` e `ficha`, e nenhuma delas conhece a `cli`. A exceção é o
par `relatorio`–`documento`: o `documento` conhece o `Relatorio` que recebe e as `formulas`
que ele traz, e o `relatorio` só chama o `documento` de dentro do `executar_relatorio`. A
`amostragem` conhece `amostral`, `formulas`, `ficha`, `manifesto` e `relatorio`, e chama o
`documento` do mesmo jeito, de dentro do `executar_amostragem`.

É o que permite testar tudo sem simular terminal — e trocar a implementação de `ficha.py` sem
que nenhum outro módulo perceba.

Duas divisões da Fase 4 valem ser lidas juntas: `banco.py` é o único módulo que abre o arquivo
do cliente, para que as Fases 5 e 6 não voltem a decidir qual arquivo é o banco; e
`dicionario.py` não importa o `pandas`, porque o formato do arquivo que guarda as decisões da
reunião não depende de como o banco foi lido.

A Fase 5 repete a divisão em outro eixo: `descritiva.py` calcula e não desenha, `graficos.py`
desenha e não calcula, e `manifesto.py` não importa nem o `pandas` nem o `matplotlib` — é o
índice que a Fase 6 lê para montar o `.docx` sem reabrir o banco.

A Fase 6 repete a divisão pela terceira vez, e cobra a promessa da segunda: `relatorio.py`
monta o conteúdo e não formata, `documento.py` formata e não decide, e **nenhum dos dois abre
o banco**. Um número que aparece no `.docx` é, letra por letra, o número que está no `.csv`
que a Fase 5 escreveu — não há uma segunda fonte para o mesmo 37%. Foi por isso que
`versao_vigente` desceu para `ficha.py` e `PASTA_DESCRITIVA` para `projeto.py`: as duas
perguntas moravam em módulos que carregam o `pandas`, e nenhuma das duas precisa dele.

## 1.1.0 — um cliente, vários projetos

A pasta do cliente deixou de ser a pasta do projeto:

    FLATCAP_ROOT/00742 - José Antônio de Sá/Projeto 006/projeto.yaml

O mesmo professor volta ao REDCap com um estudo novo e recebe um `record_id`
novo para a mesma matrícula. Antes, a segunda solicitação batia em "já existe
pasta para essa matrícula" e não tinha para onde ir.

A consequência que atravessa o pacote é de **identidade**: a matrícula
identifica a pessoa e parou de identificar o trabalho. Quem identifica o
trabalho é o `record_id`. Onde os dois eram intercambiáveis — a busca do
`ficha.localizar_projeto`, a coluna "Pasta local" do `listar`, a recusa de
duplicata do `novo` — agora há uma ordem: `record_id` primeiro, matrícula
depois e só quando ela não for ambígua.

`nomes.py` ganhou o segundo nível (`nome_do_projeto`, `projetos_do_cliente`,
`caminho_do_projeto`, `rotulo_do_projeto`) e continua sendo o único módulo que
sabe como uma pasta se chama. Pasta no formato antigo é reconhecida e
diagnosticada, nos dois módulos que esbarram nela, com um texto só
(`projeto.texto_da_migracao`) — a migração é manual, e de propósito: mover
pasta do usuário é coisa que o FlatCap nunca fez sozinho.

## 1.2.0 — a segunda análise, e o que ela cobrou

A Fase 7 acrescenta um módulo (`normalidade.py`) e um comando, e o resto da
versão é o preço de deixar de ter uma análise só. Quatro coisas mudaram de casa,
todas na mesma direção de sempre — para baixo, para o módulo que é dono da
pergunta:

**`Tabela` e `Grafico` desceram para o `manifesto.py`.** Eles são o contrato de
saída de **qualquer** análise, e moravam no módulo que importa o `pandas`. Deixá-los
lá obrigaria toda análise nova a importar a descritiva, acoplando duas análises
que não têm nada a ver uma com a outra. O `descritiva.py` reexporta os dois.

**A `SEMENTE` desceu junto**, pelo mesmo motivo que `versao_vigente` e
`formato_de_data` já tinham descido: é um valor que todo manifesto registra, e
duas sementes em dois módulos é como duas rodadas do mesmo projeto deixam de ser
reproduzíveis uma contra a outra.

**As duas recusas do dicionário ficaram públicas no `descritiva.py`**, com a
classe de erro como parâmetro. Duas regras da casa se cruzam ali: a conferência
precisa ser **uma só** (senão um comando aceita o que o outro recusou) e o painel
precisa levar o nome do comando que o usuário rodou. Passar a classe resolve as
duas sem escolher entre elas.

**O `manifesto.json` ganhou `analise` e `colunas`.** O primeiro diz de qual
análise é a rodada, sem depender do nome da pasta. O segundo diz **quais colunas
do banco** o item usou — e é ele que faz as conferências do relatório continuarem
valendo quando um item não é uma variável, como a tabela de normalidade, que fala
de todas de uma vez. O número de formato continua em `1`: os dois campos são
aditivos e não produzem interpretação errada nenhuma em quem não os conhece.

E uma que não mudou, contra a expectativa: **o `graficos.py` nunca escolheu a
pasta.** O `desenhar` sempre recebeu o caminho como parâmetro, e por isso a
normalidade escreve em `3. Análises/normalidade/` sem que uma linha dele mude. O
que ele ganhou foi a espécie `qq` e um registro de espécies no lugar do
`if/elif/else` — que, com mais de uma análise, desenhava espécie desconhecida como
gráfico de colunas em silêncio.

## 1.3.1 — o relatório passa a enxergar a segunda análise

A Fase 7 escreveu a normalidade no disco e **não** no documento. O
`preparar_relatorio` lia uma pasta de nome fixo, `3. Análises/descritiva/`, e o
`normalidade.csv` e os `qq_*.png` ficavam no disco sem que nada os apanhasse — os
dois comandos saindo com código 0, e a falta aparecendo só para quem abrisse o
`.docx` procurando. O teste t e o qui-quadrado cairiam no mesmo buraco.

São três peças, e elas se sustentam:

**O relatório varre `3. Análises/*/`.** Quem responde onde as rodadas moram é o
`projeto.pastas_das_analises`, ao lado do `pasta_da_analise` que a Fase 7 já tinha
criado para isso. Pasta com `manifesto.json` dentro é rodada; pasta sem, é pasta
sua. Nenhum nome de análise está escrito no `relatorio.py` — a próxima análise
entra no documento sem que uma linha dele mude, que era a promessa da arquitetura.

**A lista `analises:` da ficha dirige a ordem das seções.** Ela é prometida desde
a Fase 2 — *"o que foi combinado na reunião"* — e até aqui não era lida por
ninguém. O que não estiver nela sai na `ORDEM_PADRAO_DAS_ANALISES` do
`manifesto.py`, e nome escrito na ficha sem rodada no disco vira aviso no
terminal, porque quase sempre é a análise que você combinou e ainda não rodou.

**A conferência do dicionário pergunta por `colunas_usadas`.** O campo
`ItemDoManifesto.colunas` existia desde a Fase 7 e nada o lia. Comparar por
`item.variavel` funcionava enquanto todo item era uma variável; com a tabela de
normalidade, que fala de doze de uma vez e sai com `variavel=""`, todo relatório
passaria a dizer «`` saiu da descritiva depois da rodada».

O `Relatorio` ganhou `rodadas`, e `manifesto` passou a ser o **principal** — o da
descritiva quando ela existe. As propriedades do `.docx` e o cabeçalho do terminal
precisam de um banco e de uma data, e com mais de uma rodada isso deixou de ser
automático.

## 1.4.0 — o cruzamento

**`cruzamento.py`: uma tabela por par de categóricas.** Cada combinação de
categorias, quantos casos e o percentual sobre quem respondeu as duas — o `cruz()`
que se fazia à mão. Os pares vêm da lista `cruzamento:` da ficha, e a numérica de
poucos valores entra marcada `categorica` no dicionário. Sem teste e sem gráfico.

É a terceira análise e a primeira a entrar sem que o `relatorio.py` mude uma
linha: a varredura de `3. Análises/*/` da 1.3.1 a encontra sozinha. E o campo
`colunas` do manifesto, que a 1.2.0 criou esperando um par, é o que mantém as
conferências do relatório certas para uma seção que fala de duas colunas.

**`serie_de_texto` e `percentual` ficaram públicas no `descritiva.py`.** A
categoria do cruzamento sai escrita pelas mesmas funções que escrevem a tabela de
frequência da mesma variável: `1` vira `Feminino` do mesmo jeito nas duas, e um
código que o Excel leu como `1.0` não sai `1.0` em nenhuma delas.

**O `documento.py` alinha pelo conteúdo, e não pela posição.** Texto à esquerda,
número à direita. Até aqui só a primeira coluna ia à esquerda, e a segunda coluna
do cruzamento — que também é rótulo — sairia empurrada para a direita. A coluna
`leitura` da normalidade já saía assim, e passa a sair à esquerda.

## 1.5.0 — a associação

**`associacao.py`: qui-quadrado ou exato de Fisher, escolhido pela regra de
Cochran.** Os pares vêm da lista `associacao:` da ficha, em duas formas — o par
`[sexo, desfecho]` e a variável contra várias, `desfecho: [sexo, escolaridade]` —,
e saem numa tabela só: variável 1, variável 2, n, teste, p-valor e o V de Cramér.
A justificativa de cada escolha — a menor esperada e quantas caselas ficaram
abaixo de 5 — vai para as notas do `.csv` e para o manifesto, com a tabela de
contingência inteira.

**O V de Cramér sai ao lado do p**, porque o p depende do n e o V mede o tamanho
da associação. Ele usa sempre o X² de Pearson sem correção, qualquer que seja o
teste da linha, e sai também nas linhas do Fisher.

Os dois testes são os do R. O qui-quadrado é o `chisq.test` com o padrão dele:
Yates só na 2×2, e nunca maior do que a diferença. O Fisher é o `fisher.test`:
2×2 pela hipergeométrica e as maiores **exatas**, pelo algoritmo de rede. Essa
aritmética está escrita no módulo, e não importada, porque o `scipy` calcula a
tabela maior que 2×2 por simulação, sem semente — o p mudaria a cada rodada. A
conferência é contra os exemplos da documentação do R e contra a força bruta.

É a quarta análise, e de novo o `relatorio.py` não muda uma linha. Ela entra na
`ORDEM_PADRAO_DAS_ANALISES` logo depois do cruzamento, e o `valor_p` da
normalidade ficou público: o p sai escrito do mesmo jeito nas duas tabelas.

## 1.6.0 — a correlação

**`correlacao.py`: Pearson, Spearman ou Kendall, escolhido pelos pressupostos de
cada par.** Os pares vêm da lista `correlacao:` da ficha, nas duas formas da
associação, e o par aceita um terceiro nome, que é o método: `[dor, ansiedade,
kendall]`. Sem ele, a regra escolhe — Kendall quando alguma das duas tem até 10
valores distintos, com repetição; Spearman quando alguma é categórica ou quando o
Shapiro-Wilk rejeita a normal em alguma; Pearson nos outros casos. A frase de cada
escolha vai para as notas do `.csv`, para o terminal e para o manifesto, e o
método escrito contra a regra sai com aviso.

Sai uma tabela só — variável 1, variável 2, n, método, coeficiente, IC 95% e
p-valor — e uma dispersão por par, em que o ponto cresce onde vários casos
coincidem. Os três são o `cor.test` do R, e o Spearman pede aritmética escrita
aqui: o `scipy` usa sempre a aproximação t, e o R é exato até n = 1290 sem
empates, pelo algoritmo AS 89 — transcrito do `prho.c`. O intervalo do Spearman e
o do Kendall, que o R não dá, saem pela transformação de Fisher com os
erros-padrão de Bonett e Wright.

Uma escala marcada `categorica` entra, se o código for número: pela ordem dos
códigos, e só por Spearman ou Kendall.

É a quinta análise, e o `relatorio.py` continua sem mudar uma linha. O
`graficos.py` ganhou a espécie `dispersao`, o Shapiro-Wilk da normalidade ficou
público — a tabela de normalidade e a escolha da correlação saem da mesma
chamada —, e a correlação entra na `ORDEM_PADRAO_DAS_ANALISES` logo depois da
normalidade.

## 1.7.0 — a comparação

**`comparacao.py`: a média de uma numérica contra um valor de referência — o t de
Student para uma amostra.** Os itens vêm da lista `comparacao:` da ficha, `[imc,
25]`, e um terceiro nome, `t`, força o teste. Sai uma tabela só — variável, n,
média (DP), IC 95% da média, referência, teste e p-valor —, com a frase de cada
escolha nas notas do `.csv`, no terminal e no manifesto.

**Uma análise para todos os testes de comparação**, e não um módulo por teste: o
que se escreve na reunião é a pergunta, e o teste sai do delineamento e dos
pressupostos. A regra é a da correlação: o Shapiro-Wilk sobre os valores da
variável, pela mesma função da normalidade; o t quando ele não rejeita a normal, e
o Wilcoxon quando rejeita. O Wilcoxon está na regra e ainda não no cálculo: a linha
dele sai sem teste, com o motivo, e o aviso ensina a escrever `t` no item quando o
t valer ali.

**`hipoteses.py`: a aritmética dos testes, fora da análise.** Recebe números e
devolve um `Resultado`, que é o `htest` do R. O t de uma amostra é o `t.test`, pelo
`scipy`, que aqui faz igual. A fronteira existe porque o pareado é a uma amostra
sobre as diferenças, e o motor precisa estar onde os próximos delineamentos o
alcancem.

**A vírgula decimal da ficha.** `[imc, 24,9]` é lido pelo YAML como três itens, e a
recusa reconhece o engano e escreve o número certo para copiar — com o zero à
esquerda da parte decimal, que o `24,05` perderia, e o aviso de que o sinal de
`-0,5` não sobrevive à leitura.

**`descritiva.resumo_numerico` ficou pública**, com o apelido privado: a média da
tabela da comparação é, letra por letra, a do `resumo_<variável>.csv`.

É a sexta análise, e o `relatorio.py` continua sem mudar uma linha. Ela entra na
`ORDEM_PADRAO_DAS_ANALISES` no fim, depois da correlação.

## 1.8.0 — dois grupos, e o t de Student

**A comparação entre os dois grupos de uma categórica.** `[imc, sexo]` na lista
`comparacao:`, ou `sexo: [imc, idade]` para várias de uma vez. Os grupos saem do
banco, e não do dicionário: os rótulos com resposta entre os casos que responderam
as duas variáveis, pelas mesmas `serie_de_texto` e `rotulo_de` da associação, na
ordem do dicionário — que decide o sinal da diferença. Três ou mais grupos ainda não
estão no FlatCap, e o item é recusado com a frase que diz isso.

**A regra é a mesma, grupo a grupo.** O Shapiro-Wilk em cada grupo; a normal se
sustenta quando se sustenta em todos. O paramétrico da regra é o **t de Welch** — o
padrão do `t.test` do R, que não supõe variâncias iguais e dispensa o Levene —, e
ele ainda não está no FlatCap: sem método escrito, a linha sai sem teste, e o aviso
ensina a escrever `student`. **O t de Student** roda quando está escrito no item, é o
`t.test(var.equal = TRUE)` do R pelo `scipy`, e sai com o aviso de quanto o maior
desvio padrão passa do menor quando passa de duas vezes.

**Uma tabela por delineamento, na mesma pasta.** `uma_amostra.csv`, como antes, e
`dois_grupos.csv`, com um bloco por item: a linha da comparação — n, diferença das
médias com o IC 95%, teste e p — e uma linha por grupo, com n, média e desvio. O
manifesto ganha um artefato por tabela, e o documento, as duas tabelas na mesma
seção. O `relatorio.py` não mudou.

**`associacao.na_ordem_do_dicionario` ficou pública**, com o apelido privado: os
grupos da comparação saem na mesma ordem das categorias da associação.

## 1.9.0 — o t de Welch

**O paramétrico da regra entre dois grupos passa a rodar.** `[imc, sexo]` sem método
dá o t de Welch quando o Shapiro-Wilk não rejeita a normal em nenhum dos grupos: o
`t.test(x, y)` do R, o padrão dele, pelo `scipy` — cada grupo com a sua variância, os
graus de liberdade de Welch-Satterthwaite, fracionários, e o IC 95% da diferença. As
linhas que saíam sem teste por falta dele viram linhas de Welch; as que saem sem
teste agora são as da normal rejeitada, onde a regra escolhe o Mann-Whitney.

**`t` entre grupos é o de Welch**, como o `t.test` sem argumento; `welch` também, e
`welsh` é lido como ele. O de Student continua escrito, `student`, com o aviso das
variâncias — que agora diz que o de Welch não as supõe, sem o "ainda não está".

**A barreira do R para ele**: dois valores em cada grupo, porque cada grupo entra com a
sua variância, e a de um valor só não existe — o `not enough 'x' observations`. Um
grupo que não varia não barra: o t existe, com os gl do outro grupo, e o aviso de
«perda de precisão» que o `scipy` emite nesse caso é calado, porque ali a conta está
certa.

## 1.10.0 — três grupos ou mais, e a ANOVA

**A comparação entre três grupos ou mais.** O mesmo item, `[imc, escolaridade]`: o
banco diz quantos grupos há, e com três ou mais a comparação vai para a tabela
`k_grupos.csv` — o bloco da comparação e uma linha por grupo, sem a coluna da
diferença, que com k grupos não é uma só. A recusa dos três grupos, da 1.8.0, saiu.

**A regra escolhe a ANOVA de Welch**, o padrão do `oneway.test` do R, pela razão do t
de Welch — e ela ainda não está no FlatCap: sem método escrito, a linha sai sem teste,
e o aviso ensina a escrever `anova`. **A ANOVA clássica** roda quando está escrita no
item: o `oneway.test(var.equal = TRUE)`, escrito no `hipoteses.py` — quatro linhas —
porque o `f_oneway` do `scipy` dá o F e o p do R, mas não os graus de liberdade, e eles
vão para a nota. O aviso das variâncias vale para ela como para o t de Student.

**A barreira do R é a do `oneway.test`**: dois valores em cada grupo — o `aov`
aceitaria um. E uma que o R não tem: grupos que não variam por dentro, onde ele
devolve F infinito e p zero, saem sem teste.

**O método do número errado de grupos recusa e ensina a troca**: `student` numa
variável de três grupos pede `anova`; `anova` numa de dois pede `student` — com dois
grupos, o F é o t ao quadrado. Só o banco sabe quantos grupos há, e por isso essa
recusa vem depois de abri-lo, junto das outras do mesmo tipo.

**A ANOVA diz se as médias diferem, e não quais.** O pós-teste — Tukey depois da
clássica, Games-Howell depois da de Welch — fica para depois, e a nota da tabela diz
isso.

## 1.11.0 — a ANOVA de Welch

**O paramétrico da regra entre três grupos ou mais passa a rodar.** `[imc,
escolaridade]` sem método dá a ANOVA de Welch quando o Shapiro-Wilk não rejeita a
normal em nenhum dos grupos: o `oneway.test(y ~ g)` do R, o padrão dele — cada grupo
pesado pelo inverso da variância da média, e os graus de liberdade do denominador de
Welch, fracionários. Escrita no `hipoteses.py`, como a clássica, pela mesma razão: o
`f_oneway(equal_var=False)` dá o F e o p do R, e não os gl.

**`welch` escrito é o de Welch do número de grupos que o banco trouxer**: o t com dois,
a ANOVA com três ou mais. E o `t` escrito numa variável de três grupos passa a ensinar
`welch`, que agora existe.

**A barreira que o R não tem**: um grupo que não varia. O peso dele é n/0, e o R
devolve `NaN`; aqui a linha sai sem teste, com o nome do grupo. A clássica, que usa a
variância combinada dos outros, roda sobre os mesmos dados.

## 1.12.0 — as medidas repetidas

**A mesma medida, três vezes ou mais, nos mesmos casos.** O item tem a marca
`repetidas:` — `- repetidas: [pas_0, pas_1, pas_2]` —, e o método, quando vier, numa
chave ao lado, `metodo: anova`, porque a lista das medidas não tem um terceiro lugar.
Duas numéricas soltas seriam um pareado, ou um `[idade, imc]` escrito por engano; a
marca diz que são a mesma medida. Com duas medidas a recusa diz que a pergunta é a do
t pareado, que ainda não está no FlatCap e vai usar esta mesma forma.

**A ANOVA de medidas repetidas, sempre com a correção de Greenhouse-Geisser**, pela
razão do Welch: a correção custa pouco quando a esfericidade vale, protege quando não
vale, e o Mauchly sai da frente. É o `anova.mlm` do R com `test = "Spherical"` — o F do
`aov` com `Error(caso / medida)`, e o p da coluna `G-G Pr` —, transcrito no
`hipoteses.py`, porque o `scipy` não tem; o ε e o F conferem com a conta em frações
melhor do que o próprio `anova.mlm`, que erra na décima casa. O `Resultado` ganha o
campo `epsilon`, e a frase da escolha o traz: `F = 37,04; 1,84 e 67,96 gl; ε = 0,918`.

**A regra olha cada medida**: o Shapiro-Wilk em cada uma, sobre os casos completos; a
normal rejeitada em alguma leva ao Friedman, que ainda não está no FlatCap.

**Os faltantes são por item, e inteiros**: entra quem tem todas as medidas. A média de
cada medida na tabela é a desses casos — e difere da do `resumo` da descritiva quando
alguma medida tem faltante, o que a nota diz.

**A tabela `repetidas.csv`**: uma linha por medida, com o teste e o p na primeira. E
uma barreira que o R não tem: medidas que não variam dentro dos casos — cada caso
mudando o mesmo tanto —, em que o R devolve um F de 10²⁹ feito de arredondamento.

## 1.13.0 — o lote

**`flatcap analisar <id>`: as análises da lista `analises:` da ficha, de uma vez.**
A lista existia desde a Fase 2 e ordenava as seções do relatório desde a 1.3.1; agora
ela também diz o que roda. O comando obedece e não escolhe: lista vazia recusa, e a
recusa escreve a linha pronta para copiar a partir dos blocos que a ficha já tem;
nome que o FlatCap não conhece recusa com a grafia certa — `associação` pede
`associacao`, `anova` ensina que o teste roda dentro da `comparacao`; nome repetido
recusa, porque a posição na lista é a posição da seção no documento. Os seis comandos
de cada análise continuam iguais.

**`analises.py` é a soma dos comandos, e nada além.** Cada análise é preparada e
escrita pelas funções dela, com os argumentos que o comando dela passaria e o mesmo
relógio para todas — e a rodada sai, byte a byte, a que o comando dela escreveria. É
o critério de pronto, e o primeiro teste do `test_analises.py`. As três regras vêm do
plano da Fase 7: **prepara todas antes de escrever qualquer uma** (se uma recusar,
nada é arquivado, e as recusas saem todas juntas; o que vale para todas — a ficha, o
banco, o dicionário — para na primeira); **um registro nome → módulo, com import
preguiçoso** (importar o `analises.py` não traz o `pandas`); e **o relatório fica de
fora**, porque entre as análises e o documento há uma leitura sua. Nenhum dos seis
módulos de análise mudou uma linha.

**Uma falha no meio para o lote.** A análise que falhou se desfaz sozinha, como no
comando dela; as anteriores ficam; as seguintes não rodam. A frase de onde ele parou
vai para o `historico.md` e presa ao erro, e um Ctrl+C sai com 130 e a mesma frase —
dizendo que a pasta da análise interrompida pode ter ficado pela metade, porque o
desfazer de cada `executar_*` pega `Exception`, e o Ctrl+C não é uma.

**Na CLI, a saída de cada análise é a do comando dela.** O que cada comando mostrava
antes de escrever virou uma `_mostrar_*`, e o que dizia depois, a `_rodada_escrita`:
o `analisar` chama as mesmas funções, uma análise depois da outra, e fecha com uma
tabela do lote. `--resumo` mostra só a tabela. O `_NA_TELA` é o registro da tela, e
há teste que o exige igual ao `analises.REGISTRO`.

## 1.13.1 — a revisão antes da abertura do código

Uma revisão de todos os arquivos antes de o repositório virar público, e nenhuma
funcionalidade nova. Cada correção tem o seu teste de regressão.

**O perfil escreve as categorias como as análises.** Uma coluna de código com uma
célula vazia chega como `float64`, e o perfil escrevia `1.0|2.0` no `dicionario.csv` e
`1.0=Feminino` na dica; a descritiva escreve `1`, e a tabela saía com `Feminino 0` ao
lado de `1 20`. A `serie_de_texto` desceu para o `banco.py`, ao lado dos
`FORMATOS_DATA` e pelo mesmo motivo deles. O dicionário já escrito com `1.0=` não é
reescrito — a fusão nunca toca linha existente —, e o conserto é à mão.

**O `#` só é comentário no começo do arquivo.** No dicionário, a variável `#id` sumia a
cada leitura; na tabela de uma análise, a categoria `#N/D` saía do `.docx` e o `Total`
deixava de fechar. E as mensagens do dicionário passam a dar a linha do arquivo.

**O que o disco e o terminal mostram.** O cifrão do banco não vira fórmula nos
gráficos; o arquivo gravado segue o `umask`, e não `0o600`; todo erro HTTP do REDCap
vira `RedcapError`; a falha inesperada no relatório devolve o anterior ao lugar; e a
codificação do `.csv` é confirmada no arquivo inteiro, e não só nos primeiros 64 KiB.

**A distribuição por pacote.** O `.env` da sua conta é o terceiro degrau da procura,
para quem instala o FlatCap com o `pipx` ou o `uv` e roda o comando de qualquer pasta;
`flatcap doctor --criar-env` o escreve. A versão passou a morar só aqui — o
`pyproject.toml` a lê com `dynamic = ["version"]`.

**A abertura.** `LICENSE` com a GPL-3.0, `NOTICE.md` com os trechos derivados do R, o
cabeçalho SPDX em todo arquivo de código, e o `flatcap --version` dizendo a licença.

## 1.14.0 — os testes de postos

**Onde a normal não se sustenta, a comparação passa a ter teste.** O Wilcoxon contra uma
referência, o Mann-Whitney entre dois grupos, o Kruskal-Wallis entre três ou mais e o
Friedman nas medidas repetidas — os quatro que a regra já nomeava desde a 1.7.0, e que
deixavam a linha sem teste. A regra não mudou: o Shapiro-Wilk em cada vetor do
delineamento, o paramétrico quando ele não rejeita, o de postos quando rejeita ou não pode
ser verificado, e o método escrito no item por cima dos dois — `wilcoxon`, `mannwhitney`,
`kruskal`, `metodo: friedman`.

**Os quatro são os do R, com a escolha do R escrita.** O `wilcox.test` decide o p exato com
menos de 50 valores, sem empate e sem zero, e a aproximação normal com as correções de
empate e de continuidade nos outros casos; o `scipy` decide por outro critério, e por isso
a aritmética do Wilcoxon e do Mann-Whitney está no `hipoteses.py` — as distribuições exatas
contadas em inteiros, servindo ao p e ao intervalo. O Kruskal-Wallis é o `kruskal` do
`scipy`, igual ao do R; o Friedman é escrito, como a ANOVA, porque o `scipy` recusa duas
medidas, que o R aceita.

**O Wilcoxon e o Mann-Whitney saem com a estimativa de Hodges-Lehmann e o intervalo de 95%
dela** — o `conf.int = TRUE` do R: a pseudomediana na uma amostra, a diferença de locação
entre dois grupos, que não é a diferença das medianas. No caminho aproximado, o R acha os
limites com o `uniroot`, e ele está transcrito — o `R_zeroin2` —, para os limites saírem
os do R, e não outros a menos de 1e-4 deles. Com poucos valores, o intervalo de 95% pode
não existir na distribuição exata, e o menor p possível pode passar de 0,05: os dois saem
com aviso, e o intervalo que não chega a 95% fica fora da tabela.

**O resumo, linha a linha.** `média (DP)` nas linhas do t e da ANOVA, `mediana [Q1 a Q3]`
nas dos testes de postos, como o `compareGroups` — o cabeçalho diz o que a coluna tem, e
uma tabela só de paramétricos sai como antes. O mesmo no intervalo da uma amostra (`IC 95%
da média`, `da pseudomediana`, ou `IC 95%` quando a tabela tem os dois) e na diferença
entre dois grupos: `diferença de locação (IC 95%)` no Mann-Whitney, porque o documento não
leva as notas do `.csv`, e a de locação, ao lado da mediana de cada grupo, seria lida como
a diferença das duas. O manifesto guarda as duas formas do resumo de cada linha, de cada
grupo e de cada medida.

**Cada teste com a sua barreira.** O Friedman roda onde a ANOVA de medidas repetidas não
pode — cada caso mudando o mesmo tanto entre as medidas —, e o aviso da ANOVA ensina a
escrevê-lo; e recusa o caso em que cada caso tem o mesmo valor em todas as medidas, onde o
R devolve `NaN`.

**Os nomes.** `wilcoxon` é o `wilcox.test` do R: o do posto sinalizado contra uma
referência, e o Mann-Whitney entre dois grupos. O `signed rank` escrito por extenso recusa,
em vez de levar ao Mann-Whitney quem pediu o posto sinalizado; as outras grafias dos livros
— `U de Mann-Whitney`, `Wilcoxon rank sum`, `Kruskal-Wallis` — valem.

O `relatorio.py` não mudou uma linha.

## 1.14.1 — o que chega do Excel

As quatro correções de gravidade alta da varredura do repositório público, cada uma
com o seu teste de regressão. Nenhuma funcionalidade nova; as quatro são entradas comuns
que o FlatCap lia errado.

**A vírgula decimal do `.csv` do Excel em português é lida como número.** É o formato
mais comum de chegar — `;` entre campos, `70,5` na célula —, e a coluna chegava como
texto: o perfil mandava o cliente "corrigir" um arquivo certo, e toda análise recusava a
coluna. A decisão "a leitura é fiel ao que o cliente mandou" continua valendo para todo o
resto; aqui ela cede pela razão que já fazia a data escrita como texto ser convertida —
exigir do cliente o conserto de um formato que o Excel dele sempre escreve é exigir o
impossível. A conversão é da coluna inteira ou de nada, só vale onde a vírgula não separa
campos, e fica escrita no perfil e no manifesto. As condições estão no `banco.py`.

**Número de escala pequena não sai mais zero.** As estatísticas tinham duas casas fixas, e
uma concentração na casa de 0,003 saía `0` no resumo inteiro, com faixas `[0 a 0)`, e a
comparação imprimia "média 0 (0)" nos dois grupos ao lado de uma diferença "0,00 (0,00 a
0,00)" e de um p < 0,001. O `banco.casas_do_resumo` decide as casas de cada variável pela
escala dela; de 0,01 para cima nada muda.

**O nome de coluna sai numa linha e sem espaço nas pontas.** `Idade ` travava o projeto: o
perfil gravava o nome com o espaço, a leitura do dicionário o aparava, a descritiva não
achava a coluna e mandava rodar o perfil, que a acrescentava de novo — e na volta a
variável aparecia duas vezes. `Peso` e `(kg)` em duas linhas partiam o comentário das
tabelas, e o relatório saía com tabelas de uma coluna só, sem aviso. O leitor limpa os
dois, e o comentário das tabelas sai sempre numa linha só, mesmo quando o rótulo ou uma
categoria trazem a quebra.

## 1.15.0 — a amostragem

**`flatcap amostragem <id>`: o tamanho da amostra, na pasta dela, com o relatório dela.** O
projeto costuma começar com a amostragem e evoluir depois para a análise, e o fluxo começa
sempre no `flatcap novo`, que não muda — as três pastas de sempre. A amostragem vem depois
dele. A primeira rodada cria `4. Amostragem/` e escreve o `desenho.yaml`, o plano da amostra,
para preencher à mão, e para; as seguintes leem o `desenho.yaml`, fazem a conta e escrevem o
`tamanho.csv`, o `manifesto.json` e o relatório da amostra,
`Amostragem_<matrícula>_AAAA-MM-DD.docx`. Tudo da amostra mora em `4. Amostragem/`, inclusive
as versões antigas dela, e as pastas 1, 2 e 3 ficam para a análise que vem depois.

**A pasta nasce na amostragem, e não no `novo`.** O `novo` não tem como saber se o pedido é de
amostragem — o formulário do REDCap não tem essa opção —, o projeto que nunca amostra não
ganha uma pasta vazia, e o que já existia ganha a pasta do mesmo jeito, sem migração. A
amostragem não cria projeto: sem a pasta do `novo`, recusa e diz isso.

**A amostragem não é uma análise.** Não está no `analises.REGISTRO`, na
`ORDEM_PADRAO_DAS_ANALISES` nem no `flatcap analisar`. O relatório das análises varre só
`3. Análises/` e nunca vê a amostra, e o relatório da amostra nunca vê as análises. O
`ANALISE_AMOSTRAGEM` do `manifesto.py` existe para o manifesto dela dizer de que ele é.

**Um desenho, e o espaço para os outros.** A aleatória simples, sem reposição: a do pedido
mais comum, o do cliente que informa só o tamanho da população. O modelo do `desenho.yaml` já
vem com 95% de confiança, margem de 5 pontos e proporção esperada de 50%, e preencher a
`populacao` basta. A média entra com o `desvio` no lugar da `proporcao`; o tamanho decidido à
mão, no `n`; a perda esperada, na `perda`. Cada desenho é uma entrada no
`amostragem.DESENHOS`, com as chaves e a conta dele, e os previstos — sistemática,
estratificada, conglomerados, PPT, dois estágios — recusam dizendo que ainda não estão no
FlatCap, e não que não existem.

**A conta é a do OpenEpi.** n₀ = z²·V/e², corrigido pela população na forma
n = N·z²·V/[(N − 1)·e² + z²·V], arredondado para cima em cada passo, com a perda somada no fim
e o tamanho nunca maior que N. O z é o `qnorm` do R, pelo `statistics.NormalDist`. A
aritmética mora no `amostral.py`, só com a biblioteca padrão, e o teste a confere contra os
tamanhos publicados e contra o `qnorm`.

**As recusas são as do engano que muda o número em silêncio.** `12.000` é doze no YAML, e não
doze mil; `confianca: 0.95` é a confiança escrita como fração, e `confianca: 5`, o α no lugar
dela; `proporcao: 0.5` querendo 50% é meio por cento, e daria n = 8 sem erro nenhum. Saem
todas de uma vez, como nas análises. A margem escrita como fração, `margem: 0.05`, passa por
todas — 0,05 ponto existe —, e por isso sai com aviso, e não recusada. A vírgula decimal vale,
e `AAS` ou `Aleatória simples` são lidos como `aas`.

**O relatório da amostra é montado com as peças do das análises**, e três delas ficaram
públicas no `relatorio.py`: o `tabela_do_texto` — o miolo do `ler_tabela`, para a tabela do
documento ser lida do mesmo texto que vai para o `tamanho.csv` —, o `localizar_template` e o
`conferir_texto`, com os nomes privados como apelido. A primeira página é a mesma, com a
finalidade e os objetivos da ficha. O texto de metodologia tem o lugar dele, o
`amostragem.METODOLOGIA`, vazio de propósito, pela regra do `TEXTO_PADRAO`.

**O `desenho.yaml` é seu.** O FlatCap escreve o modelo uma vez e, dali em diante, só lê — e
quem lê é o `ficha.ler_yaml`, para um YAML quebrado ganhar o diagnóstico da ficha. Refazer a
rodada arquiva a anterior em `4. Amostragem/Versões antigas/`, com o `desenho.yaml` de então:
o texto que ela leu, guardado no manifesto dela, e não o da pasta, que a essa altura já é o
novo. O tamanho que muda em relação à rodada vigente sai com aviso, antes de escrever.

**O número escrito à mão desceu para o `ficha.py`.** A regra do `numero_escrito` era a do
`comparacao.referencia_escrita`, e a amostragem lê o `desenho.yaml` por ela.

**As propriedades do `.docx` dizem de qual rodada ele é.** O comentário dizia "a partir da
descritiva" em todo documento e, sem banco, "banco ?"; passa a dizer a análise do manifesto,
e "sem banco" quando não há.
## 1.16.0 — a metodologia na primeira página

**O relatório ganha um texto padrão de metodologia, para o cliente levar para o artigo.** Ele
fecha a primeira página, depois da finalidade e dos objetivos que vieram do REDCap, e antes da
quebra que abre a primeira seção: o subtítulo "Metodologia Estatística (texto padrão)" e um
parágrafo que diz, no registro de uma seção de métodos, como os números do documento foram
produzidos — como cada tipo de variável foi descrito, quais testes rodaram, o nível de
significância — e termina com "As análises foram feitas usando a linguagem Python versão
3.11.", com a versão das rodadas.

**O parágrafo sai das rodadas, e não de um texto fixo.** Um texto fixo citaria todos os testes
que o FlatCap sabe fazer, e um artigo que nomeia nos métodos um teste que não aparece em
resultado nenhum é a primeira coisa que o parecerista marca. Cada análise com rodada em
`3. Análises/` contribui com uma frase, e a frase nomeia só os testes que rodaram — o
Mann-Whitney entra quando alguma linha da comparação saiu com ele, o Fisher quando algum par da
associação foi para ele. A explicação da regra entra só quando ela escolheu: com mais de um
método na correlação, ou com o paramétrico e o de postos na comparação; e o teste escrito na
ficha não é atribuído à regra.

**Nada aqui abre o banco.** Tudo o que o parágrafo afirma está nos manifestos: o teste de cada
par, item e delineamento nos `detalhes`, o alfa e a falta de correção para comparações
múltiplas nas `regras`, e a versão do Python no `ambiente`, sem o último número. Rodar uma
análise de novo reescreve o manifesto dela, e o parágrafo acompanha sem ninguém lembrar de
editá-lo. Duas versões no parágrafo ("versões 3.11 e 3.13") são de propósito: dizem que uma
rodada foi feita noutra máquina.

**Um módulo novo, `metodologia.py`, e o subtítulo no `documento.py`.** A redação mora num bloco
emoldurado no topo do módulo, como o `TEXTO_PADRAO`: o subtítulo, a frase de cada análise, o
nome de cada teste, a frase do Python. O `Relatorio` leva a metodologia em dois campos dela,
`metodologia` e `titulo_da_metodologia`, e não no `texto`, porque o subtítulo é um título: o
`documento.py` o escreve no estilo de subtítulo — o `FlatCap Subtitulo` da linha
`matrícula - nome`, que se ajusta no Word —, preso ao parágrafo que vem depois, e o parágrafo
como o texto corrido da abertura. O módulo não importa as análises — elas trazem o `pandas`, e
o `relatorio.py`, que o importa, tem o teste em subprocesso que falha se o `pandas` for
carregado —, e por isso os nomes que os manifestos gravam estão escritos nele como texto; o
`test_metodologia.py` confere que são, letra por letra, as constantes das análises.

**Rodada sem frase é aviso, e não texto inventado.** Uma análise cujo manifesto não diz o que
rodou — uma que esta versão não conheça — sai do parágrafo, e o terminal diz qual. A que não
testou nada (toda linha "não testado") sai sem frase e sem aviso: a tabela dela já diz o
motivo.

## 1.17.0 — o painel de status

**`flatcap status`: os projetos que já têm pasta, com o status e o prazo de cada um.** Uma
tabela como a do `listar` — id, matrícula, nome, pasta local, status e prazo —, uma linha por
`Projeto NNN`, na ordem do `record_id`. O `listar` parte do REDCap e procura a pasta de cada
solicitação; o `status` faz o caminho inverso, ficha por ficha, e não fala com o REDCap: fica
de pé quando o servidor cai, e mostra a pasta cuja matrícula foi corrigida no REDCap depois de
ela existir.

**O status tem cinco valores**: `não iniciado`, `aguardando banco de dados`, `em andamento`,
`pronto` e `finalizado`, no `projeto.STATUS`. O `flatcap novo` escreve o primeiro, o
`flatcap relatorio` escreve o `pronto` quando escreve o documento, e os outros três são
escritos à mão. O `finalizado` tira o projeto do painel. A leitura é tolerante e a escrita é
estrita (`ficha.status_reconhecido`): `Em Andamento` e `nao iniciado` são os de sempre, e os
dois do cabeçalho de antes — `novo` e `em_analise` — também, porque toda ficha criada até a
1.16 diz `novo`. O terceiro de antes, `entregue`, pode ser o `pronto` ou o `finalizado`, e não
é adivinhado: sai como está escrito, em magenta, com o aviso do que escrever no lugar. Cada um
dos quatro que aparecem tem a sua cor (`cli.CORES_DO_STATUS`): branco, amarelo, azul e verde,
do `não iniciado` ao `pronto`; o magenta do que não é nenhum deles não se confunde com o
amarelo do `aguardando banco de dados`.

**O prazo é a data final**, escrita à mão depois da reunião, como `2026-11-04` ou
`04/11/2026` (`ficha.data_escrita`). O painel mostra a data, e ATRASADO, em vermelho, quando
ela passou sem o projeto estar `pronto` — o prazo é o do relatório, e o projeto pronto já o
tem. O dia do prazo ainda não é atraso. A palavra vai escrita, e não só a cor, para o painel
dizer o mesmo sem cor nenhuma. O prazo que não é data aparece como está escrito, em amarelo;
o `Ficha.prazo` entra como texto para um prazo digitado errado não impedir a ficha de abrir.

**O relatório é a única escrita nova na ficha** (`ficha.definir_status`), e a exceção que o
cabeçalho de toda ficha nova passa a dizer: o resto continua intocado, e o comentário escrito
ao lado do `status:` também. O documento vem primeiro; o status que não se escreve vira aviso
e não desfaz o relatório, e uma falha depois dele devolve a ficha ao texto que tinha. A
simulação diz que o status vai mudar, e o histórico diz que mudou.

**Um módulo novo, `painel.py`**, que monta dados e não texto: uma `LinhaDoPainel` por projeto,
com o prazo como data e o atraso como um sim ou não. A CLI os desenha; uma interface gráfica
pode ordenar, filtrar e abrir a pasta sem ler a tabela do terminal. O painel parte do
`ficha.varrer`, a mesma varredura de dois níveis do `localizar_projeto`, e lista a ficha que
não abre e a pasta no formato de antes da 1.1.0, em vez de deixá-las sumir.

## 1.18.0 — o status do cálculo amostral

**Um sexto status, `cálculo amostral`, entre o `não iniciado` e o
`aguardando banco de dados`.** É o projeto cujo tamanho da amostra está sendo calculado: o
pedido que chega com a finalidade "Cálculo amostral", ou o projeto que começa pela amostra e
só depois recebe o banco. A ordem do `projeto.STATUS` é a do atendimento, e o cálculo vem
antes da coleta. É escrito à mão, como o `aguardando banco de dados` e o `em andamento`, e
atrasa como eles: o prazo que passou sem o projeto estar `pronto` sai ATRASADO.

**A cor é o ciano, `#00d7d7`**: 11,7:1 de contraste com o fundo preto, e a cor 44 das 256 do
xterm, como o azul do `em andamento`. Num terminal de 16 cores, vira o ciano do tema, que
nenhuma outra cor do painel usa, e numa simulação de daltonismo continua distinta das outras
quatro. Das outras duas oferecidas, o laranja ficava perto do verde do `pronto` no
daltonismo vermelho-verde mais comum, e o rosa salmão, em 16 cores, virava o vizinho do
magenta do status fora da lista.

**As fichas de antes continuam valendo**: o cabeçalho delas lista cinco status, e o sexto é
lido nelas do mesmo jeito — `calculo amostral`, sem acento, também. E o próximo status que
entrar na lista sem cor quebra um teste, em vez de sair sem cor no painel.

## 1.18.1 — a matrícula com zero na frente

**A matrícula `01928` perdia o zero em tudo que lê a ficha.** O `flatcap status` mostrava
`1928` — o `listar`, que a lê do REDCap, mostrava `01928` —, o relatório saía
`Relatorio_1928_….docx`, e o `<id>` pela matrícula não achava o projeto. A causa é a
diferença entre as duas versões de YAML do FlatCap: o `projeto.py` escreve a ficha com o
PyYAML, que segue o YAML 1.1, e o `ficha.py` a lê com o ruamel, que segue o 1.2. No 1.1, um
número com zero na frente é octal, e o PyYAML punha aspas em `00742`, que seria o octal 482,
mas não em `01928`, que tem 8 e 9 e não é octal; no 1.2, `01928` é o inteiro 1928. Os testes
não pegavam porque toda matrícula deles — `00742`, `00740` — só tinha algarismos de 0 a 7.

**O conserto está dos dois lados.** O `novo` escreve entre aspas todo texto só de algarismos
(`projeto._representar_texto`), e a leitura devolve o número com o zero que estava escrito
(`ficha._texto`), porque o ruamel guarda quantos algarismos ele tinha. A ficha escrita antes,
sem as aspas, continua valendo sem edição, e o `0189` que você digitar sem aspas também. O
relatório já gerado com o nome sem o zero vai para as versões antigas no próximo
`flatcap relatorio`, como qualquer anterior: o arquivamento procura o prefixo, e não a
matrícula.

## 1.18.2 — o desfazer que conta o que não desfez

**O painel dizia "foi desfeito" mesmo quando não foi.** A etapa que o desfazer não
conseguia voltar ia para a lista de avisos do `executar_*`, que se perdia junto com o erro.
Agora ela vai presa ao erro (`ficha.desfazer`), e a CLI a mostra no lugar da promessa. As
seis análises escreviam a rodada com seis cópias do mesmo bloco, e o defeito estava nas
seis: agora é uma função só, o `descritiva.escrever_rodada`.

**Um só YAML.** O `flatcap novo` escreve a ficha com o ruamel que a lê
(`ficha.texto_da_ficha_nova`), e o PyYAML saiu das dependências. O conserto da 1.18.1 cobria
só o texto de algarismos; `12e3` e `0o17` ainda saíam sem aspas e voltavam como números.

**O `.csv` com campo a mais volta a abrir.** O pandas 3.1 passou a recusar a linha que o
`index_col=False` cortava; o corte agora é do `banco._ler_csv`, pelo `on_bad_lines`. E o
`REDCAP_API_URL` com `http://` só vale para um servidor nesta máquina.

## 1.19.0 — a troca de status pelo terminal

**`flatcap status 41 --finalizado`.** Uma opção por status, com o nome dele sem acento e com
hífen no lugar do espaço — `--nao-iniciado`, `--calculo-amostral`,
`--aguardando-banco-de-dados` (ou só `--aguardando`), `--em-andamento`, `--pronto` e
`--finalizado` —, e o `<id>` de sempre: o `record_id` da primeira coluna do painel, ou a
matrícula. A troca escreve o `status:` pelo `ficha.definir_status`, o mesmo do relatório, que
preserva os comentários, as aspas e a ordem das chaves (`painel.preparar_troca` e
`executar_troca`).

**A troca deixa a data.** Cada uma vira uma linha do `historico.md` — "Status de
`em andamento` para `finalizado`." —, que a troca feita à mão não deixa: sem ela, "quantos
projetos terminaram em outubro?" não tem resposta. A frase é uma só, a do
`projeto.frase_do_status`, e o relatório passa a escrevê-la por ela: quem contar as trocas
lendo os históricos procura uma frase, e não duas.

**Escreve sem simular** — dos comandos que escrevem na pasta do projeto, o único. A
simulação mostra o que seria criado ou movido antes de criar ou mover; aqui muda uma palavra
da ficha, o histórico guarda a de antes, e o terminal mostra o comando que a devolve. O status
em que o projeto já está não escreve nada e sai com 0, e a grafia não conta: `Em Andamento` já
é o `em andamento`. Dois status de uma vez, ou a opção sem o `<id>`, são recusados antes de a
configuração ser lida.

**Com o `<id>` e sem opção, o painel de um projeto só** (`painel.painel_do_projeto`): a linha
dele — com o finalizado, que no painel de todos não aparece — e as opções para trocar o status.
O finalizado não sai ATRASADO, pelo motivo do pronto: o relatório dele já foi entregue.

## 1.20.0 — o pareado

**As mesmas pessoas, medidas duas vezes.** O item é o das medidas repetidas com duas
medidas — `- repetidas: [pas_0, pas_1]` —, a forma que a 1.12.0 reservou para ele: antes e
depois de uma intervenção, ou duas equações da mesma grandeza nos mesmos pacientes. A recusa
de duas medidas, que dizia que o t pareado ainda não estava no FlatCap, sai. O número de
medidas escolhe o delineamento, como o número de grupos escolhe entre a tabela dos dois e a
dos k — só que aqui ele está escrito na ficha, e o método escrito é conferido antes de abrir
o banco: a `anova` com duas medidas recusa ensinando o `t`, porque o F dela seria o t pareado
ao quadrado; o `friedman`, ensinando o `wilcoxon`, porque com duas medidas ele é o teste do
sinal; e o `t` com três medidas, ensinando a `anova`.

**O t pareado e o Wilcoxon pareado são os de uma amostra sobre as diferenças**, como no R,
em que o `paired = TRUE` troca `x` por `x − y` e segue pelo caminho da uma amostra. Os
números são, bit a bit, os do `t.test` e do `wilcox.test` com `paired = TRUE`
(`hipoteses.t_pareado` e `wilcoxon_pareado`): o motor que a 1.7.0 separou para isso é o que
roda, e do `Resultado` mudam o nome do teste e o da estimativa. O Wilcoxon sai com a
pseudomediana das diferenças e o intervalo de Hodges-Lehmann, que não é a diferença das
medianas das duas medidas — e o cabeçalho diz isso: `pseudomediana das diferenças (IC 95%)`.

**A regra olha as diferenças, e não cada medida.** O Shapiro-Wilk roda na primeira medida
menos a segunda, caso a caso, sobre os casos com as duas — é a normalidade que o t pareado
supõe. Duas medidas assimétricas do mesmo jeito podem ter diferenças normais: no exemplo do
`test_comparacao.py`, o `shapiro.test` do R rejeita nas duas medidas, com p < 0,001, e não
nas diferenças, com p = 1,000.

**A tabela `pareado.csv`**: uma linha por medida, e na primeira a diferença com o IC 95%, o
teste e o p — a tabela das medidas repetidas com a coluna da diferença da dos dois grupos. A
diferença é a primeira medida menos a segunda; para o sinal ao contrário, as medidas se
escrevem na outra ordem. A metodologia ganha a frase dela, e diz que a normalidade olhada
foi a das diferenças.

**Uma barreira que o R não tem: as diferenças que não variam.** O R para o t pareado quando
o erro-padrão das diferenças some perto da média delas, e deixa passar o resto que a
subtração de duas medidas com casas decimais deixa no último bit: trinta casos que ganham
exatamente 0,1 numa PAS em torno de 100 dão, no `t.test` do R, t = −7,6 × 10¹³ e p = 0. Aqui
o resto é medido também contra a escala das medidas — o maior valor delas, e não a maior
média, que é a régua das medidas repetidas e que uma variação em torno de zero engana
(`hipoteses.sem_variacao_nas_diferencas`). A normalidade dessas diferenças não se verifica —
o `shapiro.test` do R roda sobre o resto, e rejeita —, e a regra fica com o Wilcoxon pareado,
que olha o sinal de cada uma. O aviso pede para conferir se uma coluna não foi calculada da
outra.

**O empate que o arredondamento desfaz fica desfeito, como no R.** Duas diferenças de 1,7 no
papel — 77,7 − 76,0 e 66,6 − 64,9 — diferem no último bit, e o posto as separa: é o que o
`wilcox.test` faz com o `digits.rank = Inf`, o padrão dele. O R-devel passa o padrão para 7,
e fica para decidir junto da migração para o `wilcox.test` do R 4.6.

**A recusa de duas numéricas entre colchetes diz como leu o item.** `[CKD EPI, EKFC, student]`
era recusado com "a variável de grupo é categórica" — certo, e incompreensível para quem não
escreveu variável de grupo nenhuma. A frase agora começa por "lido como a média de `CKD EPI`
entre os grupos de `EKFC`, pelo t de Student", e escreve o item do pareado.

O `relatorio.py` e o `documento.py` não mudaram uma linha.

## 1.21.0 — o abrir

**`flatcap abrir 123` abre a pasta `Projeto 123`** no gerenciador de arquivos: o Explorer no
Windows (`os.startfile`), o Finder no macOS (`open`) e, no Linux, o que o `xdg-open` escolher.
O `<id>` é o de sempre, o `record_id` ou a matrícula, achado pelo `ficha.localizar_projeto`
do `flatcap status <id>`: a matrícula com mais de um projeto e o projeto que não existe saem no
mesmo painel.

**Só lê**, e sem rede: não escreve nada, e por isso não tem `--sim`. O caminho também sai na
tela, e o painel da falha o repete — numa sessão por SSH não há gerenciador de arquivos, e o
caminho é o que serve para o `cd`.

**A saída do `xdg-open` vai para o nada, e não para um cano.** O gerenciador de arquivos que
ele lança herda a saída, e um `subprocess.run` que a capturasse esperaria a janela fechar.

## 1.22.0 — o painel com os finalizados

**`flatcap status --todos` põe os finalizados no painel** (`painel.montar_painel` com o
`com_finalizados`). A linha de cada um é a do painel de um projeto só: o status na cor do
texto, e o prazo sem ATRASADO, porque o relatório dele já foi entregue. A contagem dos que
ficaram fora é zero, e o resumo deixa de dizer "fora do painel". Com o `<id>`, o `--todos`
não muda nada: o painel de um projeto só já mostra o finalizado.

**O ATRASADO sai em `#ff0000`** (`cli.COR_DO_ATRASADO`), na coluna do prazo e na contagem do
resumo, no lugar do vermelho do tema do terminal, que muda de um tema para outro. O
`#ff0000` dá 5,3:1 contra o fundo preto e é uma das 256 cores do xterm, como o azul e o
ciano dos status.

## 1.23.0 — a regressão

**`regressao.py`: um desfecho contra vários preditores juntos.** É a primeira análise de
modelo, e abre uma família: as três primeiras são a **linear simples**, a **linear
múltipla** e a **logística**. Os modelos vêm da lista `regressao:` da ficha, o desfecho
antes dos dois-pontos — `- pas: [idade, imc, sexo]` —, e **o tipo do desfecho no
dicionário escolhe o modelo**: numérico, a linear, simples com um preditor e múltipla com
dois ou mais; categórico de duas categorias, a logística. Não há método a escrever, como na
correlação: aqui não há um paramétrico e um de postos para escolher.

**Os números são os do R.** A linear é o `lm`, pela QR, com o `summary.lm` e o `confint`; a
logística é o `glm(family = binomial)`, pelo mesmo IRLS do `glm.fit` — o ponto de partida,
as travas do logit em ±30, a convergência na deviance e as 25 iterações —, com o OR, o p do
z de Wald e o IC de Wald do `confint.default`. Wald, e não o perfilado do `confint`, para o IC
e o p da mesma linha dizerem a mesma coisa. O `test_regressao.py` confere coeficientes,
erros-padrão, p, IC, R², F, deviance e AIC contra o R 4.5.0.

**As categóricas entre os preditores** entram como indicadoras contra a primeira categoria
do dicionário — o `factor` do R com os níveis nessa ordem —, e a tabela traz a linha da
referência. **O evento da logística** é a segunda categoria do desfecho no dicionário, como
o `glm`, e a chave `evento:` ao lado do item manda, pelo rótulo ou pelo código. **Os
faltantes** são por modelo, os casos completos — o `na.omit`.

**Uma barreira que o R não tem: a separação.** Quando um preditor separa os eventos dos não
eventos, o OR é infinito, e o `glm` do R pode "convergir" com coeficientes enormes, erro-padrão
de dezenas de milhares e p perto de 1, sem aviso nenhum. Aqui a separação é procurada antes
do ajuste, pelo programa linear de Konis (2007), com o `linprog` do `scipy`, e o modelo sai
sem números, com a categoria que separa no motivo.

**Junto dos números:** o Shapiro-Wilk dos resíduos e as figuras de resíduos contra ajustados
e o Q-Q, nas lineares; os eventos por coeficiente abaixo de 10 (Peduzzi, 1996), na
logística — os dois como aviso. Sai um
`regressao.csv` com uma linha por modelo e um `coef_<modelo>.csv` por modelo, e o manifesto
tem um item de resumo e um item por modelo, para as figuras de cada modelo ficarem logo depois
da tabela dele no documento. A metodologia ganha a frase da regressão.

**`normalidade.pontos_do_qq` ficou pública**, com o apelido privado: o Q-Q dos resíduos é o
mesmo Q-Q da normalidade. A regressão entra no fim da `ORDEM_PADRAO_DAS_ANALISES`, depois da
comparação, e no lote.

**Os gráficos passam a 300 DPI** (`graficos.DPI`), de 600: é a resolução de impressão, e os
`.png` ficam quatro vezes menores — no disco, no `.docx` e no tempo da suíte.

O `relatorio.py` e o `documento.py` não mudaram uma linha.

## 1.24.0 — a marca do pareado

**O pareado ganha a marca dele: `- pareado: [pas_0, pas_1]`.** Desde a 1.20.0 o pareado era
o item `repetidas:` com duas medidas, a forma que a 1.12.0 tinha reservado para ele. Mas
`repetidas:` diz "medidas repetidas", e quem lia a ficha esperava a ANOVA de medidas
repetidas onde saía o t pareado. Agora a marca diz o delineamento: `pareado:` com duas
medidas, `repetidas:` com três ou mais.

**A marca e o número de medidas precisam concordar.** A que não concorda recusa e escreve o
item certo: o `- repetidas: [a, b]` de uma ficha da 1.20.0 até a 1.23.0 ensina
`- pareado: [a, b]`, e o `- pareado: [a, b, c]`, `- repetidas: [a, b, c]`. Aceitar as duas
formas em silêncio deixaria a ficha antiga dizendo uma coisa e o relatório outra. As recusas
que sugerem o pareado — duas numéricas entre colchetes, `[pas_0, pas_1]` — passam a
escrever `pareado:`.

Nada muda nos testes, nas tabelas nem no manifesto, além do texto da regra do pareado.

## 1.24.1 — a vírgula nos eixos

**Os eixos dos gráficos falam como as tabelas.** As marcas numéricas saíam `1.52` ao lado
da tabela que dizia `1,52`: o formatador padrão do matplotlib usa ponto. O
`graficos._VirgulaDecimal` troca o ponto pela vírgula, e é posto em `_figura`, então vale
para a dispersão, o Q-Q e o histograma. Não é o `axes.formatter.use_locale`, que segue o
locale da máquina: o mesmo banco sairia com ponto num Windows em inglês. O eixo de
categorias troca o formatador pelos próprios rótulos, e `Até R$ 1.000` continua com ponto.

**O valor-p logo abaixo do α não arredonda para o α.** Um p de 0,0495 saía `0,050` ao lado
de «o teste rejeita a normal». Quando p < α e as três casas dariam 0,050, o
`normalidade.valor_p` escreve quatro casas truncadas — `0,0495`, e `0,0499` para 0,04996 —,
com `Decimal` sobre o `repr`, porque o truncamento em `float` erra justamente em 0,0495.
Fora disso nada muda, e como o formatador é o mesmo em todas as análises, a correção também.

**O alerta de dicionário mudado confere as categorias.** Escrever `1=Masculino|2=Feminino`
no dicionário depois da descritiva deixava o documento com `1` e `2` e nenhum alerta: o
`dicionario_mudou` olhava o tipo, o rótulo e as faixas, e não as categorias, embora o
manifesto guarde os códigos e os rótulos. O `relatorio._categorias_mudaram` os compara com o
dicionário de hoje; o manifesto de antes de as chaves existirem não é comparado.

## 1.24.2 — o caractere de controle

**Um caractere de controle num valor não derruba o relatório.** Com `Pronto\\x1fSocorro` no
banco, o perfil não dizia nada, a descritiva rodava só com o aviso `Glyph 31 missing`, e o
`relatorio` terminava em `ValueError: All strings must be XML compatible`, sem `.docx`: o XML
do Word não aceita caractere de controle, e `documento._texto` escrevia o valor cru. Agora
`_texto`, por onde passa todo texto do documento, tira antes do `add_run` exatamente o que o
XML 1.0 recusa — controle C0 menos tab, LF e CR, surrogate solto, U+FFFE e U+FFFF — e o valor
sai `ProntoSocorro`. A limpeza é só do documento, e o banco continua como o cliente o
entregou: o perfil ganhou o detector `caractere_de_controle`, de gravidade `CORRIGIR`, com o
exemplo em `repr` para o caractere aparecer no `perfil.md`.

## 1.24.3 — o glifo que faltava

**O gráfico não desenha caractere de controle.** A 1.24.2 tirou o `Pronto\\x1fSocorro` do
`.docx`, mas não do `.png`: a barra saía com um quadrado no meio do rótulo, e o matplotlib
avisava `Glyph 31 missing`, porque nenhuma fonte tem glifo para caractere de controle. O
`graficos._sem_controle`, chamado no começo de `desenhar`, tira do título, do subtítulo, dos
nomes dos eixos, das categorias e dos rótulos das barras todo controle C0 e C1 menos o `\\n`,
que é com o que o `textwrap` quebra o rótulo longo. A lista não é a do `.docx`, e de
propósito: o Word aceita tab e `\\x85`, e a fonte não tem glifo para eles.

## 1.24.4 — o identificador numérico

**O identificador numérico é sugerido como `ignorar`.** `record_id`, `id` e `prontuario` em
número saíam `numerica` no dicionário, e a descritiva escrevia a média, as faixas e o
histograma do `record_id`, e a normalidade testava o Shapiro-Wilk dele. Em
`perfil._sugerir`, onde a primeira regra que casa vence, o ramo numérico respondia antes da
regra do identificador, que só o identificador em texto alcançava. Agora ela vem antes do
ramo numérico e do teste de número guardado como texto — um `prontuario` em `00123` também
saía `numerica`. A regra em si não mudou: nome com cara de identificador **e** nenhum valor
repetido, e por isso `cod_grupo` com 1, 2 e 3 continua `categorica`. A fusão nunca reescreve
linha existente, então um `dicionario.csv` que já diz `numerica` continua dizendo.

## 1.24.5 — a Tabela 1

**`caracterizacao.py`: a caracterização dos participantes, a "Tabela 1" de artigo.** As
variáveis escolhidas, uma coluna por grupo, o Total e o p — a tabela que um artigo traz antes
dos resultados, e que se montava à mão a partir da descritiva, da comparação e da associação.
Os itens vêm da lista `caracterizacao:` da ficha, uma tabela por item: o grupo antes dos
dois-pontos, como na comparação, `- sexo: [idade, imc, escolaridade]`; `- por: sexo`, com
todas as variáveis analisáveis do dicionário; ou só a lista, `- [idade, imc]`, sem grupo, com
o Total e sem p. `p: nao` na linha de baixo do item tira a coluna do p e a legenda dos testes:
no ensaio randomizado, o CONSORT desaconselha testar a linha de base.

**Sem conta nova.** A linha numérica é a comparação entre grupos, sem método escrito, pelo
`comparacao.comparar_grupos`: o Shapiro-Wilk em cada grupo decide entre a média (DP) com o t
de Welch — a ANOVA de Welch com três grupos ou mais — e a mediana [Q1 a Q3] com o
Mann-Whitney — o Kruskal-Wallis. A categórica é a associação, pelo `associacao.testar_par`: a
regra de Cochran entre o qui-quadrado, com Yates só na 2×2, e o exato de Fisher. O p de cada
linha é, letra por letra, o que as duas dariam para o mesmo par, e as células saem pelos
formatadores delas, que ficaram públicos com o apelido privado. A regra dos pressupostos manda
sempre, mesmo quando a lista `comparacao:` escreve outro método para o mesmo par.

**A tabela.** Uma coluna por categoria do grupo com caso, na ordem do dicionário, com o n no
cabeçalho. Quem não tem o grupo fica fora da tabela inteira, com aviso: os grupos somam o
Total, que por isso pode diferir do n da descritiva. Os faltantes de cada variável vão na linha
`(sem informação)`, só com o n; as categorias, em n (%) sobre os casos com resposta na coluna,
e a declarada sem caso sai com zero, fora do teste. O p sai com a letra do teste colada —
`0,026a` —, as letras na ordem em que os testes aparecem, e a legenda embaixo da tabela é a
única nota impressa no documento. As recusas são as de sempre: o formato antes de abrir o
banco, o dicionário logo depois de conferi-lo, e o grupo de uma categoria só com os casos
contados.

**A segunda página.** O relatório põe a rodada da caracterização sempre primeiro, em qualquer
posição da lista `analises:` ou fora dela, e a seção seguinte começa em página nova
(`Secao.pagina_nova`). A apresentação vem do manifesto, em três campos opcionais do `Artefato`
— `recuo`, `rodape` e `deitada` —, gravados só quando preenchidos; o `FORMATO` continua 1. O
`documento.py` recua as categorias, prende o rodapé à tabela, põe a letra do teste em
sobrescrito — formatação do Word, e não um caractere sobrescrito, que nem toda fonte tem —,
não deixa a variável se partir entre páginas, e abre uma seção em paisagem para a tabela de
três grupos ou mais, com a volta ao retrato depois. A quebra de seção vai no parágrafo que
fecha a página de antes, e não num parágrafo novo, e a seção que vem logo depois dela não leva
o `page_break_before`: nenhuma das duas sobra como página em branco.

**Sem a caracterização, nada muda**: o `.docx` sai, byte a byte, o de antes. Com ela, a
primeira página ganha a frase dela na metodologia — só os testes que deram p, e sem a frase do
nível de significância quando a tabela saiu sem o p —, e a numeração das tabelas das outras
seções anda uma casa por tabela de caracterização.

## 1.24.6 — a conta na primeira página

**O relatório da amostra mostra a conta, e tudo cabe na primeira página.** O documento saía
com a primeira página quase vazia — o título, a finalidade e os objetivos — e a tabela do
tamanho na segunda, sem a conta que levou a ele. Agora, depois dos objetivos, vem o texto de
metodologia que o cliente leva para o artigo: o desenho e a precisão pedida, a fórmula do n₀
com as letras e com os números do projeto, a correção pela população — com o N do
`desenho.yaml` na frase e na conta —, a legenda das letras e o tamanho, com a perda quando
há. A tabela vem logo embaixo, sem o título da seção, que repetia a legenda dela, e sem a
quebra de página (`Secao.na_primeira_pagina`).

**Uma frase por situação, num bloco editável.** Proporção ou média, com ou sem a população,
com ou sem perda, o tamanho escrito à mão, o censo: as frases moram no topo do
`amostragem.py`, com os campos entre chaves, como as do `metodologia.py`, e a fórmula curta
no meio da frase se escreve entre cifrões — `$N = {populacao}$`. O `METODOLOGIA` vazio, que
guardava o lugar, saiu: cada desenho tem a `metodologia` dele no registro, ao lado da conta.

**A conta escrita fecha na mão.** Quem lê a conta a refaz com o z escrito, o 1,96, e não com
o 1,959964 que o FlatCap usa: com o z exato, o n₀ de 95%, 5 pontos e 50% é 384,15; com o
1,96, 384,16. Por isso a conta que aparece no texto e no `tamanho.csv` é feita com os
números como estão escritos (`amostragem.ContaEscrita`), e o n₀ da tabela passa de 385,
arredondado, a 384,16, o do texto. E ela chega sempre ao tamanho da conta exata, que não
mudou: o z começa no valor da tabela da normal — 1,96, 1,645, 2,576, e não o 1,64 ou o 2,58,
que dariam outro tamanho em muitos projetos — e ganha casas quando nem ele basta, como em
N = 1072, em que o 1,96 daria 284, e o tamanho é 283; as casas dos resultados também sobem
quando duas não bastam. O teste confere, por força bruta, de N = 1 a 3000 em doze desenhos.

**Um módulo novo, `formulas.py`**: o que uma fórmula é — símbolo, número, fração, potência,
parênteses —, sem dependência nenhuma, porque a amostragem monta o documento na simulação. O
`documento.py` escreve a fórmula em destaque como equação do Word, com a fração empilhada, e
o cliente a edita no artigo; o número com vírgula entra nela como texto comum, sem o espaço
que o Word poria depois da vírgula. A fórmula no meio da frase sai como texto formatado — a
letra em itálico, o índice embaixo, os espaços inquebráveis —, porque a equação do Word na
linha estica a altura dela, e as linhas da legenda empurrariam a tabela para a segunda
página. Pelo mesmo motivo, a perda é uma conta no meio da frase, e o parágrafo vazio que o
Word exige depois da tabela encolhe a um ponto, para não abrir uma segunda página em branco.

**O lado das análises não muda.** A metodologia do `Relatorio` passa a aceitar os blocos com
fórmula, mas o relatório das análises continua só com texto; o `na_primeira_pagina` e o
parágrafo final encolhido são só do documento que termina na tabela da amostra.

## 1.24.7 — o tamanho em verde

**A última linha da tabela da amostra, o tamanho da amostra, sai no verde do FlatCap** — o
`FUNDO_TOTAL` da linha `Total` das tabelas das análises, com o texto em preto e em negrito.
É a resposta do documento, e é onde o olho deve parar. O destaque da linha `Total` é lido do
rótulo da célula; o desta é dito pelo relatório da amostra, que sabe que a resposta é a
última linha: um campo novo da `TabelaLida`, `ultima_em_destaque`. Ele não vem do `.csv`
nem do manifesto, e nas outras tabelas fica desligado — o relatório das análises não muda.

## 1.24.8 — o ano de dois dígitos, o caminho longo e os pós-testes

**Os pós-testes entram nesta versão, por exceção ao versionamento semântico.** São função
nova e pediriam uma 1.25; entraram na 1.24.8 porque foram mesclados antes do fechamento dela,
e a 1.25.0 continua reservada para os mapas.

**O ano de dois dígitos não vira o século errado em silêncio.** Uma data escrita `21/01/45`
era lida como 2045: o `strptime` leva `00` a `68` para 2000 a 2068 e `69` a `99` para 1969 a
1999, e nada no arquivo diz que o século está certo. Um banco de 60 linhas saiu com
nascimentos em 2045, 2052 e 2060 no `.docx`: o perfil acusava só «datas escritas como texto»,
a descritiva convertia sem aviso, e a tabela do período ia de 1971 a 2060, quase toda de
zeros. É o pior tipo de defeito do FlatCap — um número errado no documento entregue, sem
nenhum aviso.

**A regra mora no `banco.py`**, no `diagnosticar_datas`, ao lado do `formato_de_data`, e o
perfil e a descritiva a chamam: os dois têm de dar a mesma resposta para a mesma coluna, que é
o argumento do `FORMATOS_DATA`. Ela devolve um `DiagnosticoDeDatas` — se o ano tem dois
dígitos, o intervalo lido, quantas datas caem depois da referência e até cinco delas, como
foram escritas. A referência é a data da rodada, passada como argumento, e nunca lida do
relógio lá dentro. O `%d/%m/%y` continua aceito na leitura: sem ele, a coluna viraria
«formato não reconhecido», e o cliente não entenderia por quê.

**A recusa só vale quando o século é impossível.** A regra da Fase 5 é converter a data
escrita como texto quando dá para afirmar o que ela é, e recusar quando não dá. Com alguma
data depois da rodada, o século lido não pode ser o certo, e nenhum outro dá para afirmar: a
descritiva recusa a coluna, junto das outras recusas de tipo, com as três saídas de sempre.
Sem data no futuro, o século é provável, mas não afirmado: a descritiva converte, e o aviso
«ano escrito com dois dígitos; lido de 2025 a 2026» vai para a tela, para o manifesto e para
a nota do `.csv` do período. Nos dois casos o perfil acusa a coluna em «Corrigir antes de
começar» (`ano_com_dois_digitos`, que substitui o `data_como_texto` dela), porque nos dois o
século é palpite. A data futura escrita com quatro dígitos, ou guardada como data num `.xlsx`
— onde o próprio Excel pode ter lido `45` como 2045 —, é aviso, e não recusa: ela pode ser
legítima, como a data prevista de um retorno.

**O relatório mostra os avisos das rodadas.** O aviso da descritiva ficava na tela dela e no
manifesto, e ninguém o lia de volta: o `relatorio`, o último comando antes de o documento
sair, imprimia só os avisos dele. Agora ele imprime também os de cada rodada, com o nome da
análise na frente, como o `--resumo` do lote, e o que se repete entre as rodadas — os avisos
do banco vão para toda rodada que o leu — sai uma vez. Só no terminal: o documento não muda.

**O nome do banco cabe no caminho do Windows.** O `flatcap novo` grava o anexo do REDCap com
o nome que o cliente deu a ele, e há quem anexe o arquivo com o título inteiro do estudo no
nome. Numa pasta base dentro do OneDrive, o caminho do banco chegou a 267 caracteres; o
Windows aceita 259, criou as pastas, recusou o arquivo com um `[Errno 2] No such file or
directory` que não dizia o motivo, e a pasta ficou pela metade. Agora o nome original é
encurtado pelo fim, com a extensão inteira — `.csv.zip` incluída —, para o caminho completo
caber em 218 caracteres, o teto do Excel para abrir um arquivo, e não só no do Windows: o
banco é justamente o arquivo que se abre no Excel. O `flatcap dados adicionar` encurta as
versões revisadas pela mesma regra (`nomes.encurtar_nome`).

**Quando nem assim cabe, nada é criado.** Se a própria pasta do projeto já passa do limite,
o `preparar` recusa o plano com um `CaminhoLongoError` — o caminho mais longo e quantos
caracteres ele tem —, antes de qualquer escrita, em vez de deixar a pasta pela metade.

**Com três grupos ou mais, a comparação passa a dizer quais diferem.** A ANOVA, o
Kruskal-Wallis, a ANOVA de medidas repetidas e o Friedman saíam com um p só, e a nota da
tabela avisava que o pós-teste não estava no FlatCap: a primeira pergunta de quem lê
«p < 0,001» entre três escolaridades — «entre quais?» — era respondida fora dele. Agora,
quando o teste global rejeita, os pares saem numa tabela própria, uma por item, logo depois
da tabela do delineamento, no `.csv` e no documento.

**O pós-teste é o mesmo teste de dois grupos, par a par, com o p ajustado por Holm** — o
`pairwise.t.test` e o `pairwise.wilcox.test` do R —, e é o do teste que rodou, nunca uma regra
própria: depois da ANOVA de Welch, o t de Welch; da clássica, o t com o DP combinado de todos
os grupos; do Kruskal-Wallis, o Mann-Whitney; da ANOVA de medidas repetidas, o t pareado; do
Friedman, o Wilcoxon pareado. O registro é o `comparacao.POS_TESTE`, e trocar um pós-teste é
trocar uma linha dele.

**Por que não o Tukey, o Games-Howell e o Dunn**, que eram a primeira proposta. A
distribuição da amplitude studentizada do `scipy` discorda do `ptukey` do R no sétimo
algarismo da cauda, e a régua da casa é o R até 10⁻¹²: o Tukey e o Games-Howell pediriam a
transcrição do `ptukey.c` e do `qtukey.c`. O Games-Howell e o Dunn só têm referência em
pacotes do R, e o Dunn não estima nada na unidade da variável. O mesmo teste par a par usa a
aritmética já conferida, toda referência roda no R base, e a tabela do pós-teste tem as
colunas da tabela de dois grupos: a diferença de médias, a de locação ou a pseudomediana das
diferenças, com o IC 95%. **O preço é o intervalo**: é o de cada par, sem ajuste, enquanto o
p é ajustado, e a nota diz que o p ajustado é o que decide.

**O ajuste mora num lugar só, público**: o `hipoteses.ajustar_p`, o `p.adjust` do R com Holm
e Benjamini-Hochberg, conferido até o último bit. O pós-teste é o primeiro a usá-lo; a
correlação e a associação podem ser as próximas.

**Sem a rejeição global, nenhuma tabela**, e a nota da tabela principal diz por quê; com
dois grupos, nada. Não há chave na ficha para desligar o pós-teste nem para pedi-lo sem a
rejeição: o item entre grupos é uma lista, sem lugar para ela, e pedir os pares sem a
rejeição é a pesca que o portão impede. **A Tabela 1 não muda**: a caracterização chama o
`comparar_grupos` sem `pos_teste=True`, e nem calcula os pares. Um projeto sem três grupos
sai com as mesmas tabelas, byte a byte; o que muda nele é o texto do
`regras.comparacoes_multiplas` do manifesto, que passa a dizer o Holm dos pós-testes.

**A metodologia ganha uma frase** quando algum pós-teste saiu, com os testes dos pares que
rodaram e o Holm, e a do nível de significância passa a dizer «fora dos pós-testes, não houve
correção para comparações múltiplas».

## 1.24.9 — a entrada de dados

Quatro defeitos em que um dado fora do comum, vindo do cliente, punha número errado no
documento ou travava o projeto, sempre sem um aviso que apontasse a causa. Os quatro foram
reproduzidos com bancos inventados na auditoria de 02/12, e cada um tem o teste que o
reproduz.

**O separador de linha num valor não parte mais o dicionário.** Um valor colado do Word
traz o U+2028 no meio — `Pronto`, U+2028, `Socorro` —, o perfil o grava em
`categorias_ordem`, e o `csv.writer` não põe aspas nele, porque para o CSV ele não é fim de
linha. A leitura usava o `str.splitlines`, que parte também nele, no U+2029, no `\\x85`, no
`\\x0b`, no `\\x0c` e no `\\x1c` a `\\x1e`: a linha virava duas, e todo comando que lê o
dicionário recusava com «A variável `Socorro` tem tipo `sim`», uma variável e uma linha que
não existem. O nome de coluna é limpo desde a 1.14.1; o valor não pode ser, porque é a chave
da categoria no banco. O dicionário e as tabelas das análises passam a ser lidos partindo só
no `\\n` (`dicionario.linhas_do_texto`), e o perfil acusa o U+2028, o U+2029 e o `\\x85` em
«Corrigir antes de começar», como já acusava o `\\x1f`.

**Um valor com `=` não entra em `categorias_ordem`.** A divisão do código e do rótulo é no
primeiro `=`, e continua: `1=Sim = confirmado` é um rótulo com `=` dentro. Mas então o valor
`>=60` de uma faixa etária vira o código `>` com o rótulo `60`, e não há como escrevê-lo de
outro jeito. O perfil, que propunha `<60|>=60`, deixa a lista em branco quando algum valor tem
`=`, como já fazia com o `|`, com o achado `categoria_com_igual`; e a leitura recusa o código
que é só sinal de comparação — `<`, `>`, `!` —, com as duas saídas: recodificar o valor no
banco (`60 ou mais`) ou deixar a lista em branco, e a ordem sai a da frequência.

**O ponto de milhar nas faixas é recusado, e nunca lido.** Com `0|1.000|2.500|5.000`, a
leitura trocava a vírgula pelo ponto e lia `1.000` como 1, e a renda saía inteira em
«(acima da última faixa)», com um aviso de casos fora das faixas que não dizia por quê. Quem
escreve faixa de renda escreve o milhar com ponto; quem escreve com ferramenta em inglês
escreve o decimal com ponto. O ponto seguido de exatamente três dígitos tem as duas leituras,
e nada no arquivo diz qual é a certa: a leitura do dicionário recusa e mostra as duas, com o
que escrever para cada uma. Ler o ponto como milhar seria a mesma adivinhação ao contrário. A
vírgula continua sendo o decimal — `1,000` é 1 —, e `0.5|1.25` continua aceito.

**A linha de soma é marcada pela posição.** O verde e o negrito da linha `Total` no `.docx`
eram decididos pelo texto da primeira célula, e uma variável com as categorias `Parcial` e
`Total` saía com duas linhas de soma. A soma é sempre a última linha das tabelas que a têm —
a frequência, o período e as faixas da descritiva, e o cruzamento —, e é essa posição que o
documento passa a conferir, junto com o rótulo. A espécie da tabela entra porque a Tabela 1
pode terminar na categoria `Total` da última variável, sem soma nenhuma. A prévia do
cruzamento no terminal segue a mesma regra.

## 1.24.10 — os consertos pequenos

Quatro defeitos da auditoria de 02/12 que não punham número errado no documento, mas
deixavam o usuário sem saber o que fazer, ou abriam uma porta que não devia estar aberta.

**O `dados adicionar` recusa, antes de copiar, o que o leitor do banco não abre.** O PDF
virava a versão 01, e só o perfil seguinte dizia «PDF não é banco de dados» — tarde, porque
da cronologia nada se apaga. O `dados._conferir_origem` passa a conferir a extensão, com a
lista do leitor (`projeto.EXTENSOES_DE_BANCO`) e a mesma mensagem, que diz como converter
cada formato conhecido. A mensagem desceu do `banco.py` para o `projeto.py`
(`mensagem_de_formato`), pelo motivo de a lista já estar lá: o `dados.py` não pode importar
o `banco.py`. A comparação é pelo `suffix`, como a do leitor, que não abre `.csv.zip`.

**O 403 lê o corpo antes de culpar o token.** O REDCap devolve 403 ao token desconhecido e
também ao token que vale quando falta, no projeto, o direito de exportar pela API — «a que se
esquece», no `.env.example`. A mensagem que fala em exportar vira o caso da permissão, com o
caminho no REDCap (*User Rights* → *API Export*) e o aviso de que o token está certo; outra
mensagem do REDCap aparece como veio; sem corpo, as duas causas, a do token primeiro. O
servidor falso da ponta a ponta responde 403 ao token errado, como o REDCap, e ganha o
`sem_exportar=True`.

**O `FLATCAP_ROOT` dentro de um repositório Git é avisado.** O README pedia a pasta fora de
qualquer repositório, e ninguém conferia: com um `.git` nela ou acima dela, os bancos e as
fichas dos clientes ficam a um `git add .` de outro projeto, cujo `.gitignore` não é o do
FlatCap. O `config.carregar` acha o `.git` — pasta, ou arquivo, que é o das worktrees e dos
submódulos — perguntando só se ele existe, pasta a pasta até a raiz do disco, sem listar
nada, e o guarda em `Config.git`. A CLI avisa em amarelo, uma vez por comando, e o `doctor`
ganha a linha «Fora de repositório Git», com o estado AVISO, que é novo nele: funciona, mas
não devia ficar assim, e ele sai com código 0. Avisa e não recusa, porque mover a pasta é
decisão da pessoa.

**As dependências ganham piso, conferido na CI.** Sem piso, a resolução mínima instalava o
`matplotlib` 0.86, de 2006; o `scipy>=1.11` não instalava com o pandas 3.1, que pede o numpy
2; e o `numpy`, importado direto pelas análises, nem estava declarado. Cada piso é o menor que
instala no Python 3.11 e passa a suíte inteira com `--resolution lowest-direct`, e o porquê
dos que não são óbvios está no `pyproject.toml`. O `scipy` vai para a 1.17, e não para a 1.15
que a auditoria propôs: o `f_oneway(equal_var=False)` da ANOVA de Welch é da 1.16, e só a 1.17
dá o IC do t dentro de 10⁻¹² do R — entre a 1.15 e a 1.16.3, quinze testes contra o R
passavam da régua por até 2 × 10⁻¹¹. O job `minimos` do `conferir.yml` repete a instalação
pelo piso, no Ubuntu com o Python 3.11, para que um piso não envelheça sem ninguém ver.

## 1.25.0 — os projetos sem prazo

**O `flatcap status` ganha uma segunda tabela, com os projetos em aberto que ainda não têm
prazo.** O prazo é escrito à mão depois da reunião, e o projeto que ainda não o tem é o que
falta combinar. Na tabela de sempre ele aparece com um `—` na coluna do prazo, e o resumo diz
quantos são («2 sem prazo»), mas não quais: era preciso procurar os traços no meio de todas as
linhas. A segunda tabela, embaixo da primeira, lista só esses, de qualquer status, com as
colunas da primeira menos a do prazo, que ali seria um traço em toda linha.

A primeira tabela não muda: o projeto sem prazo continua nela, porque ela é a resposta a «como
está cada projeto?», e tirá-lo de lá o esconderia dessa pergunta. A segunda é uma lista, e não
um filtro. Ela não aparece quando todos têm prazo, e deixa de fora duas coisas: o prazo que não
é data (`semana que vem`), porque alguém escreveu alguma coisa ali e o aviso dele já diz o que
fazer; e o `finalizado` do `--todos`, cujo prazo não falta a ninguém. O que entra nela é
decidido no `painel.py`, pelo `Painel.abertos_sem_prazo`, e não na CLI, para uma interface
gráfica mostrar a mesma lista. O `flatcap status <id>` continua com a tabela de um projeto só.

Uma versão menor, e não um conserto: o comando passa a mostrar uma coisa que não mostrava.

## 1.25.1 — cada projeto numa tabela só

**O projeto sem prazo sai só na tabela de baixo do `flatcap status`.** Na 1.25.0 ele saía nas
duas: em cima, com um `—` na coluna do prazo, e embaixo, na tabela «Sem prazo». No uso, a
linha repetida só alongava a tabela de cima, e a pergunta que ela responde passou a ser «qual
é o prazo de cada projeto?», que o sem prazo não tem como responder. A de cima passa a trazer
o `Painel.com_prazo` — as linhas que não estão no `abertos_sem_prazo` —, e a de baixo não
muda. Continuam em cima o prazo que não é data (`semana que vem`, em amarelo, com o aviso) e o
`finalizado` do `--todos`, mesmo sem prazo, porque nenhum dos dois vai para a de baixo. Quando
nenhum projeto tem prazo, a de cima não aparece; o resumo continua contando todos.
"""

__version__ = "1.25.1"
