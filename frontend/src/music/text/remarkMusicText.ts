/**
 * A remark plugin: marks notes and glossary terms in the text of a Markdown document.
 *
 * It works on the parsed tree, after Markdown has been understood, so code is left
 * alone (its text is not a text node) and a term inside a link is marked as plain:
 * a link already does something when pressed.
 */
import type { Segmenter } from './segments';

interface Node {
  type: string;
  value?: string;
  children?: Node[];
  data?: { hName: string; hProperties?: Record<string, string> };
}

function mark(node: Node, segments: Segmenter, inLink: boolean): Node[] {
  if (node.type === 'text') {
    return segments(node.value ?? '').map((segment): Node => {
      const text: Node = { type: 'text', value: segment.text };
      if (segment.kind === 'text') return text;
      if (segment.kind === 'note') {
        return { type: 'musicNote', data: { hName: 'music-note' }, children: [text] };
      }
      return {
        type: 'musicTerm',
        data: {
          hName: 'music-term',
          hProperties: { 'data-term': segment.term.key, ...(inLink ? { 'data-plain': '1' } : {}) },
        },
        children: [text],
      };
    });
  }
  if (node.children) {
    const linked = inLink || node.type === 'link' || node.type === 'linkReference';
    node.children = node.children.flatMap((child) => mark(child, segments, linked));
  }
  return [node];
}

export function remarkMusicText(segments: Segmenter) {
  return (tree: Node) => {
    mark(tree, segments, false);
  };
}
