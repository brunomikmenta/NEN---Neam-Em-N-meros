// Página pública e área da equipe: monta as seções a partir do JSON enviado
// pelo Django e cuida das transições ao rolar a página.

import { contar, desenhar, fmt, paraTabela, tabelaHtml } from "./graficos.js";
import type { DadosCategorias, Secao } from "./tipos.js";

const LARGOS = new Set(["sankey", "heatmap", "mapa", "linha_do_tempo", "kpis"]);
const semMovimento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function ler<T>(id: string): T {
  const no = document.getElementById(id);
  return JSON.parse(no?.textContent ?? "null") as T;
}

function criar<K extends keyof HTMLElementTagNameMap>(tag: K, classe = "", html = ""): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (classe) e.className = classe;
  if (html) e.innerHTML = html;
  return e;
}

interface Montada { secao: Secao; el: HTMLElement; grafico: HTMLElement; dados: () => unknown; redesenhar: () => void }

function montar(s: Secao, indice: number): Montada {
  const chaves = s.variantes ? Object.keys(s.variantes) : [];
  let atual = chaves[0] ?? "";
  const dados = () => (s.variantes ? s.variantes[atual] : s.dados);
  const largo = LARGOS.has(s.tipo) || (s.tipo === "barras" && ((dados() as DadosCategorias)?.categorias?.length ?? 0) > 9);

  const sec = criar("section", `secao revelar ${largo ? "larga" : indice % 2 ? "invertida" : ""}`);
  sec.id = s.id;
  sec.dataset.titulo = s.titulo;
  const txt = criar("div", "secao-texto");
  txt.append(criar("p", "secao-num", String(indice).padStart(2, "0")));
  txt.append(criar("h2", "", s.titulo));
  if (s.subtitulo) txt.append(criar("p", "secao-sub", s.subtitulo));

  const cartao = criar("div", "cartao");
  const grafico = criar("div", `grafico tipo-${s.tipo}`);
  const tabWrap = criar("div", "tabela-wrap");
  tabWrap.hidden = true;

  const destaque = criar("div", "destaque");
  const atualizarDestaque = () => {
    const d = (dados() as DadosCategorias | null)?.destaque;
    const sufixo = d?.formato === "inteiro" ? "" : "%";
    destaque.innerHTML = d ? `<span class="destaque-num"><span data-alvo="${d.valor}">${fmt(d.valor)}</span>${sufixo}</span><small>${d.rotulo}</small>` : "";
    destaque.hidden = !d;
  };

  const redesenhar = () => {
    desenhar(grafico, s, dados());
    atualizarDestaque();
    if (!tabWrap.hidden) { tabWrap.innerHTML = ""; const t = paraTabela(s, dados()); if (t) tabWrap.append(tabelaHtml(t)); }
  };

  if (chaves.length) {
    const rot = criar("label", "seletor");
    rot.innerHTML = `<span>Edição</span>`;
    const sel = criar("select");
    chaves.forEach((k) => sel.append(new Option(k, k)));
    sel.addEventListener("change", () => {
      atual = sel.value;
      grafico.classList.add("trocando");
      window.setTimeout(() => { redesenhar(); grafico.classList.remove("trocando"); }, semMovimento ? 0 : 180);
    });
    rot.append(sel);
    txt.append(rot);
  }
  txt.append(destaque);
  if (s.nota) txt.append(criar("p", "secao-nota", s.nota));

  cartao.append(grafico);
  if (s.tipo !== "kpis" && s.tabela !== false) {
    const rotulo = s.rotulo_tabela ?? "Ver tabela";
    const botao = criar("button", "botao-tabela", rotulo);
    botao.type = "button";
    botao.setAttribute("aria-expanded", "false");
    botao.addEventListener("click", () => {
      tabWrap.hidden = !tabWrap.hidden;
      botao.textContent = tabWrap.hidden ? rotulo : (s.rotulo_tabela ? "Mostrar menos" : "Esconder tabela");
      botao.setAttribute("aria-expanded", String(!tabWrap.hidden));
      redesenhar();
    });
    cartao.append(botao, tabWrap);
  }
  sec.append(txt, cartao);
  return { secao: s, el: sec, grafico, dados, redesenhar };
}

