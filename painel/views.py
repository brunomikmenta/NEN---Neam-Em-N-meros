import datetime as dt

from django import forms
from django.contrib.auth import logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .acesso import eh_equipe, somente_equipe
from .consultas import Estatisticas


def publico(request):
    est = Estatisticas()
    return render(request, "painel/publico.html", {"secoes": est.publico(), "atualizado": est.b.gerado_em})


class FormEntrar(AuthenticationForm):
    """Só contas de administrador (equipe) conseguem entrar."""

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not eh_equipe(user):
            raise forms.ValidationError("Esta conta não tem acesso à área da equipe.", code="sem_acesso")


class Entrar(LoginView):
    template_name = "painel/entrar.html"
    authentication_form = FormEntrar
    redirect_authenticated_user = True


@require_POST
def sair(request):
    logout(request)
    return redirect("painel:publico")


@somente_equipe
def equipe(request):
    est = Estatisticas()
    return render(request, "painel/equipe.html", {
        "secoes": est.equipe(), "anos": est.anos_disponiveis(), "atualizado": est.b.gerado_em,
    })


@somente_equipe
def relatorio(request):
    escolha = request.GET.get("ano", "todos")
    todos = Estatisticas()
    if escolha == "todos":
        ano = None
    else:
        try:
            ano = int(escolha)
        except ValueError:
            raise Http404
        if ano not in todos.anos_disponiveis():
            raise Http404
    est = Estatisticas(ano) if ano else todos
    return render(request, "painel/relatorio.html", {
        "secoes": est.equipe(), "ano": ano, "anos": todos.anos_disponiveis(),
        "edicoes": est.edicoes, "gerado_em": dt.datetime.now(), "usuario": request.user,
    })
