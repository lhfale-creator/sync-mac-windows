#!/usr/bin/env python3
"""
stage_env.py — leva o subconjunto sincronizavel de ~/.claude pro repo canonico,
SANITIZANDO segredo. Dry-run por padrao.

RECUSA o stage se achar segredo (seguro pra porta de saida mais critica).
So sincroniza pastas de skill validas; arquivos soltos na raiz de skills/ sao
reportados mas NAO entram no repo.

Uso:
  python stage_env.py --repo /caminho/claude-env            # dry-run
  python stage_env.py --repo /caminho/claude-env --write    # grava no repo
"""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sync_common import (
    HOME, CLAUDE, SECRET_PATTERNS, SYNC_TREES,
    scan_file_for_secrets, scan_settings_json_for_secrets,
    memory_dir, iter_syncable_files, loose_files_in_root,
)

SCRIPT_DIR = Path(__file__).resolve().parent


def find_secrets():
    """Varre TODAS as fontes sincronizaveis. Igual ao audit."""
    hits = []
    # settings.json
    for h in scan_settings_json_for_secrets():
        hits.append((str(CLAUDE / "settings.json"), h))
    # arvores + memoria
    md = memory_dir()
    sources = [(CLAUDE / t, t) for t in SYNC_TREES] + [(md, "memory")]
    for root, tree in sources:
        for f in iter_syncable_files(root, tree):
            if scan_file_for_secrets(f):
                hits.append((str(f), "secret pattern"))
    return hits


def find_loose():
    """Arquivos soltos na raiz de skills/ (serao reportados, nao vao pro repo)."""
    return loose_files_in_root(CLAUDE / "skills")


def copytree(src: Path, dst: Path, tree: str, write: bool) -> list:
    """Copia a arvore usando iter_syncable_files (filtra soltos pra skills/).
    Retorna lista de (rel_path, is_overwrite)."""
    if not src.is_dir():
        return []
    plan = []
    for f in iter_syncable_files(src, tree):
        rel = f.relative_to(src)
        target = dst / rel
        overwrite = target.exists()
        plan.append((str(rel), overwrite))
        if write:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
    return plan


def portable_settings():
    """Extrai so o portavel de settings.json: model, effortLevel, allow agnostico."""
    try:
        s = json.loads((CLAUDE / "settings.json").read_text(encoding="utf-8"))
    except Exception:
        return None
    out = {}
    for k in ("model", "effortLevel"):
        if k in s:
            out[k] = s[k]
    allow = (s.get("permissions") or {}).get("allow") or []
    def is_portable(entry):
        e = str(entry)
        if e.startswith("mcp__"):
            return True
        if re.search(r"[A-Za-z]:\\|/Users/|/home/|PowerShell\(|Bash\(.*(/|\\)", e):
            return False
        return bool(re.match(r"^[A-Z][A-Za-z]+(\(|$)", e))
    kept = [a for a in allow if is_portable(a)]
    out["permissions"] = {"allow": sorted(set(kept))}
    out["_note"] = "subconjunto portavel; allow especifico de maquina fica local"
    return out


def write_gitignore(repo: Path):
    """Gitignore que blinda segredo por FORMA EXATA, nao por substring."""
    gi = (
        "# Arquivos de segredo por nome exato\n"
        ".secrets.env\n"
        "*.oauth_creds.json\n"
        "oauth_creds.json\n"
        ".env\n"
        "settings.json\n"
        "settings.local.json\n"
        "# Estado volatil de maquina\n"
        "sessions/\n"
        "cache/\n"
        "*.log\n"
        ".DS_Store\n"
        "Thumbs.db\n"
    )
    (repo / ".gitignore").write_text(gi, encoding="utf-8")


def stamp_machine_state(repo: Path):
    """Grava MACHINE_STATE.json com os/home/timestamp."""
    import time, platform
    ms = {
        "os": os.name,
        "platform": platform.system(),
        "home": str(HOME),
        "staged_at_epoch": int(time.time()),
        "staged_at_iso": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    (repo / "MACHINE_STATE.json").write_text(
        json.dumps(ms, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    repo = Path(args.repo)

    # 1. Verificar segredo antes de qualquer coisa
    secrets = find_secrets()
    loose = find_loose()

    if loose:
        print(f"AVISO: {len(loose)} arquivo(s) solto(s) na raiz de skills/ (NAO entram no repo):")
        for f in loose:
            print(f"  -> {f.name}  ({f.stat().st_size} bytes)  — mover pro lugar certo ou remover")

    if secrets:
        print("\nRECUSADO: segredo encontrado em arquivo sincronizavel:")
        for f, w in secrets:
            print(f"  >>  {w}  em  {f}")
        print("\nRotacione/remova o segredo antes de fazer stage. (fail-safe)")
        sys.exit(2)

    mode = "WRITE" if args.write else "DRY-RUN"
    print(f"\n[{mode}] stage -> {repo}")
    if args.write:
        repo.mkdir(parents=True, exist_ok=True)

    # 2. Copiar arvores
    total_new = total_over = 0
    for tree in SYNC_TREES:
        plan = copytree(CLAUDE / tree, repo / tree, tree, args.write)
        new = sum(1 for _, ov in plan if not ov)
        over = sum(1 for _, ov in plan if ov)
        total_new += new; total_over += over
        print(f"  {tree:10} {len(plan)} arquivo(s)  [{new} novos, {over} atualizados]")
    md = memory_dir()
    plan = copytree(md, repo / "memory", "memory", args.write)
    new = sum(1 for _, ov in plan if not ov)
    over = sum(1 for _, ov in plan if ov)
    print(f"  {'memory':10} {len(plan)} nota(s)  [{new} novas, {over} atualizadas]")

    # 3. Manifesto MCP
    mani = SCRIPT_DIR / "mcp.manifest.json"
    if mani.is_file():
        if args.write:
            shutil.copy2(mani, repo / "mcp.manifest.json")
        print(f"  mcp.manifest.json  copiado")

    # 4. Settings portavel
    ps = portable_settings()
    if ps is not None:
        if args.write:
            (repo / "settings.shared.json").write_text(
                json.dumps(ps, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  settings.shared.json  ({len((ps.get('permissions') or {}).get('allow', []))} allows portaveis)")

    # 5. .gitignore blindagem (sem globs amplos de 'token'/'oauth')
    if args.write:
        write_gitignore(repo)
        stamp_machine_state(repo)
        print(f"  .gitignore + MACHINE_STATE.json  gravados")

    print()
    if not args.write:
        print("DRY-RUN: nada gravado. Revise e rode com --write.")
    else:
        print("Gravado. Agora:")
        print("  git -C <repo> add -A && git commit -m 'stage: <maquina>' && git push")
        print("  python mirror_onedrive.py --repo <repo> --write")


if __name__ == "__main__":
    main()
