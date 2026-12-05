# Instalação para desenvolvimento

Este guia descreve o código de `main`. Confira o
[quadro de versões](../README.md#versões-e-fontes) antes de usar outra referência.
Os comandos abaixo são para um clone local de desenvolvimento; não são um
procedimento de instalação ou atualização da produção v7.9.11.

## Interface estática

Requisitos: Git e Python 3. Na raiz do clone:

```bash
python -m http.server 5500 --bind 127.0.0.1
```

Abra <http://localhost:5500>. A entrada é `frontend/socialmei-app.html`, alcançada
pelo redirecionamento do `index.html`. Não é necessário instalar Node ou Docker
para esse modo. Os dados locais pertencem ao navegador/origem usados; mudar a
porta ou o navegador pode apresentar outro conjunto de dados.

## API e banco locais

Requisitos: Node.js 22+, npm, Docker Engine/Desktop com Compose e Git. Python
3.12 é a versão usada pelo CI desta base para as suites Python.

```bash
npm ci
npm run setup
npm run dev:config
npm run dev
npm run db:migrate
npm run status
```

`setup` cria `.env.development` a partir do exemplo sem substituir um arquivo
existente. `dev` inicia frontend, PostgreSQL, n8n e API com `compose.dev.yaml`.
`db:migrate` aplica as migrations locais; não o execute contra um banco real.

| Serviço local            | Endereço padrão                   |
| ------------------------ | --------------------------------- |
| Frontend                 | <http://localhost:5500>           |
| API / liveness           | <http://localhost:8000/health>    |
| API / readiness de banco | <http://localhost:8000/health/db> |
| n8n de desenvolvimento   | <http://localhost:5678>           |
| PostgreSQL               | `localhost:5433`                  |

Os valores efetivos estão no exemplo e no arquivo local de desenvolvimento. Em
caso de porta ocupada, ajuste apenas esse ambiente. Não copie credenciais ou
configurações de uma implantação real.

Subir a API não muda os stores do frontend para modo remoto. Configure
explicitamente os módulos de teste em `frontend/config.js`, conforme o
[contrato de dados compartilhados](SHARED-DATA-API.md), e confira a origem da API.
Autenticação remota exige sua configuração própria; o login demonstrativo não
ativa contas no servidor. Consulte o [guia da API](API.md).

WAHA e pgAdmin são opcionais (`npm run dev:waha` e `npm run dev:tools`). Não são
necessários para navegar pela interface ou testar o CRM. Não pareie uma conta
real nem importe credenciais de canais como parte da instalação básica.

## Testar e encerrar

```bash
npm test
npm run format:check
npx playwright install chromium
npm run test:browser
npm run stop
```

Para as suites Python, instale `python-service/requirements.txt` em uma venv e
execute os testes da área. Configure `TEST_DATABASE_URL` apenas para um banco
descartável preparado para essas fixtures; o banco usado no desenvolvimento não
deve ser reutilizado automaticamente. Casos ignorados por falta de dependências
não comprovam integração.

`npm run logs` acompanha os serviços; interrompa-o com `Ctrl+C`. `stop` encerra o
Compose de desenvolvimento sem pedir remoção dos volumes. Não use comandos de
limpeza de volumes como solução genérica para falhas.
