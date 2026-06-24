"""
_sync_common.py — logica compartilhada entre audit_env, stage_env e mirror.
Importado pelos outros scripts; nunca executado diretamente.

Garante que audit e stage concordem EXATAMENTE sobre o que e segredo e o que
e arquivo sincronizavel — a causa-raiz da divergencia de veredito foi os dois
terem listas distintas.
"""
import json
import os
import re
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
CLAUDE = HOME / ".claude"

# Extensoes BINARIAS: puladas no scan textual por TODOS os scripts.
# Nunca incluir .yaml/.yml: yaml e texto e pode carregar segredo real.
BINARY_EXT = {".png", ".jpg", ".jpeg", ".pdf", ".zip", ".gif", ".webp", ".ico"}

# Padroes de segredo (regex). Compartilhado entre audit, stage e mirror.
SECRET_PATTERNS = [
    re.compile(r"\bghp_[A-Za-z0-9]{36,}\b"),          # GitHub PAT v1
    re.compile(r"\bgho_[A-Za-z0-9]{36,}\b"),           # GitHub OAuth
    re.compile(r"\bghs_[A-Za-z0-9]{20,}\b"),           # GitHub server-to-server
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),   # GitHub PAT v2
    re.compile(r"\bsk-proj-[A-Za-z0-9_-]{20,}\b"),     # OpenAI project key (real)
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),   # Slack
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),               # AWS
    re.compile(r"\bey[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\b"),  # JWT
]
# sk- sem proj: falso-positivo alto (zappfy-api-docs), excluido do padrao central.
# Use SECRET_PATTERNS_WITH_SK para contextos onde o falso-positivo e aceitavel.
SECRET_PATTERNS_WITH_SK = SECRET_PATTERNS + [
    re.compile(r"\bsk-[A-Za-z0-9]{40,}\b"),  # OpenAI key real (comprimento real >= 48)
]

# Nomes de arquivo exatos que NUNCA sincronizam (independente do conteudo).
SECRET_FILENAMES = {".secrets.env", "oauth_creds.json", ".env"}
SECRET_FILENAME_PATTERNS = [
    re.compile(r"oauth_creds.*\.json$", re.I),
    re.compile(r"settings\.local\.json$", re.I),
    re.compile(r"\.secrets\b"),
]

# Arvores sincronizaveis (relativas a CLAUDE).
SYNC_TREES = ["skills", "agents", "commands"]

# Diretorios de churn/VCS que NUNCA sincronizam, mesmo dentro de uma skill valida.
# .git de uma skill-repo (ex: sync-mac-windows) traz objetos read-only de pack que
# quebram a copia e poluem o repo canonico — sempre podar.
PRUNE_DIRS = {".git", "node_modules", "__pycache__", ".venv", ".mypy_cache", ".pytest_cache"}


def _walk_files(base: Path):
    """Itera arquivos sob `base`, podando PRUNE_DIRS (sem descer neles)."""
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in PRUNE_DIRS]
        for fn in filenames:
            yield Path(dirpath) / fn


def is_secret_filename(path_rel: str) -> bool:
    """True se o nome/caminho relativo e de um arquivo de segredo conhecido."""
    name = Path(path_rel).name
    if name in SECRET_FILENAMES:
        return True
    return any(p.search(name) for p in SECRET_FILENAME_PATTERNS)


def is_valid_skill_dir(d: Path) -> bool:
    """Uma skill valida e uma pasta (nao arquivo solto) dentro de skills/.
    Agentes e commands podem ser arquivos, entao so aplicamos pra skills/."""
    return d.is_dir()


def scan_file_for_secrets(f: Path, patterns=None) -> bool:
    """True se o arquivo contiver um padrao de segredo."""
    if patterns is None:
        patterns = SECRET_PATTERNS
    if f.suffix.lower() in BINARY_EXT:
        return False
    try:
        txt = f.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return False
    return any(p.search(txt) for p in patterns)


def scan_settings_json_for_secrets() -> list:
    """Varre settings.json procurando segredo em mcpServers[*].env."""
    hits = []
    p = CLAUDE / "settings.json"
    if not p.is_file():
        return hits
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return hits
    for name, cfg in (d.get("mcpServers") or {}).items():
        for k, v in (cfg.get("env") or {}).items():
            if isinstance(v, str) and v:
                if any(pat.search(v) for pat in SECRET_PATTERNS):
                    hits.append(f"settings.json: mcpServers.{name}.env.{k}")
                elif any(kw in k.upper() for kw in ("TOKEN", "SECRET", "KEY", "PASSWORD", "PAT")):
                    hits.append(f"settings.json: mcpServers.{name}.env.{k} (nome suspeito)")
    return hits


def memory_dir() -> Path:
    """Pasta de memoria desta maquina. Deriva a chave e tenta auto-detectar."""
    key = re.sub(r"[:/\\]", "-", str(HOME))
    derived = CLAUDE / "projects" / key / "memory"
    if derived.is_dir():
        return derived
    # fallback: primeira pasta projects/*/memory existente
    projroot = CLAUDE / "projects"
    if projroot.is_dir():
        for child in projroot.iterdir():
            md = child / "memory"
            if md.is_dir():
                return md
    return derived


def iter_syncable_files(root: Path, tree: str):
    """Itera arquivos sincronizaveis de uma arvore.
    Para skills/: pula arquivos SOLTOS na raiz (so sincroniza pastas de skill).
    Para agents/commands/: todos os arquivos (podem ser arquivos individuais).
    """
    if not root.is_dir():
        return
    if tree == "skills":
        # Pula arquivos soltos na raiz de skills/; so entra em subdiretorios.
        for child in root.iterdir():
            if child.is_dir():
                for f in _walk_files(child):
                    if f.is_file():
                        yield f
            # arquivos soltos (ex: zappfy-api-docs.yaml) sao ignorados
    else:
        for f in _walk_files(root):
            if f.is_file():
                yield f


def loose_files_in_root(root: Path) -> list:
    """Lista arquivos SOLTOS na raiz de uma arvore (nao estao em subpasta)."""
    if not root.is_dir():
        return []
    return [f for f in root.iterdir() if f.is_file()]
