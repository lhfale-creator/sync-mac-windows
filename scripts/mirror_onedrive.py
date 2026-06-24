#!/usr/bin/env python3
"""
mirror_onedrive.py — copia o bundle canonico (repo, ja sanitizado) pro espelho no
OneDrive como redundancia. NUNCA e a fonte de verdade (o git e). Dry-run por padrao.

Filtra APENAS por nome de arquivo de segredo EXATO (.secrets.env, oauth_creds.json,
etc.) — nao por substring no caminho (o que droparia notas legitimas com 'token' no
nome). O repo ja foi sanitizado pelo stage; o mirror confia nessa sanitizacao.

Uso:
  python mirror_onedrive.py --repo /caminho/claude-env            # dry-run
  python mirror_onedrive.py --repo /caminho/claude-env --write
  python mirror_onedrive.py --repo ... --dest "/caminho/custom"
"""
import argparse
import os
import re
import shutil
from pathlib import Path

HOME = Path(os.path.expanduser("~"))

# Nomes de arquivo EXATOS de segredo (filtro do mirror).
# NAO usar substring (evita dropar notas legitimas com 'token'/'oauth' no nome).
SKIP_NAMES_EXACT = {".secrets.env", ".env", "oauth_creds.json"}
SKIP_NAMES_RE = [
    re.compile(r"oauth_creds.*\.json$", re.I),
    re.compile(r"settings\.local\.json$", re.I),
    re.compile(r"\.secrets\b"),
]
SKIP_DIRS = {".git"}


def is_secret_file(name: str) -> bool:
    if name in SKIP_NAMES_EXACT:
        return True
    return any(p.search(name) for p in SKIP_NAMES_RE)


def default_dest():
    for cand in [
        HOME / "OneDrive" / "Documentos" / "claude-env-mirror",
        HOME / "Library" / "CloudStorage" / "OneDrive-Pessoal" / "Documentos" / "claude-env-mirror",
    ]:
        if cand.parent.is_dir():
            return cand
    return HOME / "OneDrive" / "Documentos" / "claude-env-mirror"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--dest")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    repo = Path(args.repo)
    dest = Path(args.dest) if args.dest else default_dest()
    if not repo.is_dir():
        print(f"repo nao encontrado: {repo}")
        return
    mode = "WRITE" if args.write else "DRY-RUN"
    print(f"[{mode}] espelho {repo} -> {dest}")

    n = skipped_secret = skipped_git = 0
    skipped_files = []
    for f in repo.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(repo)
        parts = rel.parts
        # Pular diretorios de sistema
        if any(p in SKIP_DIRS for p in parts):
            skipped_git += 1
            continue
        # Pular arquivos de segredo por nome exato
        if is_secret_file(parts[-1]):
            skipped_secret += 1
            skipped_files.append(str(rel))
            continue
        n += 1
        if args.write:
            t = dest / rel
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, t)

    print(f"  {n} arquivo(s) {'copiados' if args.write else 'a copiar'}")
    if skipped_secret:
        print(f"  {skipped_secret} pulado(s) por nome de segredo conhecido:")
        for sf in skipped_files:
            print(f"    - {sf}")
    if skipped_git:
        print(f"  {skipped_git} pulado(s) (.git)")
    if not args.write:
        print("  DRY-RUN: nada copiado. Rode com --write.")
    else:
        print(f"  Espelho em: {dest}")
        print("  AVISO: o espelho e cumulativo (nao remove arquivos obsoletos).")
        print("  Para restauracao de emergencia, sempre cruzar com o repo git.")


if __name__ == "__main__":
    main()
