# SocialMEI.IA

Plataforma de gestão para microempreendedores individuais e pequenos negócios:
clientes, catálogo, vendas, financeiro e atendimento, com frontend em HTML, CSS e
JavaScript e API em FastAPI/PostgreSQL.

![SocialMEI.IA](docs/assets/socialmei-banner.svg)

[Instalação local](docs/INSTALLATION.md) · [Mapa e documentação](docs/README.md) ·
[API](docs/API.md) · [Contribuição](CONTRIBUTING.md) · [Segurança](SECURITY.md) ·
[Manutenção](docs/MAINTENANCE.md) · [Changelog](CHANGELOG.md)

## Versões e fontes

O repositório preserva frentes de desenvolvimento diferentes. Confira a referência
antes de instalar, contribuir ou interpretar uma funcionalidade.

| Referência                                                                                                     | O que representa                                                                                                                                                                                                   |
| -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `main`                                                                                                         | Base histórica de código, em `4336181` antes desta atualização documental. Não contém automaticamente as implementações das candidatas posteriores.                                                                |
| [Produção v7.9.11](https://github.com/socialmei-ia/SocialMEI-IA/tree/71d7598302e48a50f49d78c0c24291221c899101) | Referência do frontend publicado. A execução AWS usa configuração, credenciais e componentes de atendimento administrados separadamente.                                                                           |
| [Candidata 8.0](https://github.com/socialmei-ia/SocialMEI-IA/tree/feat/production-consolidation-20261127)      | Frente de consolidação em `2883179`, com [validação de CI aprovada](https://github.com/socialmei-ia/SocialMEI-IA/actions/runs/46703135047). Continua sendo candidata; essa execução de CI não comprova publicação. |

Esta atualização altera apenas documentação. Não integra a candidata 8.0 em
`main`, não publica o frontend e não modifica a produção v7.9.11. Versões visuais,
versão do pacote de ferramentas e SHA Git são identificadores diferentes.

## O que foi comprovado

- Em produção, o site Premium foi conferido com 136 arquivos do manifesto
  publicado. A aplicação opera com PostgreSQL e Caixa Unificada. O WhatsApp
  usa WAHA GOWS. O Instagram registra atividade confirmada em uma conexão
  Meta e o n8n executa fluxos do ambiente AWS.
- Na candidata 8.0, a homologação isolada passou por login, troca de negócio,
  Agenda, Caixa–CRM, conversão de oportunidades, estoque, recebíveis,
  estornos e rascunhos da Divulgação. Esses resultados pertencem à candidata.
- Os ensaios isolados verificaram a restauração do PostgreSQL e a recuperação
  de workflows e credenciais do n8n com a chave da geração. As automações
  ficaram inativas durante o ensaio.

## Experimentar a base local

Com Git e Python 3:

```bash
git clone https://github.com/socialmei-ia/SocialMEI-IA.git
cd SocialMEI-IA
python -m http.server 5500 --bind 127.0.0.1
```

Abra <http://localhost:5500>. O `index.html` direciona para
`frontend/socialmei-app.html`; o frontend não exige build. A configuração
versionada mantém dados locais no navegador e não conecta automaticamente um
canal real. Esse modo permite conhecer a interface; não substitui persistência
compartilhada, autenticação remota ou homologação de integrações.

A [demonstração no GitHub Pages](https://socialmei-ia.github.io/SocialMEI-IA/)
é uma superfície estática independente da produção. Não insira dados pessoais ou
credenciais na demonstração pública.

## Desenvolver com API e banco

Use Node.js 22 ou superior, Python e Docker com Compose. Em um clone reservado
ao desenvolvimento:

```bash
npm ci
npm run setup
npm run dev
npm run db:migrate
```

O Compose de desenvolvimento usa serviços e volumes locais. Subir a API não
altera automaticamente o modo de armazenamento do frontend. Veja os modos, as
dependências e a configuração no [guia de instalação](docs/INSTALLATION.md).

## Escopo desta base

- Gestão de clientes, produtos/serviços, vendas e financeiro, com modo local ou
  remoto conforme a configuração.
- API com sessões individuais e resolução do negócio no servidor quando a
  autenticação remota está habilitada.
- Importações, controle de versões, operações de venda/financeiro e isolamento
  de dados cobertos pelas suites existentes.
- Caixa Unificada, assistente e automações com recursos demonstrativos nesta
  referência. Exports n8n e estruturas de canais não comprovam uma conexão ativa.

Para saber o que existe em outra candidata, leia seus arquivos e testes na
respectiva referência. Não use o conteúdo histórico de `main` para substituir
serviços ou personalizações de uma implantação mais recente.

## Validar uma alteração

```bash
npm test
npm run format:check
```

Mudanças de interface também usam `npm run test:browser`; mudanças Python usam
as suites da área. Testes de integração exigem PostgreSQL **descartável** e podem
limpar fixtures. O [guia de contribuição](CONTRIBUTING.md) explica a seleção dos
testes e da base de trabalho.

Código, CI e implantação devem ser conferidos separadamente. A
[release frontend-v7.9.11](https://github.com/socialmei-ia/SocialMEI-IA/releases/tag/frontend-v7.9.11)
identifica a referência pública do frontend publicado; não promove a candidata
8.0 nem substitui o inventário dos componentes e da configuração do ambiente.
