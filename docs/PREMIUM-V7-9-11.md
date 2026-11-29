# Premium v7.9.11

O pacote original tem SHA-256 `463daca04427c86ffa90c02eb7905d8a268de8d29d8c53e6fd369f75ad840929`. O manifesto em `deploy/premium-v7911/schema046-manifest.json` identifica os 136 recursos integrados para o gateway atual.

```powershell
python tools/build-premium-v7911.py <diretorio-novo> --profile schema046 --source-archive <ZIP-original>
```

O build valida o SHA-256 do ZIP e a cobertura de todos os seus arquivos de frontend. O manifesto de origem permite reproduzir os mesmos bytes a partir da cópia versionada. Apenas os adaptadores listados no build podem divergir do ZIP. O `config.js` vem do mount produtivo. A Agenda usa o mesmo renderizador do ZIP com dados da API autenticada. Seus controles de agendamento, horários e consulta por período ficam em painéis próprios. Automações inicializa após a autenticação e indica quando a execução depende de uma API indisponível.

O perfil `schema046` usa os contratos já publicados. O perfil `candidate` e o build de gateway com `--gateway-fixes` incorporam os módulos da 8.0, sujeitos aos respectivos gates.

O gateway monta o diretório da release somente para leitura e mantém o mount do `config.js` efetivo. O mount avulso do script da Caixa sai do Compose da candidata porque o mesmo contrato já está incorporado ao diretório integrado. A publicação recria somente `team-gateway` com a mesma imagem, redes, configuração Caddy e política de cache.

O driver `tools/publish-premium-v7911.py` valida o manifesto, congela as duas composições e ensaia os mounts em um contêiner sem rede externa. A publicação valida os arquivos servidos por HTTPS, a configuração, a saúde do banco e as identidades dos demais contêineres. O rollback restaura exclusivamente a composição anterior do gateway. O backup privado contém a árvore efetivamente servida e o inventário do contêiner.

A regressão do ZIP e o teste autenticado podem ser executados separadamente. O teste autenticado usa uma conta autorizada e bloqueia escritas comerciais e automações externas. Requer `SOCIALMEI_TEST_ACCOUNT` com o caminho de um arquivo privado e usa `SOCIALMEI_PREMIUM_STAGE` quando deve servir os arquivos locais antes do corte.

## Correção de paridade visual

O ensaio `tests/premium-v7911-parity-browser.cjs` abre o ZIP local, o ZIP com sessão de leitura equivalente e o frontend integrado. Compara a estrutura e os estilos computados das rotas autenticadas e dos painéis incorporados em 390 e 1440 px, nos dois temas. O relatório privado guarda medidas e classes, sem conteúdo comercial. A execução direta cobre também as páginas HTML de entrada, administração, transferência e relatórios restritos. As permissões do professor são verificadas com uma sessão controlada.

As 96 comparações por pixels com dados sintéticos deram 89 imagens idênticas. Nos demais casos, até 0,241% dos pixels ultrapassaram o limiar de 20 níveis em um canal de cor. O relatório autenticado complementa a comparação visual com isolamento por negócio e ações da Caixa e da Agenda. `SOCIALMEI_PARITY_DIRECT=include` inclui as páginas diretas na mesma sessão.

- A Agenda conectada voltou a usar os cartões e filtros interativos do ZIP, incluindo Hoje. As gravações continuam pelo contrato real da Agenda.
- A Caixa voltou aos cinco filtros do ZIP e aos grupos por estado. As conversas reais mantêm leitura, fixação e adiamento no servidor. Ações extras ficam no menu Organizar conversas, com recuperação, arquivo e seleção em lote.
- Início e Lia mostram a mesma classificação de conversas aguardando resposta. Oportunidades e Divulgação retomam os estilos dos painéis do ZIP. Os adaptadores de autenticação, CRM e publicação continuam no perfil correspondente.
- Negócio mantém a estrutura dos cartões do MEI e DAS. O schema 046 mostra indisponibilidade em vez de valores de exemplo. Na candidata 8.0, os dados reais ocupam os mesmos componentes.

Na republicação, o driver valida o mount da release anterior, o manifesto, o backup e o hash do `config.js`. O ensaio do gateway monta separadamente a anterior e a candidata. O rollback restaura o diretório e o Compose anteriores da Premium.
