# Manutenção do repositório

## Retomar com Codex

1. Abra a raiz do clone e leia [AGENTS.md](../AGENTS.md), o
   [mapa do código](README.md) e o [quadro de versões](../README.md#versões-e-fontes).
2. Use `git status --short` e `git rev-parse HEAD` para registrar o estado inicial.
   Preserve mudanças de outras sessões e crie uma branch para a tarefa.
3. Use o [guia de instalação](INSTALLATION.md) e selecione os testes da área.
   Use dados fictícios e serviços isolados em desenvolvimento e CI.
4. Revise os arquivos preparados para commit. Registre o SHA, testes e limitações.
   Envie a branch para revisão pela base indicada em [Contribuição](../CONTRIBUTING.md).

## Revisar uma atualização

Defina a versão de referência, as alterações previstas, a validação e o
procedimento de retorno. Preserve migrations aplicadas e confira a
compatibilidade do frontend, da API e do banco. Para os critérios técnicos da
candidata, consulte o
[CI da revisão](https://github.com/socialmei-ia/SocialMEI-IA/actions/runs/48165983022).

A `main` é a fonte da demonstração estática. Revise mudanças nessa branch em
pull request e confira os resultados do CI antes de integrar. Uma atualização
operacional exige autorização específica e verificação dos backups e do
procedimento de retorno. A documentação operacional completa fica em área
institucional privada.
