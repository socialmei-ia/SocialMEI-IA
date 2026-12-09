# Instalação para desenvolvimento

Confira o [quadro de versões](../README.md#versões-e-fontes). Use um clone e
dados descartáveis para as atividades deste guia.

## Clonar e escolher a versão

```bash
git clone https://github.com/socialmei-ia/SocialMEI-IA.git
cd SocialMEI-IA
```

Para inspecionar a referência Premium 7.9.11:

```bash
git switch --detach frontend-v7.9.11
git rev-parse HEAD
```

Para começar uma manutenção da candidata 8.0:

```bash
git switch -c fix/seu-ajuste 38df9f63f40ae9bdaff013a3cf5ed15cc218a739
git rev-parse HEAD
```

## Interface estática

Com Python 3, execute na raiz do clone:

```bash
python -m http.server 5500 --bind localhost
```

Abra <http://localhost:5500>. O `index.html` redireciona para
`frontend/socialmei-app.html`. Os dados desse modo ficam no navegador e são
vinculados à origem local.

## API e banco locais

Em um equipamento de desenvolvimento, use Node.js 22 ou superior, npm e
Docker com Compose. O CI usa Python 3.12 para as suítes Python.

```bash
npm ci
npm run setup
npm run dev:config
npm run dev
npm run db:migrate
npm run status
```

`setup` cria a configuração local de exemplo e preserva os valores existentes.
Confira a configuração com `dev:config` antes de iniciar. Use bancos, redes e
volumes exclusivos de desenvolvimento. Use o
[workflow da candidata](https://github.com/socialmei-ia/SocialMEI-IA/blob/38df9f63f40ae9bdaff013a3cf5ed15cc218a739/.github/workflows/release-8-0-validation.yml)
para reproduzir o ensaio isolado em PostgreSQL 17.

## Testar e encerrar

```bash
npm test
npm run format:check
npx playwright install chromium
npm run test:browser
npm run stop
```

Para mudanças na API, instale `python-service/requirements.txt` em uma venv e
execute os testes da área com fixtures descartáveis. Confira testes ignorados e
registre limitações junto ao resultado. `stop` encerra o ambiente local e
mantém os volumes. Para enviar a alteração, siga [Contribuição](../CONTRIBUTING.md).
