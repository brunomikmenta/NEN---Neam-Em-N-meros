// Relatório para impressão / PDF: todas as seções, sem animação, com as
// tabelas sempre visíveis e todas as edições de cada gráfico por edição.

import { contar, desenhar, paraTabela, tabelaHtml } from "./graficos.js";
import type { Secao } from "./tipos.js";

function bloco(s: Secao, dados: unknown, subtitulo?: string): HTMLElement {
  const b = document.createElement("div");
  b.className = "rel-bloco";
  if (subtitulo) {
    b.classList.add("rel-edicao");  // cartão próprio para cada edição
    const h = document.createElement("h3");
    h.textContent = subtitulo;
    b.append(h);
  }
  const g = document.createElement("div");
  g.className = `grafico tipo-${s.tipo}`;
  b.append(g);
  const t = paraTabela(s, dados);
  if (t && s.tipo !== "kpis") {
    const det = document.createElement("details");
    det.open = t.linhas.length <= 25;
    det.innerHTML = `<summary>Tabela de dados (${t.linhas.length} linhas)</summary>`;
    det.append(tabelaHtml(t));
    b.append(det);
  }
  // desenha depois de inserir no documento (precisa da largura real)
  requestAnimationFrame(() => { desenhar(g, s, dados); contar(b, true); });
  return b;
}

function iniciar(): void {
  const secoes = JSON.parse(document.getElementById("dados-secoes")?.textContent ?? "[]") as Secao[];
  const raiz = document.getElementById("secoes")!;
  const indice = document.getElementById("indice");
  secoes.forEach((s, i) => {
    const sec = document.createElement("section");
    sec.className = "rel-secao visivel";
    sec.id = `r-${s.id}`;
    sec.innerHTML = `<h2><span>${i + 1}.</span> ${s.titulo}</h2>${s.subtitulo ? `<p class="secao-sub">${s.subtitulo}</p>` : ""}`;
    if (s.variantes) {
      const entradas = Object.entries(s.variantes);
      if (!entradas.length) sec.insertAdjacentHTML("beforeend", "<p class='secao-nota'>Sem dados no período.</p>");
      entradas.forEach(([k, v]) => sec.append(bloco(s, v, `Edição ${k}`)));
    } else {
      sec.append(bloco(s, s.dados));
    }
    if (s.nota) sec.insertAdjacentHTML("beforeend", `<p class="secao-nota">${s.nota}</p>`);
    raiz.append(sec);
    if (indice) indice.insertAdjacentHTML("beforeend", `<li><a href="#r-${s.id}">${s.titulo}</a></li>`);
  });
  document.getElementById("imprimir")?.addEventListener("click", () => window.print());
}

iniciar();
