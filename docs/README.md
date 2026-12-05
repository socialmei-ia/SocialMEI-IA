# Mapa da documentação

Os guias abaixo descrevem a referência em que são lidos. Confira o
[estado das versões](../README.md#versões-e-fontes) antes de aplicar instruções de
`main` à produção v7.9.11 ou à candidata 8.0.

| Objetivo                                    | Documento                                                           |
| ------------------------------------------- | ------------------------------------------------------------------- |
| Conhecer o produto e as referências         | [README principal](../README.md)                                    |
| Executar a interface ou os serviços locais  | [Instalação](INSTALLATION.md)                                       |
| Criar uma alteração e escolher a base do PR | [Contribuição](../CONTRIBUTING.md)                                  |
| Consultar autenticação, rotas e erros       | [Guia da API](API.md) e [inventário de endpoints](API-ENDPOINTS.md) |
| Relatar uma vulnerabilidade                 | [Segurança](../SECURITY.md)                                         |
| Conferir validação, Pages e workflows       | [Manutenção](MAINTENANCE.md)                                        |
| Consultar mudanças registradas              | [Changelog](../CHANGELOG.md)                                        |

## Mapa do código

| Caminho                                 | Responsabilidade                                                                   |
| --------------------------------------- | ---------------------------------------------------------------------------------- |
| `frontend/socialmei-app.html`           | Fonte principal da interface nesta base; `index.html` redireciona para ela.        |
| `frontend/scripts/`, `frontend/styles/` | Stores, interações e estilos existentes; preservar ordem de scripts e contratos.   |
| `frontend/config.js`                    | Configuração pública de URLs/modos; nunca armazena segredos.                       |
| `python-service/`                       | API FastAPI, autorização, regras e suites Python.                                  |
| `database/migrations/`                  | Evolução incremental do schema da referência; migrations instaladas são imutáveis. |
| `n8n-workflows/`                        | Exports versionados; não são inventário automático de instâncias vivas.            |
| `tools/`                                | Ferramentas locais e operacionais; conferir alvo e efeitos antes de executar.      |
| `tests/`                                | Testes de contratos, frontend e operação isolada.                                  |
| `.github/workflows/`                    | CI e operações manuais, com disparos definidos em cada YAML.                       |

Para alterações amplas, consulte os mapas canônicos:
[Arquitetura](../ARCHITECTURE.md), [Estrutura](PROJECT-STRUCTURE.md) e
[Ambientes](ENVIRONMENTS.md). Eles preservam decisões e evidências datadas; nomes
como `team`, `production` ou uma pasta de export não comprovam publicação atual.

Produção e integrações reais dependem de configuração e autorização privadas.
Esses materiais não são distribuídos pelos guias públicos. Não copie registros
de clientes ou arquivos de um servidor para reproduzir uma dúvida local.
