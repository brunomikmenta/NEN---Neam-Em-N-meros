// Biblioteca mínima de gráficos em SVG (sem dependências).
// Cada função recebe um contêiner e os dados e desenha o gráfico dentro dele.
// As animações de entrada são feitas por CSS: o gráfico nasce "recolhido" e
// a classe .visivel na seção (adicionada ao rolar a página) dispara a transição.

import type {
  DadosCategorias, DadosFunil, DadosHeatmap, DadosLista, DadosMapa, DadosNumero, DadosPiramide, DadosSankey,
  Edicao, Formato, Kpi, Ponto, Secao,
} from "./tipos.js";

const SVG = "http://www.w3.org/2000/svg";
// Paleta validada (azul e laranja do site do NEAM + 2 de apoio). Ordem fixa.
export const CORES = ["#065b89", "#f39200", "#1baf7a", "#9a5bd0"];
const CINZA_NEUTRO = "#c9d0d6";
const RAMPA = ["#e6f0f6", "#bcd6e6", "#8bb8d3", "#5797bd", "#2a78a6", "#065b89", "#043f60"];

const nf = new Intl.NumberFormat("pt-BR");
const nf1 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const nfPct = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });  // 12% ou 0,6%

export function fmt(v: number | null | undefined, formato: Formato = "inteiro"): string {
  if (v === null || v === undefined) return "—";
  if (formato === "decimal") return nf1.format(v);
  if (formato === "porcentagem") return `${nfPct.format(v)}%`;
  return nf.format(v);
}

type Attrs = Record<string, string | number>;

function el<K extends keyof SVGElementTagNameMap>(tag: K, attrs: Attrs = {}, pai?: Element): SVGElementTagNameMap[K] {
  const e = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
  if (pai) pai.appendChild(e);
  return e;
}

function texto(pai: Element, x: number, y: number, conteudo: string, attrs: Attrs = {}): SVGTextElement {
  const t = el("text", { x, y, ...attrs }, pai);
  t.textContent = conteudo;
  return t;
}

function novoSvg(alvo: HTMLElement, largura: number, altura: number, rotulo: string): SVGSVGElement {
  alvo.innerHTML = "";
  return el("svg", {
    viewBox: `0 0 ${largura} ${altura}`, width: "100%", height: altura,
    role: "img", "aria-label": rotulo, class: "svg-grafico",
  }, alvo);
}

/** Barra com só a ponta arredondada (a base fica reta, encostada no eixo). */
function barra(x: number, y: number, w: number, h: number, ponta: "cima" | "direita", r = 4): string {
  if (w <= 0 || h <= 0) return "";
  if (ponta === "cima") {
    const rr = Math.min(r, w / 2, h);
    return `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`;
  }
  const rr = Math.min(r, h / 2, w);
  return `M${x},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h - rr}Q${x + w},${y + h} ${x + w - rr},${y + h}H${x}Z`;
}

function escala(max: number): { max: number; passos: number[] } {
  if (max <= 0) return { max: 1, passos: [0, 1] };
  const bruto = max / 4;
  const mag = 10 ** Math.floor(Math.log10(bruto));
  const passo = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((p) => p >= bruto) ?? bruto;
  const topo = Math.ceil(max / passo) * passo;
  const passos: number[] = [];
  for (let v = 0; v <= topo + 1e-9; v += passo) passos.push(+v.toFixed(6));
  return { max: topo, passos };
}

function encurtar(s: string, n: number): string {
  return s.length > n ? `${s.slice(0, n - 1)}…` : s;
}

// ---------------------------------------------------------------- dica (tooltip)

let dica: HTMLDivElement | null = null;

function mostrarDica(ev: MouseEvent | FocusEvent, html: string): void {
  if (!dica) {
    dica = document.createElement("div");
    dica.className = "dica";
    dica.setAttribute("role", "tooltip");
    document.body.appendChild(dica);
  }
  dica.innerHTML = html;
  dica.style.opacity = "1";
  let x: number, y: number;
  if (ev instanceof MouseEvent) {
    x = ev.clientX; y = ev.clientY;
  } else {
    const r = (ev.target as Element).getBoundingClientRect();
    x = r.left + r.width / 2; y = r.top;
  }
  const w = dica.offsetWidth, h = dica.offsetHeight;
  dica.style.left = `${Math.min(window.innerWidth - w - 8, Math.max(8, x + 14))}px`;
  dica.style.top = `${Math.max(8, y - h - 12)}px`;
}

function esconderDica(): void {
  if (dica) dica.style.opacity = "0";
}

function comDica(alvo: Element, html: () => string): void {
  alvo.addEventListener("mousemove", (e) => mostrarDica(e as MouseEvent, html()));
  alvo.addEventListener("mouseleave", esconderDica);
  alvo.addEventListener("focus", (e) => mostrarDica(e as FocusEvent, html()));
  alvo.addEventListener("blur", esconderDica);
}

function linhaDica(cor: string, nome: string, valor: string): string {
  return `<div class="dica-linha"><i style="background:${cor}"></i><span>${nome}</span><b>${valor}</b></div>`;
}

function legenda(alvo: HTMLElement, nomes: string[]): void {
  if (nomes.length < 2) return;
  const l = document.createElement("div");
  l.className = "legenda";
  nomes.forEach((n, i) => {
    const s = document.createElement("span");
    s.innerHTML = `<i style="background:${CORES[i % CORES.length]}"></i>${n}`;
    l.appendChild(s);
  });
  alvo.prepend(l);
}

// ---------------------------------------------------------------- KPIs

export function kpis(alvo: HTMLElement, itens: Kpi[]): void {
  alvo.innerHTML = "";
  alvo.classList.add("kpis");
  itens.forEach((k, i) => {
    const c = document.createElement("div");
    c.className = "kpi";
    c.style.setProperty("--atraso", `${i * 70}ms`);
    c.innerHTML = `<div class="kpi-valor" data-alvo="${k.valor}">0</div>
      <div class="kpi-rotulo">${k.rotulo}</div>${k.detalhe ? `<div class="kpi-detalhe">${k.detalhe}</div>` : ""}`;
    alvo.appendChild(c);
  });
}

