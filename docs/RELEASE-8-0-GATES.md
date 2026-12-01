# Candidata 8.0

A produção usa o backend da Missão 07 com schema 046 e o frontend Premium v7.9.11. A candidata precisa do aceite manual dessa versão, da homologação integrada e das autorizações de publicação. A execução local usa dados sintéticos e mantém os envios externos desativados.

## Gate final de 30/11/2026

- O dump automático das 08h18 de Fortaleza passou pela restauração isolada e comparação de 83 tabelas e 22 sequências. O timer permaneceu ativo. Na janela efetiva do corte, confira novamente a recência e a prova da geração selecionada.
- O navegador autenticou e alternou Brilho e Bella na produção 046 em 36 combinações de rotas, larguras e temas. A candidata passou no navegador em Caixa/CRM e Financeiro com transporte controlado, incluindo alteração e remoção do vínculo, conflito de revisão e barreiras por papel e empresa.
- A API, o menu privado e o worker de recuperação usam o mesmo login PostgreSQL efetivo na 046. Antes de aplicar 047–060, separe essas credenciais, identifique os demais consumidores, ensaie os grants das migrations para cada papel e congele os mounts. O rollback após novas escritas precisa recusar a credencial antiga, inclusive nas conexões já abertas, e permitir a recuperação compatível sem perda de serviço.
- O [ensaio de separação de credenciais](RELEASE-8-0-ROLE-FENCE.md) preservou a parcela confirmada e desfez a transação antiga aberta no PostgreSQL 17 isolado. Repita o gate com os clientes e as ACLs efetivas antes do corte.
- O timer ativo declara perfil `046`. A variante `060` passou em exportação TLS e restauração integral isolada. Fixe a imagem exportadora com o ledger completo e a configuração `approved_schema060_destination` na release. Antes de reabrir o tráfego após a migração, valide o primeiro ciclo com a configuração nova e a prova da restauração. Preserve os arquivos e recibos anteriores. O ensaio usou PostgreSQL sintético.
- O gateway da 046 tem um bind de raiz que sobrepõe o frontend da imagem. A pré-validação precisa comprovar o perfil `candidate` servido com o `config.js` produtivo preservado. Confira os IDs disponíveis na AWS e ensaie o rollback com os artefatos efetivos. Preserve volumes, registros de idempotência e journals dos canais.
- As pendências de cópia externa e alertas continuam em [Backup da base efetiva](BACKUP040-ACTIVATION.md). As ativações de [retenção do spool](WAHA-EDGE-RETENTION-PREFLIGHT.md) e [origem confiável de login](LOGIN-ORIGIN-046.md) têm procedimentos e gates próprios.

### Continuação a partir de de7b1d4

- O onboarding do ZIP orienta o usuário a abrir Agenda e Catálogo pelo cartão Primeiros passos. O ensaio de navegador usa essa interface. Os contratos de rascunho, confirmação, permissão, isolamento e concorrência do endpoint de preparação permanecem testados no PostgreSQL.
- O arquivo privado com as quatro imagens legadas corresponde ao inventário efetivo. A EC2 usa swap e não tem margem para rodar uma segunda pilha. O papel ativo não permite inventariar outra instância. Use um ambiente privado isolado com acesso autorizado ao arquivo para ensaiar API, gateway, menu e recuperação, com mounts equivalentes, TLS e três logins PostgreSQL distintos.
- Na janela observada de 72 horas, o WhatsApp registrou 18 entradas e 17 confirmações automáticas, com zero claims pendentes. A Meta confirmou os perfis de Instagram nas duas empresas por uma consulta autenticada, mas não houve ingressos recentes. O aceite de transporte exige um Direct autorizado por conta e conferência na Caixa. Se faltar o evento, consulte no painel Meta as entregas do webhook `messages` antes de alterar a configuração.

## Gateway após a Premium v7.9.11

