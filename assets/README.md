# Pasta `assets/`

Coloque aqui as imagens de identidade visual (opcionais) e quaisquer diagramas ou figuras usadas nos seus decks.

## Imagens de identidade visual (opcionais)

O `slide_builder.py` procura automaticamente estes arquivos dentro de `assets/` (nomes configuráveis no bloco `meta` do JSON da aula). Se algum deles não existir, o script continua normalmente sem erro:

| Arquivo padrão | Chave em `meta` | Onde aparece | Dimensão / Posição no slide (720 x 405 pt) |
|---|---|---|---|
| `badge.png` | `badge_image` | Canto superior direito da barra de título | `45.1 x 45.1 pt` em `(674.9, 0.0)` — imagem quadrada |
| `cover_logo.png` | `cover_logo` | Canto inferior direito da capa e contracapa (`cover`) | `189.8 x 128.2 pt` em `(530.2, 276.7)` |
| `the_end.jpg` | `the_end_image` | Centro do slide de encerramento (`the_end`) | `272.1 x 313.0 pt` em `(224.0, 65.3)` *(se ausente, exibe `fallback_text`)* |

## Diagramas e imagens por slide

Para inserir imagens em slides `bullets`, `two_column` ou `case_study`, salve o arquivo PNG/JPG nesta pasta e referencie apenas o nome do arquivo (ex.: `"file": "meu_diagrama.png"`).
