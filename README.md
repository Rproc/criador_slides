# Criador de Slides — Esqueleto para Google Apresentações

Esqueleto reutilizável em Python (`slide_builder.py`) com especificação declarativa em JSON para gerar apresentações padronizadas no **Google Apresentações**, pronto para uso manual via CLI ou em conjunto com agentes de IA (como Antigravity, Codex e afins).

O repositório já traz toda a geometria 16:9, tipografia, listas nativas do Google Slides, paleta de cores por seção, 11 tipos de slide e um arquivo de regras (`AGENTS.md`), **sem nenhuma chave, credencial, ID do Google Drive ou material institucional acoplado**.

---

## 1. Estrutura do Projeto

```text
criador_slides/
├── README.md                    # Documentação, regras visuais e guia de uso
├── AGENTS.md                    # Regras configuráveis para agentes de IA
├── slide_builder.py             # Compilador JSON -> Google Slides (via gslides CLI)
├── .gitignore                   # Protege credenciais, PDFs e saídas temporárias
├── assets/
│   └── README.md                # Guia para adicionar logos opcionais e diagramas
└── decks/
    └── exemplo_aula01.json      # Deck-modelo demonstrando todos os 11 tipos de slide
```

---

## 2. Configuração Inicial (para quem clonou ou fez fork)

1. **Requisitos:**
   - **Python 3.10+** (usa apenas a biblioteca padrão — não requer `pip install`)
   - CLI **`gslides`** autenticada na sua conta Google (por exemplo, via plugin **Google Slides** do Antigravity; opcionalmente o plugin **`gdrive`** se quiser mover as apresentações para uma pasta específica no Drive)
2. **Identidade visual opcional (`assets/`):**
   - Adicione suas imagens em `assets/` (`badge.png`, `cover_logo.png` e `the_end.jpg`), conforme detalhado em [`assets/README.md`](assets/README.md).
   - Se não adicionar imagens, o gerador funciona normalmente sem erro (pula os logos opcionais e exibe um texto de encerramento no slide final).
3. **Personalize o `AGENTS.md`:**
   - Substitua os placeholders `<SEU_NOME>`, `<NOME_DA_DISCIPLINA>` e, se quiser, o nome/ID da sua pasta no Google Drive e do seu plano de ensino.
   - Nunca versionar chaves de API, tokens ou arquivos `.env` no repositório.
4. **Teste localmente (sem precisar de Google Slides ainda):**
   ```bash
   python slide_builder.py decks/exemplo_aula01.json
   ```

---

## 3. Regras Visuais e Tipográficas Padrão

Todas as regras abaixo já estão codificadas em `slide_builder.py` e podem ser ajustadas nas constantes do topo do arquivo:

- **Proporção e fonte:** Widescreen 16:9 (`720 x 405 pt`), fonte **Arial** (`Courier New` em blocos de código).
- **Fundo:** Branco (`#FFFFFF`) nos slides de conteúdo e capa; cinza escuro (`#595959`) nos divisores de seção.
- **Faixa superior (`45.1 pt`):** título em branco `28pt`, alinhado no topo (`TOP`), centralizado apenas no `Sumário` e à esquerda nos demais slides, com espaço reservado no canto superior direito para o selo `badge.png` (`45.1 x 45.1 pt`).
- **Numeração:** canto inferior direito (`y=372 pt`, `10pt`), omitida na capa, sumário, divisores de seção e contracapa.
- **Divisores de seção (`section_divider`):** lista nativa única em `25pt` negrito, espaçamento `0,93`, destacando o tópico ativo na cor da seção.
- **Listas nativas (`bullets` e `summary`):** uma única caixa de texto por lista via `create-bullets` com recuo por `	`:
  - Nível 0: `18pt` (`●`)
  - Nível 1: `16pt` (`○`)
  - Nível 2: `14pt` (`■`)
  - Espaçamento `1,15` e alinhamento justificado nos slides de conteúdo.
- **Tabelas (`table`):** centralizadas horizontal e verticalmente na área útil (`y=64 pt` a `y=372 pt`), fonte `14pt`, larguras proporcionais (`col_widths`) e linhas zebradas.

### Paleta de cores (`PALETTE`)

| Chave | Hex | Uso típico |
|---|---|---|
| `sumario` / `blue` | `#0B5394` | Sumário, cabeçalhos de tabela e seções técnicas |
| `cyan` | `#00B8FF` | Seções introdutórias e conceitos |
| `gold` / `gold_dark` | `#F1C232` / `#B45F06` | Faixas em dourado e destaque legível em fundo branco |
| `green` / `green_dark` | `#33CC66` / `#278A47` | Boas práticas, comparações e destaques positivos |
| `orange` | `#E67E22` | Estudos de caso e atividades práticas |
| `red` | `#CC0000` | Alertas, erros comuns e cuidados |
| `purple` | `#8E44AD` | Seções extras |
| `black` | `#000000` | Encerramento (`the_end`) |

