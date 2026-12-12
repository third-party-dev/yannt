import { defineRouteMiddleware, type StarlightRouteData } from '@astrojs/starlight/route-data';
import outlines from './headings.json';
import sourceFiles from './source-files.json';

type Item = { depth: number; slug: string; text: string; children: Item[] };
type Entry = StarlightRouteData['sidebar'][number];
type Group = Extract<Entry, { type: 'group' }>;

function groupSources(entries: Entry[]): Entry[] {
  const result: Entry[] = [];
  const roots = new Map<string, Group>();
  for (const entry of entries) {
    if (entry.type === 'group') {
      result.push({ ...entry, entries: groupSources(entry.entries) });
      continue;
    }
    const source = sourceFiles[entry.href.replace(/\/$/, '') as keyof typeof sourceFiles];
    if (!source) {
      result.push(entry);
      continue;
    }
    let root = roots.get(source.index);
    if (!root) {
      root = { type: 'group', label: 'Source files', entries: [], collapsed: true, badge: undefined };
      roots.set(source.index, root);
      result.push(root);
    }
    const segments = source.path.split('/');
    const filename = segments.pop()!;
    let folder = root;
    for (const label of segments) {
      let child = folder.entries.find((item): item is Group => item.type === 'group' && item.label === label);
      if (!child) {
        child = { type: 'group', label, entries: [], collapsed: true, badge: undefined };
        folder.entries.push(child);
      }
      if (entry.isCurrent) folder.collapsed = false;
      folder = child;
    }
    if (entry.isCurrent) folder.collapsed = false;
    folder.entries.push({ ...entry, label: filename });
  }
  return result;
}

export const onRequest = defineRouteMiddleware(async ({ locals }, next) => {
  await next();
  const route = locals.starlightRoute;
  route.sidebar = groupSources(route.sidebar);
  const path = route.entry.filePath?.replaceAll('\\', '/');
  const entry = Object.entries(outlines).find(([suffix]) => path?.endsWith('/' + suffix));
  if (!entry) return;
  route.headings = entry[1];
  if (!route.toc) return;

  const { minHeadingLevel, maxHeadingLevel } = route.toc;
  const items: Item[] = [];
  const parents: Item[] = [];
  for (const heading of route.headings) {
    if (heading.depth < minHeadingLevel || heading.depth > maxHeadingLevel) continue;
    while (parents.length && parents[parents.length - 1].depth >= heading.depth) parents.pop();
    const item: Item = { ...heading, children: [] };
    const parent = parents[parents.length - 1];
    (parent ? parent.children : items).push(item);
    parents.push(item);
  }
  route.toc.items = items;
});
