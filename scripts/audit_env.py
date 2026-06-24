#!/usr/bin/env python3
"""
audit_env.py — varredura SO-LEITURA da camada operacional do Claude Code nesta
maquina. Reporta: inventario sincronizavel, gaps de acesso, SEGREDO exposto
(nas mesmas fontes que stage_env escaneia), e drift vs repo canonico.

Nunca escreve nada. Roda igual no Windows e no Mac.
No Windows, antes: $env:PYTHONUTF8=1; $env:PYTHONIOENCODING="utf-8"

Uso:
  python audit_env.py
  python audit_env.py --repo /caminho/claude-env   # drift vs repo
  python audit_env.py --json
"""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

# Adiciona o diretorio dos scripts ao path pra importar o helper compartilhado.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sync_common import (
    HOME, CLAUDE, BINARY_EXT, SECRET_PATTERNS, SYNC_TREES,
    scan_file_for_secrets, scan_settings_json_for_secrets,
    memory_dir as _memory_dir, iter_syncable_files, loose_files_in_root,
)

IS_WIN = os.name == "nt"
OSKEY = "win" if IS_WIN else "mac"
SCRIPT_DIR = Path(__file__).resolve().parent


def memory_key_and_dir():
    key = re.sub(r"[:/\\]", "-", str(HOME))
    md = _memory_dir()
    # encontrar todas as pastas projects/*/memory para aviso de multiplas
    found = []
    projroot = CLAUDE / "projects"
    if projroot.is_dir():
        for child in projroot.iterdir():
            if (child / "memory").is_dir():
                found.append(str(child / "memory"))
    return key, md, found


def count_skills(root: Path) -> tuple:
    """Retorna (n_skills, arquivos_soltos). Skills = subdiretorios."""
    if not root.is_dir():
        return 0, []
    subdirs = [c for c in root.iterdir() if c.is_dir()]
    soltos = [c for c in root.iterdir() if c.is_file()]
    return len(subdirs), soltos


def count_dir(p: Path, suffix=None) -> int:
    if not p.is_dir():
        return 0
    if suffix:
        return sum(1 for _ in p.rglob(f"*{suffix}"))
    return sum(1 for c in p.iterdir() if c.is_dir() or c.is_file())


def load_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return None


def live_local_mcps():
    d = load_json(HOME / ".claude.json")
    if not d:
        return {}
    proj = d.get("projects", {})
    entry = proj.get(str(HOME)) or {}
    if not entry.get("mcpServers"):
        for v in proj.values():
            if v.get("mcpServers"):
                entry = v
                break
    return entry.get("mcpServers", {}) or {}


def manifest_servers():
    mani = load_json(SCRIPT_DIR / "mcp.manifest.json")
    if not mani:
        return {}
    return mani.get("servers", {})


def scan_secrets():
    """
    Varre as mesmas fontes que stage_env varre (audit e stage devem concordar).
    Fonte 1: settings.json -> mcpServers[*].env
    Fonte 2: arquivos sincronizaveis (skills/agents/commands + memoria)
             usando iter_syncable_files (mesmo filtro do stage: pula soltos de skills/).
    """
    hits = []
    # 1) settings.json
    for h in scan_settings_json_for_secrets():
        hits.append((str(CLAUDE / "settings.json"), h))
    # 2) arvores sincronizaveis (mesma politica do stage)
    md = _memory_dir()
    sources = [(CLAUDE / t, t) for t in SYNC_TREES] + [(md, "memory")]
    for root, tree in sources:
        for f in iter_syncable_files(root, tree):
            if scan_file_for_secrets(f):
                hits.append((str(f), "secret pattern"))
    return hits


def loose_in_skills() -> list:
    """Arquivos soltos na raiz de skills/ (nao sao skill valida)."""
    return loose_files_in_root(CLAUDE / "skills")


def access_checklist():
    def has(cmd):
        return shutil.which(cmd) is not None
    rows = [
        ("node", has("node"), "runtime dos MCP npx"),
        ("npm", has("npm"), "instalar CLIs globais"),
        ("git", has("git"), "transporte fonte-de-verdade"),
        ("gh (GitHub CLI)", has("gh"), "clone do repo privado"),
        ("codex CLI", has("codex"), "painel 3 IAs / MCP codex"),
        ("gemini CLI", has("gemini"), "painel 3 IAs / MCP gemini"),
        ("~/.gemini/settings.json", (HOME / ".gemini" / "settings.json").is_file(), "headless gemini (obrigatorio)"),
        ("github-mcp-server (binario)", any((CLAUDE / "mcp-servers").glob("github-mcp-server*")) if (CLAUDE / "mcp-servers").is_dir() else False, "MCP github"),
        ("OneDrive (vault)", (HOME / "OneDrive" / "Documentos" / "Obsidian Vault").is_dir(), "espinha dorsal do conteudo"),
    ]
    return rows


