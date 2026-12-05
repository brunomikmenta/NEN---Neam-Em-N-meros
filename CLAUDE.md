# CLAUDE.md

Painel de indicadores do NEAM (Django + TypeScript). Como rodar, organização do código e decisões sobre
os dados estão no `README.md`. Leia-o antes de mudar qualquer estatística.

## Regras de trabalho

- **Privacidade**: os dados incluem menores de idade. O painel mostra só agregados: nunca nomes,
  documentos ou registros individuais. Grupos pequenos são suprimidos (`NEN_MINIMO_GRUPO`, padrão 5).
  Nas consultas exploratórias, também traga só contagens.
- **Banco somente leitura**: o esquema `public` de `neam_prod_old` nunca é alterado. As tabelas do painel
  ficam no esquema `nen`.
- **Senha do banco**: fica só no `%APPDATA%\postgresql\pgpass.conf`. Nunca peça, mostre ou grave em arquivo.
  Use `psql -w`.
- **Sistema de inscrições** (Neam-Django, em 127.0.0.1:8000): não fazer login com credenciais reais.
- **Conta de teste do painel**: em `.conta-teste` (fora do Git). Não repita a senha em respostas.
- **Commits** só quando o usuário pedir.
- O usuário escreve em português; responda em português.

## Comandos

```powershell
.venv\Scripts\python manage.py runserver 8001   # site em http://127.0.0.1:8001/
npm run build                                   # compila frontend/src -> painel/static/painel/js
```

```bash
PGCLIENTENCODING=UTF8 "/c/Program Files/PostgreSQL/18/bin/psql.exe" -w -h localhost -U claude_dev -d neam_prod_old
```

- Ao imprimir texto com acentos pelo Python, use `PYTHONIOENCODING=utf-8`.
- As estatísticas ficam 10 min em cache na memória: reinicie o servidor para ver mudanças em `consultas.py`.
- O evento 10 ("Evento Teste") é ignorado (`EVENTOS_IGNORADOS` em `painel/consultas.py`).
