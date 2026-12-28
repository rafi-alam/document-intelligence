import type { Metadata } from "next";

import { UploadPage } from "@/features/upload/upload-page";

export const metadata: Metadata = { title: "Upload files" };

export default function Page() {
  return <UploadPage />;
}