Na composição da 8.0, retire o bind de `/srv/frontend` da release Premium com perfil `schema046` para que o gateway exponha o perfil `candidate` incorporado à imagem. Preserve o mount pontual de `config.js` e os mounts privados do Caddy. Compare os hashes efetivamente servidos do HTML, do CSS base, do código nativo e dos adaptadores da 8.0 com o manifesto da candidata. Valide `window.SocialMEIVersion` e as funções condicionadas ao novo schema. A reversão deve usar a composição congelada da Premium, com o bind do perfil `schema046`.

## Preparar as imagens

```powershell
python tools/build-production-overlay.py --build api --inbox-fixes --editorial --commercial --management
python tools/build-production-overlay.py --build gateway --gateway-fixes --editorial --commercial --management
```

Use os IDs base do manifesto congelado. Registre o SHA do Git, os IDs das imagens prontas, os hashes dos mounts e as referências atuais de rollback. A opção editorial inclui o worker de fotos, com ativação separada. As candidatas de mídia dos canais exigem ensaio próprio, partindo dos workers efetivos.

## Gates para produção

1. Confirmar em produção o aceite manual da Missão 07, o ledger, a saúde e os mounts efetivos.
2. Validar backup fresco com restauração isolada. Verificar instalação limpa e atualização de 046 até 060 com as permissões do papel da API. Conferir a view de caixa, o histórico de estoque (incluindo a escrita do gatilho e o acesso à sequência) e a biblioteca privada de imagens.
3. Aprovar separadamente as migrations, o corte de API e gateway e qualquer ativação externa. Revalidar CI, uso de memória, isolamento, idempotência e journaling.
4. Ensaiar reversão de API e gateway juntos com os mounts equivalentes. Antes de aceitar escritas da candidata, usar as imagens e configurações congeladas se houver regressão. Após escritas de parcelas e recebíveis, congelar as operações afetadas e manter o ledger. A versão anterior desconhece os vínculos e poderia aceitar baixas conflitantes. Corrigir na versão compatível ou manter Financeiro e Vendas indisponíveis até a recuperação.
5. Testar HTTPS, autenticação, troca de empresa e as jornadas abaixo. Testar provedores somente com contas autorizadas e aprovação do envio. Preservar WAHA e n8n durante o corte da aplicação.

### Pré-corte 046 → 060

Gere a lista de hashes com `python tools/prepare-8-0-migration.py manifest`. São 14 arquivos, de 047 a 060. Execute a consulta produzida por `python tools/prepare-8-0-migration.py sql` em transação somente leitura, pela conexão efetiva da API. Todos os indicadores devem ser verdadeiros. A consulta confirma o banco, o ledger completo da 046, as tabelas que ainda não devem existir e as precondições de valores e estoque. Em 29/11/2026, os oito indicadores passaram na base ativa.

Para um corte futuro, fixe o SHA das 14 migrations, as imagens com `--login-p0` na API, os mounts e os papéis separados da versão antiga e da compatível. Em manutenção, drene escritores e filas, confirme o backup fresco e sua restauração isolada, aplique a cadeia sem tráfego e confira ledger, grants e invariantes. Faça smoke de HTTPS, login e isolamento antes de liberar escritas. O recibo do dump automático restaurado em 29/11 comprova a geração que foi ensaiada. Gere e restaure um backup fresco novamente na janela escolhida para a migração.

Se houver falha antes de liberar escritas, preserve o ledger aplicado e só retorne aos componentes antigos que passaram no ensaio **sobre o schema 060**. Depois de liberar escritas, feche o tráfego e a credencial legada. Recupere com a versão compatível, incluindo os recibos de operações e o diário de envios. Confira saldo dos recebíveis e parcelas, estornos, estoque e isolamento antes de reabrir. Restauração integral é recuperação de desastre, com avaliação explícita dos dados posteriores ao dump.

### Jornadas e recuperação homologadas no schema 060

O ensaio `python tools/rehearse-8-0-rollback.py` aplica 047–060 sobre uma 046 sintética já populada e usa uma rede Docker interna. Na jornada de serviços, a API aceita a conversa assinada, ignora a repetição, associa o cliente, registra a reserva e a presença e permite que a equipe emita a venda e registre o recebimento. Na jornada de comércio, duas conversões concorrentes produzem uma venda, com estoque de 5 para 2, recebível vinculado, duas parcelas e um estorno. A leitura final preserva o saldo em aberto e as barreiras entre as duas empresas.

