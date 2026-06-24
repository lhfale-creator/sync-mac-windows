#!/usr/bin/env python3
"""
apply_env.py — aplica o bundle canonico (repo) NESTA maquina, traduzindo caminho
e remapeando a pasta da memoria. Dry-run por padrao.

SEGURANCAS:
- Backup de skills/agents/commands/memory ANTES de escrever (snapshot).
- Escrita atomica de ~/.claude.json e settings.json (temp + os.replace).
- Detecta marcadores de conflito git (<<<<<<<) e recusa o apply.
- Nao semeia segredo do ambiente: injeta token so de ~/.claude/.secrets.env.

Uso:
  python apply_env.py --repo /caminho/claude-env            # dry-run
  python apply_env.py --repo /caminho/claude-env --write    # aplica
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sync_common import (
    HOME, CLAUDE, BINARY_EXT, SYNC_TREES,
    memory_dir as _memory_dir, iter_syncable_files,
)

IS_WIN = os.name == "nt"
OSKEY = "win" if IS_WIN else "mac"
BACKUPS = CLAUDE / "backups"


def memory_dir() -> Path:
    """memoria_dir com fallback de auto-deteccao (alinha audit e stage)."""
    return _memory_dir()


def backup_tree(src: Path, label: str):
    """Snapshot de arvore inteira em backups/<label>.<timestamp>/"""
    if not src.is_dir():
        return None
    BACKUPS.mkdir(parents=True, exist_ok=True)
    dst = BACKUPS / f"{label}.{int(time.time())}"
    shutil.copytree(src, dst)
    return dst


def backup_file(p: Path):
    """Backup de arquivo individual em backups/."""
    p = Path(p)
    if not p.exists():
        return None
    BACKUPS.mkdir(parents=True, exist_ok=True)
    dst = BACKUPS / f"{p.name}.bak.{int(time.time())}"
    shutil.copy2(p, dst)
    return dst


def write_atomic(path: Path, content: str):
    """Escreve content em path atomicamente (temp + os.replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp_" + path.name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def detect_conflict_markers(repo: Path, trees: list) -> list:
    """Detecta marcadores de conflito git em arquivos do repo a copiar."""
    hits = []
    MARKERS = ("<<<<<<< ", "=======", ">>>>>>> ")
    for tree in trees:
        root = repo / tree
        for f in iter_syncable_files(root, tree):
            if f.suffix.lower() in BINARY_EXT:
                continue
            try:
                lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
                for i, line in enumerate(lines, 1):
                    if any(line.startswith(m) for m in MARKERS):
                        hits.append(f"{f} (linha {i}): {line[:60]}")
                        break
            except Exception:
                pass
    return hits


def copytree(src: Path, dst: Path, tree: str, write: bool) -> dict:
    """Copia (com filtro de soltos pra skills/). Retorna stats."""
    stats = {"new": 0, "overwrite": 0, "overwritten_paths": [], "total": 0}
    if not src.is_dir():
        return stats
    for f in iter_syncable_files(src, tree):
        rel = f.relative_to(src)
        target = dst / rel
        stats["total"] += 1
        if target.exists():
            stats["overwrite"] += 1
            stats["overwritten_paths"].append(str(rel))
        else:
            stats["new"] += 1
        if write:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
    return stats


def load_secrets_env() -> dict:
    """Le segredos SO de ~/.claude/.secrets.env; nunca de os.environ."""
    secrets = {}
    sf = CLAUDE / ".secrets.env"
    if sf.is_file():
        for line in sf.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                secrets[k.strip()] = v.strip()
    return secrets


def have_cli(name: str) -> bool:
    return shutil.which(name) is not None


def apply_mcp(repo: Path, write: bool) -> list:
    mani_p = repo / "mcp.manifest.json"
    if not mani_p.is_file():
        return ["(sem mcp.manifest.json no repo)"]
    mani = json.loads(mani_p.read_text(encoding="utf-8"))
    servers = mani.get("servers", {})
    msgs = []
    built = {}
    # Segredos so de .secrets.env (nao de os.environ)
    local_secrets = load_secrets_env()

    for name, cfg in servers.items():
        form = cfg.get(OSKEY)
        if not form:
            msgs.append(f"  - {name}: sem forma '{OSKEY}', pulado")
            continue
        cli = cfg.get("requires_cli")
        if cli and not have_cli(cli):
            msgs.append(f"  - {name}: PULADO (CLI '{cli}' nao instalado — veja access_parity.md)")
            continue
        if cfg.get("requires_binary"):
            cmd_str = str(form.get("command", ""))
            expanded = os.path.expanduser(cmd_str)
            if not Path(expanded).exists():
                msgs.append(f"  - {name}: PULADO (binario ausente: {expanded})")
                continue
        entry = json.loads(json.dumps(form))
        entry["command"] = os.path.expanduser(str(entry.get("command", "")))
        missing_secret = False
        for env_name in cfg.get("secret_env", []):
            val = local_secrets.get(env_name)
            if not val:
                msgs.append(f"  - {name}: PULADO (segredo {env_name} ausente em ~/.claude/.secrets.env)")
                missing_secret = True
                break
            entry.setdefault("env", {})[env_name] = val
        if missing_secret:
            continue
        built[name] = entry
        msgs.append(f"  - {name}: OK ({entry['command']})")

    if write and built:
        claudejson = HOME / ".claude.json"
        backup_file(claudejson)
        d = json.loads(claudejson.read_text(encoding="utf-8")) if claudejson.is_file() else {}
        proj = d.setdefault("projects", {})
        entry_proj = proj.setdefault(str(HOME), {})
        ms = entry_proj.setdefault("mcpServers", {})
        ms.update(built)
        write_atomic(claudejson, json.dumps(d, indent=2, ensure_ascii=False))
        msgs.append(f"  -> ~/.claude.json atualizado (atomico + backup). Reload Window + /mcp.")
    return msgs


def apply_settings(repo: Path, write: bool) -> str:
    sp = repo / "settings.shared.json"
    if not sp.is_file():
        return "(sem settings.shared.json)"
    shared = json.loads(sp.read_text(encoding="utf-8"))
    local_p = CLAUDE / "settings.json"
    local = {}
    if local_p.is_file():
        try:
            local = json.loads(local_p.read_text(encoding="utf-8"))
        except Exception:
            local = {}
    for k in ("model", "effortLevel"):
        if k in shared:
            local[k] = shared[k]
    perm = local.setdefault("permissions", {})
    allow = set(perm.get("allow") or [])
    allow |= set((shared.get("permissions") or {}).get("allow") or [])
    perm["allow"] = sorted(allow)
    if write:
        backup_file(local_p)
        write_atomic(local_p, json.dumps(local, indent=2, ensure_ascii=False))
        return f"merge aplicado (atomico + backup). allow: {len(allow)} entradas."
    return f"merge PREVISTO: allow ficaria com {len(allow)} entradas."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--force", action="store_true", help="prosseguir mesmo com conflito git")
    args = ap.parse_args()
    repo = Path(args.repo)
    if not repo.is_dir():
        print(f"repo nao encontrado: {repo}")
        sys.exit(1)

    mode = "WRITE" if args.write else "DRY-RUN"
    print(f"[{mode}] apply em {OSKEY}  {HOME}")

    # 1. Detectar marcadores de conflito git
    all_trees = SYNC_TREES + ["memory"]
    conflicts = detect_conflict_markers(repo, all_trees)
    if conflicts and not args.force:
        print("\nRECUSADO: marcadores de conflito git detectados:")
        for c in conflicts[:10]:
            print(f"  >> {c}")
        print("\nResolva os conflitos (git mergetool / editar o arquivo) antes de apply.")
        print("Use --force para prosseguir mesmo assim (nao recomendado).")
        sys.exit(2)
    elif conflicts and args.force:
        print(f"\nAVISO: {len(conflicts)} conflito(s) ignorado(s) por --force.")

    # 2. Copiar arvores (com backup antes de escrever)
    md = memory_dir()
    pairs = [(t, CLAUDE / t) for t in SYNC_TREES] + [("memory", md)]

    if args.write:
        print("\nBackup antes de escrever:")
        for tree, dst in pairs:
            bkp = backup_tree(dst, tree)
            if bkp:
                print(f"  {tree:10} -> {bkp}")

    print("\nArvores (skills/agents/commands/memory):")
    for tree, dst in pairs:
        src = repo / tree
        stats = copytree(src, dst, tree, args.write)
        overwrite_note = ""
        if stats["overwrite"] and not args.write:
            paths = stats["overwritten_paths"][:5]
            overwrite_note = f"  [{stats['overwrite']} a SOBRESCREVER: {', '.join(paths)}{'...' if len(stats['overwritten_paths'])>5 else ''}]"
        print(f"  {tree:10} {stats['total']} arquivo(s)  [{stats['new']} novos, {stats['overwrite']} atualiz.]{overwrite_note}")
    print(f"\n  Memoria -> {md}")

    print("\nMCP (forma por-SO do manifesto):")
    for m in apply_mcp(repo, args.write):
        print(m)

    print("\nSettings (merge do portavel):")
    print("  " + apply_settings(repo, args.write))

    if not args.write:
        print("\nDRY-RUN: nada escrito. Revise e rode com --write.")
        print("  Arquivos a SOBRESCREVER aparecem listados acima.")
    else:
        print("\nAplicado. Reload Window no VS Code e cheque /mcp (esperar connected).")
        print("Rode o curador para confirmar que a memoria esta conectada e na nuvem.")


if __name__ == "__main__":
    main()