/** Animação de contagem dos números (chamada quando a seção aparece). */
export function contar(raiz: HTMLElement, instantaneo = false): void {
  raiz.querySelectorAll<HTMLElement>("[data-alvo]").forEach((e) => {
    const alvo = Number(e.dataset.alvo);
    if (instantaneo) { e.textContent = fmt(alvo); return; }
    const t0 = performance.now(), dur = 1400;
    const passo = (t: number) => {
      const p = Math.min(1, (t - t0) / dur);
      e.textContent = fmt(Math.round(alvo * (1 - (1 - p) ** 3)));
      if (p < 1) requestAnimationFrame(passo);
    };
    requestAnimationFrame(passo);
  });
}

// ---------------------------------------------------------------- colunas (verticais)

export function colunas(alvo: HTMLElement, d: DadosCategorias, titulo: string): void {
  const W = Math.max(320, alvo.clientWidth), H = 340;
  const girar = (W - 60) / d.categorias.length < 52;
  const m = { t: 24, r: 12, b: girar ? 58 : 34, l: 48 };
  const svg = novoSvg(alvo, W, H, titulo);
  const formato = d.formato ?? "inteiro";
  const totais = d.categorias.map((_, i) => d.empilhado
    ? d.series.reduce((s, x) => s + (x.valores[i] || 0), 0)
    : Math.max(...d.series.map((x) => x.valores[i] || 0)));
  const esc = escala(formato === "porcentagem" && d.empilhado ? 100 : Math.max(...totais, d.referencia ?? 0));
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const y = (v: number) => m.t + ih - (v / esc.max) * ih;
  const grade = el("g", { class: "grade" }, svg);
  esc.passos.forEach((p) => {
    el("line", { x1: m.l, x2: W - m.r, y1: y(p), y2: y(p) }, grade);
    texto(grade, m.l - 8, y(p) + 4, fmt(p, formato), { "text-anchor": "end", class: "eixo" });
  });
  const banda = iw / d.categorias.length;
  const grupo = d.empilhado ? 1 : d.series.length;
  const bw = Math.min(56, (banda * 0.72) / grupo);
  const passoRotulo = Math.max(1, Math.ceil(d.categorias.length / Math.floor(iw / (girar ? 16 : 52))));
  d.categorias.forEach((cat, i) => {
    const cx = m.l + banda * i + banda / 2;
    let acumulado = 0;
    d.series.forEach((s, j) => {
      const v = s.valores[i] || 0;
      const x = d.empilhado ? cx - bw / 2 : cx - (bw * grupo) / 2 + j * bw;
      const y0 = d.empilhado ? y(acumulado + v) : y(v);
      const h = d.empilhado ? y(acumulado) - y(acumulado + v) : y(0) - y(v);
      const topo = !d.empilhado || j === d.series.length - 1 || d.series.slice(j + 1).every((z) => !z.valores[i]);
      const p = el("path", {
        d: topo ? barra(x + 1, y0, bw - 2, Math.max(0, h - (d.empilhado && j ? 2 : 0)), "cima")
          : `M${x + 1},${y0}h${bw - 2}v${Math.max(0, h - (j ? 2 : 0))}h${-(bw - 2)}Z`,
        fill: s.neutra ? CINZA_NEUTRO : CORES[j % CORES.length],
        class: s.neutra ? "marca coluna neutra" : "marca coluna", ...(s.neutra ? {} : { tabindex: 0 }),
        style: `--atraso:${i * 40 + j * 20}ms`,
      }, svg);
      if (!s.neutra) comDica(p, () => `<b>${cat}</b>` + d.series.map((z, k) => z.neutra ? "" : linhaDica(CORES[k % CORES.length], z.nome, fmt(z.valores[i], formato))).join(""));
      acumulado += v;
    });
    if (i % passoRotulo === 0) {
      const t = texto(svg, cx, H - m.b + 18, encurtar(cat, 14), { "text-anchor": girar ? "end" : "middle", class: "eixo" });
      if (girar) t.setAttribute("transform", `rotate(-40 ${cx} ${H - m.b + 18})`);
    }
    // rótulo direto: só com uma série (ou total do empilhado) e poucas colunas
    if (d.categorias.length <= 14 && (d.series.length === 1 || d.empilhado) && formato !== "porcentagem") {
      texto(svg, cx, y(totais[i]) - 6, fmt(totais[i], formato), { "text-anchor": "middle", class: "rotulo-valor" });
    }
  });
  el("line", { x1: m.l, x2: W - m.r, y1: y(0), y2: y(0), class: "eixo-base" }, svg);
  legenda(alvo, d.series.filter((s) => !s.neutra).map((s) => s.nome));
}

// ---------------------------------------------------------------- barras (horizontais)

