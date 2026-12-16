async function postMetadata(action, metadata) {
  const response = await fetch("/api/documents/upload?action=" + action, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(metadata),
    cache: "no-store",
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || !result) {
    throw new Error(typeof result?.detail === "string" ? result.detail : "Could not process the PDF upload.");
  }
  return result;
}

export async function uploadPdf(storage, file, docType, onStatus) {
  if (!file.size || file.size > 30 * 1024 * 1024 || !/\.pdf$/i.test(file.name)) {
    throw new Error("Select a nonempty PDF up to 30 MB.");
  }
  const metadata = { file_name: file.name, size: file.size, doc_type: docType };
  const ticket = await postMetadata("sign", metadata);
  onStatus("Uploading PDF to private storage...");
  const { error } = await storage.from(ticket.bucket).uploadToSignedUrl(
    ticket.path, ticket.token, file, { contentType: "application/pdf", upsert: false }
  );
  if (error) throw new Error("The PDF could not be stored. Please try again.");
  onStatus("Checking PDF integrity and ownership...");
  return postMetadata("complete", { ...metadata, upload_id: ticket.upload_id });
}
