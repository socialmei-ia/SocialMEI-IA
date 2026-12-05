# Segurança

## Relatar uma vulnerabilidade

Não abra uma issue pública com credenciais, dados pessoais, conteúdo de
conversas, cookies, dumps ou detalhes que permitam explorar um ambiente real.
Use o recurso privado **Report a vulnerability** do GitHub, quando estiver
disponível, ou o canal privado já combinado com o mantenedor. Este documento não
estabelece um endereço de contato ou prazo de resposta que não tenha sido
provisionado.

Informe a referência Git, o componente afetado, o impacto e uma reprodução com
dados sintéticos. Não teste a falha em contas de terceiros ou serviços reais.

## Limites de cada modo

O modo local de demonstração usa o navegador e não concede acesso a um backend.
Com autenticação remota habilitada, a API desta base usa sessões, validações de
origem/CSRF e associação do usuário ao workspace. A proteção do gateway é uma
camada adicional; não substitui a identidade individual do aplicativo.

Com autenticação desabilitada, o workspace fixo é um modo de compatibilidade e
não oferece isolamento entre contas de MEIs. Código ou export de integração não
comprova que o endpoint publicado está protegido. Recursos e configurações de
branches posteriores devem ser avaliados na sua própria referência.

## Dados e credenciais

- Não versione `.env`, chaves privadas, senhas, tokens, cookies, credenciais n8n
  ou backups com dados reais.
- `frontend/config.js` é público: não coloque segredos nesse arquivo.
- Exemplos e testes devem usar dados fictícios e contatos reservados, como
  `usuario@example.test`.
- Não conecte `TEST_DATABASE_URL` a produção; algumas suites truncam tabelas.
- Não compartilhe contas administrativas, chaves SSH ou credenciais do banco
  para conceder acesso ao produto.

Se um segredo for exposto, avise o responsável privadamente, identifique os
consumidores e coordene a revogação/rotação. Remover o valor do último commit não
o remove do histórico ou de cópias existentes. Não altere a chave de criptografia
do n8n sem um procedimento que preserve suas credenciais.

## Alterações operacionais

Mudanças em autenticação, banco, canais, rede ou publicação exigem alvo e estado
atuais, menor escopo possível, backup quando necessário, retorno e verificação
posterior. Endpoints de saúde não substituem um teste de autorização ou de
isolamento. A [manutenção](docs/MAINTENANCE.md) descreve o fluxo público, sem
distribuir configuração de ambientes reais.

Produção v7.9.11 e candidata 8.0 são referências distintas. Não há compromisso
de suporte para toda branch histórica nem indicação de que a candidata foi
promovida apenas por existir no GitHub.
