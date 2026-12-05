"""Controle de acesso da área restrita.

Só entra quem tem conta ATIVA no painel e está marcada como equipe (is_staff).
Visitantes sem login são enviados para a tela de login; usuários logados sem
permissão recebem 403.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def eh_equipe(user) -> bool:
    return bool(user.is_authenticated and user.is_active and user.is_staff)


def somente_equipe(view):
    @wraps(view)
    def envoltorio(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not eh_equipe(request.user):
            raise PermissionDenied
        resposta = view(request, *args, **kwargs)
        resposta["Cache-Control"] = "no-store, private"
        return resposta
    return envoltorio
