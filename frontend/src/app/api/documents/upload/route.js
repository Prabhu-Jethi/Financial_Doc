import { NextResponse } from "next/server";
import { uploadDocumentToFastAPI } from "../../../../lib/server/api.js";
import { createClient } from "../../../../lib/supabase/server.js";

export const dynamic = "force-dynamic";
export const maxDuration = 60; // Allow up to 60s for LLM/PDF extraction

export async function POST(req) {
  try {
    // Layer 1/2 Security: Require authenticated Supabase session for custom document uploads
    const supabase = createClient();
    const {
      data: { user },
      error: authErr,
    } = await supabase.auth.getUser();

    if (authErr || !user) {
      return NextResponse.json(
        {
          detail: "Authentication required to upload custom documents. Please sign in or create an account.",
          auth_required: true,
        },
        {
          status: 401,
          headers: {
            "Cache-Control": "no-store, private",
          },
        }
      );
    }

    // The browser sends file bytes directly to Storage. Retain multipart for older clients.
    const action = new URL(req.url).searchParams.get("action");
    if (action !== null) {
      if (!["sign", "complete"].includes(action) ||
          !req.headers.get("content-type")?.startsWith("application/json")) {
        return NextResponse.json({ detail: "Invalid upload request." }, { status: 400 });
      }
      const metadata = await req.json().catch(() => null);
      if (!metadata) return NextResponse.json({ detail: "Invalid upload metadata." }, { status: 400 });
      const result = await uploadDocumentToFastAPI(metadata, action);
      return NextResponse.json(result, {
        status: action === "sign" ? 200 : 202,
        headers: { "Cache-Control": "no-store, private" },
      });
    }
    const formData = await req.formData();
    const file = formData.get("file");

    if (!file || typeof file === "string") {
      return NextResponse.json(
        { detail: "No file was uploaded. Please attach a valid PDF document." },
        { status: 400 }
      );
    }

    if (!file.name?.toLowerCase().endsWith(".pdf")) {
      return NextResponse.json(
        { detail: "Only PDF files are supported." },
        { status: 400 }
      );
    }

    // Default doc_type to general if not provided
    if (!formData.has("doc_type")) {
      formData.set("doc_type", "general");
    }

    const result = await uploadDocumentToFastAPI(formData);

    return NextResponse.json(result, {
      status: 200,
      headers: {
        "Cache-Control": "no-store, private",
      },
    });
  } catch (err) {
    const status = err.status || 500;
    return NextResponse.json(
      {
        detail: err.message || "An unexpected error occurred during document ingestion.",
      },
      {
        status,
        headers: {
          "Cache-Control": "no-store, private",
        },
      }
    );
  }
}

