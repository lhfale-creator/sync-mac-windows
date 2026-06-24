# access_parity — "mesmos acessos" nas duas maquinas

Config viaja pelo git; ACESSO (login, token, oauth, binario) se reestabelece em cada
maquina porque segredo nunca sincroniza. Este e o checklist que o `audit_env.py`
verifica e que o bootstrap reconstroi.

## Checklist por maquina

| Acesso | Como checar | Como reconstruir | Mac hoje |
|---|---|---|---|
| Conta Claude | logado no VS Code | login `<sua-conta>@gmail.com` | OK |
| Node/npm | `node -v` / `npm -v` | instalar Node LTS | OK (node em /usr/local/bin) |
| gh (GitHub CLI) | `gh auth status` | `gh auth login` | OK (`<seu-github-user>`) |
| MCPs cloud | `/mcp` (Gmail, Drive, Supabase...) | reconectam no login | OK |
| MCP local npx | `/mcp` (context7/playwright/earthdeck/open-meteo) | vem do manifesto | OK |
| Codex CLI | `codex login status` | `npm i -g @openai/codex` + `codex login` | **FALTA** |
| Gemini CLI | `gemini --version` | `npm i -g @google/gemini-cli` + `gemini auth login` | **FALTA** |
| Gemini headless | `~/.gemini/settings.json` existe | criar (abaixo) | **FALTA** |
| github MCP | `/mcp` mostra `github` | binario mac + PAT via env | **FALTA** |
| OneDrive rodando | vault path resolve | abrir OneDrive, esperar sync | OK |

## Reconstrucao dos gaps do Mac

### Codex + Gemini CLI (painel das 3 IAs)
```
npm install -g @openai/codex   && codex login
npm install -g @google/gemini-cli && gemini auth login
```
Depois, no manifesto, as entradas `codex` e `gemini` ja tem a forma `mac` (comando
direto, sem `cmd /c`). `apply_env.py` escreve no `~/.claude.json`.

### Gemini headless (obrigatorio pro MCP)
Criar `~/.gemini/settings.json`:
```json
{ "security": { "auth": { "selectedType": "oauth-personal" }, "folderTrust": { "enabled": false } } }
```
Sem isso a chamada headless falha mesmo logado. `mcp__gemini__ping` e so echo; testar
de verdade com `mcp__gemini__ask-gemini`. Ver `[[reference_codex_gemini_mcp]]`.

### github MCP no Mac
1. Baixar o binario `darwin-arm64` (M1) do github-mcp-server em
   https://github.com/github/github-mcp-server/releases -> `~/.claude/mcp-servers/`.
2. PAT NUNCA no manifesto/git. Guardar em `~/.claude/.secrets.env` (fora do git):
   ```
   GITHUB_PERSONAL_ACCESS_TOKEN=ghp_xxx
   ```
   `apply_env.py` le esse arquivo (ou a env do shell) e injeta so na maquina.
3. **Rotacionar o token atual** que vazou no `settings.json` (estava em texto puro,
   vindo do Windows). Gerar novo PAT, atualizar o `.secrets.env` das duas maquinas,
   revogar o antigo.

## Regra de seguranca dos acessos

- Token/oauth ficam em `~/.claude/.secrets.env` ou na env do shell, **sempre fora do
  git e do espelho OneDrive**.
- `audit_env.py` alerta se achar segredo dentro de qualquer arquivo sincronizavel.
- `stage_env.py` RECUSA o stage enquanto houver segredo num arquivo que iria pro repo.
