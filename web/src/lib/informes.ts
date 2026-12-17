import "server-only";

export interface ResumenCriterio {
  numero: number;
  nombre: string;
  puntaje: number;
  puntaje_maximo: number;
  porcentaje: number;
  bucket: string;
  narrativa: string;
}

export interface ResumenGlobal {
  puntaje: number;
  puntaje_maximo: number;
  porcentaje: number;
  bucket: string;
  es_parcial: boolean;
  cierre: string;
  temas_obligatorios: string[];
  temas_optativos: string[];
}

export interface ResumenInforme {
  evaluacion_id: string;
  empresa_nombre: string;
  criterios: ResumenCriterio[];
  global: ResumenGlobal;
}

// Más que el despertar del plan gratuito de Render (30-50 s), para no dar por
// caído un servicio que solo estaba dormido.
const MS_LIMITE_RESUMEN = 75_000;

function urlServicioPython(): string {
  const baseUrl = process.env.PYTHON_SERVICE_URL;
  if (!baseUrl) throw new Error("Falta configurar PYTHON_SERVICE_URL");
  return baseUrl;
}

export async function obtenerResumenInforme(evaluacionId: string): Promise<ResumenInforme | null> {
  const res = await fetch(`${urlServicioPython()}/informes/${evaluacionId}/resumen`, {
    cache: "no-store",
    signal: AbortSignal.timeout(MS_LIMITE_RESUMEN),
  });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`Error al obtener el resumen del informe (status ${res.status})`);
  return res.json();
}

export type FormatoInforme = "docx" | "pdf";

const TIPO_POR_FORMATO: Record<FormatoInforme, string> = {
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  pdf: "application/pdf",
};

/** Pide el informe al servicio y arma la respuesta de descarga para el
 * navegador. La usan el panel y la página pública. */
export async function responderInforme(
  evaluacionId: string,
  {
    formato,
    revision = false,
    preliminar = false,
  }: { formato: FormatoInforme; revision?: boolean; preliminar?: boolean }
): Promise<Response> {
  const query = `revision=${revision}&preliminar=${preliminar}&formato=${formato}`;
  const respuesta = await fetch(`${urlServicioPython()}/informes/${evaluacionId}?${query}`, {
    cache: "no-store",
  });
  const tipo = TIPO_POR_FORMATO[formato];
  if (!respuesta.ok || !respuesta.headers.get("content-type")?.startsWith(tipo)) {
    return Response.json(
      { error: "No se pudo generar el informe" },
      { status: respuesta.status === 404 ? 404 : 502 }
    );
  }

  const nombreRespaldo = `Informe-prediagnostico-empresarial${preliminar ? "-PRELIMINAR" : ""}.${formato}`;
  return new Response(await respuesta.arrayBuffer(), {
    headers: {
      "Content-Type": tipo,
      "Content-Disposition":
        respuesta.headers.get("content-disposition") ??
        `attachment; filename="${nombreRespaldo}"`,
      "Cache-Control": "no-store",
    },
  });
}

/** Igual que `obtenerResumenInforme`, pero nunca lanza — si el servicio de
 * informes no responde, se ve como "sin resultados" en vez de romper toda
 * la vista (útil en el listado del panel, donde se piden varios resúmenes
 * a la vez y uno solo no debería tumbar la página completa). */
export async function obtenerResumenInformeSeguro(
  evaluacionId: string
): Promise<ResumenInforme | null> {
  try {
    return await obtenerResumenInforme(evaluacionId);
  } catch {
    return null;
  }
}
