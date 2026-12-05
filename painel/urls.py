from django.urls import path

from . import views

app_name = "painel"

urlpatterns = [
    path("", views.publico, name="publico"),
    path("entrar/", views.Entrar.as_view(), name="entrar"),
    path("sair/", views.sair, name="sair"),
    path("equipe/", views.equipe, name="equipe"),
    path("equipe/relatorio/", views.relatorio, name="relatorio"),
]
