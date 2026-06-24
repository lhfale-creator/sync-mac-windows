# sync_protocol — o fluxo hibrido (Git + OneDrive), direcao e conflito

## Topologia

```
   Dell G15 (Windows)                          MacBook Pro M1 (Mac, principal)
   ~/.claude (local)                           ~/.claude (local)
        |  stage (sanitiza, neutraliza)             ^  apply (traduz, remapeia)
        v                                           |
   ====================  Git: &lt;seu-github&gt;/claude-env (FONTE DE VERDADE)  ====
        |                                           
        v  mirror                                   
   OneDrive/Documentos/claude-env-mirror  (REDUNDANCIA, sincroniza sozinho)
```

- **Git e a fonte de verdade.** Todo stage/apply passa por ele. Da diff, historico
  e arbitragem de conflito.
- **OneDrive e redundancia.** Copia do mesmo bundle ja sanitizado. Util pra
  inspecionar rapido e sobreviver sem git. NUNCA aplicar a partir do espelho sem
  passar pelo git (sem diff = risco).
- **Conteudo (vault + memoria-como-nota)** continua no OneDrive via curador, separado.

## Estrutura do repo `claude-env`

```
claude-env/
  skills/                 # espelho de ~/.claude/skills
  agents/
  commands/
  memory/                 # NEUTRO: os .md da memoria (sem o nome de pasta de maquina)
  mcp.manifest.json       # forma por-SO dos MCP locais
  settings.shared.json    # so o portavel (model, effortLevel, allow-list agnostica)
  .gitignore              # blinda segredo e churn
  MACHINE_STATE.json      # qual maquina fez o ultimo stage, quando (carimbado fora do script)
```

`.gitignore` (minimo): `*.secrets*`, `.secrets.env`, `*oauth*`, `*token*`,
`settings.json`, `settings.local.json`, `sessions/`, `cache/`, `*.log`.

## Bootstrap (uma vez — Windows -> Mac, ja que o Mac e a maquina nova)

No Windows (fonte):
1. `python scripts/audit_env.py` — ver o que sera enviado, confirmar zero segredo.
2. `python scripts/stage_env.py --repo <repo> --write` — popula o repo sanitizado.
3. `git -C <repo> add -A && git commit -m "bootstrap: estado Windows" && git push`.

No Mac (destino):
4. `gh repo clone &lt;seu-github&gt;/claude-env <repo>` (privado).
5. `python scripts/apply_env.py --repo <repo>` (dry-run) — revisar TUDO.
6. `python scripts/apply_env.py --repo <repo> --write` — aplica com traducao + backup.
7. Reconstruir acessos: `references/access_parity.md` (Codex/Gemini CLI,
   `~/.gemini/settings.json`, binario mac do github-mcp, re-login). Segredo nao veio
   pelo git — entra local.
8. Reload Window -> `/mcp` (esperar `connected`). Rodar o curador.

## Sync do dia-a-dia (os dois sentidos)

Quem mexeu envia:
1. `audit_env.py` -> ver o delta.
2. `stage_env.py --write` -> `git commit` -> `git push`.
3. `mirror_onedrive.py` -> atualiza o espelho.

Quem senta na outra maquina recebe (FAZER ANTES DE COMECAR):
4. `git pull`.
5. `apply_env.py` (dry-run -> `--write`).
6. Reload Window se MCP mudou.

## Direcao e conflito

- **Mac e principal**: em empate (mesma area editada nas duas sem pull no meio), o
  Mac vence por padrao. Mas SEMPRE via diff consciente, nunca overwrite cego.
- **Git arbitra**: se `git pull` der conflito, resolver no diff antes de `apply_env`.
  `apply_env` nunca escreve sobre um working tree com conflito pendente.
- **Memoria**: conflito de memoria e do curador resolver (conteudo), nao desta skill.
  Esta skill so garante que o arquivo final chegou na pasta certa da maquina.
- **Regra anti-perda**: `apply_env --write` faz backup de `~/.claude.json` e
  `settings.json` antes de tocar (em `~/.claude/backups/`), igual a pratica que ja
  existe na maquina.

## Cadencia (resumo, casada com o curador)

| Quando | Acao |
|---|---|
| Sentar na maquina | `git pull` + `apply_env.py` |
| Mexeu em skill/agent/command/memoria | `stage_env.py --write` + push + mirror |
| Encerrar o dia | curador (`audit_kb`) + `audit_env` + stage/push se mudou |
| Semanal | audit das duas maquinas + reconciliacao + espelho |
| Trocar de maquina (definitivo) | faxina do curador + stage completo + apply na nova |
