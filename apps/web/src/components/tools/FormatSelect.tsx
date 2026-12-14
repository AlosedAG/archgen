"use client";

/** The HubSpot format picker for a Data Migration column: HubSpot's own field types, then checked single-line text. */

import { FORMATS, type FormatId } from "@/lib/data-cleaner";

export function FormatSelect({
  value,
  onChange,
  label,
  className = "input",
}: {
  value: FormatId;
  onChange: (format: FormatId) => void;
  label?: string;
  className?: string;
}) {
  const group = (g: (typeof FORMATS)[number]["group"]) =>
    FORMATS.filter((f) => f.group === g).map((f) => (
      <option key={f.id} value={f.id}>
        {f.label}
      </option>
    ));
  return (
    <select className={className} value={value} aria-label={label} onChange={(e) => onChange(e.target.value as FormatId)}>
      <optgroup label="HubSpot field types">{group("hubspot")}</optgroup>
      <optgroup label="Single-line text, checked as">{group("checked")}</optgroup>
      {group("none")}
    </select>
  );
}
