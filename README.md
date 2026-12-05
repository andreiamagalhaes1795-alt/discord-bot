# Bot de Discord (roda 24/7 na nuvem)

## 1. Criar o bot no Discord
1. Acesse https://discord.com/developers/applications → **New Application**.
2. Aba **Bot** → **Reset Token** → copie o token (guarde em segredo!).
3. Aba **OAuth2 → URL Generator**: marque `bot` e `applications.commands`;
   em permissões, marque *Send Messages*, *Manage Messages* e *Embed Links*.
4. Abra o link gerado e adicione o bot ao seu servidor.

## 2. Testar no PC (opcional)
```
pip install -r requirements.txt
export DISCORD_TOKEN=seu_token      # Windows: set DISCORD_TOKEN=seu_token
python bot.py
```

## 3. Hospedar na nuvem (PC desligado)
Suba esta pasta para um repositório no GitHub (o `.env` NÃO vai junto) e escolha um serviço:

**Railway (mais fácil)** — railway.app → New Project → Deploy from GitHub.
Em *Variables*, crie `DISCORD_TOKEN` com o seu token. Ele detecta o Dockerfile sozinho.

**Fly.io** — `fly launch` (usa o Dockerfile), depois `fly secrets set DISCORD_TOKEN=...`
e `fly scale count 1`. Remova qualquer config de http/portas, o bot não precisa.

**VPS (Oracle Cloud Free, Hetzner etc.)**
```
docker build -t meubot .
docker run -d --restart unless-stopped -e DISCORD_TOKEN=seu_token meubot
```

> Atenção: planos gratuitos mudam com frequência; confira os limites atuais do serviço.
> Nunca publique o token. Se vazar, gere outro em "Reset Token".

## Comandos
Gerais: `/ping`, `/ola`, `/dado`, `/userinfo`, `/limpar`, `/ajuda`

| Comando | Subcomandos |
|---|---|
| `/contabilidade-spots` | registrar, resumo, listar, remover |
| `/horarios` | adicionar*, listar, remover* |
| `/ausencias` | registrar, listar, cancelar |
| `/loot` | registrar, listar, remover |
| `/avisos` | publicar*, listar |

\* exige a permissão **Gerenciar Servidor** (staff). Staff também pode remover registros de outros.

## ⚠️ Dados persistentes
Os dados ficam num banco SQLite (`DB_PATH`). Na nuvem, o disco do container é apagado a cada
novo deploy, então crie um **volume** (Railway: Volumes → mount em `/data`; Fly.io: `fly volumes create`)
e defina `DB_PATH=/data/bot.db`. Sem volume, você perde os registros ao reiniciar/atualizar.
