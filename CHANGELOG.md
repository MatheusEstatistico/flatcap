# Mudanças

O que mudou em cada versão, em uma linha por mudança. O porquê de cada uma — o texto longo,
com as decisões e os defeitos que elas evitam — está no docstring de
[`src/flatcap/__init__.py`](src/flatcap/__init__.py), reproduzido na
[documentação](docs/Doc.Flatcap.md). O formato segue o
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/), e as versões, o
[versionamento semântico](https://semver.org/lang/pt-BR/).

## [1.25.1] — cada projeto numa tabela só

### Alterado
- No `flatcap status`, o projeto em aberto sem prazo sai só na tabela «Sem prazo», e não mais
  também na de cima com um `—`. A de cima traz os que têm prazo — e o prazo que não é data, e o
  finalizado do `--todos` —, e some quando nenhum tem. Vem do `Painel.com_prazo`.

## [1.25.0] — os projetos sem prazo

### Acrescentado
- O `flatcap status` desenha uma segunda tabela, embaixo da de sempre, com os projetos em
  aberto, de qualquer status, que ainda não têm o `prazo:` escrito — sem a coluna do prazo.
  A primeira continua igual; a segunda não aparece quando todos têm prazo, e não traz o
  finalizado do `--todos` nem o prazo que não é data. Vem do `Painel.abertos_sem_prazo`.

## [1.24.10] — os consertos pequenos

### Corrigido
- `flatcap dados adicionar 42 questionario.pdf --sim` registrava a versão 01, e só o perfil
  seguinte recusava o PDF, quando da cronologia já nada se apagava. O arquivo que o FlatCap
  não abre — o que não é `.xlsx` nem `.csv`, maiúsculas à parte — é recusado antes de ser
  copiado, com a mensagem do leitor do banco, que diz como convertê-lo.
- Todo HTTP 403 do REDCap virava «Token recusado», e o `doctor` mandava trocar um token
  certo quando faltava ao projeto a permissão *API Export*. O corpo da resposta é lido antes:
  a falta da permissão é dita como tal, as outras mensagens do REDCap aparecem como vieram, e
  o 403 sem corpo diz as duas causas possíveis.
- As dependências ganham piso, e o `numpy`, importado direto, passa a ser declarado. Pela
  resolução mínima o `matplotlib` saía na 0.86, de 2006, e a instalação quebrava; o
  `scipy>=1.11` nem instalava com o pandas 3.1. O `scipy` sobe para a 1.17.

### Acrescentado
- Um aviso quando o `FLATCAP_ROOT` está dentro de um repositório Git — um `.git`, pasta ou
  arquivo, nele ou numa pasta acima —, em todo comando e numa linha própria do `doctor`, com o
  estado AVISO: os dados dos clientes ficavam a um `git add .` de outro projeto.
- O job `minimos` na conferência automática: instala cada dependência pelo piso e roda a
  suíte offline, no Ubuntu com o Python 3.11.

## [1.24.9] — a entrada de dados

### Corrigido
- Um valor com o separador de linha invisível que vem colando do Word — `Pronto`, U+2028,
  `Socorro` — partia a linha do `dicionario.csv`, e todo comando recusava com «A variável
  `Socorro` tem tipo `sim`», uma variável e uma linha que não existem. O dicionário e as
  tabelas das análises são lidos partindo só no fim de linha, e o perfil acusa o U+2028, o
  U+2029 e o `\x85` como caractere de controle.
- Um valor com `=`, como `>=60`, ia para `categorias_ordem` e era lido como o código `>` com
  o rótulo `60`: a tabela saía com uma categoria a mais, de n = 0. O perfil deixa a lista em
  branco (`categoria_com_igual`), e a leitura do dicionário recusa, dizendo como recodificar o
  valor ou deixar a lista em branco.
- O ponto de milhar em `faixas` — `0|1.000|2.500|5.000` — era lido como decimal, e a renda
  saía inteira acima da última faixa. A leitura recusa o ponto seguido de três dígitos,
  mostrando as duas leituras e como escrever cada uma; a vírgula continua sendo o decimal.
- Uma categoria chamada `Total` saía verde e em negrito no `.docx`, como a linha de soma. A
  soma é reconhecida pela posição: a última linha das tabelas que somam.

## [1.24.8] — o ano de dois dígitos, o caminho longo e os pós-testes

Os pós-testes são função nova e pediriam uma 1.25; entraram na 1.24.8 porque foram mesclados
antes do fechamento dela, e a 1.25.0 continua reservada para os mapas.

### Acrescentado
- `python tools/ritual.py`: o ritual de cada mudança num comando — `ruff`, a documentação em
  dia, `git diff --check`, a suíte offline e a ponta a ponta —, rodando todos mesmo quando um
  falha e dizendo no fim quais falharam. `--rapido` pula a ponta a ponta; `--so` roda só os
  passos nomeados.
- A conferência automática, `.github/workflows/conferir.yml`: o mesmo ritual em cada pull
  request para o `main` e em cada push nele, com a suíte no Ubuntu e no Windows, no Python 3.11
  e no 3.14, e a montagem e a instalação do pacote. Só confere: não abre nem comenta nada, não
  publica versão nem pacote, não cria etiqueta e não usa segredo.
- O pós-teste da comparação: com três grupos ou medidas ou mais e o teste global rejeitando
  (p < 0,05), os pares saem numa tabela própria, uma por item —
  `pos_teste_<variável>_por_<grupo>.csv` ou `pos_teste_<medidas>.csv` —, logo depois da
  tabela do delineamento, no `.csv` e no `.docx`: o par, o n, a diferença com o IC 95% do par
  e o p ajustado por Holm. O teste do par é o mesmo de dois grupos, escolhido pelo teste que
  rodou: t de Welch depois da ANOVA de Welch, t com o DP combinado depois da clássica,
  Mann-Whitney depois do Kruskal-Wallis, t pareado depois da ANOVA de medidas repetidas e
  Wilcoxon pareado depois do Friedman — o `pairwise.t.test` e o `pairwise.wilcox.test` do R.
- `hipoteses.ajustar_p`: o `p.adjust` do R, com Holm e Benjamini-Hochberg, conferido até o
  último bit; `hipoteses.dois_a_dois` e `hipoteses.t_combinado_dois_a_dois`, os pós-testes.
- A frase do pós-teste na metodologia, quando algum saiu.

### Mudado
- O `relatorio` mostra no terminal os avisos de cada rodada, com o nome da análise na frente;
  o que se repete entre as rodadas, como os do banco, sai uma vez. Nada disso entra no `.docx`.
- As notas das tabelas dos k grupos e das medidas repetidas deixam de dizer que o pós-teste
  não está no FlatCap, e dizem, item por item, se ele saiu ou por que não.
- `regras.comparacoes_multiplas` no manifesto da comparação: «nenhuma correção entre os itens;
  Holm entre os pares de cada pós-teste».
- A frase do nível de significância da metodologia, com pós-teste: «fora dos pós-testes, não
  houve correção para comparações múltiplas».

### Corrigido
- A data com o ano em dois dígitos não vira mais o século errado em silêncio: `21/01/45` era
  lido como 2045 e ia para a tabela do período e para o `.docx`. O perfil acusa a coluna em
  «Corrigir antes de começar» (`ano_com_dois_digitos`), com o intervalo lido e quantas datas
  caem depois de hoje; a descritiva a recusa quando alguma data cai no futuro, junto das outras
  recusas de tipo, e a converte com aviso — na tela, no manifesto e na nota do `.csv` do
  período — quando nenhuma cai.
- A coluna `data` com datas depois da data da rodada, escrita com quatro dígitos ou guardada
  como data num `.xlsx`, sai com aviso na descritiva, com a contagem e os exemplos.
- O `flatcap novo` falhava com `[Errno 2] No such file or directory` quando o caminho do banco
  passava de 260 caracteres (o limite do Windows) — o caso de um anexo com o título inteiro do
  estudo no nome, numa pasta base dentro do OneDrive. O nome do banco agora é encurtado (a
  extensão fica inteira, `.csv.zip` incluída) para o caminho completo caber em 218 caracteres,
  o teto do Excel. O `flatcap dados adicionar` encurta as versões revisadas pela mesma regra.
- Quando nem encurtando o banco o caminho cabe (a pasta do projeto já é longa demais), o
  `flatcap novo` recusa antes de criar qualquer pasta, dizendo qual caminho e quantos
  caracteres, em vez de deixar a pasta pela metade.

## [1.24.7] — o tamanho em verde

### Mudado
- No relatório da amostra, a última linha da tabela — o tamanho da amostra — sai no verde
  da linha `Total` das tabelas das análises, em negrito.

## [1.24.6] — a conta na primeira página

### Mudado
- O relatório da amostra mostra a conta, na primeira página, depois dos objetivos: o
  desenho e a precisão pedida, a fórmula do n₀ com as letras e com os números do projeto, a
  correção pela população — com o N do `desenho.yaml` —, a legenda das letras e o tamanho,
  com a perda quando há. As fórmulas saem como equações do Word, editáveis no artigo.
- A tabela do tamanho vem logo abaixo da conta, na mesma página, sem o título da seção e sem
  a quebra de página.
- A conta escrita usa o z escrito — 1,96, 1,645, 2,576 — e fecha na mão: o n₀ da tabela
  passa de 385 a 384,16, o mesmo do texto. O tamanho é o de antes; quando o z da tabela da
  normal não chegaria a ele, o z sai com mais casas.
- Sem população e com perda, a tabela ganha a linha do tamanho necessário, que é o que a
  perda divide.

### Acrescentado
- O texto de metodologia da amostra, num bloco editável do `amostragem.py`, com uma frase
  por situação: proporção ou média, com ou sem população, com ou sem perda, o tamanho escrito
  à mão e o censo.

## [1.24.5] — a Tabela 1

### Acrescentado
- `flatcap caracterizacao <id>`: a Tabela 1 de artigo — as variáveis da lista
  `caracterizacao:` da ficha, uma coluna por grupo, o Total e o p. A numérica sai em média
  (DP) ou em mediana [Q1 a Q3], pela regra dos pressupostos da comparação entre grupos, com o
  t de Welch ou o Mann-Whitney — a ANOVA de Welch ou o Kruskal-Wallis com três grupos ou
  mais —; a categórica, em n (%), com o qui-quadrado — com Yates só na 2×2 — ou o exato de
  Fisher, pela regra de Cochran. O p de cada linha é o que a comparação e a associação dariam
  para o mesmo par.
- Três formas de item: `- sexo: [idade, imc, escolaridade]`, o grupo antes dos dois-pontos;
  `- por: sexo`, com todas as variáveis do dicionário; e `- [idade, imc]`, sem grupo, só com o
  Total. `p: nao` na linha de baixo do item tira a coluna do p e a legenda dos testes, para o
  ensaio randomizado.
- O p sai com a letra do teste — `0,026a` —, e a legenda embaixo da tabela diz qual teste é
  cada letra. Quem não tem o grupo fica fora da tabela, com aviso.
- O relatório traz a Tabela 1 na segunda página, qualquer que seja a posição dela na lista
  `analises:`, e as seções das outras análises começam na página seguinte. As categorias
  saem recuadas, a variável não se parte entre páginas, e a tabela de três grupos ou mais
  sai numa página deitada.
- A caracterização entra no `flatcap analisar` e na metodologia da primeira página.
- Sem rodada de caracterização, o documento sai como antes. Com ela, a numeração das tabelas
  das outras seções anda uma casa por tabela de caracterização.

## [1.24.4] — o identificador numérico

### Corrigido
- `record_id`, `id` e `prontuario` em número eram sugeridos `numerica` no dicionário, e a
  descritiva e a normalidade os analisavam: média, histograma, Shapiro-Wilk. Agora saem
  `ignorar`, como o identificador em texto. Num `dicionario.csv` que já existe a linha não
  muda: troque para `ignorar` à mão.

## [1.24.3] — o glifo que faltava

### Corrigido
- O mesmo caractere de controle — `Pronto\x1fSocorro` — saía no gráfico da descritiva como
  um quadrado no meio do rótulo, com o aviso `Glyph 31 missing`. Agora os gráficos saem sem
  ele, em todas as espécies.

## [1.24.2] — o caractere de controle

### Corrigido
- Um caractere invisível de controle num valor do banco — `Pronto\x1fSocorro` — derrubava o
  `relatorio` com `ValueError: All strings must be XML compatible`, sem `.docx`. Agora ele sai
  do texto do documento, e o perfil o acusa em «Corrigir antes de começar».

## [1.24.1] — a vírgula nos eixos

### Corrigido
- As marcas numéricas dos eixos dos gráficos — a dispersão, o Q-Q e o histograma — saíam
  com ponto decimal (`1.52`), ao lado das tabelas com vírgula (`1,52`). Agora saem com
  vírgula em qualquer máquina, e o rótulo de categoria, como `Até R$ 1.000`, não muda.
- O valor-p logo abaixo do α — `0,0495` — saía `0,050` ao lado de «o teste rejeita»: o
  arredondamento a três casas cruzava o α. Agora sai com quatro casas truncadas, `0,0495`,
  nas tabelas e nas frases de todas as análises que mostram p.
- Os rótulos escritos no dicionário depois da análise — `1=Masculino|2=Feminino` — deixavam
  o relatório com `1` e `2` e nenhum alerta. O alerta de dicionário mudado agora confere os
  rótulos e a ordem das categorias.

## [1.24.0] — a marca do pareado

### Mudado
- O pareado na comparação ganha a marca dele: `- pareado: [antes, depois]`. A
  `- repetidas: [...]` fica para três medidas ou mais. A marca que não concorda com o
  número de medidas recusa e escreve o item certo — um `- repetidas: [a, b]` de uma ficha
  antiga ensina `- pareado: [a, b]`.

## [1.23.0] — a regressão

### Acrescentado
- `flatcap regressao <id>`: a regressão **linear simples**, a **linear múltipla** e a
  **logística**, para os modelos da lista `regressao:` da ficha — `- pas: [idade, imc,
  sexo]`, o desfecho antes dos dois-pontos. O tipo do desfecho no dicionário escolhe o
  modelo: numérico, a linear; categórico de duas categorias, a logística, em razão de
  chances (OR). Os números são os do `lm` e do `glm` do R.
- As categóricas entre os preditores entram como indicadoras, contra a primeira categoria do
  dicionário; o evento da logística é a segunda categoria do desfecho, ou a da chave
  `evento:` ao lado do item.
- Sai o `regressao.csv`, com uma linha por modelo — o R² e o F, ou os eventos, o AIC e a
  razão de verossimilhança —, um `coef_<modelo>.csv` por modelo e, nas lineares, as figuras
  dos resíduos contra os ajustados e o Q-Q dos resíduos.
- Avisos: os resíduos que o Shapiro-Wilk rejeita, e menos de 10 eventos por coeficiente na
  logística.
- A separação na logística — um preditor que separa os eventos dos não eventos — tira o
  modelo da tabela, com a categoria que separa no motivo. O `glm` do R ajustaria, às vezes
  sem aviso, com um OR que não quer dizer nada.
- A regressão entra no `flatcap analisar`, no fim da ordem padrão do relatório, e na
  metodologia da primeira página.

### Mudado
- Os gráficos são desenhados a 300 DPI, e não mais a 600: é a resolução de impressão, e os
  `.png` ficam quatro vezes menores.

## [1.22.0] — o painel com os finalizados

### Acrescentado
- `flatcap status --todos` mostra no painel também os projetos finalizados, sem ATRASADO,
  como no `flatcap status <id>`.

### Mudado
- O ATRASADO do `flatcap status`, e a contagem dele no resumo, saem em `#ff0000`
  (`cli.COR_DO_ATRASADO`), no lugar do vermelho do tema do terminal.

## [1.21.0] — o abrir

### Acrescentado
- `flatcap abrir <id>` abre a pasta do projeto no gerenciador de arquivos — o Explorer, o
  Finder ou o do Linux (`xdg-open`): `flatcap abrir 123` abre a `Projeto 123`. O `<id>` é o
  `record_id` ou a matrícula, como no `flatcap status <id>`. Só lê, e o caminho sai na tela
  também, para quando não há gerenciador de arquivos que o abra.

## [1.20.0] — o pareado

### Acrescentado
- O pareado na comparação: `- repetidas: [antes, depois]`, com duas medidas, compara as
  mesmas pessoas medidas duas vezes — antes e depois, ou por dois métodos — pelo t pareado,
  ou pelo Wilcoxon pareado quando o Shapiro-Wilk rejeita a normal **das diferenças**. São o
  `t.test` e o `wilcox.test` do R com `paired = TRUE`; o Wilcoxon sai com a pseudomediana
  das diferenças e o intervalo de Hodges-Lehmann. O método, quando vier, vai na chave
  `metodo:` ao lado — `t` ou `wilcoxon`.
- A tabela `pareado.csv`: uma linha por medida, e na primeira a diferença (a primeira
  medida menos a segunda) com o IC 95%, o teste e o p. Ela entra na seção da comparação do
  relatório, e a metodologia ganha a frase do pareado.
- Uma barreira que o R não tem: o t pareado não sai quando cada caso muda o mesmo tanto da
  primeira medida para a segunda — também quando a diferença só varia no último bit, onde o
  `t.test` do R devolve um t de 10¹³ com p = 0. A normalidade dessas diferenças não se
  verifica, e a regra fica com o Wilcoxon pareado.

### Mudado
- `- repetidas: [a, b]`, com duas medidas, era recusado ("o t pareado ainda não está no
  FlatCap"), e agora roda. `metodo: anova` ou `friedman` num item de duas medidas recusa
  ensinando o `t` ou o `wilcoxon`; `metodo: t` ou `wilcoxon` num de três, a `anova` ou o
  `friedman`.
- Duas numéricas entre colchetes — `[CKD EPI, EKFC, student]` — são recusadas dizendo como
  o item foi lido ("a média de `CKD EPI` entre os grupos de `EKFC`, pelo t de Student") e
  com o item do pareado escrito, em vez de "a variável de grupo é categórica".

## [1.19.0] — a troca de status pelo terminal

### Acrescentado
- `flatcap status <id> --<status>` troca o status do projeto: `--nao-iniciado`,
  `--calculo-amostral`, `--aguardando-banco-de-dados` (ou só `--aguardando`),
  `--em-andamento`, `--pronto` ou `--finalizado`. Escreve na hora, sem `--sim`, muda só o
  `status:` da ficha — os comentários ficam — e deixa no `historico.md` a linha
  "Status de `em andamento` para `finalizado`.", com a data. O terminal mostra o comando que
  desfaz a troca.
- `flatcap status <id>`, sem opção, mostra a linha do projeto — mesmo finalizado — e as opções
  para trocar o status.

### Mudado
- O cabeçalho da ficha nova diz que o status também se troca pelo terminal.

## [1.18.2] — o desfazer que conta o que não desfez

### Corrigido
- Um `.csv` com um campo a mais numa linha — um `;` digitado num campo de texto — não abria
  mais: desde o pandas 3.1 o arquivo inteiro era recusado, com a mensagem de arquivo
  corrompido. A linha volta a ser cortada na largura do cabeçalho, com o aviso de sempre.
- Quando uma etapa do desfazer falhava — a pasta arquivada presa pela sincronização da
  nuvem, por exemplo —, o painel dizia que tudo tinha sido desfeito, com a rodada anterior
  ainda em `2. Versões antigas/`. Agora ele diz qual etapa não voltou, e o `analisar` também.
- O `flatcap novo` escreve a ficha com o mesmo ruamel que a lê: `12e3` e `0o17`, que o
  PyYAML deixava sem aspas, não voltam mais como os números 12000.0 e 15.
- O `REDCAP_API_URL` com `http://` é recusado fora desta máquina: o token iria pela rede sem
  criptografia.

### Removido
- A dependência do PyYAML.

## [1.18.1] — a matrícula com zero na frente

### Corrigido
- A matrícula com zero na frente e um 8 ou um 9 — `0189`, `01928` — perdia o zero em tudo
  que lê o `projeto.yaml`: o `flatcap status` mostrava `1928` (o `listar`, que a lê do
  REDCap, mostrava `01928`), o relatório saía `Relatorio_1928_….docx`, e o `<id>` pela
  matrícula não achava o projeto. O `flatcap novo` passa a escrevê-la entre aspas, e a ficha
  escrita antes, sem elas, é lida com o zero: **nenhuma ficha precisa ser editada**. O
  relatório já gerado sem o zero vai para `2. Versões antigas/` no próximo
  `flatcap relatorio`, como qualquer anterior.

## [1.18.0] — o status do cálculo amostral

### Acrescentado
- O status `cálculo amostral`, entre o `não iniciado` e o `aguardando banco de dados`: o
  projeto cujo tamanho da amostra está sendo calculado, antes da coleta. É escrito à mão,
  como o `aguardando banco de dados` e o `em andamento`, e sai em ciano no `flatcap status`.

### Mudado
- O cabeçalho da ficha nova lista os seis status. As fichas criadas antes não precisam ser
  editadas: o sexto é lido nelas do mesmo jeito.

## [1.17.0] — o painel de status

### Acrescentado
- `flatcap status`: os projetos que já têm pasta, numa tabela como a do `listar` — id,
  matrícula, nome, pasta local, status e prazo —, na ordem do `record_id`. Lê as fichas do
  `FLATCAP_ROOT`, não fala com o REDCap e não escreve nada.
- Os cinco status do `projeto.yaml`: `não iniciado`, `aguardando banco de dados`,
  `em andamento`, `pronto` e `finalizado`. O `finalizado` tira o projeto do painel, e os
  outros quatro saem cada um na sua cor — branco, amarelo, azul e verde.
- O prazo no painel: a data final escrita no `prazo:` depois da reunião, como `2026-11-04` ou
  `04/11/2026`, e ATRASADO, em vermelho, quando ela passou sem o projeto estar `pronto`.
- Os avisos do painel: status fora da lista, prazo que não é data, ficha que não abre e pasta
  no formato anterior à 1.1.0.

### Mudado
- O `flatcap novo` escreve `status: não iniciado`, no lugar de `status: novo`, e o cabeçalho
  da ficha explica os cinco status e os dois formatos do prazo.
- O `flatcap relatorio`, quando escreve o documento, passa o `status:` da ficha para `pronto`,
  preservando o resto do arquivo; a simulação mostra a troca, e o histórico a registra.
- O `novo` e o `em_analise` das fichas de antes são lidos como `não iniciado` e
  `em andamento`; nenhuma ficha precisa ser editada.

## [1.16.0] — a metodologia na primeira página

### Acrescentado
- O texto padrão de metodologia na primeira página do relatório, depois da finalidade e dos
  objetivos, para o cliente levar para a seção de métodos do artigo: o subtítulo
  "Metodologia Estatística (texto padrão)", no estilo de subtítulo do documento, e um
  parágrafo que diz como as variáveis foram descritas, quais testes rodaram e o nível de
  significância, e termina com a versão do Python ("As análises foram feitas usando a
  linguagem Python versão 3.11.").
- O parágrafo é montado dos manifestos das rodadas, e nomeia só os testes que de fato rodaram;
  a regra que escolheu entre eles só é explicada quando escolheu. A redação mora no bloco
  editável no topo do `metodologia.py`.
- O aviso de terminal quando uma rodada não diz quais testes rodaram e fica fora do parágrafo.

## [1.15.0] — a amostragem

### Acrescentado
- `flatcap amostragem <id>`: o tamanho da amostra de um projeto, com o relatório da amostra.
  Vem depois do `flatcap novo`, e tudo dela mora em `4. Amostragem/`, dentro da pasta do
  projeto: o `desenho.yaml`, o `tamanho.csv`, o `manifesto.json`, o
  `Amostragem_<matrícula>_AAAA-MM-DD.docx` e as versões antigas, em
  `4. Amostragem/Versões antigas/`.
- O `desenho.yaml`, a ficha da amostra, preenchida à mão: a primeira rodada escreve o modelo
  comentado — 95% de confiança, margem de 5 pontos, proporção esperada de 50% —, e o FlatCap
  nunca o reescreve. Percentuais em %, e a vírgula decimal vale.
- A amostragem aleatória simples, sem reposição: para uma proporção ou, com o `desvio`, para
  uma média; com ou sem a população (`populacao`); com a perda esperada (`perda`); ou com o
  tamanho decidido à mão (`n`). A conta é a do OpenEpi, arredondada para cima, e o tamanho
  nunca passa de N — quando chega a ele, é um censo, e o comando avisa.
- As recusas do `desenho.yaml`, todas de uma vez: o `12.000` que no YAML é doze, a confiança
  ou a proporção escritas como fração, a confiança escrita como o α (`5`), a margem que não
  cabe na proporção, a chave com acento, e os desenhos que ainda não estão no FlatCap
  (sistemática, estratificada, conglomerados, PPT, dois estágios).
- Os avisos da margem que parece fração (`margem: 0.05`) e de quando o tamanho da amostra
  muda em relação à rodada vigente.

### Mudado
- As propriedades do `.docx` dizem a análise da rodada e, sem banco, "sem banco" — no lugar
  de "a partir da descritiva" e de "banco ?".
- `relatorio.tabela_do_texto`, `relatorio.localizar_template`, `relatorio.conferir_texto`,
  `ficha.ler_yaml` e `ficha.numero_escrito` são públicos. Os nomes privados continuam valendo.

## [1.14.1] — o que chega do Excel

### Corrigido
- O `.csv` do Excel em português (`;` entre campos e `70,5` na célula) tem as colunas de
  vírgula decimal lidas como número, a coluna inteira ou nada. O perfil mandava "corrigir"
  um arquivo certo, e toda análise recusava a coluna. As colunas lidas assim aparecem no
  cabeçalho do perfil e no manifesto de cada análise.
- Número de escala pequena — uma concentração na casa de 0,003 — não sai mais zero: a
  descritiva, a comparação e o perfil escrevem a variável com as casas que a escala dela
  pede. Idade, peso, IMC e altura em metros continuam com as duas casas de sempre.
- O corte de faixa escrito no dicionário sai como foi escrito, no rótulo e no manifesto; com
  mais de quatro casas ele era arredondado, e o relatório acusava um "dicionário mudou"
  falso.
- O nome de coluna com espaço nas pontas (`Idade `) não trava mais o projeto num laço entre o
  perfil e a descritiva, e o com quebra de linha (`Peso` e `(kg)` em duas linhas) não
  estraga mais as tabelas do relatório: o leitor limpa os dois (`Idade`, `Peso (kg)`), e o
  perfil mostra o nome de antes.
- O comentário dos `.csv` das análises sai sempre numa linha só, mesmo quando o rótulo ou uma
  categoria trazem uma quebra de linha.
- O achado `virgula_decimal` do perfil mostra o valor que impediu a leitura da coluna, e
  `1234,5` deixa de ser diagnosticado como "número guardado como texto".

## [1.14.0] — os testes de postos

### Acrescentado
- Os testes de postos na comparação: o Wilcoxon contra uma referência, o Mann-Whitney entre
  dois grupos, o Kruskal-Wallis entre três ou mais e o Friedman nas medidas repetidas. A
  regra dos pressupostos os escolhe onde o Shapiro-Wilk rejeita a normal, e essas linhas
  deixam de sair "não testado".
- No item: `wilcoxon` (entre dois grupos, o Mann-Whitney, como no R), `mannwhitney`,
  `kruskal`, e `metodo: friedman` nas medidas repetidas.
- O Wilcoxon e o Mann-Whitney com a estimativa de Hodges-Lehmann e o intervalo de 95% dela —
  a pseudomediana e a diferença de locação —, como o `wilcox.test` do R até a 4.5 com
  `conf.int = TRUE`. O R 4.6 passou a dar o p exato também com empates; seguir o 4.6 fica
  para decidir.
- Avisos para o intervalo que não chega a 95% (ele sai da tabela e fica no manifesto) e para
  o menor p possível acima de 0,05, nas amostras pequenas.
- No manifesto da comparação, a mediana e os quartis de cada linha, grupo e medida, e o
  caminho do p dos testes de postos.

### Mudado
- O resumo de cada linha é o do teste dela: `média (DP)` no t e na ANOVA, `mediana [Q1 a Q3]`
  nos testes de postos. Os cabeçalhos do resumo, do intervalo da uma amostra e da diferença
  entre dois grupos dizem o que a coluna tem; uma tabela só de paramétricos sai como antes.
- A ANOVA de medidas repetidas que não pode rodar — cada caso mudando o mesmo tanto entre as
  medidas — ensina a escrever o Friedman.
- `wilcoxon`, `mannwhitney`, `kruskal` e `friedman` escritos em `analises:` ensinam que são
  testes da `comparacao`.

### Removido
- A pasta `.github`: a CI, a publicação de versões no GitHub, o Dependabot e os modelos de
  issue e de pull request. As conferências rodam na máquina de quem muda o código, e a
  instalação vem direto do repositório (`uv tool install git+https://…`).

### Corrigido
- A dica do `doctor` para reinstalar pelo `uv` é `uv tool upgrade --reinstall flatcap`, que
  reinstala de onde o FlatCap veio. O `uv tool install --reinstall flatcap` procurava o nome
  no PyPI, onde o FlatCap não está.
- Os anos do R no `hipoteses.py`: o cabeçalho passa a `1995-2024 The R Core Team`, e o
  docstring do `_quantil`, a `1999-2024` — os do `signrank.c` e do `wilcox.c`, de onde vem o
  quantil das distribuições exatas.

## [1.13.1] — a revisão antes da abertura do código

### Corrigido
- O `perfil` propõe as categorias com a mesma escrita das análises: numa coluna de código
  com uma célula vazia, ele propunha `1.0|2.0` e ensinava `1.0=Feminino`, que a descritiva
  nunca encontrava. **Dicionários já escritos com `1.0=` precisam ser corrigidos à mão.**
- O `#` só é comentário no cabeçalho do `dicionario.csv` e das tabelas: a variável `#id` e a
  categoria `#N/D` deixaram de sumir. As mensagens do dicionário dão a linha do arquivo.
- O cifrão do banco (`R$ 1.000 a R$ 2.000`) não vira fórmula matemática nos gráficos.
- Os arquivos gravados seguem o `umask`, e não `0600` — num `FLATCAP_ROOT` dividido pela
  equipe, no Linux e no macOS, só o dono os abria.
- Todo erro HTTP do REDCap, e toda falha do `requests`, vira mensagem, e não traceback.
- Uma falha inesperada ao escrever o `.docx` devolve o relatório anterior ao lugar; uma
  figura ilegível vira mensagem com o nome do arquivo.
- A codificação de um `.csv` é confirmada no arquivo inteiro, e não só nos primeiros 64 KiB.
- Mensagens: frases coladas no `novo`, o resumo do `listar`, "com a ANOVA" no histórico, a
  ajuda do `template` e do `relatorio`, e nenhuma "Fase 5" no texto que o usuário lê.

### Acrescentado
- O `.env` da sua conta, para quem instala o FlatCap com o `pipx` ou o `uv`, e
  `flatcap doctor --criar-env`, que o escreve.
- `LICENSE` (GPL-3.0-or-later), `NOTICE.md`, cabeçalhos SPDX, e a licença no
  `flatcap --version`.
- CI, publicação de versões no GitHub, `pre-commit`, e os modelos de issue e de pull request.

## [1.13.0] — o lote
- `flatcap analisar`: as análises da lista `analises:` da ficha, de uma vez, preparadas
  todas antes de qualquer uma ser escrita.

## [1.12.0] — as medidas repetidas
- A ANOVA de medidas repetidas, sempre com a correção de Greenhouse-Geisser
  (`- repetidas: [pas_0, pas_1, pas_2]`), e a tabela `repetidas.csv`.

## [1.11.0] — a ANOVA de Welch
- Entre três grupos ou mais, a ANOVA de Welch é o paramétrico da regra, como o `oneway.test`.

## [1.10.0] — três grupos ou mais, e a ANOVA
- A comparação entre três grupos ou mais (`k_grupos.csv`) e a ANOVA clássica, quando escrita.

## [1.9.0] — o t de Welch
- Entre dois grupos, o t de Welch é o paramétrico da regra, como o `t.test` sem argumento.

## [1.8.0] — dois grupos, e o t de Student
- A comparação entre os dois grupos de uma categórica (`dois_grupos.csv`) e o t de Student,
  quando escrito.

## [1.7.0] — a comparação
- `flatcap comparacao`: a média contra um valor de referência, pelo t de uma amostra, e o
  `hipoteses.py` com a aritmética dos testes, conferida contra o R.

## [1.6.0] — a correlação
- `flatcap correlacao`: Pearson, Spearman ou Kendall pelos pressupostos, com o Spearman
  exato do AS 89 e uma dispersão por par.

## [1.5.0] — a associação
- `flatcap associacao`: qui-quadrado ou Fisher exato pela regra de Cochran, com o V de Cramér.

## [1.4.0] — o cruzamento
- `flatcap cruzamento`: uma tabela cruzada por par de categóricas.

## [1.3.1] — o relatório enxerga todas as análises
- O relatório varre `3. Análises/*/`, e a lista `analises:` da ficha ordena as seções.

## [1.3.0] — os rótulos de categoria
- `1=Feminino|2=Masculino` em `categorias_ordem` dá nome aos códigos de uma coluna.

## [1.2.0] — a normalidade
- `flatcap normalidade`: Shapiro-Wilk, assimetria, curtose e Q-Q das numéricas.

## [1.1.0] — um cliente, vários projetos
- A pasta do cliente (`matrícula - nome`) passa a guardar uma pasta por projeto
  (`Projeto NNN`).

## [1.0.0] — o relatório
- `flatcap relatorio` e `flatcap template`: o `.docx` montado a partir das análises.

## [0.6.0] — a descritiva
- `flatcap descritiva`: frequências, resumos, faixas, períodos e gráficos, obedecendo ao
  `dicionario.csv`.

## [0.5.0] — o perfil
- `flatcap perfil`: o `perfil.md` para a reunião e o `dicionario.csv`.

## [0.4.0] — o versionamento dos bancos
- `flatcap dados adicionar` e `flatcap dados listar`.

## [0.3.0] — a pasta do projeto
- `flatcap novo`: a pasta, o banco baixado do REDCap, a ficha e o histórico.

## [0.2.0] — as solicitações
- `flatcap listar`.

## [0.1.0] — a fundação
- `flatcap doctor`: a configuração e a conexão com o REDCap.
