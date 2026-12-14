"use client";

/**
 * SOW QA form pieces: a text / multi-line field, a dropdown, a list edited
 * one item per line, and an editable table over SOW rows.
 */

import { useEffect, useState } from "react";

import { EditableTable, type Column } from "@/components/project/EditableTable";
import { fromRows, linesToList, toRows } from "@/lib/sow-qa";

export function TextField({
  label,
  value,
  onChange,
  rows,
  placeholder,
  help,
}: {
  label: string;
  value: string | undefined;
  onChange: (v: string) => void;
  rows?: number;
  placeholder?: string;
  help?: React.ReactNode;
}) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {rows ? (
        <textarea className="textarea" rows={rows} placeholder={placeholder} value={value ?? ""} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <input className="input" placeholder={placeholder} value={value ?? ""} onChange={(e) => onChange(e.target.value)} />
      )}
      {help && <span className="t-caption">{help}</span>}
    </label>
  );
}

export function NumberField({ label, value, onChange, min = 0 }: { label: string; value: number | undefined; onChange: (v: number) => void; min?: number }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      <input type="number" className="input" min={min} value={value ?? 0} onChange={(e) => onChange(Math.max(min, Number(e.target.value) || 0))} />
    </label>
  );
}

export function SelectField({ label, value, options, onChange }: { label: string; value: string; options: readonly (string | { id: string; label: string })[]; onChange: (v: string) => void }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      <select className="input" value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => {
          const id = typeof o === "string" ? o : o.id;
          return (
            <option key={id} value={id}>
              {typeof o === "string" ? o : o.label}
            </option>
          );
        })}
      </select>
    </label>
  );
}

/** A list of strings, typed one per line. Keeps the text as typed while focused so blank lines can be added. */
export function ListField({ label, items, onChange, rows = 5, help }: { label: string; items: string[] | undefined; onChange: (items: string[]) => void; rows?: number; help?: string }) {
  const joined = (items ?? []).join("\n");
  const [draft, setDraft] = useState(joined);
  const [focused, setFocused] = useState(false);
  useEffect(() => {
    if (!focused) setDraft(joined);
  }, [joined, focused]);
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      <textarea
        className="textarea"
        rows={Math.max(rows, Math.min(14, (items?.length ?? 0) + 1))}
        value={draft}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        onChange={(e) => {
          setDraft(e.target.value);
          onChange(linesToList(e.target.value));
        }}
      />
      <span className="t-caption">{help ?? "One per line."}</span>
    </label>
  );
}

export function RowsTable<T extends object>({
  title,
  caption,
  columns,
  rows,
  onChange,
  addLabel,
}: {
  title?: string;
  caption?: React.ReactNode;
  columns: Column[];
  rows: T[] | undefined;
  onChange: (rows: T[]) => void;
  addLabel?: string;
}) {
  return (
    <div className="stack" style={{ gap: 8 }}>
      {title && <h3 className="t-card-title">{title}</h3>}
      {caption && <span className="t-caption">{caption}</span>}
      <EditableTable
        columns={columns}
        rows={toRows(rows, columns)}
        onChange={(next) => onChange(fromRows<T>(next, columns, rows))}
        label={title ?? "Rows"}
        addLabel={addLabel}
      />
    </div>
  );
}
