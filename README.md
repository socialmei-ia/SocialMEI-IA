# SocialMEI.IA

Plataforma de gestão e atendimento para MEIs e pequenos negócios. Reúne
clientes, catálogo, vendas e financeiro. A interface usa HTML, CSS e JavaScript.
A API usa FastAPI e PostgreSQL.

![SocialMEI.IA](docs/assets/socialmei-banner.svg)

[Instalação local](docs/INSTALLATION.md) · [Mapa do código](docs/README.md) ·
[Contribuição](CONTRIBUTING.md) · [Manutenção](docs/MAINTENANCE.md)

## Versões e fontes

| Referência                                                                           | Uso                                                                                                                                                          |
| ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `main`                                                                               | Branch padrão, documentação geral e demonstração estática.                                                                                                   |
| [Premium 7.9.11](https://github.com/socialmei-ia/SocialMEI-IA/tree/frontend-v7.9.11) | Referência `frontend-v7.9.11`, commit `71d7598`.                                                                                                             |
| [Candidata 8.0](https://github.com/socialmei-ia/SocialMEI-IA/tree/fix/mission08-p0)  | Revisão `38df9f6`, com [CI aprovado](https://github.com/socialmei-ia/SocialMEI-IA/actions/runs/48165983022). A publicação depende de autorização específica. |

Escolha a referência que corresponde à tarefa e registre o SHA antes de editar
ou reproduzir um teste.

## Experimentar localmente

Com Git e Python 3:

```bash
git clone https://github.com/socialmei-ia/SocialMEI-IA.git
cd SocialMEI-IA
python -m http.server 5500 --bind localhost
```

Abra <http://localhost:5500>. Use dados fictícios na interface local e na
[demonstração pública](https://socialmei-ia.github.io/SocialMEI-IA/).
O [guia de instalação](docs/INSTALLATION.md) também descreve o ambiente local
com API, banco e testes.

## Manter e contribuir

Leia [AGENTS.md](AGENTS.md), confira o estado do checkout e trabalhe em uma
branch de revisão. O [guia de manutenção](docs/MAINTENANCE.md) reúne a retomada
com Codex, o fluxo de PR e os cuidados antes de uma atualização autorizada.
