/** Short names for the shapes in schema.ts, which is generated from the backend. */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type User = Schemas["UserOut"];
export type DocumentStatus = Schemas["DocumentStatus"];
export type FileType = Schemas["FileType"];
export type ValidationStatus = Schemas["ValidationStatus"];
export type FieldState = Schemas["FieldState"];

export type FoundDocument = Schemas["FoundDocumentOut"];
/** What every list and the page of one document know. */
export type ListedDocument = Omit<FoundDocument, "matches">;
export type SimilarDocument = Schemas["SimilarDocumentOut"];
export type DocumentDetail = Schemas["DocumentDetail"];
export type DocumentPage = Schemas["PageOut"];
export type SheetPage = Schemas["SheetPageOut"];
export type DocumentEvent = Schemas["EventOut"];
export type UploadResult = Schemas["UploadResult"];
export type Job = Schemas["JobOut"];

export type Invoice = Schemas["InvoiceOut"];
export type LineItem = Schemas["LineItemOut"];
export type InvoiceField = Schemas["FieldOut_str_"];
export type Source = Schemas["SourceOut"];
export type CorrectionRequest = Schemas["CorrectionIn"];
export type Correction = Schemas["DocumentCorrectionOut"];

export type Validation = Schemas["ValidationOut"];
export type Finding = Schemas["FindingOut"];
export type FindingRule = Schemas["ValidationRule"];
export type Verification = Schemas["VerificationOut"];
export type Comparison = Schemas["ComparisonOut"];
export type DocumentComparison = Schemas["DocumentComparisonOut"];
export type Statistics = Schemas["StatisticsOut"];

export interface Page<Item> {
  items: Item[];
  page: number;
  page_size: number;
  total: number;
}