export function barras(alvo: HTMLElement, d: DadosCategorias, titulo: string): void {
  const W = Math.max(320, alvo.clientWidth);
  const grupo = d.series.length;
  const alturaGrupo = grupo === 1 ? 30 : grupo * 13 + 14;
  const H = d.categorias.length * alturaGrupo + 30;
  const rotW = Math.min(W * 0.42, 250);
  const m = { t: 10, r: 56, b: 20, l: rotW + 10 };
  const svg = novoSvg(alvo, W, H, titulo);
  const formato = d.formato ?? "inteiro";
  const max = Math.max(...d.series.flatMap((s) => s.valores), d.referencia ?? 0);
  const esc = escala(max);
  const iw = W - m.l - m.r;
  const x = (v: number) => m.l + (v / esc.max) * iw;
  const grade = el("g", { class: "grade" }, svg);
  esc.passos.forEach((p) => {
    el("line", { x1: x(p), x2: x(p), y1: m.t, y2: H - m.b }, grade);
    texto(grade, x(p), H - 4, fmt(p, formato), { "text-anchor": "middle", class: "eixo" });
  });
  if (d.referencia) {
    el("line", { x1: x(d.referencia), x2: x(d.referencia), y1: m.t, y2: H - m.b, class: "referencia" }, svg);
  }
  const bh = grupo === 1 ? 20 : 11;
  d.categorias.forEach((cat, i) => {
    const y0 = m.t + i * alturaGrupo + (alturaGrupo - bh * grupo - (grupo - 1) * 2) / 2;
    const rot = texto(svg, rotW, y0 + (bh * grupo) / 2 + 4, encurtar(cat, Math.floor(rotW / 6.6)), { "text-anchor": "end", class: "rotulo-cat" });
    const titulo = el("title", {}, rot); titulo.textContent = cat;
    d.series.forEach((s, j) => {
      const v = s.valores[i] || 0;
      const yy = y0 + j * (bh + 2);
      const p = el("path", {
        d: barra(m.l, yy, x(v) - m.l, bh, "direita"), fill: CORES[j % CORES.length],
        class: "marca barra-h", tabindex: 0, style: `--atraso:${i * 35}ms`,
      }, svg);
      comDica(p, () => `<b>${cat}</b>` + d.series.map((z, k) => linhaDica(CORES[k % CORES.length], z.nome, fmt(z.valores[i], formato))).join(""));
      texto(svg, x(v) + 6, yy + bh / 2 + 4, fmt(v, formato), { class: "rotulo-valor" });
    });
  });
  legenda(alvo, d.series.map((s) => s.nome));
}

// ---------------------------------------------------------------- linhas

export function linhas(alvo: HTMLElement, d: DadosCategorias, titulo: string): void {
  const W = Math.max(320, alvo.clientWidth), H = 320;
  const m = { t: 20, r: 20, b: 34, l: 48 };
  const svg = novoSvg(alvo, W, H, titulo);
  const formato = d.formato ?? "inteiro";
  const esc = escala(Math.max(...d.series.flatMap((s) => s.valores)));
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const n = d.categorias.length;
  const x = (i: number) => m.l + (n === 1 ? iw / 2 : (i / (n - 1)) * iw);
  const y = (v: number) => m.t + ih - (v / esc.max) * ih;
  const grade = el("g", { class: "grade" }, svg);
  esc.passos.forEach((p) => {
    el("line", { x1: m.l, x2: W - m.r, y1: y(p), y2: y(p) }, grade);
    texto(grade, m.l - 8, y(p) + 4, fmt(p, formato), { "text-anchor": "end", class: "eixo" });
  });
  const passoRotulo = Math.max(1, Math.ceil(n / Math.floor(iw / 70)));
  d.categorias.forEach((c, i) => {
    if (i % passoRotulo === 0) texto(svg, x(i), H - 12, c, { "text-anchor": "middle", class: "eixo" });
  });
  d.series.forEach((s, j) => {
    const caminho = s.valores.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    el("path", { d: caminho, fill: "none", stroke: CORES[j % CORES.length], "stroke-width": 2, class: "linha", pathLength: 1 }, svg);
    if (n <= 16) s.valores.forEach((v, i) => el("circle", { cx: x(i), cy: y(v), r: 4, fill: CORES[j % CORES.length], stroke: "#fff", "stroke-width": 2, class: "ponto" }, svg));
    if (d.series.length <= 4) {
      const ult = s.valores.length - 1;
      texto(svg, x(ult) - 4, y(s.valores[ult]) - 8, fmt(s.valores[ult], formato), { "text-anchor": "end", class: "rotulo-valor" });
    }
  });
  // cursor vertical + dica
  const cursor = el("line", { y1: m.t, y2: H - m.b, class: "cursor", opacity: 0 }, svg);
  const area = el("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent" }, svg);
  area.addEventListener("mousemove", (e) => {
    const r = svg.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    const i = Math.max(0, Math.min(n - 1, Math.round(((px - m.l) / iw) * (n - 1))));
    cursor.setAttribute("x1", String(x(i))); cursor.setAttribute("x2", String(x(i))); cursor.setAttribute("opacity", "1");
    mostrarDica(e, `<b>${d.categorias[i]}</b>` + d.series.map((s, k) => linhaDica(CORES[k % CORES.length], s.nome, fmt(s.valores[i], formato))).join(""));
  });
  area.addEventListener("mouseleave", () => { cursor.setAttribute("opacity", "0"); esconderDica(); });
  el("line", { x1: m.l, x2: W - m.r, y1: y(0), y2: y(0), class: "eixo-base" }, svg);
  legenda(alvo, d.series.map((s) => s.nome));
}

// ---------------------------------------------------------------- pirâmide etária

export function piramide(alvo: HTMLElement, d: DadosPiramide, titulo: string): void {
  const W = Math.max(320, alvo.clientWidth), linhaH = 22, H = d.faixas.length * linhaH + 50;
  const meio = W / 2, centro = 26;
  const svg = novoSvg(alvo, W, H, titulo);
  const max = Math.max(...d.esquerda.valores, ...d.direita.valores);
  const larg = meio - centro - 44;
  const s = (v: number) => (v / max) * larg;
  texto(svg, meio - centro - 4, 14, d.esquerda.nome, { "text-anchor": "end", class: "rotulo-serie" });
  texto(svg, meio + centro + 4, 14, d.direita.nome, { class: "rotulo-serie" });
  d.faixas.forEach((f, i) => {
    const yy = 26 + (d.faixas.length - 1 - i) * linhaH;
    texto(svg, meio, yy + 14, f, { "text-anchor": "middle", class: "eixo" });
    const ve = d.esquerda.valores[i], vd = d.direita.valores[i];
    const espelho = el("g", { transform: `translate(${meio - centro}) scale(-1,1)` }, svg);
    const pe = el("path", {
      d: barra(0, yy + 2, s(ve), linhaH - 4, "direita"), fill: CORES[1], class: "marca barra-h",
      tabindex: 0, style: `--atraso:${i * 30}ms`,
    }, espelho);
    const pd = el("path", {
      d: barra(meio + centro, yy + 2, s(vd), linhaH - 4, "direita"), fill: CORES[0], class: "marca barra-h",
      tabindex: 0, style: `--atraso:${i * 30}ms`,
    }, svg);
    const html = () => `<b>${f} anos</b>` + linhaDica(CORES[1], d.esquerda.nome, fmt(ve)) + linhaDica(CORES[0], d.direita.nome, fmt(vd));
    comDica(pe, html); comDica(pd, html);
    if (ve) texto(svg, meio - centro - s(ve) - 5, yy + 15, fmt(ve), { "text-anchor": "end", class: "rotulo-valor pequeno" });
    if (vd) texto(svg, meio + centro + s(vd) + 5, yy + 15, fmt(vd), { class: "rotulo-valor pequeno" });
  });
  texto(svg, meio, H - 4, "idade", { "text-anchor": "middle", class: "eixo" });
}

