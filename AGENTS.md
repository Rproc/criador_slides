# Regras do Projeto — Criador de Slides (Google Slides)

Ao criar ou atualizar apresentações neste workspace, siga integralmente as especificações documentadas em `README.md` e implementadas em `slide_builder.py`.

## Configuração pessoal (edite antes de começar)

- **Docente / Autor na capa:** `Docente: <SEU_NOME>`
- **Disciplina padrão (`course_title`):** `<NOME_DA_DISCIPLINA>:`
- **Pasta de destino no Google Drive (opcional):** `<NOME_DA_PASTA_NO_DRIVE>` (`<ID_DA_PASTA_NO_DRIVE>`)
- **Base pedagógica / plano de ensino (opcional):** `<CAMINHO_OU_REFERENCIA_DO_PLANO>`

## Padrão visual e tipográfico

- **Faixas superiores:** largura total `720pt`, altura `45.1pt`, título em **Arial `28pt`** branco, alinhamento vertical `TOP`, **sem numeração nos títulos** (ex.: `Entrevistas`, nunca `1. Entrevistas`), com selo opcional `assets/badge.png` no canto superior direito.
- **Divisores de seção (`section_divider`):** fundo `#595959`, **1 única caixa de texto**, lista nativa (`25pt` negrito), espaçamento **`0,93` (`93`)**, sem linhas em branco extras, apenas o item ativo colorido na cor da seção.
- **Listas de conteúdo (`bullets`) e `Sumário`:** **1 única caixa de texto** por lista via lista nativa (`create-bullets`), tópicos nível 0 em **`18pt`**, subtópicos nível 1 em **`16pt`**, nível 2 em **`14pt`**, espaçamento **`1,15` (`115`)**, alinhamento **justificado** nos slides de conteúdo, aplicando span base cobrindo todo o parágrafo `[para_start, para_end]` antes dos destaques inline para garantir `bulletStyle.fontSize` uniforme nos marcadores.
- **Quadros e cartões (`comparison_cards`, `two_column`, `concept_map`):** centralizar verticalmente (`MIDDLE`) o texto dentro das caixas de conteúdo por padrão.
- **Folga abaixo da faixa de título (enquadramento):** manter sempre respiro visível entre a faixa superior (`y=45.1pt`) e o início de qualquer texto/quadro/imagem (`y >= 62–66pt`) e acima da numeração (`y=372pt`). Em colunas estreitas (`two_column`) ou caixas centralizadas (`MIDDLE`), manter o texto conciso para nunca encostar na barra de título — qualquer slide colado na faixa na inspeção visual do PDF deve ser condensado antes de concluir.
- **Tom de voz nos slides:** evitar referências impessoais em terceira pessoa ao docente (ex.: *"avaliado pelo instrutor"*); usar linguagem direta (`Critérios de avaliação:`, `O que vamos observar:`) ou primeira pessoa.
- **Tabelas (`table`):** centralizadas na horizontal e na vertical na área útil (`y=64pt` a `y=372pt`). Quando houver `intro`, centralizar a introdução e a tabela juntas. Usar **`14pt`** no cabeçalho e nas células.
- **Revisão visual obrigatória:** sempre exportar PDF ao final (`gslides readonly export <PRESENTATION_ID> aula.pdf --format pdf`) e inspecionar visualmente todos os slides antes de concluir.
