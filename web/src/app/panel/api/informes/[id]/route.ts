import type { NextRequest } from "next/server";
import { responderInforme } from "@/lib/informes";

/** Informe oficial, en Word (por defecto) o en PDF con `?formato=pdf`. */
export async function GET(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { searchParams } = req.nextUrl;
  return responderInforme(id, {
    formato: searchParams.get("formato") === "pdf" ? "pdf" : "docx",
    revision: searchParams.get("revision") !== "false",
  });
}
