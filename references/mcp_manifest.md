# mcp_manifest — MCP local com forma por-SO

O MCP local NAO pode ser copiado cru entre maquinas: os comandos diferem por SO
(`cmd /c ...` no Windows vs comando direto no Mac) e alguns servers so existem numa
maquina. A solucao e um manifesto declarativo (`scripts/mcp.manifest.json`) que e a
FONTE UNICA dos MCP locais, com uma forma `win` e uma `mac` por server. O
`apply_env.py` le o manifesto e escreve a forma certa em
`~/.claude.json -> projects[<home>].mcpServers`, preservando o resto do arquivo e
fazendo backup antes.

## Estado real hoje

| Server | Mac | Windows | Forma |
|---|---|---|---|
| context7 | OK | OK | `npx -y @upstash/context7-mcp` (igual nos dois) |
| playwright | OK | OK | `npx -y @playwright/mcp@latest` |
| earthdeck | OK | OK | `npx -y earthdeck` |
| open-meteo | OK | OK | `npx -y open-meteo-mcp` |
| codex | FALTA | OK | painel das 3 IAs — instalar CLI no Mac |
| gemini | FALTA | OK | idem |
| github | FALTA | OK (.exe) | precisa binario mac + PAT via env |

Os 4 primeiros usam `npx` direto e funcionam igual nos dois SO. Os 3 ultimos sao o
gap do Mac (ver `access_parity.md`).

## Forma por-SO (regras)

- **npx-based** (context7, playwright, earthdeck, open-meteo, gemini-mcp-tool):
  - Mac: `{"command":"npx","args":["-y","<pacote>"]}`
  - Windows: `{"command":"cmd","args":["/c","npx","-y","<pacote>"]}` (a forma `cmd /c`
    e a prova de bala pros shims de npm no Windows — ver `[[reference_codex_gemini_mcp]]`).
- **codex** (server first-party):
  - Mac: `{"command":"codex","args":["mcp-server"]}`
  - Windows: `{"command":"cmd","args":["/c","codex","mcp-server"]}`
- **github** (binario, NAO via npx):
  - Mac: binario darwin-arm64 do github-mcp-server em `~/.claude/mcp-servers/`,
    `{"command":"<caminho>/github-mcp-server","args":["stdio"]}`
  - Windows: `{"command":"C:\\Users\\alexa\\.claude\\mcp-servers\\github-mcp-server.exe","args":["stdio"]}`
  - **Token NUNCA no manifesto.** Sai de uma variavel de ambiente
    `GITHUB_PERSONAL_ACCESS_TOKEN` ou de um arquivo local-only nao versionado. O
    apply injeta o env localmente; o stage recusa se achar o token escrito.

## Token via env (regra de seguranca)

No manifesto, um server que precisa de segredo declara o NOME da variavel, nunca o
valor:
```json
"github": {
  "secret_env": ["GITHUB_PERSONAL_ACCESS_TOKEN"],
  "win": { "command": "...github-mcp-server.exe", "args": ["stdio"] },
  "mac": { "command": "~/.claude/mcp-servers/github-mcp-server", "args": ["stdio"] }
}
```
O `apply_env.py`, ao montar a entrada pro `~/.claude.json`, le o valor do ambiente
local (ou de `~/.claude/.secrets.env`, fora do git) e injeta so na maquina. Assim o
mesmo manifesto serve as duas maquinas sem nunca carregar o segredo.

## Ativacao

MCP carrega no inicio da sessao. Depois de `apply_env.py` escrever o
`~/.claude.json`, precisa **Reload Window** no VS Code e verificar com `/mcp`
(esperar `connected`). O `mcp__gemini__ping` e so echo, nao valida auth — testar de
verdade com `mcp__gemini__ask-gemini`.
