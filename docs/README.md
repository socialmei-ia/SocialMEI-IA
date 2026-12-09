# Mapa da documentação

Confira o [quadro de versões](../README.md#versões-e-fontes) antes de escolher
a base de uma alteração.

| Objetivo                              | Documento                                                            |
| ------------------------------------- | -------------------------------------------------------------------- |
| Conhecer o produto e as versões       | [README principal](../README.md)                                     |
| Instalar e testar localmente          | [Instalação](INSTALLATION.md)                                        |
| Criar uma branch e enviar uma revisão | [Contribuição](../CONTRIBUTING.md)                                   |
| Retomar com Codex                     | [Regras do repositório](../AGENTS.md) e [Manutenção](MAINTENANCE.md) |
| Consultar mudanças registradas        | [Changelog](../CHANGELOG.md)                                         |

## Mapa do código

| Caminho                | Responsabilidade                                |
| ---------------------- | ----------------------------------------------- |
| `frontend/`            | HTML, CSS, JavaScript e entrada da interface.   |
| `python-service/`      | API FastAPI e testes Python.                    |
| `database/migrations/` | Migrations versionadas da referência escolhida. |
| `tests/`               | Testes de contratos e de navegador.             |
| `.github/workflows/`   | Workflows versionados de validação e revisão.   |
