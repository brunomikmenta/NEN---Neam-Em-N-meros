"""Versão dos arquivos estáticos, usada na URL (?v=...) para o navegador
não reaproveitar um CSS/JS antigo do cache depois de uma atualização."""
from pathlib import Path

_ESTATICOS = Path(__file__).resolve().parent / "static" / "painel"


def versao_estaticos(request) -> dict:
    try:
        v = max(int(p.stat().st_mtime) for p in _ESTATICOS.rglob("*") if p.is_file())
    except ValueError:
        v = 0
    return {"versao_estaticos": v}
