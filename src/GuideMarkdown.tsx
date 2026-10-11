import type { ReactNode } from 'react';

type ListItem = { indent: number; ordered: boolean; content: string };

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).filter(Boolean).map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (part.startsWith('*') && part.endsWith('*')) return <em key={index}>{part.slice(1, -1)}</em>;
    return part;
  });
}

function listEntry(line: string): ListItem | null {
  const match = /^(\s*)([-*]|\d+\.)\s+(.+)$/.exec(line);
  return match ? { indent: match[1].length, ordered: /\d/.test(match[2][0]), content: match[3] } : null;
}

function renderList(items: ListItem[], start: number, indent: number): [ReactNode, number] {
  const ordered = items[start].ordered;
  const children: ReactNode[] = [];
  let index = start;
  while (index < items.length && items[index].indent === indent && items[index].ordered === ordered) {
    const item = items[index++];
    let nested: ReactNode = null;
    if (index < items.length && items[index].indent > indent) {
      [nested, index] = renderList(items, index, items[index].indent);
    }
    children.push(<li key={children.length}>{inline(item.content)}{nested}</li>);
  }
  return ordered ? [<ol key={start}>{children}</ol>, index] : [<ul key={start}>{children}</ul>, index];
}

function renderLists(items: ListItem[]): ReactNode[] {
  const lists: ReactNode[] = [];
  for (let index = 0; index < items.length;) {
    const [list, next] = renderList(items, index, items[index].indent);
    lists.push(list);
    index = next;
  }
  return lists;
}

function tableCells(line: string): string[] {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim());
}

function isHeading(line: string): boolean {
  return /^#{1,3}\s+/.test(line) || /^\*\*[^*]+\*\*$/.test(line);
}

export default function GuideMarkdown({ text }: { text: string }) {
  const lines = text.replace(/\r\n?/g, '\n').split('\n');
  const blocks: ReactNode[] = [];
  for (let index = 0; index < lines.length;) {
    const line = lines[index].trim();
    if (!line) { index++; continue; }

    if (isHeading(line)) {
      const title = line.replace(/^#{1,3}\s+/, '').replace(/^\*\*|\*\*$/g, '');
      blocks.push(<h4 key={index}>{title}</h4>);
      index++;
      continue;
    }

    if (line.startsWith('|')) {
      const rows: string[][] = [];
      const start = index;
      while (index < lines.length && lines[index].trim().startsWith('|')) rows.push(tableCells(lines[index++]));
      const [header, ...body] = rows.filter(row => !row.every(cell => /^:?-{3,}:?$/.test(cell)));
      if (header) blocks.push(<div className="guided-guide-table-wrap" key={start}><table><thead><tr>{header.map((cell, col) => <th scope="col" key={col}>{inline(cell)}</th>)}</tr></thead><tbody>{body.map((row, rowIndex) => <tr key={rowIndex}>{header.map((_, col) => <td key={col}>{inline(row[col] || '')}</td>)}</tr>)}</tbody></table></div>);
      continue;
    }

    if (listEntry(lines[index])) {
      const items: ListItem[] = [];
      const start = index;
      while (index < lines.length) {
        const item = listEntry(lines[index]);
        if (!item) break;
        items.push(item);
        index++;
      }
      blocks.push(<div key={start}>{renderLists(items)}</div>);
      continue;
    }

    const start = index;
    const paragraph: string[] = [];
    while (index < lines.length && lines[index].trim() && !isHeading(lines[index].trim()) && !lines[index].trim().startsWith('|') && !listEntry(lines[index])) {
      paragraph.push(lines[index++].trim());
    }
    blocks.push(<p key={start}>{inline(paragraph.join(' '))}</p>);
  }
  return <div className="guided-guide-content">{blocks}</div>;
}