Antes das escritas, API, gateway e menu legados voltaram com saúde no 060. Depois das escritas, a borda de manutenção devolveu HTTP 503. A credencial legada perdeu o acesso. A recuperação usou as imagens compatíveis, preservou os hashes dos registros e do ledger e conferiu reserva e recebível pela API. O ensaio usou referências locais do 046 para o retorno. Ainda é necessário congelar e conferir as imagens e os mounts efetivos da AWS na janela de corte.

A candidata ensaiada usa a API `sha256:e6c4c6fbce9b0d2f51684d48274ed8c589aa7638a1daac190ba462ff25b5227e` e o gateway `sha256:8b3d712e0d79abe67441f41ae03a6adfbda53406e1580861024b17871b9f4331`. O painel de cliente da Caixa do ZIP voltou a refletir o estado do vínculo CRM. A interface da Caixa, a presença na Agenda e a gestão financeira passaram em navegador com transporte controlado.

## Roteiro do responsável e do professor

| Área            | Ação e resultado esperado                                                                                                                                                                                                              |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Sessão          | Alternar entre Brilho e Bella e recarregar. Cada empresa mostra somente seus próprios registros.                                                                                                                                       |
| Caixa           | Na versão publicada, testar leitura, arquivo, recuperação, fixação, adiamento, respostas rápidas e o controle de automação. Registrar o aceite da Missão 07.                                                                           |
| Agenda e CRM    | Registrar e cancelar um agendamento no ambiente de teste. Conferir o histórico do cliente, os filtros e a liberação do horário.                                                                                                        |
| Venda e estoque | Converter uma oportunidade em venda. Uma repetição do mesmo pedido mantém uma venda e uma baixa de estoque.                                                                                                                            |
| Financeiro      | Criar um recebível para a venda em ambiente de teste, registrar uma parcela e conferir caixa e saldo aberto. Quitar o restante, consultar a venda e estornar uma parcela com motivo. A venda volta a pendente e o caixa é recalculado. |
| Negócio e DAS   | Conferir o corte do faturamento anterior. Declarar um DAS fictício no ambiente de teste, consultar a revisão e revogar a declaração. O registro é interno.                                                                             |
| Divulgação      | Salvar, recarregar, editar, duplicar e arquivar um rascunho de texto. Conferir o agendamento de foto sem ativar a publicação externa.                                                                                                  |
| Professor       | Usar a conta individual autorizada. Conferir os relatórios permitidos e a troca de empresa. Operações de escrita exigem papel próprio e autorização.                                                                                   |

## Pendências de liberação

- Aceite manual da Missão 07, CI do commit de release e rollback conjunto com mounts equivalentes.
- Homologação e autorizações para áudio/mídias, Meta e Brevo. Lembretes, presença e agendamento público exigem seus próprios testes e autorizações.
- Manter no backlog os formatos de publicação e as métricas da Meta, atendimento por mídias, jornada da Agenda pelos canais, notificações e homologação de onboarding/Brevo.

## Continuação da Missão 10

- **Estoque.** A migration 055 registra movimentos posteriores à instalação. Em um produto novo, a primeira entrada registra o saldo inicial. Em produtos preexistentes, a primeira linha indica o saldo real anterior àquela operação. Faça uma venda, repita a solicitação, cancele e confira a reposição e o vínculo no histórico do produto. Confira o estoque mínimo atual e a movimentação do período no relatório.
- **Divulgação.** A migration 056 guarda imagens compatíveis por negócio. Selecione uma foto, salve o rascunho, recarregue com outra sessão autorizada e confira a imagem e o enquadramento. Reutilize a imagem em outro rascunho e confira que o outro negócio não tem acesso. Limites de 2 MiB por imagem e de 50 imagens ou 24 MiB por negócio. Vídeos permanecem na prévia local. Dados legados de navegador continuam preservados no navegador.
- **Texto na Divulgação.** Os botões de legenda e ideia chamam o contrato existente de geração de texto depois de um clique explícito. A sugestão de legenda tem botão próprio para aplicação. A validação isolada usa transporte sintético. A homologação com o provedor exige autorização de consumo.

