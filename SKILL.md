---
name: sync-mac-windows
description: "Guardiao da PARIDADE entre as duas maquinas do Alexandre (Dell G15 Windows + MacBook Pro M1, o Mac agora e o principal). Garante que a camada operacional do Claude Code (~/.claude: skills, agents, commands, memoria, manifesto de MCP, settings sem segredo) e os mesmos ACESSOS estejam identicos nos dois sistemas, traduzindo caminhos Windows<->Mac e migrando conteudo e aprendizados nas duas direcoes. Transporte hibrido: Git privado (fonte de verdade, versionado, com diff) + espelho no OneDrive (redundancia). NUNCA sincroniza segredo (token, oauth, ~/.claude.json cru). Trabalha JUNTO do curador: curador cuida do CONTEUDO (memoria + vault, durabilidade na nuvem); esta skill cuida da PARIDADE OPERACIONAL entre maquinas. Use quando o Alexandre pedir rodar o sync, sincronizar as maquinas, checar drift entre Dell e MacBook, migrar/trazer aprendizados pro Mac, garantir mesmos acessos e MCPs nos dois, bootstrapar a maquina nova, ou ao encerrar o dia/semana junto do curador pra confirmar que as duas pontas estao iguais."
---

# sync-mac-windows (Paridade entre as duas maquinas)

## Proposito

O Alexandre opera de DUAS maquinas:
- **Dell G15 (Windows)** usuario `alexa` — onde quase tudo foi construido.
- **MacBook Pro M1 (Mac)** usuario `alexandrehemza` — a maquina **nova e principal**.

As duas tem que trabalhar com o MESMO estado: mesmas skills, agents, commands,
memoria, MCPs e acessos. O problema central: a camada operacional do Claude Code
vive em `~/.claude` e **nao esta em git nem no OneDrive** — e 100% local em cada
maquina. No segundo que uma muda, as duas divergem e ninguem reconcilia.

Esta skill fecha esse buraco. Tres frentes:
1. **Paridade**: manter `~/.claude` (a parte duravel) identico nos dois, traduzindo
   caminhos Windows<->Mac.
2. **Migracao de conteudo e aprendizados**: levar memoria e aprendizados nas duas
   direcoes (Windows->Mac no bootstrap, e depois sempre os dois sentidos).
3. **Mesmos acessos**: garantir que MCPs, CLIs (Codex/Gemini/GitHub) e logins
   estejam presentes e funcionando nas duas pontas.

## Divisao de trabalho com o curador (LER PRIMEIRO)

Esta skill NAO substitui o curador. Elas fazem par:

| | **curador** | **sync-mac-windows** |
|---|---|---|
| Cuida de | CONTEUDO (memoria + vault) | PARIDADE OPERACIONAL entre maquinas |
| Garante | higiene, links, sem orfao, durabilidade na nuvem (OneDrive) | mesmas skills/agents/commands/MCP/acessos nos dois SO |
| Dominio | dentro de UMA maquina + nuvem | ENTRE as duas maquinas |
| Memoria | regras de conteudo (nome, link, indice) | transporte e colocacao do arquivo na maquina certa |

Regra de ouro do par: **o curador decide o que a memoria DIZ e como ela se conecta;
esta skill decide ONDE o arquivo fica em cada maquina e como ele viaja.** Nunca
duplicar o trabalho: ao sincronizar memoria, esta skill NAO reescreve frontmatter
nem links (isso e do curador) — so move/traduz. Detalhe em `references/boundary_curador.md`.

## Modelo de transporte (hibrido)

- **Git privado = fonte de verdade.** Repo `<seu-github>/claude-env` (privado).
  Versionado, com diff e deteccao de conflito. A camada operacional sanitizada vive
  la. Bootstrap e sync passam por ele.
- **Espelho no OneDrive = redundancia.** Uma copia do mesmo bundle ao lado do vault
  (`OneDrive/Documentos/claude-env-mirror`), pra sobreviver mesmo sem git e pra
  voce abrir/inspecionar facil. NUNCA e a fonte de verdade (sem diff/historico).
- **Conteudo (vault + memoria-como-nota)** continua no OneDrive via curador, intacto.

Fluxo completo, direcao e resolucao de conflito em `references/sync_protocol.md`.

## O que sincroniza vs o que NUNCA sincroniza

**Sincroniza** (apos traducao de caminho/SO):
`skills/`, `agents/`, `commands/`, a memoria (`projects/<key>/memory/*.md`),
`mcp.manifest.json` (o manifesto de MCP por-SO), e um `settings.shared.json`
sanitizado (so o portavel: model, effortLevel, allow-list agnostica de caminho).

**NUNCA sincroniza** (segredo / especifico de maquina / churn):
`~/.claude.json` cru (oauth, userID, machineID, tokens), `settings.json` cru
(tem segredo e caminho de maquina), `settings.local.json`, `sessions/`, `cache/`,
`shell-snapshots/`, `file-history/`, `ide/`, `session-env/`, `backups/`,
`mcp-needs-auth-cache.json`, e qualquer token/oauth (`~/.gemini/oauth_creds.json`,
PAT do GitHub). Lista fechada em `references/machine_map.md`.

> SEGREDO JA EXPOSTO (corrigir): o `settings.json` atual carrega um
> `GITHUB_PERSONAL_ACCESS_TOKEN` em texto puro vindo do Windows. Rotacionar o token
> e mover o MCP do github pro manifesto com o token via variavel de ambiente / arquivo
> local-only. O sanitizador (`stage_env.py`) recusa stage enquanto houver segredo.

