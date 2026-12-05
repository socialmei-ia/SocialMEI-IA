# API pública para desenvolvedores

Este é um guia do contrato versionado em `main`, não um endereço público de
serviço nem o contrato completo da candidata 8.0. O inventário detalhado desta
base está em [API-ENDPOINTS.md](API-ENDPOINTS.md); os modelos e routers de
`python-service/` têm precedência para a referência escolhida.

## Execução e consulta local

Siga a [instalação](INSTALLATION.md). Na API de desenvolvimento, os metadados
gerados pelo FastAPI podem ser consultados em `/docs` e `/openapi.json`. A
exposição dessas rotas por um gateway depende da configuração do ambiente.

```bash
curl http://localhost:8000/health
curl http://localhost:8000/health/db
```

`/health` verifica o processo. `/health/db` verifica a prontidão configurada da
persistência; pode responder `503` sanitizado. Nenhum dos dois comprova
autorização, escrita completa, funcionamento de canais ou entrega de mensagens.

## Contratos principais

| Área                | Rotas desta base                                                                    |
| ------------------- | ----------------------------------------------------------------------------------- |
| Clientes            | `/api/v1/clientes` e importações em `/clientes/importacoes/*`                       |
| Produtos e serviços | `/api/v1/produtos` e operações de estoque/importação                                |
| Vendas              | `/api/v1/vendas`, ações e importações                                               |
| Financeiro          | `/api/v1/financeiro`, ações e importações                                           |
| Identidade          | `/api/v1/auth/login`, `/auth/register`, `/auth/session`, `/auth/me`, `/auth/logout` |
| Administração       | `/api/v1/admin/*`, protegida por autorização específica                             |
| Compatibilidade n8n | `POST /processar`; não é uma operação de venda ou envio de canal                    |

Nas rotas abreviadas da tabela, o prefixo de gestão continua sendo `/api/v1`.
Não presuma a existência em `main` de endpoints documentados apenas em uma
branch posterior, como recursos ampliados de agenda ou atendimento.

## Identidade e escrita

Com autenticação remota habilitada, a sessão usa cookie protegido e o servidor
resolve o negócio pela associação do usuário. Escritas humanas verificam origem
e CSRF; login/cadastro usam JSON e os cabeçalhos do cliente previstos no código.
Use os stores existentes como referência de consumo. Não envie um workspace
arbitrário para selecionar dados de outro negócio.

O token técnico de leitura n8n tem finalidade limitada e não autentica um MEI ou
autoriza escrita. A proteção Basic, quando configurada no gateway, também não
substitui a sessão individual. Segredos permanecem fora da configuração pública.

Vendas/financeiro usam `operation_id` e controle de versão. Repita uma operação
com a mesma identidade e o mesmo conteúdo apenas conforme seu contrato de replay;
não gere outra identidade para contornar uma resposta perdida ou conflito.

Erros usam `detail`, que pode ser texto ou uma lista de validação. `409` indica
conflito e exige reconciliação; `401`/`403` indicam condições de acesso conforme
a rota; `422` é validação e `429` é limite. Não exponha o corpo integral de erros
em logs públicos, pois campos de entrada podem conter dados privados.

Teste com contas sintéticas, cenários de repetição/concorrência e dois negócios
independentes. Não valide uma integração enviando mensagens reais ou alterando
dados de produção sem o procedimento operacional autorizado.