### CI do commit candidato

O workflow `Repository checks` dispara por push em `main` ou por pull request para as branches-base listadas no arquivo. O push para a branch de consolidação, sem PR, não dispara essa CI. Os workflows manuais de deploy têm outra finalidade.

O workflow `Release 8.0 candidate validation` roda no push da branch de consolidação, sem cache de Actions, sem upload de artefatos e sem deploy. Confirme a conclusão no SHA exato. A CI valida a instalação limpa e a atualização populada de 046 a 060, os contratos, o pacote público e o navegador. A homologação dos mounts e das imagens privadas exige ensaio próprio.

### Evidências desta continuação

- PostgreSQL 17 descartável. Instalação limpa 001–056 e restauração de cópia sintética do schema 046 seguida de atualização até 056. O saldo legado foi preservado, sem movimentos retroativos. Um papel SQL restrito registrou uma alteração pelo gatilho e teve a exclusão do histórico negada.
- 43 testes Python passaram em catálogo, estoque, vendas, oportunidades, biblioteca, agendamento editorial e relatórios. Navegador em 390 px e 1280 px verificou o histórico de estoque, o novo gerenciamento do rascunho com imagem e a sugestão de texto com resposta de teste.
- AWS permanece na publicação conhecida da Missão 07. Os bots e os serviços externos mantêm o estado anterior à candidata. O corte da aplicação, o aceite manual, a homologação real de provedores e o ensaio de rollback conjunto continuam pendentes.

## Fechamento das integrações da Missão 10

### Instagram e Agenda

- A migration 057 adiciona uma interpretação por mensagem e vincula o resultado ao anexo, negócio, mensagem e hash. O anexo já pertence ao evento autenticado e à conta Meta. A legenda original continua intacta. Resultado incerto fica registrado sem nova tentativa.
- A ativação requer o ingresso de anexos habilitado, o opt-in `SOCIALMEI_INSTAGRAM_MEDIA_AI_ENABLED=YES`, a lista de negócios em `SOCIALMEI_INSTAGRAM_MEDIA_AI_WORKSPACES`, um corte ISO 8601 com fuso em `SOCIALMEI_INSTAGRAM_MEDIA_AI_START_UTC` e a credencial privada `SOCIALMEI_INSTAGRAM_MEDIA_AI_KEY`. Rodar `python -m instagram_media_interpretation --workspace ID` processa no máximo um anexo elegível por execução. O limite por negócio é de 12 tentativas em 24 horas, com uma em andamento e 2 MiB por arquivo. Mídias fora da janela de dois minutos não entram na fila de interpretação.
- Respostas de mídia e evidências comerciais têm flags próprias e desativadas por padrão: `SOCIALMEI_INSTAGRAM_MEDIA_AI_REPLIES_ENABLED` e `SOCIALMEI_INSTAGRAM_MEDIA_AI_COMMERCIAL_ENABLED`. Apenas intenções permitidas viram opções do menu ou descrições comerciais padronizadas. A interpretação de imagem permanece como contexto privado. Um pedido de horário em áudio pode listar serviços, e a confirmação exige uma resposta textual separada.
- A política da Agenda aceita `special_days` pela configuração existente. A data substitui os intervalos semanais daquele dia. Uma lista `hours` vazia fecha o dia. Intervalos separados preservam pausas. A mesma política controla apresentação de datas, oferta e revalidação do horário. O agendamento público permanece desativado.
- O delta foi portado para os arquivos capturados da API e do remetente, preservando a personalização do menu, a seleção de conversas e as regras comerciais congeladas. As flags de mídia e despacho permanecem desativadas em produção.

```powershell
python tools/build-production-overlay.py --build api --inbox-fixes --editorial --commercial --management --media-commercial --instagram-media --booking-special-days --instagram-media-ai
python tools/build-production-overlay.py --build menu --whatsapp-media --booking-special-days
```

