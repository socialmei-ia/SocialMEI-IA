# Origem confiável no login do schema 046

A inspeção somente leitura confirmou o caminho **Caddy público → gateway privado → Uvicorn**. O primeiro salto passa pela rede web que também atende o edge. O segundo passa pela rede interna que também atende workers. A API e o gateway não têm portas publicadas. Os arquivos ativos foram aceitos pelo preparador que espera essa estrutura. A quota por conta já está publicada.

O preparador `tools/prepare-login-origin-046.py` opera sobre o JSON adaptado dos dois Caddys, em arquivos privados. Ele cria uma rota adicional apenas para `POST /api/v1/auth/login`. A borda sobrescreve o cabeçalho de trânsito com o endereço da conexão TCP. O gateway só converte esse valor em `X-Forwarded-For` quando o peer é o endereço reservado da borda. A API recebe `FORWARDED_ALLOW_IPS` com o endereço reservado do gateway. Os outros endpoints usam as rotas existentes. O login via rede interna conserva a proteção por conta. A regra do backend só aplica a quota de origem a um IP global. [Caddy reverse proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) · [Uvicorn HTTP settings](https://www.uvicorn.org/settings/#http)

```text
python tools/prepare-login-origin-046.py <caddy-publico-adaptado.json> <gateway-adaptado.json> <diretorio-privado-novo> --host <dominio> --edge-peer <ipv4-reservado-do-caddy-na-rede-web> --gateway-peer <ipv4-reservado-do-gateway-na-rede-api>
```

Para o corte, congele imagens, redes, composição e o estado efetivo dos listeners. Reserve os dois IPv4 por serviço na composição e mantenha-os fora das faixas de alocação dinâmica. Caso as redes atuais não permitam a reserva, prepare redes dedicadas antes de ligar a confiança. Confira que as conexões de outros serviços não usam esses IPs e que a borda vê o IP real da conexão direta do cliente. Valide as configurações com as versões exatas de Caddy e Uvicorn e com os mounts congelados. Verifique HTTPS, login, recuperação e agendamento após o corte. A reversão restaura os dois arquivos Caddy prévios e remove a alteração do ambiente Uvicorn, respeitando o restante da composição.

O teste opt-in `tests/test_login_origin_046.py` usa dois bridges Docker internos, dois Caddys e um Uvicorn sintético, sem credenciais, portas publicadas ou dados de produção. Para executar no PowerShell:

```powershell
$env:SOCIALMEI_TEST_PROXY_DOCKER = "1"
$env:SOCIALMEI_PROXY_TEST_API_IMAGE = "<imagem-local-com-uvicorn>"
python -m unittest discover -s tests -p test_login_origin_046.py
```

O ensaio confirma a origem real nos dois saltos e demonstra que cabeçalhos enviados por clientes diretos não substituem o endereço da conexão. A configuração de produção aguarda a reserva dos endereços e o corte autorizado.
