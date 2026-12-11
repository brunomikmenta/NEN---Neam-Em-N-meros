"""Leitura do banco do NEAM (somente SELECT) e cálculo das estatísticas.

Os dados brutos são lidos uma vez (são poucos milhares de linhas), normalizados
em Python e reduzidos a AGREGADOS. Nenhum nome, documento ou contato sai deste
módulo: as funções públicas devolvem apenas contagens.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations

from django.conf import settings
from django.db import connections

from . import normaliza as nz

EVENTOS_IGNORADOS = {10}  # "Evento Teste"
STATUS_ENVIADO = {-1, 1, 2, 3, 4}  # exclui "Em elaboração" (0) e "Excluído" (-2)
STATUS_SORTEADO = {2, 3, 4}
STATUS_LIBERADO = {3, 4}
ANO_MINIMO_NEAM = 2015  # datas de ingresso anteriores são placeholders (1111-11-11 etc.)
LOG_LOGIN, LOG_INSCRICAO, LOG_CERTIFICADO = 1, 48, 73
LOG_CERTIFICADOS_NEAM = (88, 89, 90)
DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
_ASPAS = re.compile(r"[\"'`]")  # tira aspas dos nomes de eventos


def _sql(sql: str, params=()) -> list[dict]:
    with connections["neam"].cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, linha)) for linha in cur.fetchall()]


def _digitos(texto) -> str:
    d = re.sub(r"\D", "", texto or "")
    return d if len(d) >= 9 and len(set(d)) > 1 else ""


def _idade(nasc: dt.date | None, em: dt.date) -> int | None:
    if not nasc or nasc.year < 1950:
        return None
    anos = em.year - nasc.year - ((em.month, em.day) < (nasc.month, nasc.day))
    return anos if 5 <= anos <= 40 else None


def _data_valida(d: dt.date | None) -> dt.date | None:
    return d if d and d.year >= ANO_MINIMO_NEAM else None


def _identificar_jovens(inscritos: list[dict]) -> None:
    """Cada família cria um novo cadastro a cada edição; aqui o mesmo jovem recebe a
    mesma chave `jovem` quando coincide o documento OU nome + data de nascimento."""
    pai: dict = {}

    def achar(x):
        while pai.setdefault(x, x) != x:
            pai[x] = pai[pai[x]]
            x = pai[x]
        return x

    for i in inscritos:
        raiz = ("p", i["pessoa"])
        achar(raiz)
        if i["doc"]:
            pai[achar(("d", i["doc"]))] = achar(raiz)
        if i["chave_nome"][0] and i["chave_nome"][1]:
            pai[achar(("n", i["chave_nome"]))] = achar(raiz)
    for i in inscritos:
        i["jovem"] = achar(("p", i["pessoa"]))


# =========================================================================== dados brutos

@dataclass
class Base:
    """Todas as linhas necessárias, já normalizadas. Fica em cache na memória."""

    edicoes: list[dict] = field(default_factory=list)
    inscritos: list[dict] = field(default_factory=list)
    cursos: dict[int, dict] = field(default_factory=dict)
    preferencias: list[dict] = field(default_factory=list)
    alunos: list[dict] = field(default_factory=list)
    matriculas: list[dict] = field(default_factory=list)
    neam: list[dict] = field(default_factory=list)
    cursa: list[dict] = field(default_factory=list)
    eventos: list[dict] = field(default_factory=list)
    instituicoes: list[dict] = field(default_factory=list)
    logs_inscricao: list[dict] = field(default_factory=list)
    logs_login: list[dict] = field(default_factory=list)
    certificados: list[dict] = field(default_factory=list)
    gerado_em: dt.datetime | None = None


def _carregar() -> Base:
    b = Base()
    oficiais = {nz.chave(r["nome"]): r["nome"] for r in _sql("select nome from bairros")}

    for e in _sql("""select evento_id, nome, data_hora_ini, data_hora_fim, coalesce(vagas_reservadas,0) vr
                     from subscription_evento order by data_hora_ini"""):
        if e["evento_id"] in EVENTOS_IGNORADOS or "teste" in e["nome"].lower():
            continue
        ini = dt.datetime.fromisoformat(str(e["data_hora_ini"])).astimezone().date()
        rotulo = nz.edicao_curta(e["nome"])
        # O ano da edição é o do rótulo (2026.1 = 1º semestre de 2026), mesmo que as
        # inscrições tenham aberto em dezembro do ano anterior.
        ano = int(rotulo[:4]) if re.match(r"20\d\d\.", rotulo) else ini.year
        b.edicoes.append({
            "id": e["evento_id"], "rotulo": rotulo, "tipo": nz.tipo_edicao(e["nome"]),
            "nome": re.sub(r"\s*-\s*(?=20\d\d)", " ", e["nome"]), "ini": ini, "ano": ano,
            "fim": dt.datetime.fromisoformat(str(e["data_hora_fim"])).astimezone().date(),
        })
    b.edicoes.sort(key=lambda e: e["rotulo"])
    validas = {e["id"] for e in b.edicoes}
    por_id = {e["id"]: e for e in b.edicoes}

    for c in _sql("""select curso_id, fk_evento_id, nome, local, coalesce(vagas_totais,0) vt,
                            coalesce(vagas_reservadas,0) vr, data_ini, data_fim from subscription_curso"""):
        nome = nz.curso(c["nome"])
        if c["fk_evento_id"] in validas and nome:
            b.cursos[c["curso_id"]] = {
                "id": c["curso_id"], "edicao": c["fk_evento_id"], "nome": nome, "local": nz.local(c["local"]),
                "vagas": c["vt"], "reservadas": c["vr"], "ini": c["data_ini"], "fim": c["data_fim"],
            }

    for r in _sql("""select i.inscrito_id, i.status, n.fk_evento_id ev, d.pessoa_id, d.dependente_sexo sexo, d.cor_raca_etnia etnia,
                            d.dependente_data_nascimento nasc, d.endereco_bairro bairro, d.documento_numero doc,
                            d.nome, r.pessoa_id resp_id, r.responsavel_profissao prof
                     from subscription_inscrito i
                     join subscription_inscricao n on n.inscricao_id = i.fk_inscricao_id
                     join subscription_pessoa d on d.pessoa_id = i.fk_dependente_id
                     left join subscription_pessoa r on r.pessoa_id = d.fk_responsavel_id"""):
        if r["ev"] not in validas or r["status"] not in STATUS_ENVIADO:
            continue
        ed = por_id[r["ev"]]
        b.inscritos.append({
            "id": r["inscrito_id"], "edicao": r["ev"], "status": r["status"], "pessoa": r["pessoa_id"],
            "sexo": {"F": "F", "M": "M"}.get((r["sexo"] or "").upper(), "O"),
            "etnia": nz.etnia(r["etnia"]),
            "idade": _idade(r["nasc"], ed["ini"]), "bairro": nz.bairro(r["bairro"], oficiais),
            "doc": _digitos(r["doc"]), "chave_nome": (nz.chave(r["nome"]), r["nasc"]),
            "resp": r["resp_id"], "profissao": nz.profissao(r["prof"]),
        })
    _identificar_jovens(b.inscritos)
    ids_inscritos = {i["id"] for i in b.inscritos}

    b.preferencias = [p for p in _sql("""select fk_inscrito_id insc, fk_curso_id curso, curso_principal principal
                                          from subscription_preferencia""")
                      if p["insc"] in ids_inscritos and p["curso"] in b.cursos]
    b.alunos = [a for a in _sql("""select aluno_id, fk_evento_id ev, fk_pessoa_id pessoa, data_confirmacao,
                                          data_hora_desativacao from subscription_aluno""") if a["ev"] in validas]
    ids_alunos = {a["aluno_id"] for a in b.alunos}
    b.matriculas = [m for m in _sql("""select fk_aluno_id aluno, fk_curso_id curso, data_hora_desligamento
                                       from subscription_matricula""")
                    if m["aluno"] in ids_alunos and m["curso"] in b.cursos]

    for p in _sql("""select pk_matricula_neam id, tipo::text tipo, sexo, data_nascimento nasc, endereco_bairro bairro,
                            data_ingresso ingresso, desligamento_data saida, desligamento_motivo motivo,
                            desligamento_destino destino, identificador_numero doc, nome,
                            certificado_recebimento_data cert from pessoa"""):
        texto = nz.chave(f"{p['motivo'] or ''} {p['destino'] or ''}")
        b.neam.append({
            "id": p["id"], "tipo": p["tipo"], "sexo": (p["sexo"] or "O").upper(),
            "ingresso": _data_valida(p["ingresso"]), "saida": _data_valida(p["saida"]),
            "bairro": nz.bairro(p["bairro"], oficiais), "doc": _digitos(p["doc"]),
            "chave_nome": (nz.chave(p["nome"]), p["nasc"]),
            "destino": nz.destino(texto),
            "virou_aprendiz": p["tipo"] == "aluno" and bool(nz.VIROU_APRENDIZ.search(texto)),
            "terminou": bool(nz.TERMINOU.search(texto)), "tem_saida": bool(p["saida"] or p["motivo"]),
        })

    b.cursa = _sql("""select c.fk_matricula_neam_pessoa pessoa, a.nome, c.data_ini from cursa c
                      join atividade_neam a on a.atividade_neam_id = c.fk_atividade_neam_id""")
    for c in b.cursa:
        c["nome"] = nz.atividade(c["nome"])
    b.eventos = _sql("""select e.nome, e.data_evento data, count(p.participa_id) n from evento e
                        left join participa p on p.fk_evento_id = e.evento_id
                        where e.nome not ilike 'Ciclo B%%' group by 1, 2 order by 2""")
    b.instituicoes = [{"bairro": nz.bairro(i["endereco_bairro"], oficiais)}
                      for i in _sql("select endereco_bairro from instituicao")]

    b.logs_inscricao = _sql(f"""select (time at time zone %s) t from logger_log where event = {LOG_INSCRICAO}""",
                            [settings.TIME_ZONE])
    b.logs_login = _sql(f"""select (time at time zone %s)::date dia, count(distinct user_id) usuarios,
                                   count(*) acessos
                            from logger_log where event = {LOG_LOGIN} group by 1 order by 1""", [settings.TIME_ZONE])
    b.certificados = _sql(f"""select extract(year from time at time zone %s)::int ano,
                                     case when event = {LOG_CERTIFICADO} then 'cb' else 'neam' end tipo, count(*) n
                              from logger_log where event in ({LOG_CERTIFICADO}, {",".join(map(str, LOG_CERTIFICADOS_NEAM))})
                              group by 1, 2""", [settings.TIME_ZONE])
    b.gerado_em = dt.datetime.now()
    return b


_cache: dict = {"base": None, "quando": 0.0}
_trava = threading.Lock()


def base() -> Base:
    with _trava:
        if _cache["base"] is None or time.time() - _cache["quando"] > settings.NEN_CACHE_SEGUNDOS:
            _cache["base"] = _carregar()
            _cache["quando"] = time.time()
        return _cache["base"]


# =========================================================================== utilidades

def _suprimir(contagem: Counter, minimo: int, rotulo_resto: str = "Outros") -> list[list]:
    """Ordena e junta grupos pequenos (privacidade). Devolve [[rótulo, valor], ...]."""
    itens, resto = [], 0
    for rotulo, n in contagem.most_common():
        if n >= minimo and rotulo != nz.NAO_INFORMADO:
            itens.append([rotulo, n])
        elif rotulo != nz.NAO_INFORMADO:
            resto += n
    if resto:
        itens.append([rotulo_resto, resto])
    return itens


def _secao(id_, titulo, tipo, dados, subtitulo="", nota="", **extra) -> dict:
    return {"id": id_, "titulo": titulo, "subtitulo": subtitulo, "tipo": tipo, "dados": dados, "nota": nota, **extra}


class Estatisticas:
    """Calcula as seções do painel. `ano=None` = todos os anos."""

    def __init__(self, ano: int | None = None):
        self.b = base()
        self.ano = ano
        self.edicoes = [e for e in self.b.edicoes if ano is None or e["ano"] == ano]
        self.ids = {e["id"] for e in self.edicoes}
        self.inscritos = [i for i in self.b.inscritos if i["edicao"] in self.ids]
        self.cursos = {k: c for k, c in self.b.cursos.items() if c["edicao"] in self.ids}
        ids_insc = {i["id"] for i in self.inscritos}
        self.prefs = [p for p in self.b.preferencias if p["insc"] in ids_insc]
        self.alunos = [a for a in self.b.alunos if a["ev"] in self.ids]
        ids_al = {a["aluno_id"] for a in self.alunos}
        self.matriculas = [m for m in self.b.matriculas if m["aluno"] in ids_al]

    # ------------------------------------------------------------------ auxiliares
    def _ativo_no_ano(self, p: dict, ano: int) -> bool:
        if not p["ingresso"] or p["ingresso"].year > ano:
            return False
        return not p["saida"] or p["saida"].year >= ano

    def _neam(self) -> list[dict]:
        if self.ano is None:
            return list(self.b.neam)
        return [p for p in self.b.neam if self._ativo_no_ano(p, self.ano)]

    def _matriculados_por_edicao(self) -> dict[int, set]:
        alunos_ed = {a["aluno_id"]: (a["ev"], a["pessoa"]) for a in self.alunos}
        r = defaultdict(set)
        for m in self.matriculas:
            ev, pessoa = alunos_ed[m["aluno"]]
            r[ev].add(pessoa)
        return r

    def anos_disponiveis(self) -> list[int]:
        anos = {e["ano"] for e in self.b.edicoes} | {p["ingresso"].year for p in self.b.neam if p["ingresso"]}
        return sorted(anos)

    # ------------------------------------------------------------------ 58 / 1: números
    def numeros(self, publico: bool = True) -> dict:
        jovens = {i["jovem"] for i in self.inscritos}
        jovem_de = {i["pessoa"]: i["jovem"] for i in self.b.inscritos}
        neam = self._neam()
        tipos = Counter(p["tipo"] for p in neam)
        bairros = {i["bairro"] for i in self.inscritos if i["bairro"] != nz.NAO_INFORMADO}
        bairros_cont = Counter(i["bairro"] for i in self.inscritos)
        bairros_rel = [b for b, n in bairros_cont.items() if n >= settings.NEN_MINIMO_GRUPO and b != nz.NAO_INFORMADO]
        cert = sum(c["n"] for c in self.b.certificados if self.ano is None or c["ano"] == self.ano)
        destinos = Counter()
        for l in self.jornada()["dados"]["links"]:
            if l["para"] in nz.DESTINOS:
                destinos[l["para"]] += l["valor"]
        cursos_unicos = {c["nome"] for c in self.cursos.values()}
        itens = [
            {"rotulo": "jovens se inscreveram no Ciclo Básico", "valor": len(jovens),
             "detalhe": f"{len(self.inscritos):,} inscrições em {len(self.edicoes)} {'edição' if len(self.edicoes) == 1 else 'edições'}".replace(",", ".")},
            {"rotulo": "jovens estudaram no Ciclo Básico", "valor": len({jovem_de.get(a["pessoa"], a["pessoa"]) for a in self.alunos}),
             "detalhe": f"inscritos que foram selecionados e viraram alunos; {len(self.matriculas):,} matrículas "
                        "em cursos".replace(",", ".")},
            {"rotulo": "turmas oferecidas", "valor": len(self.cursos),
             "detalhe": f"{len(cursos_unicos)} cursos diferentes"},
            {"rotulo": "bairros e comunidades alcançados", "valor": len(bairros_rel) if publico else len(bairros),
             "detalhe": f"com {settings.NEN_MINIMO_GRUPO} ou mais jovens inscritos" if publico else "todos os bairros citados"},
            {"rotulo": "alunos no NEAM", "valor": tipos.get("aluno", 0), "detalhe": "programa de formação"},
            {"rotulo": "jovens aprendizes", "valor": tipos.get("aprendiz", 0), "detalhe": "contratados pelo programa Jovem Aprendiz"},
            {"rotulo": "efetivados, contratados ou estagiários",
             "valor": destinos[nz.EFETIVADO] + destinos[nz.ESTAGIO]},
            {"rotulo": "certificados gerados", "valor": cert},
        ]
        if not publico:
            itens.append({"rotulo": "voluntários", "valor": tipos.get("voluntario", 0), "detalhe": "cadastrados no NEAM"})
        return _secao("numeros", "NEAM em números", "kpis", itens,
                      "Calculado automaticamente a partir do sistema de inscrições e do cadastro do NEAM.")

    # ------------------------------------------------------------------ 7 / 5 / 18 / 33
    def por_edicao(self) -> dict[int, dict]:
        r = {}
        for e in self.edicoes:
            cursos = [c for c in self.cursos.values() if c["edicao"] == e["id"]]
            insc = [i for i in self.inscritos if i["edicao"] == e["id"]]
            vagas = sum(c["vagas"] for c in cursos)
            r[e["id"]] = {"rotulo": e["rotulo"], "inscritos": len(insc), "vagas": vagas,
                          "reservadas": sum(c["reservadas"] for c in cursos), "turmas": len(cursos)}
        return r

    def inscritos_por_edicao(self) -> dict:
        pe = self.por_edicao()
        return _secao("inscritos", "Inscritos a cada edição", "colunas",
                      {"categorias": [v["rotulo"] for v in pe.values()],
                       "series": [{"nome": "Jovens inscritos", "valores": [v["inscritos"] for v in pe.values()]}]},
                      "Inscrições enviadas em cada edição do Ciclo Básico.", tabela=False)

    def candidatos_por_vaga(self) -> dict:
        pe = self.por_edicao()
        return _secao("candidatos-vaga", "Candidatos por vaga", "colunas",
                      {"categorias": [v["rotulo"] for v in pe.values()],
                       "series": [{"nome": "Candidatos por vaga",
                                   "valores": [round(v["inscritos"] / v["vagas"], 1) if v["vagas"] else 0 for v in pe.values()]}],
                       "formato": "decimal"},
                      "Jovens inscritos divididos pelo total de vagas de cada edição.", tabela=False)

    def vagas_reservadas(self) -> dict:
        pe = self.por_edicao()
        return _secao("vagas-reservadas", "Vagas reservadas × vagas abertas", "colunas",
                      {"categorias": [v["rotulo"] for v in pe.values()], "empilhado": True,
                       "series": [{"nome": "Vagas abertas", "valores": [v["vagas"] - v["reservadas"] for v in pe.values()]},
                                  {"nome": "Vagas reservadas", "valores": [v["reservadas"] for v in pe.values()]}]},
                      "Soma das vagas das turmas de cada edição.", tabela=False)

    def linha_do_tempo(self) -> dict:
        itens = []
        for e in self.edicoes:
            cursos = [c for c in self.cursos.values() if c["edicao"] == e["id"]]
            inis = [c["ini"] for c in cursos if c["ini"]]
            fins = [c["fim"] for c in cursos if c["fim"]]
            itens.append({"rotulo": e["rotulo"], "tipo": e["tipo"], "inscricoes": e["ini"].isoformat(),
                          "ini": min(inis).isoformat() if inis else None, "fim": max(fins).isoformat() if fins else None,
                          "turmas": len(cursos), "cursos": sorted({c["nome"] for c in cursos})})
        return _secao("linha-tempo", "Linha do tempo das edições", "linha_do_tempo", itens,
                      "Abertura das inscrições, período de aulas e cursos oferecidos.")

    # ------------------------------------------------------------------ cursos: 8 / 9 / 10 / 4 / 12 / 13 / 35
    def cursos_oferecidos(self) -> dict:
        nomes = sorted({c["nome"] for c in self.cursos.values()}, key=nz.chave)
        return _secao("cursos-oferecidos", "Cursos oferecidos", "lista",
                      {"total": len(nomes), "rotulo": "cursos diferentes", "itens": nomes},
                      "Todos os cursos que já tiveram turma no Ciclo Básico, em ordem alfabética.", tabela=False)

    def ranking_cursos(self, top: int = 12) -> dict:
        interesse = Counter(self.cursos[p["curso"]]["nome"] for p in self.prefs)
        itens = interesse.most_common(top)
        return _secao("ranking-cursos", "Categorias de cursos mais procurados", "barras",
                      {"categorias": [n for n, _ in itens], "series": [{"nome": "Jovens interessados", "valores": [v for _, v in itens]}]},
                      "Número de vezes que um curso de cada categoria foi escolhido como preferência, somando todas as edições.",
                      "Cursos parecidos de edições diferentes foram agrupados na mesma categoria.", tabela=False)

    def _cursos_da_edicao(self, ed_id: int) -> list[dict]:
        interesse = Counter(p["curso"] for p in self.prefs)
        matric = Counter(m["curso"] for m in self.matriculas)
        linhas = []
        for c in self.cursos.values():
            if c["edicao"] == ed_id:
                linhas.append({"nome": c["nome"], "vagas": c["vagas"], "interesse": interesse[c["id"]],
                               "matriculas": matric[c["id"]], "local": c["local"]})
        return sorted(linhas, key=lambda x: -x["interesse"])

    def _variantes(self, fn) -> dict:
        """{rótulo da edição: dados} — do mais recente ao mais antigo."""
        return {e["rotulo"]: fn(e["id"]) for e in reversed(self.edicoes)}

    def procura_por_curso(self) -> dict:
        def dados(ed):
            ls = self._cursos_da_edicao(ed)
            return {"categorias": [l["nome"] for l in ls],
                    "series": [{"nome": "Procura", "valores": [l["interesse"] for l in ls]},
                               {"nome": "Vagas", "valores": [l["vagas"] for l in ls]},
                               {"nome": "Matrículas", "valores": [l["matriculas"] for l in ls]}]}
        return _secao("procura-curso", "Procura × vagas × matrículas por curso", "barras", None,
                      "Por turma, na edição escolhida.", variantes=self._variantes(dados), tabela=False)

    def candidatos_vaga_curso(self) -> dict:
        def dados(ed):
            ls = sorted(self._cursos_da_edicao(ed), key=lambda l: -(l["interesse"] / l["vagas"] if l["vagas"] else 0))
            return {"categorias": [l["nome"] for l in ls], "formato": "decimal",
                    "series": [{"nome": "Candidatos por vaga",
                                "valores": [round(l["interesse"] / l["vagas"], 1) if l["vagas"] else 0 for l in ls]}]}
        return _secao("candidatos-curso", "Candidatos por vaga, por curso", "barras", None,
                      "Jovens que escolheram o curso (qualquer opção) ÷ vagas.", variantes=self._variantes(dados), tabela=False)

    def ocupacao(self) -> dict:
        def dados(ed):
            ls = [l for l in self._cursos_da_edicao(ed) if l["vagas"]]
            ls.sort(key=lambda l: -l["matriculas"] / l["vagas"])
            return {"categorias": [l["nome"] for l in ls], "formato": "porcentagem", "referencia": 100,
                    "series": [{"nome": "Ocupação", "valores": [round(100 * l["matriculas"] / l["vagas"]) for l in ls]}]}
        return _secao("ocupacao", "Taxa de ocupação das turmas", "barras", None,
                      "Matrículas ÷ vagas. Acima de 100% = turma com mais alunos que vagas previstas.",
                      variantes=self._variantes(dados), tabela=False)

    def coprocura(self) -> dict:
        def dados(ed):
            cursos = {c["id"]: c["nome"] for c in self.cursos.values() if c["edicao"] == ed}
            escolhas = defaultdict(set)
            for p in self.prefs:
                if p["curso"] in cursos:
                    escolhas[p["insc"]].add(cursos[p["curso"]])
            nomes = sorted({n for s in escolhas.values() for n in s})
            pares = Counter()
            for s in escolhas.values():
                for a, b_ in combinations(sorted(s), 2):
                    pares[(a, b_)] += 1
            matriz = [[pares.get(tuple(sorted((a, b_))), 0) if a != b_ else None for b_ in nomes] for a in nomes]
            return {"linhas": nomes, "colunas": nomes, "valores": matriz}
        return _secao("coprocura", "Quem escolhe um curso também escolhe…", "heatmap", None,
                      "Número de jovens que marcaram os dois cursos entre as preferências.",
                      variantes=self._variantes(dados))

    def primeira_opcao(self) -> dict:
        prefs_por_insc = defaultdict(dict)
        for p in self.prefs:
            prefs_por_insc[p["insc"]][p["curso"]] = p["principal"]
        insc_por_pessoa_ed = {(i["pessoa"], i["edicao"]): i["id"] for i in self.inscritos}
        alunos = {a["aluno_id"]: (a["pessoa"], a["ev"]) for a in self.alunos}
        cont = defaultdict(Counter)
        for m in self.matriculas:
            pessoa, ev = alunos[m["aluno"]]
            prefs = prefs_por_insc.get(insc_por_pessoa_ed.get((pessoa, ev)), {})
            if m["curso"] in prefs and prefs[m["curso"]]:
                cont[ev]["1ª opção"] += 1
            elif m["curso"] in prefs:
                cont[ev]["Outra opção marcada"] += 1
            else:
                cont[ev]["Curso não escolhido"] += 1
        rotulos = ["1ª opção", "Outra opção marcada", "Curso não escolhido"]
        return _secao("primeira-opcao", "Os alunos estudaram o curso que queriam?", "colunas",
                      {"categorias": [e["rotulo"] for e in self.edicoes], "empilhado": True, "formato": "porcentagem",
                       "series": [{"nome": r, "valores": [round(100 * cont[e["id"]][r] / max(1, sum(cont[e["id"]].values())))
                                                          for e in self.edicoes]} for r in rotulos]},
                      "Matrículas segundo a preferência que o jovem marcou na inscrição (% por edição).", tabela=False)

    def cursos_por_local(self) -> dict:
        cont = Counter(c["local"] for c in self.cursos.values())
        itens = cont.most_common()
        return _secao("locais", "Onde as aulas acontecem", "barras",
                      {"categorias": [n for n, _ in itens], "series": [{"nome": "Turmas", "valores": [v for _, v in itens]}]},
                      "Número de turmas por local, somando as edições.", tabela=False)

    # ------------------------------------------------------------------ 6: funil
    def funil(self) -> dict:
        matric = self._matriculados_por_edicao()

        def dados(ed):
            insc = [i for i in self.inscritos if i["edicao"] == ed]
            return {"etapas": [
                {"rotulo": "Inscrições enviadas", "valor": len(insc)},
                {"rotulo": "Sorteadas", "valor": sum(1 for i in insc if i["status"] in STATUS_SORTEADO)},
                {"rotulo": "Liberadas (vaga garantida)", "valor": sum(1 for i in insc if i["status"] in STATUS_LIBERADO)},
                {"rotulo": "Matriculadas em curso", "valor": len(matric.get(ed, ()))},
            ]}
        return _secao("funil", "Funil de cada edição", "funil", None,
                      "Da inscrição à matrícula. Cancelamentos saem do funil na etapa em que aconteceram.",
                      variantes=self._variantes(dados), tabela=False)

    # ------------------------------------------------------------------ 14 / 15 / 52: atividade no sistema
    def _logs_insc(self) -> list[dt.datetime]:
        return [l["t"] for l in self.b.logs_inscricao if self.ano is None or l["t"].year == self.ano]

    def horario_inscricoes(self) -> dict:
        cont = Counter((t.weekday(), t.hour) for t in self._logs_insc())
        horas = list(range(24))
        return _secao("horario", "Quando as famílias fazem a inscrição", "heatmap",
                      {"linhas": DIAS_SEMANA, "colunas": [f"{h}h" for h in horas],
                       "valores": [[cont[(d, h)] for h in horas] for d in range(7)]},
                      "Inscrições criadas por dia da semana e hora do dia.", tabela=False)

    def usuarios_ativos(self) -> dict:
        logs = [l for l in self.b.logs_login if self.ano is None or l["dia"].year == self.ano]
        semanas = defaultdict(lambda: [0, 0])
        for l in logs:
            seg = l["dia"] - dt.timedelta(days=l["dia"].weekday())
            semanas[seg][0] = max(semanas[seg][0], l["usuarios"])
            semanas[seg][1] += l["acessos"]
        chaves = []
        if semanas:  # semanas sem nenhum login entram com zero (eixo de tempo contínuo)
            k, fim = min(semanas), max(semanas)
            while k <= fim:
                chaves.append(k)
                k += dt.timedelta(days=7)
        return _secao("usuarios", "Usuários ativos no sistema", "linhas",
                      {"categorias": [k.strftime("%d/%m/%y") for k in chaves],
                       "series": [{"nome": "Pico de usuários distintos num dia", "valores": [semanas[k][0] for k in chaves]},
                                  {"nome": "Logins na semana", "valores": [semanas[k][1] for k in chaves]}]},
                      "Por semana, a partir dos logins registrados.")

    # ------------------------------------------------------------------ demografia: 19 / 20 / 24 / 27
    def piramide(self) -> dict:
        por_pessoa = {}
        for i in self.inscritos:  # cada jovem conta uma vez (idade na primeira inscrição do recorte)
            por_pessoa.setdefault(i["jovem"], i)
        faixas = list(range(10, 26))
        cont = Counter()
        for i in por_pessoa.values():
            if i["idade"] is not None and i["sexo"] in "FM":
                cont[(min(max(i["idade"], 10), 25), i["sexo"])] += 1
        rot = [f"{a}" if 10 < a < 25 else ("≤10" if a == 10 else "25+") for a in faixas]
        return _secao("piramide", "Idade e sexo dos jovens inscritos", "piramide",
                      {"faixas": rot, "esquerda": {"nome": "Feminino", "valores": [cont[(a, "F")] for a in faixas]},
                       "direita": {"nome": "Masculino", "valores": [cont[(a, "M")] for a in faixas]}},
                      "Idade na data da inscrição. Cada jovem é contado uma vez.", tabela=False)

    def diversidade(self) -> dict:
        etnia = {}
        for i in self.inscritos:  # cada jovem conta uma vez; vale qualquer declaração feita no recorte
            if i["etnia"] != nz.NAO_DECLARADA or i["jovem"] not in etnia:
                etnia[i["jovem"]] = i["etnia"]
        cont = Counter(etnia.values())
        nao_decl = cont.pop(nz.NAO_DECLARADA, 0)
        itens = _suprimir(cont, settings.NEN_MINIMO_GRUPO, "Outras")
        if itens and itens[-1][0] == "Outras" and itens[-1][1] < settings.NEN_MINIMO_GRUPO and len(itens) > 2:
            # "Outras" com um grupo só e pequeno deixaria adivinhar qual é: soma o menor grupo visível
            itens[-1][1] += itens.pop(-2)[1]
        if nao_decl:
            itens.append([nz.NAO_DECLARADA, nao_decl])
        total = max(1, len(etnia))
        return _secao("diversidade", "Diversidade no NEAM", "barras",
                      {"categorias": [n for n, _ in itens], "formato": "porcentagem",
                       "series": [{"nome": "Jovens inscritos", "valores": [round(100 * v / total, 1) for _, v in itens]}]},
                      "Cor, raça ou etnia declarada no cadastro dos jovens inscritos (% do total). "
                      "Cada jovem é contado uma vez.",
                      "Categorias do IBGE." + (f" Grupos com menos de {settings.NEN_MINIMO_GRUPO} jovens aparecem "
                                               "somados em \"Outras\"." if any(n == "Outras" for n, _ in itens) else ""),
                      tabela=False)

    def profissoes(self) -> dict:
        resp = {}
        for i in self.inscritos:
            if i["resp"]:
                resp[i["resp"]] = i["profissao"]
        itens = _suprimir(Counter(resp.values()), settings.NEN_MINIMO_GRUPO, "Outras")
        itens = [x for x in itens if x[0] != "Outras"] + [x for x in itens if x[0] == "Outras"]
        return _secao("profissoes", "Ocupação declarada", "barras",
                      {"categorias": [n for n, _ in itens], "series": [{"nome": "Responsáveis", "valores": [v for _, v in itens]}]},
                      "Agrupada por semelhança. Muitas contas foram criadas pelo responsável do jovem candidato.", tabela=False)

    def _contagem_bairros(self) -> Counter:
        por_pessoa = {}
        for i in self.inscritos:
            por_pessoa.setdefault(i["jovem"], i["bairro"])
        return Counter(por_pessoa.values())

    def mapa_bairros(self, publico: bool = True) -> dict:
        cont = self._contagem_bairros()
        minimo = settings.NEN_MINIMO_GRUPO if publico else 1
        pontos, sem_coord = [], 0
        for nome, n in cont.most_common():
            if nome == nz.NAO_INFORMADO or n < minimo:
                continue
            if nome in nz.COORDENADAS:
                lat, lon = nz.COORDENADAS[nome]
                pontos.append({"nome": nome, "lat": lat, "lon": lon, "valor": n})
            else:
                sem_coord += n
        tabela = _suprimir(cont, minimo, "Outros bairros")
        return _secao("mapa", "De onde vêm os jovens", "mapa",
                      {"pontos": pontos, "tabela": tabela[:40] if publico else tabela, "unidade": "jovens"},
                      "Jovens inscritos por bairro de residência (cada jovem contado uma vez).",
                      f"Bairros com menos de {minimo} jovens aparecem somados em 'Outros bairros'." if publico else
                      "Grafias diferentes do mesmo bairro foram unificadas. Posição no mapa = centro aproximado do bairro.",
                      rotulo_tabela="Ver todos")

    def instituicoes(self) -> dict:
        return _secao("instituicoes", "Instituições parceiras", "numero",
                      {"valor": len(self.b.instituicoes), "rotulo": "instituições parceiras cadastradas"},
                      "Escolas, empresas e organizações cadastradas como parceiras no sistema do NEAM.", tabela=False)

    # ------------------------------------------------------------------ NEAM geral: 39 / 41 / 43 / 44 / 49
    def evolucao_neam(self) -> dict:
        anos = range(2016, (self.ano or dt.date.today().year) + 1)
        tipos = [("aluno", "Alunos"), ("aprendiz", "Jovens aprendizes"), ("voluntario", "Voluntários")]
        return _secao("evolucao-neam", "Alunos, aprendizes e voluntários ao longo do tempo", "linhas",
                      {"categorias": [str(a) for a in anos],
                       "series": [{"nome": rot, "valores": [sum(1 for p in self.b.neam if p["tipo"] == t and self._ativo_no_ano(p, a))
                                                            for a in anos]} for t, rot in tipos]},
                      "Pessoas ativas em algum momento de cada ano (entre o ingresso e o desligamento).",
                      "Registros sem data de ingresso válida foram desconsiderados.")

    def conversao(self) -> dict:
        alunos = [p for p in self._neam() if p["tipo"] == "aluno" and p["ingresso"]]
        aprendizes_docs = {p["doc"] for p in self.b.neam if p["tipo"] == "aprendiz" and p["doc"]}
        aprendizes_nomes = {p["chave_nome"] for p in self.b.neam if p["tipo"] == "aprendiz" and p["chave_nome"][0]}
        por_ano = defaultdict(lambda: [0, 0, 0])  # total, viraram aprendiz, ainda são alunos
        for p in alunos:
            virou = p["virou_aprendiz"] or (p["doc"] and p["doc"] in aprendizes_docs) or p["chave_nome"] in aprendizes_nomes
            por_ano[p["ingresso"].year][0] += 1
            por_ano[p["ingresso"].year][1] += int(bool(virou))
            por_ano[p["ingresso"].year][2] += int(not virou and not p["tem_saida"])
        anos = sorted(por_ano)
        total, viraram = sum(v[0] for v in por_ano.values()), sum(v[1] for v in por_ano.values())
        return _secao("conversao", "De aluno a Jovem Aprendiz", "colunas",
                      {"categorias": [str(a) for a in anos], "empilhado": True,
                       "series": [{"nome": "Tornaram-se aprendizes", "valores": [por_ano[a][1] for a in anos]},
                                  {"nome": "Ainda são alunos", "valores": [por_ano[a][2] for a in anos]},
                                  {"nome": "Outros", "neutra": True, "valores": [por_ano[a][0] - por_ano[a][1] - por_ano[a][2] for a in anos]}],
                       "destaque": {"valor": round(100 * viraram / total) if total else 0, "rotulo": "dos alunos viraram Jovem Aprendiz"}},
                      "Alunos do NEAM por ano de ingresso.", tabela=False)

    def atividades(self, top: int = 12) -> dict:
        cs = [c for c in self.b.cursa if self.ano is None or (c["data_ini"] and c["data_ini"].year == self.ano)]
        itens = Counter(c["nome"] for c in cs).most_common(top)
        return _secao("atividades", "Atividades mais frequentadas", "barras",
                      {"categorias": [n for n, _ in itens], "series": [{"nome": "Participações", "valores": [v for _, v in itens]}]},
                      "Inscrições de alunos e aprendizes nas atividades do NEAM.", tabela=False)

    def eventos(self) -> dict:
        evs = [e for e in self.b.eventos if e["n"] and (self.ano is None or e["data"].year == self.ano)]
        return _secao("eventos", "Participação em eventos e passeios", "barras",
                      {"categorias": [f"{_ASPAS.sub('', e['nome']).strip()[:48]} ({e['data']:%m/%Y})" for e in evs],
                       "series": [{"nome": "Participantes", "valores": [e["n"] for e in evs]}]},
                      "Eventos com participação registrada no sistema.")

    def certificados(self) -> dict:
        cert = [c for c in self.b.certificados if self.ano is None or c["ano"] == self.ano]
        anos = sorted({c["ano"] for c in cert})
        val = defaultdict(int)
        for c in cert:
            val[(c["ano"], c["tipo"])] += c["n"]
        total = sum(c["n"] for c in cert)
        return _secao("certificados", "Certificados gerados", "colunas",
                      {"categorias": [str(a) for a in anos], "empilhado": True,
                       "series": [{"nome": "Ciclo Básico", "valores": [val[(a, "cb")] for a in anos]},
                                  {"nome": "Programa Jovem / Aprendiz", "valores": [val[(a, "neam")] for a in anos]}],
                       "destaque": {"valor": total, "rotulo": "certificados gerados", "formato": "inteiro"}},
                      "Quantas vezes a equipe gerou um certificado em PDF no sistema.",
                      "O registro começou em março de 2022. Segundas vias do mesmo certificado também entram na conta, "
                      "porque o sistema não guarda de quem era cada certificado.")

    # ------------------------------------------------------------------ 55: jornada
    def jornada(self) -> dict:
        """Sankey: une pessoas do Ciclo Básico e do NEAM geral por documento OU nome + nascimento."""
        pai: dict = {}

        def achar(x):
            while pai.setdefault(x, x) != x:
                pai[x] = pai[pai[x]]
                x = pai[x]
            return x

        def unir(a, b_):
            pai[achar(a)] = achar(b_)

        def chaves(reg, prefixo):
            ks = [(prefixo, reg["id_unico"])]
            if reg["doc"]:
                ks.append(("doc", reg["doc"]))
            if reg["chave_nome"][0] and reg["chave_nome"][1]:
                ks.append(("nome", reg["chave_nome"]))
            return ks

        alunos_cb = {a["pessoa"] for a in self.alunos}
        registros = []
        for i in self.inscritos:
            registros.append({"id_unico": i["pessoa"], "doc": i["doc"], "chave_nome": i["chave_nome"], "fonte": "cb",
                              "aluno_cb": i["pessoa"] in alunos_cb})
        for p in self.b.neam:
            if p["tipo"] in ("aluno", "aprendiz") and (self.ano is None or self._ativo_no_ano(p, self.ano)):
                registros.append({"id_unico": p["id"], "doc": p["doc"], "chave_nome": p["chave_nome"], "fonte": p["tipo"], "p": p})
        for r in registros:
            ks = chaves(r, r["fonte"] if r["fonte"] != "cb" else "cb")
            for k in ks[1:]:
                unir(ks[0], k)

        pessoas = defaultdict(lambda: {"cb": False, "aluno_cb": False, "aluno": False, "aprendiz": False,
                                        "virou": False, "destino": None, "terminou": False, "saiu": False,
                                        "aluno_ativo": False})
        for r in registros:
            st = pessoas[achar((r["fonte"] if r["fonte"] != "cb" else "cb", r["id_unico"]))]
            if r["fonte"] == "cb":
                st["cb"] = True
                st["aluno_cb"] |= r["aluno_cb"]
            else:
                p = r["p"]
                st[p["tipo"]] = True
                st["virou"] |= p["virou_aprendiz"]
                if p["destino"] and (st["destino"] is None or nz.DESTINOS.index(p["destino"]) < nz.DESTINOS.index(st["destino"])):
                    st["destino"] = p["destino"]
                if p["tipo"] == "aluno" and not p["tem_saida"]:
                    st["aluno_ativo"] = True
                if p["tipo"] == "aprendiz":
                    st["terminou"] |= p["terminou"]
                    st["saiu"] |= p["tem_saida"]
        links = Counter()
        for st in pessoas.values():
            aprendiz = st["aprendiz"] or st["virou"]
            if st["aluno_cb"]:
                origem = "Alunos do Ciclo Básico"
            elif st["aluno"] or aprendiz:
                origem = "Entraram direto no NEAM"  # inclui inscritos no CB que não chegaram a estudar
            else:
                continue
            if st["aluno"]:
                links[(origem, "Alunos do NEAM")] += 1
                if aprendiz:
                    links[("Alunos do NEAM", "Jovens Aprendizes")] += 1
                else:
                    links[("Alunos do NEAM", st["destino"] or ("Ainda são alunos" if st["aluno_ativo"] else "Não concluíram/Motivo não informado"))] += 1
                    continue
            elif aprendiz:
                links[(origem, "Jovens Aprendizes")] += 1
            else:
                links[(origem, "Somente o Ciclo Básico")] += 1
                continue
            if st["destino"]:
                destino = st["destino"]
            elif st["terminou"]:
                destino = "Concluíram o contrato"
            elif st["saiu"]:
                destino = "Não concluíram"
            else:
                destino = "Em andamento"
            links[("Jovens Aprendizes", destino)] += 1
        ordem = ["Alunos do Ciclo Básico", "Entraram direto no NEAM",
                 "Somente o Ciclo Básico", "Alunos do NEAM", "Jovens Aprendizes", "Ainda são alunos", "Não concluíram/Motivo não informado",
                 *nz.DESTINOS, "Concluíram o contrato", "Em andamento", "Não concluíram"]
        usados = {n for l in links for n in l}
        nos = [n for n in ordem if n in usados]
        return _secao("jornada", "A jornada dos jovens", "sankey",
                      {"nos": nos, "links": [{"de": a, "para": b_, "valor": v} for (a, b_), v in links.items() if v]},
                      "Do Ciclo Básico ao programa Jovem Aprendiz e ao mercado de trabalho.")

    # ------------------------------------------------------------------ conjuntos de seções
    def publico(self) -> list[dict]:
        return [self.numeros(True), self.inscritos_por_edicao(), self.candidatos_por_vaga(), self.cursos_oferecidos(),
                self.ranking_cursos(), self.funil(), self.piramide(), self.diversidade(),
                self.mapa_bairros(True), self.instituicoes(),
                self.linha_do_tempo(), self.conversao(), self.jornada()]

    def equipe(self) -> list[dict]:
        return [self.numeros(False), self.funil(), self.procura_por_curso(), self.candidatos_vaga_curso(),
                self.ocupacao(), self.coprocura(), self.primeira_opcao(),
                self.horario_inscricoes(), self.vagas_reservadas(), self.profissoes(), self.mapa_bairros(False),
                self.cursos_por_local(), self.evolucao_neam(), self.conversao(), self.jornada(),
                self.atividades(), self.eventos(), self.usuarios_ativos(),
                self.inscritos_por_edicao(), self.candidatos_por_vaga(), self.cursos_oferecidos(), self.ranking_cursos(),
                self.piramide(), self.diversidade(), self.instituicoes(), self.linha_do_tempo()]
