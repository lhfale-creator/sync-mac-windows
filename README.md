# sync-mac-windows

**Claude Code skill** para manter a camada operacional do `~/.claude` **idêntica em duas máquinas com SOs diferentes** (Windows e macOS), traduzindo caminhos, sanitizando segredos e garantindo os mesmos acessos nos dois lados.

---

## O problema que resolve

O `~/.claude` (skills, agents, commands, memória, config de MCP) vive **apenas local** em cada máquina. No segundo que você edita uma skill no Mac, o Windows diverge — e ninguém reconcilia. Copiar a pasta às cegas quebra porque:

- A pasta da **memória** tem nome derivado do caminho do home (`-Users-alexandrehemza` vs `C--Users-alexa`)
- Os **comandos de MCP** diferem por SO (`cmd /c ...` no Windows vs direto no Mac)
- **Segredos** (PAT do GitHub, oauth) nunca podem viajar entre máquinas
- O `settings.json` acumula caminhos de máquina que não funcionam na outra

Esta skill resolve tudo isso com **transporte híbrido** (Git + espelho OneDrive) e scripts que entendem os dois SOs.

---

## Arquitetura

```
   Windows (~/.claude)          macOS (~/.claude)
        │  stage (sanitiza)          ▲  apply (traduz caminho)
        ▼                            │
   ══ Git: <seu-github>/claude-env (FONTE DE VERDADE) ══
        │
        ▼  mirror
   OneDrive/Documentos/claude-env-mirror  (REDUNDÂNCIA)
```

- **Git** = fonte de verdade (versionado, diff, arbitragem de conflito)
- **OneDrive** = redundância de leitura rápida (sem histórico)
- **Segredo nunca viaja**: `stage_env.py` recusa com `sys.exit(2)` se detectar token

---

## O que sincroniza vs o que nunca sincroniza

| Sincroniza | Nunca sincroniza |
|---|---|
| `skills/` (pastas válidas) | `~/.claude.json` cru (oauth, tokens) |
| `agents/` | `settings.json` cru (tem segredo + caminhos de máquina) |
| `commands/` | `sessions/`, `cache/`, `shell-snapshots/` |
| `memory/*.md` (notas) | `~/.gemini/oauth_creds.json`, PATs do GitHub |
| `mcp.manifest.json` (forma por-SO) | Qualquer token/senha |
| `settings.shared.json` (portável) | Binários, `.exe` |

---

## Scripts

| Script | Função | Escreve? |
|---|---|---|
| `audit_env.py` | Varredura read-only: inventário, gaps de acesso, segredo exposto, drift vs repo | Nunca |
| `stage_env.py` | Copia `~/.claude` sanitizado pro repo Git | Só com `--write` |
| `apply_env.py` | Aplica o repo nesta máquina, traduzindo caminhos e fazendo backup | Só com `--write` |
| `mirror_onedrive.py` | Copia o repo pro espelho OneDrive | Só com `--write` |
| `mcp.manifest.json` | Manifesto declarativo dos MCP locais com forma `win`/`mac` por servidor | — |
| `_sync_common.py` | Helper compartilhado (secret patterns, file filters) — garante que audit e stage sempre concordam | — |

**Todos os scripts são dry-run por padrão.** Nada é escrito sem `--write`.

---

## Instalação

```bash
# Clonar a skill na pasta de skills do Claude Code
git clone https://github.com/lhfale-creator/sync-mac-windows \
  ~/.claude/skills/sync-mac-windows
```

Depois, no seu `~/.claude.json`, recarregue o Claude Code (Reload Window no VS Code).

---

## Uso

### 1. Auditoria (sempre primeiro)

```bash
python3 ~/.claude/skills/sync-mac-windows/scripts/audit_env.py
```

Reporta: inventário sincronizável, MCPs e CLIs faltando, segredo exposto, arquivos soltos na raiz de `skills/`.

