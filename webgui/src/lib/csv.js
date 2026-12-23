// SPDX-License-Identifier: 0BSD
// Spreadsheets set to French expect ';' between cells and ',' as the decimal mark.
export function toCsv(header, rows, language) {
  const french = language === 'fr';
  const separator = french ? ';' : ',';
  const cell = (value) => {
    if (value == null) return '';
    const text = typeof value === 'number' && french
      ? String(value).replace('.', ',') : String(value);
    return text.includes(separator) || /["\r\n]/.test(text)
      ? `"${text.replaceAll('"', '""')}"` : text;
  };
  return [header, ...rows].map((r) => `${r.map(cell).join(separator)}\r\n`).join('');
}

export function download(name, csv) {
  // the byte order mark makes spreadsheets read the file as UTF-8
  const url = URL.createObjectURL(new Blob(['\ufeff', csv], { type: 'text/csv' }));
  const link = Object.assign(document.createElement('a'), { href: url, download: name });
  link.click();
  URL.revokeObjectURL(url);
}