Os builds verificaram os 62 arquivos congelados e usaram as bases fixadas no manifesto. O gateway permanece o da candidata anterior. Identidades locais:

- API `sha256:92eefdb2f8a7cec7b69341fc48d01c39808feae9ff46e712834a1574a02b8374`
- Remetente WhatsApp `sha256:ecf7c82f5b1ee1440d9ccc27b4d3f28d94a76277d7a0200cdb3489600f946db1`
- Gateway `sha256:c08e80bd6f15bb03a38c285cfcee43bdbbb1688a279702e8533e456b425ba02d`

A API passou em seis testes empacotados com PostgreSQL isolado, chave sintética em mount somente leitura e sem Internet. A imagem do remetente passou nos dois testes de horários especiais, sem rede. O próximo gate da release é o ensaio conjunto com mounts equivalentes e reversão compatível após escritas financeiras.

### PR e CI

- Rascunho proposto: **SocialMEI-IA 8.0 — consolidação e homologação**. Base de revisão `release/functional-completion-20261112`, ancestral da consolidação, com gatilhos de `Repository checks`, `MEI demo isolated gates` e `WhatsApp GOWS release gates`. A abertura do PR nessa base aciona validações. Os workflows de publicação exigem disparo manual.
- O repositório é público, o acesso consultado permite escrita e Actions está habilitado. Os workflows de validação usam runners padrão. Segundo [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions), a execução desses runners é gratuita em repositórios públicos. Há etapas de upload de artefatos, cuja margem de armazenamento ainda não foi confirmada. A consulta de cobrança retornou 404. O PR e a CI aguardam a confirmação dessa margem.
- Checklist do rascunho: CI no SHA candidato, ensaio integrado com os mounts, rollback compatível depois de escritas financeiras e aceite manual da Missão 07. Manter mídia, envios, publicação na Meta e agendamento público desativados até homologação e autorizações correspondentes.

- PostgreSQL 17 descartável: instalação limpa até 057 e restauração sintética do schema 046 seguida de atualização até 057 com dados preservados e gravação da interpretação autorizada pelo papel restrito. A instalação não enfileira mídias antigas.
- A regressão de mídia, Agenda e publicação pública de horários em isolamento passou. O ensaio final sem rede externa confirmou deduplicação do anexo, evidência comercial sem transcrição, atendimento humano, abertura da lista real de serviços por áudio sem criar reserva, confirmação textual e regras de dias especiais.
- Nenhuma ativação da Meta, do Gemini ou da publicação externa foi executada. A decisão para produção continua bloqueada até validar os serviços e mounts efetivos, o rollback conjunto, a CI e as autorizações.

## Ensaio conjunto desta candidata

Rode `python tools/rehearse-8-0-rollback.py`. O ensaio fixa os IDs locais e cria um PostgreSQL 17 descartável com o ledger no formato efetivo. A rede Docker interna não publica portas. Configurações sintéticas entram por mounts somente leitura. Edge, Instagram e worker despachante permanecem ociosos. O ensaio cobre a API principal, o gateway e a API privada do menu. O processamento dos workers com o conjunto final de mounts ainda é um gate separado.

- **Antes de escritas.** A API e o gateway legados e a API privada do menu voltaram com saúde no schema 057. O estado do banco ficou igual.
- **Depois de escritas.** Pelo gateway, o ensaio registrou uma venda com repetição concorrente da chave, vinculou o recebível, reaplicou a mesma parcela e verificou o isolamento. Durante a reversão, o gateway retornou 503 e o papel legado ficou sem login. A recuperação iniciou as imagens compatíveis e conferiu os hashes de vendas, recebíveis, parcelas, movimentos de estoque e ledger. Nenhuma restauração de banco foi executada nessa reversão.
- **Condição para repetir em produção.** Vincular os IDs e mounts efetivos, identificar credenciais compartilhadas e provar que a imagem antiga não consegue autenticar depois do bloqueio. Drenar os serviços e desligar consumidores antes da transição. Manter a borda em manutenção e preservar o ledger enquanto os componentes compatíveis são recuperados. Se uma credencial for compartilhada, não reaproveitá-la na versão antiga. Testar segregação ou suspensão no plano produtivo antes de liberar escritas.
- **Agenda no navegador.** Em Funcionamento e disponibilidade, abra Horários especiais e feriados. Registre um dia fechado, configure dois intervalos separados para outro dia e confira as opções oferecidas nos canais. O ensaio de interface passou em 390 px e 1280 px, incluindo proteção por revisão e troca de negócio. Não altera o horário descritivo do perfil, a habilitação dos canais ou o agendamento público.
- **Gateway deste incremento.** `sha256:5c0a593957309d1e0b920ae086725971abffbc9767e71419f0c93c7035ed296e`. A API e o remetente mantêm os IDs da seção anterior. O ensaio verifica o carregamento de `agenda-hours.js` no gateway.