def repo_drift(repo):
    repo = Path(repo)
    if not repo.is_dir():
        return {"error": f"repo nao encontrado: {repo}"}
    out = {}
    pairs = [(t, CLAUDE / t) for t in SYNC_TREES]
    _, md, _ = memory_key_and_dir()
    pairs.append(("memory", md))
    for name, localp in pairs:
        repop = repo / name
        # Para skills: usa os mesmos arquivos que stage/apply usaria (sem soltos)
        local_files = _relset_tree(localp, name)
        repo_files = _relset_tree(repop, name)
        out[name] = {
            "so_local": sorted(local_files - repo_files)[:20],
            "so_repo": sorted(repo_files - local_files)[:20],
            "n_so_local": len(local_files - repo_files),
            "n_so_repo": len(repo_files - local_files),
            "n_comum": len(local_files & repo_files),
        }
    return out


def _relset_tree(root: Path, tree: str) -> set:
    return {str(f.relative_to(root)) for f in iter_syncable_files(root, tree)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", help="caminho do repo claude-env pra medir drift")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    key, memdir, found = memory_key_and_dir()
    n_skills, soltos = count_skills(CLAUDE / "skills")
    inv = {
        "skills": n_skills,
        "loose_in_skills": len(soltos),
        "agents": count_dir(CLAUDE / "agents"),
        "commands": count_dir(CLAUDE / "commands"),
        "memory_notes": count_dir(memdir, ".md"),
    }
    live = live_local_mcps()
    mani = manifest_servers()
    mcp_missing = [s for s in mani if s not in live]
    mcp_extra = [s for s in live if s not in mani]
    secrets = scan_secrets()
    loose = [str(f) for f in soltos]
    access = access_checklist()
    drift = repo_drift(args.repo) if args.repo else None

    report = {
        "machine": {"os": OSKEY, "home": str(HOME), "memory_key": key,
                     "memory_dir": str(memdir), "memory_dirs_found": found},
        "inventory_syncable": inv,
        "loose_files_in_skills": loose,
        "mcp": {"live_local": sorted(live.keys()), "manifest": sorted(mani.keys()),
                 "missing_here": mcp_missing, "extra_here": mcp_extra},
        "secrets_exposed": [{"file": f, "where": w} for f, w in secrets],
        "access": [{"item": i, "ok": ok, "detail": d} for i, ok, d in access],
        "drift_vs_repo": drift,
    }

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return

    P = print
    P("=" * 64)
    P(f"  VARREDURA — camada operacional ({OSKEY})  {HOME}")
    P("=" * 64)
    P(f"\nMemoria: chave '{key}'  |  dir: {memdir}")
    if len(found) > 1:
        P(f"  ATENCAO: {len(found)} pastas projects/*/memory: {found}")

    P("\nInventario sincronizavel:")
    P(f"  skills         {inv['skills']} pastas (unidade de sync = pasta de skill)")
    if inv["loose_in_skills"]:
        P(f"  SOLTOS em skills/ (NAO sincronizam): {inv['loose_in_skills']}")
        for lf in loose:
            P(f"    - {lf}  -> mover/remover antes do stage")
    P(f"  agents         {inv['agents']}")
    P(f"  commands       {inv['commands']}")
    P(f"  memory_notes   {inv['memory_notes']}")

    P("\nMCP local:")
    P(f"  ativos aqui : {', '.join(sorted(live.keys())) or '(nenhum)'}")
    P(f"  no manifesto: {', '.join(sorted(mani.keys())) or '(nenhum)'}")
    if mcp_missing:
        P(f"  >> FALTAM nesta maquina: {', '.join(mcp_missing)}")
    if mcp_extra:
        P(f"  >> aqui mas fora do manifesto: {', '.join(mcp_extra)}")

    P("\nAcessos:")
    for i, ok, d in access:
        P(f"  [{'OK ' if ok else 'X  '}] {i:32} {d}")

    P("\nSegredo exposto em arquivo sincronizavel:")
    if not secrets:
        P("  nenhum (ok pra sincronizar)")
    else:
        for f, w in secrets:
            P(f"  >> {w}  em  {f}")
        P("  ACAO: rotacionar/remover ANTES de qualquer stage/push.")

    if drift is not None:
        P("\nDrift vs repo:")
        if "error" in drift:
            P("  " + drift["error"])
        else:
            for name, d in drift.items():
                extras = ""
                if d["n_so_local"]:
                    extras += f"  -> {d['n_so_local']} pra ENVIAR"
                if d["n_so_repo"]:
                    extras += f"  -> {d['n_so_repo']} pra RECEBER"
                P(f"  {name:10} comum={d['n_comum']}  so_local={d['n_so_local']}  so_repo={d['n_so_repo']}{extras}")

    pend = []
    if mcp_missing:
        pend.append(f"MCP faltando: {', '.join(mcp_missing)}")
    bad_access = [i for i, ok, _ in access if not ok]
    if bad_access:
        pend.append(f"Acessos faltando: {', '.join(bad_access)}")
    if secrets:
        pend.append(f"Segredo exposto: {len(secrets)} ocorrencia(s)")
    if inv["loose_in_skills"]:
        pend.append(f"Arquivos soltos em skills/ (nao sincronizam): {inv['loose_in_skills']}")

    P("\n" + "-" * 64)
    if pend:
        P("PENDENCIAS DESTA MAQUINA:")
        for p in pend:
            P(f"  - {p}")
    else:
        P("Sem pendencias criticas. Maquina pronta pra paridade.")
    P("-" * 64)


if __name__ == "__main__":
    main()