// ---------------------------------------------------------------- funil

export function funil(alvo: HTMLElement, d: DadosFunil, titulo: string): void {
  const W = Math.max(320, alvo.clientWidth), etapaH = 64, H = d.etapas.length * etapaH;
  const svg = novoSvg(alvo, W, H, titulo);
  const max = d.etapas[0]?.valor || 1;
  const area = W - 220;
  d.etapas.forEach((e, i) => {
    const w = Math.max(4, (e.valor / max) * area);
    const x = 220 + (area - w) / 2, yy = i * etapaH + 8;
    const p = el("rect", {
      x, y: yy, width: w, height: etapaH - 22, rx: 4, fill: CORES[0], "fill-opacity": 1 - i * 0.17,
      class: "marca funil-etapa", tabindex: 0, style: `--atraso:${i * 120}ms`,
    }, svg);
    const pct = Math.round((100 * e.valor) / max);
    const conv = i ? Math.round((100 * e.valor) / (d.etapas[i - 1].valor || 1)) : 100;
    comDica(p, () => `<b>${e.rotulo}</b>${linhaDica(CORES[0], "Total", fmt(e.valor))}${i ? linhaDica(CORES[1], "da etapa anterior", `${conv}%`) : ""}`);
    texto(svg, 0, yy + 18, e.rotulo, { class: "rotulo-cat forte" });
    texto(svg, 0, yy + 36, i ? `${pct}% do total · ${conv}% da etapa anterior` : "100%", { class: "eixo" });
    texto(svg, x + w / 2, yy + (etapaH - 22) / 2 + 5, fmt(e.valor), { "text-anchor": "middle", class: "rotulo-dentro" });
  });
}

// ---------------------------------------------------------------- mapa de calor

export function heatmap(alvo: HTMLElement, d: DadosHeatmap, titulo: string): void {
  const W = Math.max(320, alvo.clientWidth);
  const rotW = Math.min(200, Math.max(...d.linhas.map((l) => l.length)) * 6.6 + 12);
  const topo = Math.min(130, Math.max(...d.colunas.map((c) => c.length)) * 5.5 + 16);
  const cw = (W - rotW - 8) / d.colunas.length;
  const ch = Math.min(34, Math.max(18, cw * 0.8));
  const H = topo + d.linhas.length * ch + 6;
  const svg = novoSvg(alvo, W, H, titulo);
  const max = Math.max(1, ...d.valores.flat().filter((v): v is number => v !== null));
  const girar = Math.max(...d.colunas.map((c) => Math.min(22, c.length))) * 6.2 > cw;
  d.colunas.forEach((c, j) => {
    const cx = rotW + j * cw + cw / 2;
    const t = texto(svg, cx, topo - 6, encurtar(c, 22), { class: "eixo", "text-anchor": girar ? "start" : "middle" });
    if (girar) t.setAttribute("transform", `rotate(-50 ${cx} ${topo - 6})`);
  });
  d.linhas.forEach((l, i) => {
    texto(svg, rotW - 8, topo + i * ch + ch / 2 + 4, encurtar(l, 30), { "text-anchor": "end", class: "rotulo-cat" });
    d.colunas.forEach((c, j) => {
      const v = d.valores[i][j];
      const nivel = v === null ? -1 : Math.min(RAMPA.length - 1, Math.floor((v / max) * (RAMPA.length - 0.001)));
      const r = el("rect", {
        x: rotW + j * cw + 1, y: topo + i * ch + 1, width: cw - 2, height: ch - 2, rx: 3,
        fill: v === null ? "#f1f1ef" : v === 0 ? "#f7f9fa" : RAMPA[nivel], class: "marca celula",
        style: `--atraso:${(i + j) * 12}ms`, tabindex: v === null ? -1 : 0,
      }, svg);
      if (v !== null) comDica(r, () => `<b>${l}</b><br>${c}${linhaDica(RAMPA[5], "Total", fmt(v))}`);
      if (v && cw > 34) texto(svg, rotW + j * cw + cw / 2, topo + i * ch + ch / 2 + 4, fmt(v), {
        "text-anchor": "middle", class: nivel >= 4 ? "rotulo-dentro pequeno" : "rotulo-valor pequeno",
      });
    });
  });
}

// ---------------------------------------------------------------- sankey

