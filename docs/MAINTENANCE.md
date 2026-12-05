# Manutenção do repositório

## Escolher a referência

Consulte o [quadro de versões](../README.md#versões-e-fontes). `main`, produção
v7.9.11 e candidata 8.0 são estados distintos. Registre branch e SHA antes de
uma revisão. Preserve alterações locais e não sobrescreva configurações de uma
implantação com arquivos de uma base histórica.

Para trabalhar no código, siga [Contribuição](../CONTRIBUTING.md). As referências
canônicas são `ARCHITECTURE.md`, `docs/PROJECT-STRUCTURE.md` e
`docs/ENVIRONMENTS.md` na branch escolhida; registros datados continuam sendo
evidência histórica, não confirmação automática do estado atual.

## Verificações

Comece pelo diff e pelos testes da área. Confira formatação, compatibilidade de
contratos e ausência de dados privados. Suites de banco e de backup/restore
devem apontar somente para recursos descartáveis. Em documentação, valide links
e comandos sem disparar operações reais descritas por eles.

Para uma publicação autorizada, identifique fonte, imagens/configuração efetivas,
backup restaurável, procedimento de retorno e verificações posteriores. Use o
menor escopo necessário. Não reinicie toda uma stack para uma alteração documental.
Um rollback de aplicação não implica restaurar ou rebaixar o banco.

## GitHub Pages e workflows

Verificação pública em 04/12/2026: o endereço
[GitHub Pages](https://socialmei-ia.github.io/SocialMEI-IA/) respondeu HTTP 200.
Isso confirma disponibilidade da superfície estática, mas não sua branch/fonte
de publicação. A configuração de Pages em Settings não foi consultada nesta
rodada. Antes de alterar arquivos usados por essa publicação, confira essa fonte
com o mantenedor.

O checkout de `main` contém estes workflows:

| Workflow                       | Disparo e efeito                                                                                                                       |
| ------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------- |
| `repository-checks.yml`        | Push em `main` e PRs para as bases listadas no arquivo; validação de código, banco/stack isolados e navegador. Não publica a produção. |
| `manual-staging-deploy.yml`    | `workflow_dispatch`, com confirmação `STAGING` e condição de branch. Faz atualização remota pelo Compose genérico.                     |
| `manual-production-deploy.yml` | `workflow_dispatch`, com confirmação `DEPLOY` e condição de branch. Faz atualização remota pelo Compose genérico.                      |

Não há workflow de Pages nesses arquivos. Isso não exclui publicação por branch
configurada no GitHub. Os workflows manuais genéricos não comprovam que seus
alvos, secrets ou proteções estejam configurados, nem que sejam adequados à
produção v7.9.11. Não os execute para atualizar uma implantação diferente de seu
contrato. Esta atualização documental não modifica nem dispara workflows.

## Atualizar a documentação

Mantenha o README curto e use o [mapa](README.md) para os guias específicos. No
changelog, distinga código integrado, candidata, CI e implantação. Só crie uma
entrada de release publicada após existir o respectivo marco aprovado.

Materiais públicos não devem conter dumps, dados de clientes, endereços internos,
credenciais ou configurações privadas. Evidências operacionais completas ficam
no local privado definido pelo responsável; publique apenas o resumo necessário.