### Confirmação de armazenamento para abrir o PR

Na conta proprietária, abra **Settings → Billing & Licensing → Usage** e filtre por **Actions** e pelo SKU de armazenamento de artefatos no período atual. Confira a franquia, o consumo e o orçamento aplicável. Em **Settings → Actions → General** do repositório, confira **Artifact and log retention**. O workflow define 14 dias para `SocialMEI-public-demo`. `release-candidate-readiness`, `frontend-regression` e `isolated-preview` herdam a retenção do repositório. Valide margem para esses uploads antes de abrir o rascunho. [Orientação de uso e cobrança do GitHub](https://docs.github.com/en/billing/how-tos/products/view-productlicense-use) [Retenção de artefatos e logs](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)

## Workers e presença — schema 058

- Execute `python tools/rehearse-8-0-workers.py` para o observer e o edge. O ensaio usa a imagem de observação revisada, dois negócios sintéticos e CA temporária montada em `/run/database-ca.crt`. Verifica TLS `verify-full`, contagens separadas, exclusividade do lease no PostgreSQL, recuperação do checkpoint após reinício e rejeição da credencial legada. O observer tem papel somente leitura. Os envios ficaram em zero.
- O edge rejeitou permissões abertas no registry e assinaturas inválidas. Quatro entregas concorrentes da mesma entrada criaram uma linha. Uma falha 503 manteve o evento no spool. Após reabrir a fila, a repetição preservou os bytes e aceitou o recibo de duplicata como entrega. O teste do menu empacotado passou em ingresso assinado de áudio, seleção e claim únicos e pausa humana. A ligação conjunta do despachante com os aliases e mounts efetivos da AWS permanece um gate.
- Na Agenda, um responsável confirma presença ou registra ausência depois do horário. O registro tem revisão e recibo idempotente, aparece no histórico da Agenda e no CRM, e fica associado ao horário original. Reagendar limpa a presença vigente e conserva o histórico. A migration 058 não cria presença para reservas anteriores. Lembretes externos, agendamento público e envio pelos provedores permanecem desativados.

```powershell
python tools/build-production-overlay.py --build api --inbox-fixes --editorial --commercial --management --media-commercial --instagram-media --booking-special-days --instagram-media-ai --attendance
python tools/build-production-overlay.py --build gateway --gateway-fixes --editorial --commercial --management --attendance
```

Identidades locais deste incremento:

- API `sha256:b8088831064d175523f067499abb8f0442f390fb71e58d116a9bb8fb1f3e94de`
- Gateway `sha256:ff2a4781e63297cb97baabf13d5b43b53625762d835a7919ad734b19fc57741c`
- Menu `sha256:ecf7c82f5b1ee1440d9ccc27b4d3f28d94a76277d7a0200cdb3489600f946db1`

O ensaio de rollback financeiro continua congelado nos artefatos e no schema 057 usados na sua homologação. Para o corte produtivo, aprove a sequência **manutenção → drenagem → backup e restauração isolada → migrations aditivas → API privada, API e gateway → smoke tests → liberação das escritas**. Em caso de falha antes de escritas, use os artefatos anteriores homologados. Após escritas novas, preserve o ledger e os recibos e mantenha bloqueada a credencial legada até a recuperação compatível. Reavalie a permissão de alteração da Agenda antes de reabrir o tráfego. A ativação dos workers e provedores tem autorização separada.

### CI e teste manual

Na amostra dos 100 artefatos mais recentes, a soma dos maiores tamanhos observados para os quatro uploads do workflow foi de 24.251.450 bytes (23,13 MiB) por execução como estimativa, sujeita à variação dos testes. A retenção observada foi de 14 dias para o demo público e 90 dias para os outros três. A margem de cobrança pertence à conta proprietária. O rascunho fica pronto para abertura após essa confirmação. [Histórico de artefatos pela API do GitHub](https://api.github.com/repos/socialmei-ia/SocialMEI-IA/actions/artifacts?per_page=100)

Checklist de presença para o responsável: em ambiente de teste, confirme presença em uma reserva futura, recarregue, confira o detalhe e o CRM. Reagende e confira que o horário novo pede outra confirmação. Depois do fim de uma reserva passada, registre ausência e confira o histórico. Para o professor, use conta autorizada de leitura e confira a Agenda e o histórico do cliente de cada negócio permitido.

Validações do incremento. 29 testes Python de Agenda e gerenciamento por canal, teste direcionado na imagem da API, caso de áudio na imagem do menu e navegador a 390 px e 1280 px. PostgreSQL 17 passou em instalação limpa e numa atualização da restauração isolada de 046 para 058, preservando a reserva anterior e restringindo a edição do histórico.

## Presença por canal, histórico e som — schema 059

- A migration 059 associa confirmações do cliente à mensagem autenticada, ao canal e ao negócio. A seleção que abre o resumo não grava presença. Somente a confirmação textual ou a seleção interativa verificada pode criar o recibo. Repetições retornam o resultado existente e o atendimento humano continua bloqueando o fluxo. Ativação por `SOCIALMEI_CHANNEL_ATTENDANCE_ENABLED=YES` e `SOCIALMEI_CHANNEL_ATTENDANCE_WORKSPACES`, desativada por padrão.
- O histórico da Divulgação usa registros de publicações da conta ativa. A consulta opcional lê apenas curtidas e comentários do identificador confirmado pela publicação. Campo ausente aparece como indisponível. Uma publicação incerta continua identificada como incerta. [Campos oficiais de mídia da Meta](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/v21.0/)
- O som da Caixa é uma preferência deste navegador, por usuário e negócio. Reaproveita a consulta existente da Caixa e ignora a primeira carga, mensagens antigas, repetições e conversas adiadas.

```powershell
python tools/build-production-overlay.py --build api --inbox-fixes --editorial --commercial --management --media-commercial --instagram-media --booking-special-days --instagram-media-ai --attendance --channel-attendance
python tools/build-production-overlay.py --build menu --whatsapp-media --booking-special-days --channel-attendance
python tools/build-production-overlay.py --build gateway --gateway-fixes --editorial --commercial --management --attendance
```

Identidades locais:

- API `sha256:61377123f8820c589912d3c2533022195f6d18d10b8f6ba0f3b352243ce98c14`
- Menu `sha256:7d3467523deed357b6d9069193f0d6d85c424f4290835e48d98c098e32676f59`
- Gateway `sha256:7bde4e950b269c70ba1d30c94a7374b1e2ec3b066c537490a39df0fd41e881b5`

A aplicação voltou a respeitar as variáveis já fornecidas ao container para validar o vínculo WAHA, mantendo os valores capturados como padrões. Antes do corte, compare a configuração efetiva de API e menu com o mesmo registry e com o hash revisado. Ambientes com divergência permanecem bloqueados pelo contrato existente.

As duas rodadas de regressão passaram com 18 e 20 testes Python. O Chrome passou nas jornadas de som e histórico editorial com transporte controlado. O PostgreSQL descartável passou na instalação limpa e na atualização de uma restauração de 046 até 059, preservando as confirmações manuais de 058. Os testes de métricas e despacho permanecem confinados ao ambiente isolado.

### Ensaio isolado do despachante

`python tools/rehearse-8-0-dispatcher.py` executa o despachante congelado com o menu reconstruído e PostgreSQL 17. A rede interna não publica portas. Os aliases do menu e do GOWS são equivalentes aos do runtime e as credenciais sintéticas são montadas somente para leitura.

O ensaio comprovou a recusa do token legado, o isolamento do segundo negócio, a recuperação após falha de leitura do GOWS, um único recibo confirmado e a preservação de um resultado incerto sem reenvio em uma nova execução. O provedor do ensaio é local. A execução cobre o modo `--run-once`. Os mounts privados efetivos e a continuidade do journal no serviço final ainda precisam ser confirmados antes do corte.

### Jornada isolada de contas

Passaram 56 testes de recuperação de senha, autenticação, convites e configuração inicial de negócios sobre PostgreSQL 17 descartável. A rede interna não tinha acesso a serviços externos. O transporte de e-mail foi simulado. A entrega real pelo Brevo segue condicionada à autorização e à homologação com destinatário controlado.

## Incremento da candidata após a publicação da Premium — schema 060

- A suíte JavaScript passou com 455 testes e 2 pulados. As correções cobrem os fixtures de DOM, a arquitetura externalizada do ZIP, os contratos atuais de integração e as regressões de polling. A conexão do Instagram voltou a exigir confirmação do negócio e descarta a autorização se a sessão mudar. Os testes do professor passaram com API controlada, verificando indicadores agregados, consulta somente leitura, temas e resoluções.
- A migration 060 cria uma preferência por revisão de agendamento. Requisições concorrentes idênticas gravam uma só configuração. Uma revisão nova pede nova autorização. O horário pode ser configurado e revogado na Agenda. O incremento registra a preferência e o consentimento, com disparos, fila de entrega e ativação de provedor pendentes.
- O PostgreSQL 17 passou em instalação limpa e restauração sintética de 046 atualizada até 060. Foram preservados os dados anteriores e verificados os grants restritos. Passaram 30 testes de Agenda, lembretes e operações de agendamento por canal. O formulário foi exercitado em 390 e 1280 px.
- O despachante contínuo passou com aliases sintéticos equivalentes, volumes de segredos e journal separados e rede sem saídas externas. Foi comprovada a recusa da credencial legada, a retomada após falha de leitura, a exclusividade do lock e o retorno à consulta após reinício, preservando o recibo incerto sem repetição. A conferência dos mounts efetivos continua obrigatória antes do corte. O rollback financeiro anterior permanece como evidência no schema em que foi ensaiado.
- Imagens locais atualizadas. API `sha256:4ff11578ff9b10f3c2c26fa3c3cfca23bc90e72e7fa94a3c0bbb285d2831851f`. Gateway `sha256:6e6c599f2ec45a59230134e13f11a9b5bf9fea646684173a5a96381052ec61b1`. A release publicada da Premium continua reproduzível pelo perfil `schema046`.

### Checklist consolidada para o responsável

1. Entrar em Brilho e Bella, trocar de negócio, conferir os dados de cada um e abrir a conta de leitura do professor.
2. Na Caixa, conferir leitura, arquivamento, respostas rápidas, pausa humana e exibição de mídias. Acionar testes de envio somente com autorização específica.
3. Na Agenda, criar, reagendar, cancelar, conferir o histórico e alternar um lembrete com consentimento. Conferir que o horário antigo perde a configuração após a troca da revisão.
4. Converter uma oportunidade de teste em venda, conferir estoque e recebível, registrar pagamento parcial e verificar os totais e o estorno.
5. Em Divulgação, recuperar um rascunho, consultar o calendário e verificar que o estado incerto permanece sem repetição. Publicações reais exigem autorização.
6. Homologar com credenciais e contatos autorizados os fluxos reais de WhatsApp, Instagram e Brevo após os gates próprios.

Pendências de implementação incluem a central persistente de notificações, a entrega programada de lembretes, os formatos adicionais da Meta e os fluxos de inteligência comercial ainda registrados no backlog. PR e corte produtivo continuam condicionados à margem de armazenamento e autorização, aceite manual, CI, backup restaurado e validação final de rollback e mounts.
