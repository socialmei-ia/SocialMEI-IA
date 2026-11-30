# Separação das credenciais PostgreSQL no corte da 8.0

A API, o menu privado e a recuperação usam a mesma credencial no schema 046 da AWS. Bloquear essa credencial hoje interromperia os três serviços. A reversão após novas escritas exige que os processos compatíveis tenham logins independentes e que os artefatos legados conservem apenas o acesso antigo.

## Ensaio isolado

Execute `python tools/rehearse-8-0-role-fence.py` com a imagem PostgreSQL 17 fixada no script. O contêiner usa `--network none`, armazenamento temporário e dados sintéticos. O ensaio aplica a cadeia 001–060 e valida:

- API, menu e recuperação têm identidades de sessão próprias e herdam os grants do papel de aplicação legado. Os vínculos permitem `INHERIT` e recusam `SET ROLE` e administração da associação.
- A migration 051 cria relações financeiras sem grants explícitos. A AWS não tem ACL padrão aplicável. O ensaio reproduz a recusa e valida o complemento versionado `tools/release-8-0-role-acl.sql`. Os grants nominais da Agenda nas migrations 058 e 060 são herdados pelos novos logins.
- Uma parcela gravada permanece disponível após bloquear o login antigo, invalidar a senha anterior e encerrar as sessões antigas. Uma alteração legada ainda aberta é revertida. O menu, a recuperação e o ledger permanecem operacionais em nível de banco.

## Complemento de permissões para 047–060

| Migrations | Relações e acesso | Origem |
| --- | --- | --- |
| 047, 057 | `ig_inbound_media`, `ig_inbound_media_id_seq` e `ig_inbound_media_ai` | Grants nominais das migrations. |
| 049, 053 | `mei_tracking_revisions`, `mei_das_revisions` | Complemento com `SELECT` e `INSERT`. |
| 051 | `crm_financeiro_caixa`, `crm_financeiro_liquidacoes` | Complemento com leitura de ambos, inserção de liquidações e atualização só das colunas de estorno. |
| 054, 056 | `editorial_draft_revisions`, `editorial_draft_assets` | Complemento com leitura e inserção, mais `UPDATE (id)` para a trava `FOR KEY SHARE` usada ao vincular um arquivo. |
| 055 | `stock_movements` | Complemento com leitura do histórico e inserção pelo gatilho que roda com os privilégios do usuário da aplicação. |
| 058, 060 | `agenda_attendance_events`, `agenda_appointment_reminder_preferences` | Grants nominais das migrations. |
| 048, 050, 052, 059 | Alterações em relações existentes | Verificar que os grants existentes cobrem colunas e operações novas, sobretudo se houver ACL por coluna. |

O operador deve aplicar o complemento após a cadeia de migrations, em uma transação pelo proprietário efetivo, junto da verificação de ACL. Preserve esse complemento durante rollback compatível. Revogue apenas grants introduzidos nesse corte após conferir as ACL anteriores e o impacto sobre gatilhos e clientes. Não use grants indiscriminados sobre o schema ou permissões padrão para objetos futuros.

## Gate de produção

1. Inventarie todos os consumidores, inclusive observadores, tarefas agendadas, recuperação, conexões direta e por pool e sessões inativas do usuário atual. Confira propriedades de papéis, associações diretas e transitivas, grants padrão do proprietário da migração, permissões de conexão, opções por papel e ACL de objetos. Os grants herdados preservam o acesso do papel existente. A redução de permissões por serviço exige uma matriz própria.
2. Na restauração isolada mais próxima do runtime, use o mesmo proprietário e os grants reais. Valide os acessos da API às relações financeiras e aos vínculos de venda/estoque, da Agenda aos eventos e preferências, do menu às tabelas de despacho e da recuperação à fila. Teste cada cliente com seus mounts, TLS e credenciais próprios. Confira permissões da cadeia 047–060, inclusive nas relações criadas pela migration 051, e o tempo de obtenção dos locks de DDL e de validação de constraints em volume equivalente ao da AWS.
3. Congele artefatos, referências privadas de configuração e a ordem do corte. Em manutenção, drene filas e escritores. Prepare logins novos com senhas independentes, sem opções administrativas. Preserve a identidade antiga como papel de grants para os nomes esperados pelas migrations. Cada composição compatível referencia apenas a sua credencial. As composições legadas ficam com a referência anterior.
4. Após validar conexões dos consumidores compatíveis, bloqueie o login antigo em uma transação confirmada, invalide a senha e só então encerre as sessões restantes daquele usuário no cluster inventariado. Confirme a falha de conexão pelo caminho antigo e a ausência de sessões legadas antes de liberar escritas. Preserve um mecanismo administrativo independente para contingência.
5. Após a primeira escrita 060, mantenha o bloqueio e o ledger. Em caso de falha, restabeleça o acesso com a composição compatível, com escritores parados até revalidar parcelas, estornos, estoque, Agenda, recibos e isolamento. Uma restauração total exige análise explícita dos registros posteriores ao dump.

O ensaio cobre autenticação e ACL do PostgreSQL em isolamento. A validação dos grants efetivos na AWS e dos três processos com mounts novos ainda é obrigatória. [Associação de papéis](https://www.postgresql.org/docs/17/role-membership.html) · [Grants padrão](https://www.postgresql.org/docs/17/sql-alterdefaultprivileges.html)