Com drift vs repo:
```bash
python3 audit_env.py --repo /caminho/para/claude-env
```

### 2. Bootstrap (primeira vez, máquina nova)

**Na máquina fonte (Windows):**
```bash
python3 stage_env.py --repo /caminho/claude-env              # dry-run
python3 stage_env.py --repo /caminho/claude-env --write      # grava
git -C /caminho/claude-env add -A && git commit -m "bootstrap: Windows" && git push
```

**Na máquina nova (Mac):**
```bash
gh repo clone <seu-github>/claude-env /caminho/claude-env
python3 apply_env.py --repo /caminho/claude-env              # dry-run
python3 apply_env.py --repo /caminho/claude-env --write      # aplica
```

Depois reconstruir os acessos por máquina (ver `references/access_parity.md`).

### 3. Sync do dia a dia

```bash
# Quem mexeu — envia:
python3 stage_env.py --repo /caminho/claude-env --write
git -C /caminho/claude-env add -A && git commit -m "sync: <maquina>" && git push
python3 mirror_onedrive.py --repo /caminho/claude-env --write

# Quem senta na outra máquina — recebe (ANTES de começar):
git -C /caminho/claude-env pull
python3 apply_env.py --repo /caminho/claude-env --write
```

---

## MCP por SO

O `mcp.manifest.json` declara cada servidor MCP com uma forma `win` e uma forma `mac`. O `apply_env.py` escreve a forma certa em `~/.claude.json` para a máquina atual.

```json
{
  "servers": {
    "context7": {
      "win": { "command": "cmd", "args": ["/c", "npx", "-y", "@upstash/context7-mcp"] },
      "mac": { "command": "npx", "args": ["-y", "@upstash/context7-mcp"] }
    },
    "github": {
      "secret_env": ["GITHUB_PERSONAL_ACCESS_TOKEN"],
      "win": { "command": "~\\.claude\\mcp-servers\\github-mcp-server.exe", "args": ["stdio"] },
      "mac": { "command": "~/.claude/mcp-servers/github-mcp-server", "args": ["stdio"] }
    }
  }
}
```

Tokens nunca ficam no manifesto — entram via `~/.claude/.secrets.env` (fora do git).

---

## Segurança

- `stage_env.py` **recusa** o stage inteiro (`sys.exit(2)`) se detectar token/oauth em qualquer arquivo sincronizável
- Lógica de detecção compartilhada entre `audit_env.py` e `stage_env.py` via `_sync_common.py` — os dois sempre concordam
- Escrita atômica em `~/.claude.json` e `settings.json` (temp + `os.replace`) — não corrompe em interrupção
- Backup de `skills/`, `agents/`, `commands/` e `memory/` antes de qualquer `--write`
- Detecção de marcadores de conflito git (`<<<<<<<`) — recusa o apply se o repo estiver em conflito

---

## Par com o curador

Esta skill **não substitui** o [`curador`](https://github.com/lhfale-creator/curador) — as duas fazem par:

| | curador | sync-mac-windows |
|---|---|---|
| Cuida de | Conteúdo (memória + vault Obsidian) | Paridade operacional entre máquinas |
| Garante | Higiene, links, sem órfão, durabilidade OneDrive | Mesmos skills/agents/MCP/acessos nos dois SOs |
| Quando rodar | Ao salvar/encerrar o dia | Ao sentar na outra máquina ou encerrar o dia |

**Ordem correta:** curador primeiro (limpa a memória) → sync depois (espalha o estado limpo).

---

## Requisitos

- Python 3.8+
- `git`, `gh` (GitHub CLI)
- Claude Code (VS Code extension ou CLI)
- OneDrive sincronizado (para o espelho)

No Windows, forçar UTF-8 antes de rodar qualquer script:
```powershell
$env:PYTHONUTF8=1; $env:PYTHONIOENCODING="utf-8"
```

---

## Licença

MIT
