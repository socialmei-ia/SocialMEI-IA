# Como contribuir

Comece pelo [quadro de versões](README.md#versões-e-fontes) e pelo
[mapa do projeto](docs/README.md). `main` é uma base histórica; uma correção da
produção ou da candidata precisa partir da referência acordada com o mantenedor.
Não escolha a base apenas por ser a branch padrão do GitHub.

## Preparar o trabalho

1. Leia `AGENTS.md`, `ARCHITECTURE.md`, `docs/PROJECT-STRUCTURE.md` e
   `docs/ENVIRONMENTS.md` na referência escolhida.
2. Confira branch, SHA, alterações locais e arquivos não rastreados. Preserve o
   trabalho existente; use outra worktree quando necessário.
3. Defina o problema, os contratos afetados e como verificar o resultado.
4. Crie uma branch curta e instale o ambiente conforme o
   [guia local](docs/INSTALLATION.md).

Use prefixos como `fix/`, `feat/`, `docs/` ou `refactor/`. Faça mudanças pequenas;
evite misturar uma correção com redesign ou reorganização ampla.

## Preservar contratos

- Identificadores técnicos em inglês; textos da interface em português brasileiro.
- Preserve rotas, campos JSON/SQL, IDs, seletores e chaves de armazenamento.
- Resolva permissões e workspace no servidor. Não aceite um negócio arbitrário
  informado pelo navegador como autorização.
- Preserve a ordem dos scripts clássicos e os componentes existentes.
- Migrations instaladas são imutáveis; alterações usam migrations incrementais.
- Exports Git e workflows vivos do n8n são estados distintos.
- Não introduza fallback silencioso de uma escrita remota para o navegador.

## Validar e revisar

Execute primeiro os testes da área. Para JavaScript, use `npm test`; para
formatação, `npm run format:check`. Interface exige navegador/responsividade;
API exige testes de autenticação, validação e isolamento pertinentes. Testes
Python que usam `TEST_DATABASE_URL` precisam de banco descartável. Falhas e casos
ignorados devem ser informados, sem tratá-los como aprovação.

Para documentação, confira links, comandos e formatação dos arquivos alterados.
Não afirme que uma feature foi publicada com base apenas em um teste ou merge.

Antes do commit, revise `git diff` e inclua os arquivos explicitamente com
`git add caminho/do/arquivo`. Confira que não há credenciais, dados pessoais,
dumps ou configuração privada no diff.

Abra o PR para a **base revisada**, indicando o problema resolvido, o efeito da
mudança e a validação executada. Informe dependências de outras branches. Push,
merge e publicação são operações separadas; alterações em serviços reais
dependem do responsável pelo ambiente e de um procedimento de retorno.

Problemas de segurança seguem a [política de segurança](SECURITY.md). Não
publique um segredo para demonstrar uma falha.
