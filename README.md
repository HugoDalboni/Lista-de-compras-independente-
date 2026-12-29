# Lista de compras

Lista de compras para o celular, com total automático, leitor de código de barras, último preço pago e itens por quilo.

- Funciona no navegador e pode ser instalada como app (PWA).
- A lista e os preços ficam salvos só no aparelho de quem usa.
- O nome do produto vem, nesta ordem: da memória do aparelho, da base própria em `base/` e, por último, da [Open Food Facts](https://world.openfoodfacts.org) direto.

## Base de produtos (`base/`)

Gerada pelo script `ferramentas/gerar_base.py`, que roda sozinho no GitHub Actions todo dia (e quando o script ou `contribuicoes/` mudam). Ele baixa as exportações públicas da Open Food Facts, Open Beauty Facts e Open Products Facts e guarda só os produtos vendidos no Brasil ou com código brasileiro (789/790).

Para rodar na hora: aba **Actions** > "Atualizar base de produtos" > **Run workflow**.

## Produtos confirmados (`contribuicoes/`)

Arquivos JSON no formato `{"codigo": "nome"}`. Na geração da base, esses nomes substituem os da Open Food Facts. Quando a pasta muda, a base é gerada de novo na hora.

Para juntar produtos exportados pela versão do Claude (botão **Copiar produtos**): salve o texto copiado num arquivo e rode `python ferramentas/juntar_contribuicao.py texto.txt`. Ele atualiza `contribuicoes/hugo.json`.

## Correções de nome (Formulário Google)

Quem usa a lista pode corrigir um nome errado antes de adicionar o item, ou depois em **Editar**, e pode digitar o nome de um produto que não estava na base. O app manda só o código de barras e o nome para um Formulário Google (sem preço e sem dado de quem mandou). As respostas caem numa planilha publicada como CSV.

Todo dia o GitHub Actions lê essa planilha e aplica estas regras:
- **Produto sem nome na base:** entra o primeiro nome enviado.
- **Produto que já tem nome:** só troca quando 2 envios mandam o mesmo nome. A comparação ignora maiúsculas, acentos e espaços extras, e a base usa a grafia mais caprichada.
- **Nomes de `contribuicoes/`** valem mais que os envios dos outros.
- **Modo dono:** com a senha de dono salva no celular (abra o site com `#dono` no fim do endereço), o app assina cada envio. O GitHub confere a assinatura com o segredo `CHAVE_DONO` e esses nomes valem sobre todos, até sobre `contribuicoes/`. A senha nunca é enviada nem fica na planilha.
- Nomes com link, e-mail ou marcação, e códigos inválidos (como o "TESTE"), são ignorados.

Configuração:
1. No `index.html`, preencha `FORM_URL` (termina em `/formResponse`), `FORM_CODIGO` e `FORM_NOME` (`entry.NÚMERO` de cada pergunta).
2. Para o modo dono: crie no formulário a pergunta **Assinatura** (resposta curta), ponha o `entry.NÚMERO` dela em `FORM_ASSINATURA` e salve a senha como segredo `CHAVE_DONO` em Settings > Secrets and variables > Actions.
3. Em `ferramentas/formulario.json`, ponha o link CSV da planilha publicada: `{"csv": "https://docs.google.com/...output=csv", "votos": 2}` (`votos` vale só para trocar um nome que já existe). (Ou crie a variável `FORMULARIO_CSV` em Settings > Secrets and variables > Actions.)

## App Android (APK)

Link fixo da versão mais nova, para mandar a quem vai testar:
https://github.com/HugoDalboni/Lista-de-compras-independente-/releases/latest/download/lista-de-compras.apk

- O app (`android/`) é uma casca que abre este site. Mudanças na página e na base de nomes chegam sozinhas, sem APK novo; depois da primeira abertura funciona sem internet.
- Câmera para ler código de barras e "Foto do código" funcionam dentro do app (o Android pede a permissão na primeira vez).
- A lista e os preços ficam no próprio app e continuam guardados nas atualizações. Eles não passam do navegador para o app sozinhos: use "Copiar dados" e "Colar dados".
- Modo dono no app: 5 toques seguidos na linha "Versão do app" no fim da página.
- Com a senha de dono salva, aparece ao lado de "Item" de onde veio o nome (salvo no aparelho, base: Open Food Facts / formulário / seus nomes / assinado por você, Open Food Facts direto, não achado, digitado). Quem não é dono não vê nada. A origem fica em `base/origem/NN.json`.
- Versão nova do APK (só quando `android/` muda): aumente `android/versao.txt`, escreva `novidades/vX.Y.Z.md` (uma linha por novidade, começando com `-`) e envie para a main. O Actions "Publicar versão do app" assina com a chave oficial e publica em Releases; o app avisa quem usa.
- Precisa do segredo `LISTA_SENHA` (16 caracteres ou mais). A chave oficial fica trancada no ramo `chave-oficial`. Não apague esse ramo nem troque a senha.
- APK de teste (chave pública de teste) sai em Actions > "Gerar APK de teste"; ele não instala por cima do publicado.

## Serviço de nomes em Python (opcional, não usado)

A pasta `servico-nomes/` tem um serviço Flask que faz o mesmo papel do formulário, com votação por IP. Não está em uso: o formulário substitui o serviço sem precisar de servidor. Fica aqui caso um dia valha a pena.

## Licença dos dados

Os nomes de produtos vêm da Open Food Facts e projetos irmãos, sob a [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/). A pasta `base/`, com as correções dos usuários, também é distribuída sob a ODbL.
