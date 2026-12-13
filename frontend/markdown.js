// Small, safe markdown renderer for chat replies.
// It builds DOM nodes with textContent only (never innerHTML), so model output
// can't inject HTML or scripts. Supports headings, paragraphs, bold, italic,
// inline code, code blocks, bullet and numbered lists (nested), blockquotes,
// tables, horizontal rules and http(s) links.
(function () {
  const HEADING = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/;
  const HR = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/;
  const FENCE = /^\s{0,3}(```|~~~)\s*([\w+#.-]*)\s*$/;
  const QUOTE = /^\s{0,3}>\s?/;
  const LIST_ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
  const TABLE_SEP = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

  // Groups: 1 code, 2 link text, 3 link url, 4 bold, 5 italic, 6 bare url
  const INLINE_SOURCE = /`([^`\n]+)`|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|\*\*(\S(?:[\s\S]*?\S)?)\*\*|\*(\S(?:[^*\n]*?\S)?)\*|(https?:\/\/[^\s<>]+)/;

  function el(tag, parent) {
    const node = document.createElement(tag);
    if (parent) parent.appendChild(node);
    return node;
  }

  function text(parent, value) {
    if (value) parent.appendChild(document.createTextNode(value));
  }

  function link(parent, url, label, allowNested) {
    const a = el("a", parent);
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    if (label === null) text(a, url);
    else renderInline(a, label, allowNested);
  }

  function renderInline(parent, source, allowLinks = true) {
    let last = 0;
    // A fresh regex per call: nested calls (bold, links) must not share lastIndex.
    const INLINE = new RegExp(INLINE_SOURCE.source, "g");
    let m;
    while ((m = INLINE.exec(source)) !== null) {
      if (m[6] !== undefined && !allowLinks) continue;
      text(parent, source.slice(last, m.index));
      last = m.index + m[0].length;

      if (m[1] !== undefined) {
        text(el("code", parent), m[1]);
      } else if (m[2] !== undefined) {
        if (allowLinks) link(parent, m[3], m[2], false);
        else text(parent, m[2]);
      } else if (m[4] !== undefined) {
        renderInline(el("strong", parent), m[4], allowLinks);
      } else if (m[5] !== undefined) {
        renderInline(el("em", parent), m[5], allowLinks);
      } else {
        // Bare URL: keep trailing punctuation outside the link.
        let url = m[6];
        let trailing = "";
        while (/[.,;:!?'"\]]$/.test(url) || (url.endsWith(")") && !url.includes("("))) {
          trailing = url.slice(-1) + trailing;
          url = url.slice(0, -1);
        }
        link(parent, url, null, false);
        text(parent, trailing);
      }
    }
    text(parent, source.slice(last));
  }

  function indentOf(line) {
    return line.match(/^\s*/)[0].length;
  }

  function isBlockStart(line) {
    return HEADING.test(line) || HR.test(line) || FENCE.test(line) ||
      QUOTE.test(line) || LIST_ITEM.test(line);
  }

  function splitRow(line) {
    return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  }

  function renderTable(lines, start, parent) {
    const table = el("table", parent);
    const headRow = el("tr", el("thead", table));
    splitRow(lines[start]).forEach((cell) => renderInline(el("th", headRow), cell));
    const body = el("tbody", table);
    let i = start + 2;
    while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
      const row = el("tr", body);
      splitRow(lines[i]).forEach((cell) => renderInline(el("td", row), cell));
      i++;
    }
    return i;
  }

  function nextNonBlank(lines, from) {
    let k = from;
    while (k < lines.length && !lines[k].trim()) k++;
    return k;
  }

  function renderList(lines, start, parent) {
    const first = lines[start].match(LIST_ITEM);
    const baseIndent = first[1].length;
    const ordered = /\d/.test(first[2]);
    const list = el(ordered ? "ol" : "ul", parent);
    if (ordered && parseInt(first[2], 10) !== 1) list.start = parseInt(first[2], 10);

    let i = start;
    while (i < lines.length) {
      const m = lines[i].match(LIST_ITEM);
      if (!m || m[1].length !== baseIndent || /\d/.test(m[2]) !== ordered) break;

      // The item's first line, then any indented continuation or nested lines.
      const body = [m[3]];
      let dedent = null;
      let j = i + 1;
      while (j < lines.length) {
        if (!lines[j].trim()) {
          const k = nextNonBlank(lines, j);
          if (k < lines.length && indentOf(lines[k]) > baseIndent) {
            body.push("");
            j++;
            continue;
          }
          break;
        }
        if (indentOf(lines[j]) <= baseIndent) break;
        if (dedent === null) dedent = indentOf(lines[j]);
        body.push(lines[j].slice(Math.min(dedent, indentOf(lines[j]))));
        j++;
      }
      renderBlocks(body, el("li", list));
      i = j;

      // Allow blank lines between items of the same list.
      const k = nextNonBlank(lines, i);
      const next = k < lines.length && lines[k].match(LIST_ITEM);
      if (next && next[1].length === baseIndent && /\d/.test(next[2]) === ordered) i = k;
      else break;
    }
    return i;
  }

  function renderBlocks(lines, parent) {
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { i++; continue; }

      let m = line.match(FENCE);
      if (m) {
        const marker = m[1];
        const code = [];
        i++;
        // An unclosed fence (e.g. mid-stream) runs to the end of the text.
        while (i < lines.length && !lines[i].trim().startsWith(marker)) code.push(lines[i++]);
        i++;
        const codeEl = el("code", el("pre", parent));
        if (m[2]) codeEl.className = `language-${m[2]}`;
        text(codeEl, code.join("\n"));
        continue;
      }

      m = line.match(HEADING);
      if (m) {
        renderInline(el(`h${m[1].length}`, parent), m[2]);
        i++;
        continue;
      }

      if (HR.test(line)) { el("hr", parent); i++; continue; }

      if (QUOTE.test(line)) {
        const quoted = [];
        while (i < lines.length && QUOTE.test(lines[i])) quoted.push(lines[i++].replace(QUOTE, ""));
        renderBlocks(quoted, el("blockquote", parent));
        continue;
      }

      if (LIST_ITEM.test(line)) { i = renderList(lines, i, parent); continue; }

      if (line.includes("|") && i + 1 < lines.length &&
          lines[i + 1].includes("|") && TABLE_SEP.test(lines[i + 1])) {
        i = renderTable(lines, i, parent);
        continue;
      }

      // Paragraph: runs until a blank line or the start of another block.
      const para = [line.trim()];
      i++;
      while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i])) para.push(lines[i++].trim());
      renderInline(el("p", parent), para.join(" "));
    }
  }

  function renderMarkdown(container, source) {
    container.replaceChildren();
    renderBlocks(source.replace(/\r\n?/g, "\n").split("\n"), container);
  }

  globalThis.renderMarkdown = renderMarkdown;
})();
