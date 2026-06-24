# boundary_curador — a fronteira com o curador (sem pisar um no outro)

As duas skills tocam a memoria, entao a fronteira precisa ser explicita pra nao
duplicarem trabalho nem brigarem.

## Quem manda em que

| Pergunta | Responde |
|---|---|
| O que a nota DIZ? | curador |
| O nome canonico (underscore), o frontmatter, os links, o indice? | curador |
| Tem orfao, duplicata, link quebrado, incho? | curador |
| A nota esta duravel na nuvem (vault/OneDrive)? | curador |
| O arquivo `.md` esta na pasta CERTA DESTA maquina? | sync-mac-windows |
| A outra maquina tem a mesma nota? | sync-mac-windows |
| Skill/agent/command/MCP/acesso identico nos dois SO? | sync-mac-windows |

Resumo: **curador = conteudo e nuvem (uma maquina + OneDrive). sync = paridade entre
as duas maquinas.** O curador olha "pra dentro e pra cima" (nuvem); o sync olha "pro
lado" (a outra maquina).

## Regra de nao-sobreposicao

1. `sync-mac-windows` ao mover memoria entre maquinas **NAO reescreve** frontmatter,
   nome nem links. So transporta e coloca na pasta certa (traduzindo a chave). Se um
   `.md` chega torto, quem conserta e o curador, depois.
2. `curador` cuida da durabilidade na nuvem do CONTEUDO (vault). `sync-mac-windows`
   cuida da durabilidade da CONFIG (repo git + espelho). Sao nuvens/proposito
   diferentes; nao concorrem.
3. A memoria existe nos DOIS canais por design: como `.md` operacional (sync trata o
   transporte) e como nota no vault (curador trata o conteudo/nuvem). Isso e
   redundancia proposital, nao conflito.

## Ordem de execucao quando rodam juntos (encerrar o dia)

1. Salvar o aprendizado nos dois sistemas (regra do curador / `[[feedback_atualizar_obsidian]]`).
2. **curador** primeiro: `audit_kb.py` — garante que a memoria nasceu conectada e
   limpa NESTA maquina.
3. **sync** depois: `audit_env.py` + `stage_env.py --write` + push + mirror —
   propaga o estado ja limpo pra outra maquina.
   (Ordem importa: sincronizar memoria suja so espalha sujeira. Curador limpa, sync
   espalha o limpo.)

## Padrao ensinavel compartilhado

Os dois reforcam a mesma causa-raiz por angulos diferentes:
- curador: "nota nao nasce solta" (sem link/indice).
- sync: "estado nao nasce so numa maquina" (sem propagar pra outra).
Juntos: nada de valor fica orfao NEM preso numa unica maquina.