export function sankey(alvo: HTMLElement, d: DadosSankey, titulo: string): void {
  const W = Math.max(520, alvo.clientWidth), H = 600;
  const svg = novoSvg(alvo, W, H, titulo);
  // camada de cada nó = maior distância a partir de uma origem
  const camada = new Map<string, number>(d.nos.map((n) => [n, 0]));
  for (let k = 0; k < d.nos.length; k++) {
    d.links.forEach((l) => camada.set(l.para, Math.max(camada.get(l.para)!, camada.get(l.de)! + 1)));
  }
  const nCamadas = Math.max(...camada.values()) + 1;
  const entrada = new Map<string, number>(), saida = new Map<string, number>();
  d.links.forEach((l) => {
    saida.set(l.de, (saida.get(l.de) ?? 0) + l.valor);
    entrada.set(l.para, (entrada.get(l.para) ?? 0) + l.valor);
  });
  const valor = (n: string) => Math.max(entrada.get(n) ?? 0, saida.get(n) ?? 0);
  const porCamada: string[][] = Array.from({ length: nCamadas }, () => []);
  d.nos.forEach((n) => porCamada[camada.get(n)!].push(n));
  const pad = 34, nw = 14, mTopo = 30, mBase = 10;
  const totalMax = Math.max(...porCamada.map((c) => c.reduce((s, n) => s + valor(n), 0)));
  const maxNos = Math.max(...porCamada.map((c) => c.length));
  // escala comum, com altura mínima para nós pequenos continuarem visíveis
  const k = (H - mTopo - mBase - pad * (maxNos - 1)) / totalMax;
  const altura = (n: string) => Math.max(3, valor(n) * k);
  const pos = new Map<string, { x: number; y: number; h: number }>();
  const xPasso = (W - nw - 170) / Math.max(1, nCamadas - 1);
  porCamada.forEach((c, i) => {
    const alturaTotal = c.reduce((s, n) => s + altura(n), 0) + pad * (c.length - 1);
    let yy = mTopo + (H - mTopo - mBase - alturaTotal) / 2;
    c.forEach((n) => { pos.set(n, { x: 4 + i * xPasso, y: yy, h: altura(n) }); yy += altura(n) + pad; });
  });
  const corNo = (n: string) => {
    if (/efetiv|contratad/i.test(n)) return CORES[2];
    if (/estágio/i.test(n)) return CORES[3];
    if (/não|somente|outros|saíram|conclu|andamento|ainda/i.test(n)) return "#9aa5ad";
    if (/aprendiz/i.test(n)) return CORES[1];
    return CORES[0];
  };
  const usadoSaida = new Map<string, number>(), usadoEntrada = new Map<string, number>();
  const ordenados = [...d.links].sort((a, b) => pos.get(a.para)!.y - pos.get(b.para)!.y);
  const gLinks = el("g", {}, svg);
  ordenados.forEach((l, i) => {
    const a = pos.get(l.de)!, b = pos.get(l.para)!;
    const ka = a.h / (valor(l.de) || 1), kb = b.h / (valor(l.para) || 1);
    const ha = l.valor * ka, hb = l.valor * kb;
    const ya = a.y + (usadoSaida.get(l.de) ?? 0), yb = b.y + (usadoEntrada.get(l.para) ?? 0);
    usadoSaida.set(l.de, (usadoSaida.get(l.de) ?? 0) + ha);
    usadoEntrada.set(l.para, (usadoEntrada.get(l.para) ?? 0) + hb);
    const x0 = a.x + nw, x1 = b.x, xm = (x0 + x1) / 2;
    const p = el("path", {
      d: `M${x0},${ya}C${xm},${ya} ${xm},${yb} ${x1},${yb}L${x1},${yb + hb}C${xm},${yb + hb} ${xm},${ya + ha} ${x0},${ya + ha}Z`,
      fill: corNo(l.para), class: "fluxo", tabindex: 0, style: `--atraso:${200 + i * 60}ms`,
    }, gLinks);
    comDica(p, () => `<b>${l.de} → ${l.para}</b>${linhaDica(corNo(l.para), "Jovens", fmt(l.valor))}`);
  });
  d.nos.forEach((n, i) => {
    const p = pos.get(n)!;
    const r = el("rect", { x: p.x, y: p.y, width: nw, height: p.h, rx: 2, fill: corNo(n), class: "marca no-sankey", style: `--atraso:${i * 50}ms` }, svg);
    comDica(r, () => `<b>${n}</b>${linhaDica(corNo(n), "Jovens", fmt(valor(n)))}`);
    // última coluna: rótulo à direita do nó; demais: rótulo acima do nó (não cobre os fluxos)
    const ultima = camada.get(n) === nCamadas - 1;
    const t = ultima
      ? texto(svg, p.x + nw + 6, p.y + p.h / 2 + 4, "", { class: "rotulo-cat forte" })
      : texto(svg, p.x, p.y - 7, "", { class: "rotulo-cat forte" });
    t.innerHTML = `${n} <tspan class="eixo" font-weight="400">${fmt(valor(n))}</tspan>`;
    t.setAttribute("paint-order", "stroke");
  });
}

// ---------------------------------------------------------------- mapa de bolhas

// Fundo: blocos de mapa (Esri World Street Map, sem chave de API), na projeção de
// Mercator, como no Google Maps. O zoom inicial enquadra todos os pontos; depois
// dá para aproximar (Ctrl + rolagem, duplo clique, botões ou pinça) e arrastar.
const BLOCOS = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}";
const mercX = (lon: number) => (lon + 180) / 360;
const mercY = (lat: number) => {
  const f = (lat * Math.PI) / 180;
  return (1 - Math.log(Math.tan(f) + 1 / Math.cos(f)) / Math.PI) / 2;
};

