# Retenção do spool WAHA

A retenção está desativada. O parâmetro proposto é `WAHA_DELIVERED_BODY_RETENTION_HOURS=168`. A rotina limpa apenas o corpo e a assinatura de entregas confirmadas. Pendências, quarentena e chaves de deduplicação continuam no mesmo SQLite.

## Pré-corte

1. Execute `sudo -n python3 tools/edge-retention-preflight.py` no host, usando o verificador operacional já instalado. Guarde o JSON em local privado. Exija saúde 204, fila drenada, ausência de quarentena, remetente ocioso, binding GOWS do workspace 60 revisão 2 e margem de disco. Repita com `--expected-plan <sha256>` imediatamente antes do corte.
2. Preserve a composição efetiva e o inventário do edge em arquivo privado. O edge atual foi criado diretamente pelo Docker e tem dois networks sem portas publicadas. Os dois arquivos Python têm binds somente leitura e sobrepõem a imagem. Prepare fontes novas com os hashes de `new_modules` em caminhos privados versionados. Guarde as fontes atuais e os seus hashes. Preserve o bind do registro, o spool, os aliases e os limites. O build isolado disponível é `python tools/build-production-overlay.py --build edge --edge-retention`.
3. Antes de ativar, crie uma cópia consistente do SQLite em diretório privado com proprietário validado e permissões 0700. Use a API de backup SQLite, com WAL incluído. A função `verified_backup` do preflight usa criação exclusiva, `quick_check`, conferência do binding, contagens, fsync e SHA-256. O preflight em modo CLI só lê. A cópia deve ficar fora da árvore de trabalho, com a retenção e o acesso aprovados.
4. Após autorização, troque somente o edge pelo candidato com os arquivos validados. Confira saúde 204, contagens, início de recuperação do spool e a identidade do contêiner WAHA, incluindo sua contagem de reinícios. Mantenha o monitor local. Use tráfego normal para observar recibos. Faça testes de repetição com dados sintéticos em isolamento.

O rollback recoloca o edge anterior com as fontes e parâmetros congelados, usando o **mesmo spool atual**. A cópia privada serve para investigação e recuperação separada. Restaurá-la sobre a fila ativa pode perder eventos posteriores ou repetir envios. A limpeza de payloads já executada continua valendo no spool ativo após o rollback do código.
