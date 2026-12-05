// Formato das seções que o Django envia (painel/consultas.py -> _secao).

/** neutra: fatia cinza sem legenda nem dica (só completa a altura da barra). */
export interface Serie { nome: string; valores: number[]; neutra?: boolean }
export type Formato = "inteiro" | "decimal" | "porcentagem";

export interface Destaque { valor: number; rotulo: string; formato?: Formato }

export interface DadosCategorias {
  categorias: string[];
  series: Serie[];
  empilhado?: boolean;
  formato?: Formato;
  referencia?: number;
  destaque?: Destaque;
}

export interface Kpi { rotulo: string; valor: number; detalhe?: string }

export interface DadosPiramide { faixas: string[]; esquerda: Serie; direita: Serie }
export interface DadosFunil { etapas: { rotulo: string; valor: number }[] }
export interface DadosHeatmap { linhas: string[]; colunas: string[]; valores: (number | null)[][] }
export interface DadosSankey { nos: string[]; links: { de: string; para: string; valor: number }[] }
export interface Ponto { nome: string; lat: number; lon: number; valor: number }
export interface DadosMapa { pontos: Ponto[]; tabela: [string, number][]; unidade: string; total?: number }
export interface DadosNumero { valor: number; rotulo: string }
export interface DadosLista { total: number; rotulo: string; itens: string[] }
export interface Edicao {
  rotulo: string; tipo: string; inscricoes: string; ini: string | null; fim: string | null;
  turmas: number; cursos: string[];
}

export type TipoSecao =
  | "kpis" | "colunas" | "barras" | "linhas" | "piramide" | "funil"
  | "heatmap" | "sankey" | "mapa" | "linha_do_tempo" | "lista" | "numero";

export interface Secao {
  id: string;
  titulo: string;
  subtitulo: string;
  nota: string;
  tipo: TipoSecao;
  dados: unknown;
  variantes?: Record<string, unknown>;
  /** false = sem o botão "Ver tabela" */
  tabela?: boolean;
  /** texto do botão da tabela (padrão: "Ver tabela") */
  rotulo_tabela?: string;
}