export function mapa(alvo: HTMLElement, d: DadosMapa, titulo: string): void {
  alvo.innerHTML = "";
  const wrap = document.createElement("div");
  wrap.className = "mapa-wrap";
  alvo.appendChild(wrap);
  const areaMapa = document.createElement("div");
  areaMapa.className = "mapa-area";
  const lista = document.createElement("ol");
  lista.className = "mapa-lista";
  wrap.append(areaMapa, lista);
  d.tabela.slice(0, 10).forEach(([nome, v]) => {
    const li = document.createElement("li");
    li.innerHTML = `<span>${nome}</span><b>${fmt(v)}</b>`;
    lista.appendChild(li);
  });

  requestAnimationFrame(() => {
    const W = Math.max(300, areaMapa.clientWidth || alvo.clientWidth * 0.62), H = 420;
    // estilos essenciais embutidos: o mapa não quebra se o CSS estiver desatualizado no cache
    areaMapa.style.cssText = `position:relative;overflow:hidden;border-radius:12px;height:${H}px`;
    const pts = d.pontos;
    if (!pts.length) {
      const svg = novoSvg(areaMapa, W, H, titulo);
      texto(svg, W / 2, H / 2, "Sem localização cadastrada", { "text-anchor": "middle", class: "eixo" });
      return;
    }
    const max = Math.max(...pts.map((p) => p.valor));
    const ordem = [...pts].sort((a, b) => b.valor - a.valor);

    // enquadramento inicial: todos os pontos + margem para as bolhas e os rótulos
    const folga = 0.004, margem = 48;
    const x0 = mercX(Math.min(...pts.map((p) => p.lon)) - folga), x1 = mercX(Math.max(...pts.map((p) => p.lon)) + folga);
    const y0 = mercY(Math.max(...pts.map((p) => p.lat)) + folga), y1 = mercY(Math.min(...pts.map((p) => p.lat)) - folga);
    const esc0 = Math.min((W - 2 * margem) / Math.max(x1 - x0, 1e-6), (H - 2 * margem) / Math.max(y1 - y0, 1e-6), 256 * 2 ** 15);
    const inicio = { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, esc: esc0 };
    const v = { ...inicio };
    const escMin = esc0 / 2, escMax = 256 * 2 ** 17;

    const fundo = document.createElement("div");
    fundo.className = "mapa-blocos";
    fundo.setAttribute("aria-hidden", "true");
    fundo.style.cssText = "position:absolute;inset:0;z-index:0;pointer-events:none";
    const blocos = new Map<string, HTMLImageElement>();
    let limpeza = 0;

    const svg = novoSvg(areaMapa, W, H, titulo);
    svg.style.cssText += ";position:relative;z-index:1";
    areaMapa.prepend(fundo);

    const origem = () => ({ ox: v.cx - W / 2 / v.esc, oy: v.cy - H / 2 / v.esc });

    const desenharBlocos = () => {
      const { ox, oy } = origem();
      const z = Math.min(18, Math.max(1, Math.ceil(Math.log2(v.esc / 256))));
      const n = 2 ** z;
      for (let tx = Math.floor(ox * n); tx <= Math.floor((ox + W / v.esc) * n); tx++) {
        for (let ty = Math.max(0, Math.floor(oy * n)); ty <= Math.min(n - 1, Math.floor((oy + H / v.esc) * n)); ty++) {
          const k = `${z}/${tx}/${ty}`;
          if (blocos.has(k)) continue;
          const img = document.createElement("img");
          img.alt = "";
          img.decoding = "async";
          img.draggable = false;
          img.dataset.z = String(z); img.dataset.x = String(tx); img.dataset.y = String(ty);
          img.src = BLOCOS.replace("{z}", String(z)).replace("{x}", String(tx)).replace("{y}", String(ty));
          blocos.set(k, img);
          fundo.appendChild(img);
        }
      }
      // reposiciona tudo; blocos de outro zoom ficam por baixo até os novos carregarem
      blocos.forEach((img) => {
        const bz = Number(img.dataset.z), bn = 2 ** bz, lado = v.esc / bn;
        img.style.cssText = `position:absolute;max-width:none;left:${(Number(img.dataset.x) / bn - ox) * v.esc}px;` +
          `top:${(Number(img.dataset.y) / bn - oy) * v.esc}px;width:${lado + 0.5}px;height:${lado + 0.5}px;z-index:${bz === z ? 1 : 0}`;
      });
      window.clearTimeout(limpeza);
      limpeza = window.setTimeout(() => {
        blocos.forEach((img, k) => {
          const r = img.getBoundingClientRect(), a = fundo.getBoundingClientRect();
          const fora = r.right < a.left || r.left > a.right || r.bottom < a.top || r.top > a.bottom;
          if (Number(img.dataset.z) !== z || fora) { img.remove(); blocos.delete(k); }
        });
      }, 900);
    };

    const desenharPontos = () => {
      svg.replaceChildren();
      const { ox, oy } = origem();
      const px = (p: Ponto) => (mercX(p.lon) - ox) * v.esc;
      const py = (p: Ponto) => (mercY(p.lat) - oy) * v.esc;
      const fator = Math.min(1.8, (v.esc / esc0) ** 0.2);
      const raio = (val: number) => Math.max(4, Math.sqrt(val / max) * 34 * fator);
      ordem.forEach((p, i) => {
        const c = el("circle", {
          cx: px(p), cy: py(p), r: raio(p.valor), fill: CORES[i === 0 ? 1 : 0], "fill-opacity": 0.75,
          stroke: "#fff", "stroke-width": 2, class: "marca bolha", tabindex: 0,
        }, svg);
        comDica(c, () => `<b>${p.nome}</b>${linhaDica(CORES[i === 0 ? 1 : 0], d.unidade, fmt(p.valor))}`);
      });
      // rótulos diretos nas maiores bolhas que couberem sem sobrepor (mais rótulos quanto maior o zoom)
      const ocupados: [number, number][] = [];
      ordem.slice(0, Math.round(14 * Math.max(1, v.esc / esc0))).forEach((p) => {
        const x = px(p), y = py(p) - raio(p.valor) - 5;
        if (x < 0 || x > W || y < 10 || y > H) return;
        if (ocupados.some(([a, b]) => Math.abs(a - x) < 80 && Math.abs(b - y) < 16)) return;
        ocupados.push([x, y]);
        texto(svg, x, y, p.nome, { "text-anchor": "middle", class: "rotulo-mapa" });
      });
    };

    let pedido = 0;
    const render = () => {
      cancelAnimationFrame(pedido);
      pedido = requestAnimationFrame(() => { desenharBlocos(); desenharPontos(); });
    };

    // zoom mantendo fixo o ponto sob o cursor (sx, sy em px da área do mapa)
    const zoomEm = (sx: number, sy: number, fatorZoom: number) => {
      const { ox, oy } = origem();
      const mx = ox + sx / v.esc, my = oy + sy / v.esc;
      v.esc = Math.min(escMax, Math.max(escMin, v.esc * fatorZoom));
      v.cx = mx - (sx - W / 2) / v.esc;
      v.cy = my - (sy - H / 2) / v.esc;
      render();
    };
    const local = (ev: { clientX: number; clientY: number }) => {
      const r = areaMapa.getBoundingClientRect();
      return [ev.clientX - r.left, ev.clientY - r.top] as const;
    };

    // aviso "Ctrl + rolagem", como no Google Maps, para não sequestrar a rolagem da página
    const aviso = document.createElement("div");
    aviso.className = "mapa-aviso";
    aviso.textContent = /Mac/i.test(navigator.platform) ? "Use ⌘ + rolagem para aproximar o mapa" : "Use Ctrl + rolagem para aproximar o mapa";
    aviso.style.cssText = "position:absolute;inset:0;z-index:3;display:grid;place-items:center;pointer-events:none;opacity:0";
    let avisoT = 0;
    areaMapa.addEventListener("wheel", (ev) => {
      if (!(ev.ctrlKey || ev.metaKey)) {
        aviso.style.opacity = "1";
        window.clearTimeout(avisoT);
        avisoT = window.setTimeout(() => { aviso.style.opacity = "0"; }, 1200);
        return;
      }
      ev.preventDefault();
      const [sx, sy] = local(ev);
      zoomEm(sx, sy, Math.exp(-ev.deltaY * 0.0025));
    }, { passive: false });
    areaMapa.addEventListener("dblclick", (ev) => { const [sx, sy] = local(ev); zoomEm(sx, sy, 2); });

    // arrastar (mouse / caneta) e pinça (dois dedos)
    const toques = new Map<number, { x: number; y: number }>();
    let arrastando: { x: number; y: number } | null = null;
    areaMapa.addEventListener("pointerdown", (ev) => {
      if ((ev.target as Element).closest("button, a")) return;
      if (ev.pointerType === "touch") { toques.set(ev.pointerId, { x: ev.clientX, y: ev.clientY }); return; }
      if (ev.button !== 0) return;
      arrastando = { x: ev.clientX, y: ev.clientY };
      areaMapa.setPointerCapture(ev.pointerId);
      areaMapa.classList.add("arrastando");
    });
    areaMapa.addEventListener("pointermove", (ev) => {
      if (ev.pointerType === "touch") {
        if (!toques.has(ev.pointerId)) return;
        const antes = [...toques.values()];
        toques.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
        if (toques.size !== 2) return;
        const depois = [...toques.values()];
        const dist = (a: typeof antes) => Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y) || 1;
        const meio = (a: typeof antes) => ({ x: (a[0].x + a[1].x) / 2, y: (a[0].y + a[1].y) / 2 });
        const m0 = meio(antes), m1 = meio(depois);
        v.cx -= (m1.x - m0.x) / v.esc; v.cy -= (m1.y - m0.y) / v.esc;
        const [sx, sy] = local({ clientX: m1.x, clientY: m1.y });
        zoomEm(sx, sy, dist(depois) / dist(antes));
        return;
      }
      if (!arrastando) return;
      v.cx -= (ev.clientX - arrastando.x) / v.esc;
      v.cy -= (ev.clientY - arrastando.y) / v.esc;
      arrastando = { x: ev.clientX, y: ev.clientY };
      render();
    });
    const soltar = (ev: PointerEvent) => {
      toques.delete(ev.pointerId);
      if (ev.pointerType !== "touch") { arrastando = null; areaMapa.classList.remove("arrastando"); }
    };
    areaMapa.addEventListener("pointerup", soltar);
    areaMapa.addEventListener("pointercancel", soltar);

    // botões de zoom
    const ctrl = document.createElement("div");
    ctrl.className = "mapa-zoom";
    ctrl.style.cssText = "position:absolute;top:10px;right:10px;z-index:4;display:flex;flex-direction:column;gap:4px";
    const botao = (rotulo: string, aria: string, acao: () => void) => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = rotulo; b.title = aria; b.setAttribute("aria-label", aria);
      b.addEventListener("click", acao);
      ctrl.appendChild(b);
    };
    botao("+", "Aproximar", () => zoomEm(W / 2, H / 2, 2));
    botao("−", "Afastar", () => zoomEm(W / 2, H / 2, 0.5));
    botao("⟲", "Voltar ao enquadramento inicial", () => { Object.assign(v, inicio); render(); });

    const credito = document.createElement("div");
    credito.className = "mapa-credito";
    credito.style.cssText = "position:absolute;right:6px;bottom:5px;z-index:4";
    credito.innerHTML = `Posição = centro aproximado do bairro · Mapa © <a href="https://www.esri.com" target="_blank" rel="noopener noreferrer">Esri</a>, HERE, Garmin, © OpenStreetMap`;
    areaMapa.append(aviso, ctrl, credito);
    desenharBlocos(); desenharPontos();
  });
}

