import { defineRouteMiddleware, type StarlightRouteData } from '@astrojs/starlight/route-data';
import outlines from './headings.json';
import sourceFiles from './source-files.json';
import apiPages from './api-pages.json';

type Item = { depth: number; slug: string; text: string; children: Item[] };
type Entry = StarlightRouteData['sidebar'][number];
type Group = Extract<Entry, { type: 'group' }>;

function groupSources(entries: Entry[]): Entry[] {
  const links = new Map(entries.flatMap((entry) =>
    entry.type === 'link' ? [[entry.href.replace(/\/$/, ''), entry] as const] : []));
  const roots = new Map<string, Group>();
  const nested = new Set<string>();
  for (const [href, entry] of links) {
    const source = sourceFiles[href as keyof typeof sourceFiles];
    const index = source && links.get(source.index);
    if (!index) continue;
    nested.add(href);
    let root = roots.get(source.index);
    if (!root) {
      root = {
        type: 'group', label: index.label, entries: [{ ...index, label: 'Overview' }],
        collapsed: !index.isCurrent, badge: index.badge,
      };
      roots.set(source.index, root);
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
  return entries.flatMap((entry): Entry[] => {
    if (entry.type === 'group') return [{ ...entry, entries: groupSources(entry.entries) }];
    const href = entry.href.replace(/\/$/, '');
    return nested.has(href) ? [] : [roots.get(href) ?? entry];
  });
}

function groupApi(entries: Entry[]): Entry[] {
  const links = new Map(entries.flatMap((entry) =>
    entry.type === 'link' ? [[entry.href.replace(/\/$/, ''), entry] as const] : []));
  const children = new Map<string, Entry[]>();
  for (const [href, entry] of links) {
    const parent = (apiPages as Record<string, string>)[href];
    if (parent && links.has(parent)) children.set(parent, [...(children.get(parent) ?? []), entry]);
  }
  const branch = (entry: Entry): Entry => {
    if (entry.type === 'group') return { ...entry, entries: groupApi(entry.entries) };
    const nested = children.get(entry.href.replace(/\/$/, ''));
    if (!nested) return entry;
    const items = [{ ...entry, label: 'Overview' }, ...nested.map(branch)];
    return {
      type: 'group', label: entry.label, entries: items, badge: undefined,
      collapsed: items.every((item) => item.type === 'link' ? !item.isCurrent : item.collapsed),
    };
  };
  return entries.filter((entry) => {
    if (entry.type === 'group') return true;
    const parent = (apiPages as Record<string, string>)[entry.href.replace(/\/$/, '')];
    return !parent || !links.has(parent);
  }).map(branch);
}

export const onRequest = defineRouteMiddleware(async ({ locals }, next) => {
  await next();
  const route = locals.starlightRoute;
  route.sidebar = groupApi(groupSources(route.sidebar));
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