---

## 4. Tipos de Slide Suportados (`slide_builder.py`)

| `type` | Finalidade | Campos principais no JSON |
|---|---|---|
| `cover` | Capa inicial e contracapa final | `subtitle_tag`, `course_title`, `lesson_title`, `instructor`, `cover_logo`, `notes` |
| `summary` | Sumário da aula (1 caixa, `18pt`) | `title`, `items`, `notes` |
| `section_divider` | Divisor de seção (`#595959`, `25pt`, `0,93`) | `color`, `active_index`, `topics`, `notes` |
| `bullets` | Slide de tópicos hierárquicos com destaques inline | `color`, `title`, `bullets`, `footer_tip`, `images`, `notes` |
| `question` | Slide reflexivo / pergunta disparadora | `color`, `title`, `question`, `subtext`, `notes` |
| `concept_map` | Mapa conceitual com caixa raiz, 2 ramos e base | `color`, `title`, `root`, `branches`, `foundation`, `notes` |
| `comparison_cards` | 2 cartões temáticos lado a lado | `color`, `title`, `cards`, `notes` |
| `two_column` | 2 colunas (`bullets`, `code` em Courier New ou `image`) | `color`, `title`, `left_ratio`, `left`, `right`, `notes` |
| `table` | Tabela comparativa centralizada (`14pt`) | `color`, `title`, `intro`, `headers`, `col_widths`, `rows`, `table_height`, `body_font_size`, `notes` |
| `case_study` | Cenário prático em destaque + orientações | `color`, `title`, `scenario_label`, `narrative`, `prompts`, `notes` |
| `the_end` | Encerramento com imagem opcional ou texto padrão | `title`, `image`, `fallback_text`, `notes` |

Consulte [`decks/exemplo_aula01.json`](decks/exemplo_aula01.json) para ver um exemplo funcional de todos os 11 tipos.

---

## 5. Como Gerar Apresentações

### Validação rápida (sem chamar a API do Google)

```bash
python slide_builder.py decks/exemplo_aula01.json
```

### Modo 1 — Direto (terminal com `gslides` CLI autenticada)

```bash
python slide_builder.py decks/exemplo_aula01.json --create --export-pdf aula01.pdf
```

Para mover a apresentação criada para uma pasta no Google Drive usando `gdrive`:

```bash
gdrive mutate mv <PRESENTATION_ID> <DRIVE_FOLDER_ID>
```

### Modo 2 — Em 3 passes (ideal para ambientes sandbox / agentes de IA)

Quando as credenciais são injetadas separadamente por chamada de CLI:

1. Gerar o plano offline (`pass1.json`, `pending_styles.json`, `pending_images.json`):
   ```bash
   python slide_builder.py decks/exemplo_aula01.json --emit-plan out_plan
   ```
2. Criar a apresentação e aplicar o Passe 1:
   ```bash
   gslides mutate create --title "Aula 01" --json
   gslides mutate batch <PRESENTATION_ID> -f out_plan/pass1.json --json
   ```
3. Ler o AST resultante, compilar o Passe 2 (listas nativas e estilos inline) e aplicar:
   ```bash
   gslides readonly read <PRESENTATION_ID> --json > ast.json
   python slide_builder.py --build-pass2 ast.json batch_res.json out_plan/pending_styles.json out_plan/pass2.json
   gslides mutate batch <PRESENTATION_ID> -f out_plan/pass2.json --json
   ```
4. Inserir as imagens listadas em `out_plan/pending_images.json` com `gslides mutate insert-image-from-file` e exportar PDF para revisão visual:
   ```bash
   gslides readonly export <PRESENTATION_ID> aula01.pdf --format pdf
   ```

---

## 6. Usando com Agentes de IA (ex.: Antigravity)

1. Abra esta pasta como workspace e conecte os plugins **`gslides`** (e opcionalmente **`gdrive`**) com a sua conta Google.
2. Atualize os placeholders no [`AGENTS.md`](AGENTS.md) com o seu nome, disciplina e (se desejar) a pasta do Drive onde os slides devem ser salvos.
3. Peça ao agente algo como:
   > *"Leia o `README.md` e o `AGENTS.md`, crie o JSON da Aula 01 sobre `<TEMA>` em `decks/` usando `decks/exemplo_aula01.json` como modelo e gere a apresentação no Google Slides com `slide_builder.py`, exportando o PDF para revisão visual."*

---

## 7. Licença

Distribuído sob a licença **MIT + No Capture (MITNC-1.1)**. Consulte [LICENSE](LICENSE) para os termos completos.