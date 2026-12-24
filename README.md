# Lista de compras

Lista de compras para o celular, com total automático, leitor de código de barras, último preço pago e itens por quilo.

- Funciona no navegador e pode ser instalada como app (PWA).
- A lista e os preços ficam salvos só no aparelho de quem usa.
- O nome do produto vem, nesta ordem: da memória do aparelho, do serviço de nomes (se configurado), da base própria em `base/` e, por último, da [Open Food Facts](https://world.openfoodfacts.org) direto.

## Base de produtos (`base/`)

Gerada pelo script `ferramentas/gerar_base.py`, que roda sozinho no GitHub Actions toda segunda-feira (e quando o script muda). Ele baixa as exportações públicas da Open Food Facts, Open Beauty Facts e Open Products Facts e guarda só os produtos vendidos no Brasil ou com código brasileiro (789/790).

Para rodar na hora: aba **Actions** > "Atualizar base de produtos" > **Run workflow**.

## Produtos confirmados (`contribuicoes/`)

Arquivos JSON no formato `{"codigo": "nome"}`. Na geração da base, esses nomes substituem os da Open Food Facts. Quando a pasta muda, a base é gerada de novo na hora.

Para juntar produtos exportados pela versão do Claude (botão **Copiar produtos**): salve o texto copiado num arquivo e rode `python ferramentas/juntar_contribuicao.py texto.txt`. Ele atualiza `contribuicoes/hugo.json`.

## Correções de nome

Quem usa a lista pode corrigir um nome errado antes de adicionar o item, ou depois em **Editar**. Com o serviço de nomes ligado (`servico-nomes/`), a correção vai para ele. Quando duas pessoas diferentes mandam o mesmo nome, ele passa a valer para todo mundo e entra na base na próxima atualização semanal.

Para ligar:
1. Publique `servico-nomes/` (ex.: PythonAnywhere) com `PERMITIR_CONTRIBUICOES=1`.
2. Coloque o endereço do serviço em `API`, no começo do script do `index.html`.
3. Em Settings > Secrets and variables > Actions > Variables, crie `SERVICO_URL` com o mesmo endereço.

## Licença dos dados

Os nomes de produtos vêm da Open Food Facts e projetos irmãos, sob a [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/). A pasta `base/`, com as correções dos usuários, também é distribuída sob a ODbL.
