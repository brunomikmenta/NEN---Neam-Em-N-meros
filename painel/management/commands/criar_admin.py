"""Cria (ou atualiza) uma conta de administrador do painel.

    python manage.py criar_admin <usuario> [--nome "Nome Sobrenome"] [--email x@y]

A senha é pedida no terminal (não aparece na tela nem fica no histórico).
As contas ficam no esquema `nen` do banco, separadas das contas do sistema do NEAM.
"""
import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Cria ou atualiza uma conta de administrador (equipe) do painel NEN."

    def add_arguments(self, parser):
        parser.add_argument("usuario")
        parser.add_argument("--nome", default="")
        parser.add_argument("--email", default="")
        parser.add_argument("--desativar", action="store_true", help="Bloqueia o acesso da conta.")

    def handle(self, usuario, nome, email, desativar, **_):
        User = get_user_model()
        conta, nova = User.objects.get_or_create(username=usuario)
        if desativar:
            if nova:
                conta.delete()
                raise CommandError("Conta inexistente.")
            conta.is_active = False
            conta.save()
            self.stdout.write(self.style.WARNING(f"Conta '{usuario}' desativada."))
            return
        if nome:
            primeiro, _, resto = nome.partition(" ")
            conta.first_name, conta.last_name = primeiro, resto
        if email:
            conta.email = email
        while True:
            senha = getpass.getpass("Senha: ")
            if senha != getpass.getpass("Repita a senha: "):
                self.stderr.write("As senhas não conferem.")
                continue
            try:
                validate_password(senha, conta)
                break
            except ValidationError as e:
                self.stderr.write(" ".join(e.messages))
        conta.set_password(senha)
        conta.is_staff = True
        conta.is_active = True
        conta.save()
        self.stdout.write(self.style.SUCCESS(f"Conta '{usuario}' {'criada' if nova else 'atualizada'} com acesso à área da equipe."))
