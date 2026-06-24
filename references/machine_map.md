# machine_map — traducao de caminho e fronteira do que sincroniza

A lei de "como as duas maquinas se correspondem". Tudo que traduz caminho ou decide
o que entra/sai do sync se ancora aqui.

## As duas maquinas

| | Dell G15 (Windows) | MacBook Pro M1 (Mac) — principal |
|---|---|---|
| usuario | `alexa` | `alexandrehemza` |
| home | `C:\Users\alexa` | `/Users/alexandrehemza` |
| claude root | `C:\Users\alexa\.claude` | `/Users/alexandrehemza/.claude` |
| pasta da memoria | `...\.claude\projects\C--Users-alexa\memory` | `.../.claude/projects/-Users-alexandrehemza/memory` |
| OneDrive | `C:\Users\alexa\OneDrive` | `~/OneDrive` (symlink -> `Library/CloudStorage/OneDrive-Pessoal`) |
| Vault | `...\OneDrive\Documentos\Obsidian Vault` | `~/OneDrive/Documentos/Obsidian Vault` |
| separador | `\` | `/` |
| forma de comando MCP | `cmd /c <x>` | `<x>` direto |
| python (UTF-8) | `$env:PYTHONUTF8=1; $env:PYTHONIOENCODING="utf-8"` antes | nativo |

## A chave da pasta de memoria (o gotcha mais perigoso)

O Claude deriva o nome da pasta `projects/<key>/` do caminho, trocando cada um de
`: / \` por `-`:
- `/Users/alexandrehemza`  -> `-Users-alexandrehemza`
- `C:\Users\alexa`         -> `C--Users-alexa`

Portanto **a pasta da memoria tem nome DIFERENTE em cada maquina.** Copiar
`projects/` as cegas joga os `.md` no diretorio errado e o Claude da maquina nao
le. Regra: o repo guarda a memoria num caminho NEUTRO (`memory/`), e o `apply_env.py`
calcula a chave da maquina atual (ou auto-detecta `projects/*/memory` existente) e
coloca os arquivos no lugar certo. Nunca versionar o nome da pasta de uma maquina.

Derivacao (usada pelos scripts):
```python
import re, os
home = os.path.expanduser("~")
key = re.sub(r"[:/\\]", "-", home)   # casa os dois exemplos acima
memdir = os.path.join(home, ".claude", "projects", key, "memory")
```

## O que SINCRONIZA (a parte duravel)

| Item | Caminho | Observacao |
|---|---|---|
| skills | `~/.claude/skills/` | portavel; cuidado so com skill que tenha caminho hardcoded |
| agents | `~/.claude/agents/` | portavel |
| commands | `~/.claude/commands/` | portavel |
| memoria | `projects/<key>/memory/*.md` | traduzir a chave; conteudo e do curador |
| manifesto MCP | `mcp.manifest.json` | forma por-SO; ver `mcp_manifest.md` |
| settings portavel | `settings.shared.json` (derivado) | so model/effortLevel/allow-list agnostica |

## O que NUNCA SINCRONIZA (segredo / maquina / churn)

| Item | Por que |
|---|---|
| `~/.claude.json` cru | oauth, userID, machineID, tokens, estado de sessao por projeto |
| `settings.json` cru | tem `GITHUB_PERSONAL_ACCESS_TOKEN` + caminhos `C:\...` + 630 allow especificos |
| `settings.local.json` | especifico de maquina (a memoria de setup manda reconstruir) |
| `sessions/` `cache/` `shell-snapshots/` `file-history/` `ide/` `session-env/` | estado volatil / churn |
| `backups/` `mcp-needs-auth-cache.json` `.last-cleanup` | derivados locais |
| `~/.gemini/oauth_creds.json`, PAT do GitHub, qualquer `*_TOKEN`/`*_KEY` | SEGREDO — re-autentica por maquina |

## settings.json: merge, nao overwrite

O `settings.json` real e um caldeirao de coisa de maquina (630 allow, muitos com
`PowerShell(...)`/`C:\...`, mais `additionalDirectories` com caminhos do Windows,
mais um token). Logo:
- `stage_env.py` extrai so o PORTAVEL pra um `settings.shared.json`: `model`,
  `effortLevel`, e o subconjunto de `permissions.allow` que NAO tem caminho absoluto
  nem comando de shell de maquina (mantem `mcp__*` e permissoes de tool genericas).
- `apply_env.py` faz UNIAO desse shared no `settings.json` local (nao apaga o que e
  especifico da maquina), com backup antes.
- Segredo e `mcpServers` no `settings.json` ficam de fora (MCP vem do manifesto).

## Aprendizados ja consolidados (da memoria de setup)

- O que migra sozinho: vault (OneDrive), conta Claude (login), MCPs cloud (reconectam),
  codigo (GitHub). Ver `[[feedback_claude_code_setup]]`.
- `mcpServers` no `settings.json` NAO carrega na extensao do VS Code (so CLI) — por
  isso o MCP local vai em `~/.claude.json` (chave `projects[<home>].mcpServers`).
- `settings.local.json` antigo com `C:\Users\alexa\...` hardcoded: nao copiar, deixar
  reconstruir.