// ---------------------------------------------------------------- número único

export function numero(alvo: HTMLElement, d: DadosNumero): void {
  alvo.innerHTML = `<div class="numero-unico"><span class="numero-valor" data-alvo="${d.valor}">0</span>` +
    `<span class="numero-rotulo">${d.rotulo}</span></div>`;
}

// ---------------------------------------------------------------- lista (número + nomes)

export function lista(alvo: HTMLElement, d: DadosLista): void {
  alvo.innerHTML = "";
  const topo = document.createElement("div");
  topo.className = "lista-topo";
  topo.innerHTML = `<span class="lista-numero" data-alvo="${d.total}">0</span><span class="lista-rotulo">${d.rotulo}</span>`;
  const ol = document.createElement("ol");
  ol.className = "lista-rolavel";
  ol.tabIndex = 0;
  ol.setAttribute("aria-label", d.rotulo);
  d.itens.forEach((nome) => {
    const li = document.createElement("li");
    li.textContent = nome;
    ol.appendChild(li);
  });
  alvo.append(topo, ol);
}

// ---------------------------------------------------------------- linha do tempo

export function linhaDoTempo(alvo: HTMLElement, itens: Edicao[]): void {
  alvo.innerHTML = "";
  const trilho = document.createElement("div");
  trilho.className = "trilho";
  const df = (s: string | null) => s ? new Date(`${s}T12:00:00`).toLocaleDateString("pt-BR", { day: "2-digit", month: "short", year: "numeric" }) : "—";
  itens.forEach((e, i) => {
    const c = document.createElement("article");
    c.className = `marco ${e.tipo === "Ciclo Básico" ? "cb" : "ferias"}`;
    c.style.setProperty("--atraso", `${i * 60}ms`);
    c.innerHTML = `<div class="marco-ponto"></div>
      <div class="marco-rotulo">${e.rotulo}</div><div class="marco-tipo">${e.tipo}</div>
      <dl><dt>Inscrições</dt><dd>${df(e.inscricoes)}</dd><dt>Aulas</dt><dd>${df(e.ini)} – ${df(e.fim)}</dd>
      <dt>Turmas</dt><dd>${e.turmas}</dd></dl>
      <ul class="chips">${e.cursos.map((n) => `<li>${n}</li>`).join("")}</ul>`;
    trilho.appendChild(c);
  });
  alvo.appendChild(trilho);
}