## Os desafios mapeados (e como a skill resolve cada um)

1. **Caminhos divergem.** `C:\Users\alexa` vs `/Users/alexandrehemza`, `\` vs `/`,
   e a pasta da memoria tem nome derivado do caminho (`C--Users-alexa` vs
   `-Users-alexandrehemza`). -> `apply_env.py` traduz e recalcula a chave da pasta
   por maquina; nunca copia pasta as cegas. Tabela em `references/machine_map.md`.
2. **MCP partido e por-SO.** Mac tem 4 (context7/playwright/earthdeck/open-meteo),
   falta codex/gemini/github; e Windows usa `cmd /c ...` que nao roda no Mac.
   -> `mcp.manifest.json` declara cada server com forma `win` e `mac`; o apply
   escreve a forma certa em `~/.claude.json`. Detalhe em `references/mcp_manifest.md`.
3. **Segredos.** Token/oauth nunca viajam; re-autentica por maquina.
   -> sanitizacao no stage + checklist de re-auth em `references/access_parity.md`.
4. **Binarios/runtimes por maquina.** github-mcp-server (.exe vs binario mac),
   CLIs globais, `~/.gemini/settings.json` headless. -> checklist de bootstrap.
5. **Conflito bidirecional.** Mac e principal, mas Windows opera. -> Git como arbitro
   (diff antes de aplicar, nunca overwrite cego), Mac vence empate por padrao.

## Ferramentas (scripts/)

| Script | Faz | Seguranca |
|---|---|---|
| `audit_env.py` | so-leitura: inventaria a camada operacional desta maquina, detecta drift vs o repo, gaps de acesso (MCP/CLI faltando) e SEGREDO exposto | nunca escreve |
| `stage_env.py` | leva o subconjunto sincronizavel pro repo, SANITIZANDO segredo e neutralizando caminho | dry-run por padrao; recusa se achar segredo |
| `apply_env.py` | aplica o bundle canonico NESTA maquina, traduzindo caminho e remapeando a pasta da memoria | dry-run por padrao; backup antes de escrever |
| `mirror_onedrive.py` | copia o bundle canonico pro espelho do OneDrive (redundancia) | so copia o que stage ja sanitizou |
| `mcp.manifest.json` | manifesto declarativo dos MCP locais, com forma por-SO (fonte unica de MCP) | sem segredo (token via env/arquivo local) |

Comum a todos: no Windows, forcar UTF-8 antes (`$env:PYTHONUTF8=1;
$env:PYTHONIOENCODING="utf-8"`), igual ao curador.

## Fluxo de trabalho

### A. Auditar (sempre primeiro, nunca agir as cegas)
```
python scripts/audit_env.py            # estado desta maquina + drift + gaps de acesso + segredo
```
Reporta: o que esta sincronizavel, o que diverge do repo, quais MCP/CLI/acessos
faltam nesta maquina, e qualquer segredo exposto que precisa sair antes do sync.

### B. Bootstrap da maquina nova (uma vez, Mac agora)
1. Rodar `audit_env.py` no Windows (fonte) e `stage_env.py --write` -> push pro repo.
2. No Mac: `git clone` do repo -> `apply_env.py` (dry-run, revisar) -> `--write`.
3. Reconstruir ACESSOS pelo `references/access_parity.md` (instalar Codex/Gemini CLI,
   criar `~/.gemini/settings.json`, baixar binario mac do github-mcp, re-logar).
4. Rodar o curador pra confirmar que a memoria nasceu conectada e esta na nuvem.
Passo a passo detalhado em `references/sync_protocol.md`.

### C. Sync do dia-a-dia (os dois sentidos)
1. `audit_env.py` -> ver o que mudou desta maquina.
2. `stage_env.py` (dry-run -> `--write`) -> commit/push.
3. Na outra maquina: `git pull` -> `apply_env.py` (dry-run -> `--write`).
4. `mirror_onedrive.py` pra atualizar o espelho.
5. Conflito? Git mostra o diff; resolver consciente (Mac vence empate por padrao).

### D. Encerrar o dia/semana (junto do curador)
- Salvar nos dois sistemas (regra do curador) -> `audit_kb.py` (curador) ->
  `audit_env.py` (esta skill) -> `stage_env.py --write` + push -> `mirror_onedrive.py`.
- Garante que nada nasceu solto (curador) E que as duas maquinas terminam iguais (esta).

## Cadencia

- **Encerrar o dia** ("armazenar/sync"): curador + `audit_env.py` + stage/push se mudou.
- **Semanal**: audit completo das duas maquinas + reconciliacao + espelho OneDrive.
- **Ao trocar de maquina / sentar na outra**: `git pull` + `apply_env.py` antes de
  comecar, pra herdar o estado mais novo.

## Seguranca

- **Segredo nunca viaja.** `stage_env.py` recusa o stage enquanto detectar token/oauth.
- **Dry-run sempre antes de `--write`**, igual ao curador. Backup antes de escrever
  em `~/.claude.json` ou `settings.json`.
- **Caminho traduzido, nunca copiado cru** — especialmente a pasta da memoria.
- **Git e o arbitro de conflito**: diff antes de aplicar, sem overwrite cego.
- Reportar drift e gaps com fidelidade (numero real, sem inflar nem esconder).