function navegacao(montadas: Montada[]): void {
  const nav = document.getElementById("nav-secoes");
  if (!nav) return;
  montadas.forEach((m) => {
    const a = criar("a");
    a.href = `#${m.secao.id}`;
    a.title = m.secao.titulo;
    a.setAttribute("aria-label", m.secao.titulo);
    a.innerHTML = `<span>${m.secao.titulo}</span>`;
    nav.append(a);
  });
}

function observar(montadas: Montada[]): void {
  const links = new Map<string, HTMLAnchorElement>();
  document.querySelectorAll<HTMLAnchorElement>("#nav-secoes a").forEach((a) => links.set(a.hash.slice(1), a));
  const ativar = (m: Montada) => {
    if (m.el.classList.contains("visivel")) return;
    m.el.classList.add("visivel");
    contar(m.el, semMovimento);
  };
  if (semMovimento || !("IntersectionObserver" in window)) { montadas.forEach(ativar); return; }
  const porEl = new Map(montadas.map((m) => [m.el, m]));
  const revela = new IntersectionObserver((entradas) => {
    entradas.forEach((e) => { if (e.isIntersecting) ativar(porEl.get(e.target as HTMLElement)!); });
  }, { threshold: 0.18, rootMargin: "0px 0px -8% 0px" });
  const atual = new IntersectionObserver((entradas) => {
    entradas.forEach((e) => {
      if (e.isIntersecting) {
        links.forEach((a) => a.classList.remove("ativo"));
        links.get(e.target.id)?.classList.add("ativo");
      }
    });
  }, { rootMargin: "-45% 0px -50% 0px" });
  montadas.forEach((m) => { revela.observe(m.el); atual.observe(m.el); });
}

function progresso(): void {
  const barra = document.getElementById("progresso");
  const topo = document.querySelector<HTMLElement>(".topo");
  const capa = document.querySelector<HTMLElement>(".capa");
  const atualizar = () => {
    const h = document.documentElement;
    const p = h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight);
    if (barra) barra.style.transform = `scaleX(${p})`;
    topo?.classList.toggle("solido", h.scrollTop > 40);
    if (capa && !semMovimento) {
      const k = Math.min(1, h.scrollTop / Math.max(1, capa.offsetHeight));
      capa.style.setProperty("--saida", String(k));
    }
  };
  window.addEventListener("scroll", atualizar, { passive: true });
  atualizar();
}

function relatorio(): void {
  const form = document.getElementById("form-relatorio") as HTMLFormElement | null;
  const dialogo = document.getElementById("dialogo-relatorio") as HTMLDialogElement | null;
  document.querySelectorAll("[data-abrir-relatorio]").forEach((b) => b.addEventListener("click", () => dialogo?.showModal()));
  dialogo?.querySelector("[data-fechar]")?.addEventListener("click", () => dialogo.close());
  form?.addEventListener("submit", () => dialogo?.close());
}

function iniciar(): void {
  const secoes = ler<Secao[]>("dados-secoes") ?? [];
  const raiz = document.getElementById("secoes");
  if (!raiz) return;
  const montadas = secoes.map((s, i) => montar(s, i + 1));
  montadas.forEach((m) => raiz.append(m.el));
  montadas.forEach((m) => m.redesenhar());
  navegacao(montadas);
  observar(montadas);
  progresso();
  relatorio();
  let espera = 0, largura = window.innerWidth;
  window.addEventListener("resize", () => {
    if (Math.abs(window.innerWidth - largura) < 30) return;
    largura = window.innerWidth;
    window.clearTimeout(espera);
    espera = window.setTimeout(() => montadas.forEach((m) => m.secao.tipo !== "kpis" && m.redesenhar()), 200);
  });
}

iniciar();