// ---------------------------------------------------------------- tabela (acessibilidade / relatório)

export function paraTabela(s: Secao, dados: unknown): { cab: string[]; linhas: (string | number)[][] } | null {
  switch (s.tipo) {
    case "colunas": case "barras": case "linhas": {
      const d = dados as DadosCategorias;
      return { cab: ["", ...d.series.map((x) => x.nome)], linhas: d.categorias.map((c, i) => [c, ...d.series.map((x) => fmt(x.valores[i], d.formato))]) };
    }
    case "piramide": {
      const d = dados as DadosPiramide;
      return { cab: ["Idade", d.esquerda.nome, d.direita.nome], linhas: d.faixas.map((f, i) => [f, fmt(d.esquerda.valores[i]), fmt(d.direita.valores[i])]) };
    }
    case "funil": {
      const d = dados as DadosFunil;
      const t = d.etapas[0]?.valor || 1;
      return { cab: ["Etapa", "Total", "% do início"], linhas: d.etapas.map((e) => [e.rotulo, fmt(e.valor), `${Math.round((100 * e.valor) / t)}%`]) };
    }
    case "heatmap": {
      const d = dados as DadosHeatmap;
      return { cab: ["", ...d.colunas], linhas: d.linhas.map((l, i) => [l, ...d.valores[i].map((v) => fmt(v))]) };
    }
    case "sankey": {
      const d = dados as DadosSankey;
      return { cab: ["De", "Para", "Jovens"], linhas: d.links.map((l) => [l.de, l.para, fmt(l.valor)]) };
    }
    case "mapa": {
      const d = dados as DadosMapa;
      return { cab: ["Bairro", d.unidade], linhas: d.tabela.map(([n, v]) => [n, fmt(v)]) };
    }
    case "numero": {
      const d = dados as DadosNumero;
      return { cab: ["Indicador", "Valor"], linhas: [[d.rotulo, fmt(d.valor)]] };
    }
    case "lista": {
      const d = dados as DadosLista;
      return { cab: ["Curso"], linhas: d.itens.map((n) => [n]) };
    }
    case "linha_do_tempo": {
      const d = dados as Edicao[];
      return { cab: ["Edição", "Tipo", "Inscrições", "Aulas", "Turmas", "Cursos"], linhas: d.map((e) => [e.rotulo, e.tipo, e.inscricoes, `${e.ini ?? "—"} a ${e.fim ?? "—"}`, e.turmas, e.cursos.join(", ")]) };
    }
    case "kpis": {
      const d = dados as Kpi[];
      return { cab: ["Indicador", "Valor", "Detalhe"], linhas: d.map((k) => [k.rotulo, fmt(k.valor), k.detalhe ?? ""]) };
    }
  }
  return null;
}

export function tabelaHtml(t: { cab: string[]; linhas: (string | number)[][] }): HTMLTableElement {
  const tab = document.createElement("table");
  tab.className = "tabela";
  const esc = (v: string | number) => String(v).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]!);
  tab.innerHTML = `<thead><tr>${t.cab.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
    <tbody>${t.linhas.map((l) => `<tr>${l.map((c, i) => i ? `<td>${esc(c)}</td>` : `<th scope="row">${esc(c)}</th>`).join("")}</tr>`).join("")}</tbody>`;
  return tab;
}

// ---------------------------------------------------------------- despachante

export function desenhar(alvo: HTMLElement, s: Secao, dados: unknown): void {
  alvo.innerHTML = "";
  switch (s.tipo) {
    case "kpis": return kpis(alvo, dados as Kpi[]);
    case "colunas": return colunas(alvo, dados as DadosCategorias, s.titulo);
    case "barras": return barras(alvo, dados as DadosCategorias, s.titulo);
    case "linhas": return linhas(alvo, dados as DadosCategorias, s.titulo);
    case "piramide": return piramide(alvo, dados as DadosPiramide, s.titulo);
    case "funil": return funil(alvo, dados as DadosFunil, s.titulo);
    case "heatmap": return heatmap(alvo, dados as DadosHeatmap, s.titulo);
    case "sankey": return sankey(alvo, dados as DadosSankey, s.titulo);
    case "mapa": return mapa(alvo, dados as DadosMapa, s.titulo);
    case "linha_do_tempo": return linhaDoTempo(alvo, dados as Edicao[]);
    case "lista": return lista(alvo, dados as DadosLista);
    case "numero": return numero(alvo, dados as DadosNumero);
  }
}
