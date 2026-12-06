import { Fragment, type ReactNode } from 'react';

/**
 * A small Markdown renderer for assistant replies: paragraphs, headings, bullet and numbered
 * lists, tables, bold, italic and inline code. It builds React elements (never HTML strings),
 * so model output cannot inject markup. Rupee amounts are set in Geist Mono like everywhere else.
 */
export function Markdown({ text }: { text: string }) {
  return <div className="flex flex-col gap-2.5 text-[14px] leading-6">{blocks(text)}</div>;
}

const AMOUNT = /(Rs\.?\s?[\d,]+(?:\.\d+)?(?:\s?(?:k|lakh|crore))?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?%)/g;

function inline(text: string, key = ''): ReactNode[] {
  const out: ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*|_[^_\s][^_]*_)/g;
  let last = 0;
  let i = 0;
  for (const m of text.matchAll(pattern)) {
    if (m.index > last) out.push(...amounts(text.slice(last, m.index), `${key}t${i}`));
    const token = m[0];
    if (token.startsWith('**')) out.push(<strong key={`${key}b${i}`} className="font-medium">{amounts(token.slice(2, -2), `${key}b${i}`)}</strong>);
    else if (token.startsWith('`')) out.push(<code key={`${key}c${i}`} className="num rounded bg-raised px-1 text-[13px]">{token.slice(1, -1)}</code>);
    else out.push(<em key={`${key}i${i}`}>{amounts(token.slice(1, -1), `${key}i${i}`)}</em>);
    last = m.index + token.length;
    i++;
  }
  if (last < text.length) out.push(...amounts(text.slice(last), `${key}e`));
  return out;
}

function amounts(text: string, key: string): ReactNode[] {
  return text.split(AMOUNT).map((part, i) =>
    i % 2 ? (
      <span key={`${key}a${i}`} className="num">
        {part}
      </span>
    ) : (
      <Fragment key={`${key}s${i}`}>{part}</Fragment>
    ),
  );
}

const isRow = (line: string) => /^\s*\|.*\|\s*$/.test(line);
const isRule = (line: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line);
const cells = (line: string) => line.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
const numeric = (cell: string) => /^(Rs\.?\s?)?[-+]?[\d,]+(\.\d+)?%?$/.test(cell.replace(/\*\*/g, ''));

function blocks(text: string): ReactNode[] {
  const lines = text.replace(/\r/g, '').split('\n');
  const out: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i++;
      continue;
    }
    if (isRow(line) && i + 1 < lines.length && isRule(lines[i + 1])) {
      const head = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && isRow(lines[i])) rows.push(cells(lines[i++]));
      const right = head.map((_, c) => rows.length > 0 && rows.every((r) => !r[c] || numeric(r[c])));
      out.push(
        <div key={`tbl${i}`} className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full border-collapse text-[13px]">
            <thead>
              <tr className="bg-raised/60 text-left text-ink-2">
                {head.map((h, c) => (
                  <th key={c} className={`px-3 py-2 font-medium ${right[c] ? 'text-right' : ''}`}>
                    {inline(h, `h${c}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, n) => (
                <tr key={n} className="border-t border-line">
                  {head.map((_, c) => (
                    <td key={c} className={`px-3 py-2 ${right[c] ? 'num text-right' : ''}`}>
                      {inline(r[c] ?? '', `r${n}c${c}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }
    const heading = /^(#{1,4})\s+(.*)$/.exec(line);
    if (heading) {
      out.push(
        <p key={`h${i}`} className="mt-1 text-[15px] font-medium">
          {inline(heading[2], `h${i}`)}
        </p>,
      );
      i++;
      continue;
    }
    if (/^\s*([-*•]|\d+[.)])\s+/.test(line)) {
      const ordered = /^\s*\d+[.)]/.test(line);
      const items: string[] = [];
      while (i < lines.length && /^\s*([-*•]|\d+[.)])\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*([-*•]|\d+[.)])\s+/, ''));
        i++;
      }
      const List = ordered ? 'ol' : 'ul';
      out.push(
        <List key={`l${i}`} className={`flex flex-col gap-1 pl-5 ${ordered ? 'list-decimal' : 'list-disc'} marker:text-ink-3`}>
          {items.map((item, n) => (
            <li key={n}>{inline(item, `l${i}-${n}`)}</li>
          ))}
        </List>,
      );
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !isRow(lines[i]) && !/^(#{1,4})\s/.test(lines[i]) && !/^\s*([-*•]|\d+[.)])\s+/.test(lines[i])) {
      para.push(lines[i]);
      i++;
    }
    out.push(
      <p key={`p${i}`} className="whitespace-pre-wrap">
        {inline(para.join('\n'), `p${i}`)}
      </p>,
    );
  }
  return out;
}
