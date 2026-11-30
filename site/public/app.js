let DATA = null;

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

/** Minimal markdown → HTML (headings, tables, code, lists, bold, inline code) */
function mdToHtml(md) {
  const parts = [];
  const lines = md.split('\n');
  let i = 0;
  let inCode = false;
  let codeLang = '';
  let codeBuf = [];
  let tableBuf = [];

  function flushTable() {
    if (!tableBuf.length) return;
    const rows = tableBuf.filter(r => !/^\s*\|?\s*:?-{3,}/.test(r));
    tableBuf = [];
    if (!rows.length) return;
    let html = '<table>';
    rows.forEach((row, idx) => {
      const cells = row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
      const tag = idx === 0 ? 'th' : 'td';
      html += '<tr>' + cells.map(c => `<${tag}>${inline(c)}</${tag}>`).join('') + '</tr>';
    });
    html += '</table>';
    parts.push(html);
  }

  function inline(t) {
    return escapeHtml(t)
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  }

  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith('```')) {
      if (!inCode) {
        flushTable();
        inCode = true;
        codeLang = line.slice(3).trim();
        codeBuf = [];
      } else {
        const body = codeBuf.join('\n');
        if (codeLang === 'mermaid') {
          parts.push(`<div class="mermaid">${escapeHtml(body)}</div>`);
        } else {
          parts.push(`<pre><code>${escapeHtml(body)}</code></pre>`);
        }
        inCode = false;
        codeLang = '';
      }
      i++; continue;
    }
    if (inCode) { codeBuf.push(line); i++; continue; }

    if (line.trim().startsWith('|')) {
      tableBuf.push(line);
      i++; continue;
    } else {
      flushTable();
    }

    if (/^### /.test(line)) parts.push(`<h3>${inline(line.slice(4))}</h3>`);
    else if (/^## /.test(line)) parts.push(`<h2>${inline(line.slice(3))}</h2>`);
    else if (/^# /.test(line)) parts.push(`<h1>${inline(line.slice(2))}</h1>`);
    else if (/^[-*] /.test(line)) parts.push(`<li>${inline(line.slice(2))}</li>`);
    else if (line.trim() === '') parts.push('');
    else parts.push(`<p>${inline(line)}</p>`);
    i++;
  }
  flushTable();
  return parts.join('\n');
}

function renderTree(node, container, filter = '') {
  const q = filter.trim().toLowerCase();
  function match(n) {
    if (!q) return true;
    if ((n.title || '').toLowerCase().includes(q)) return true;
    return (n.children || []).some(match);
  }
  function walk(n, parent) {
    if (!match(n)) return;
    if (n.children && n.children.length) {
      const det = document.createElement('details');
      det.open = !q ? (n.id === 'root' || n.id === 'regras' || n.id === 'ent' || n.id === 'core') : true;
      const sum = document.createElement('summary');
      sum.textContent = n.title;
      if (n.doc) {
        sum.addEventListener('click', (e) => {
          // allow toggle; also select
          openDoc(n.doc);
        });
      }
      det.appendChild(sum);
      n.children.forEach(ch => walk(ch, det));
      parent.appendChild(det);
    } else {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = n.title;
      btn.dataset.doc = n.doc || '';
      btn.addEventListener('click', () => openDoc(n.doc));
      parent.appendChild(btn);
    }
  }
  container.innerHTML = '';
  (node.children || []).forEach(ch => walk(ch, container));
}

async function openDoc(id) {
  if (!id || !DATA.docs[id]) return;
  const doc = DATA.docs[id];
  document.getElementById('title').textContent = doc.title;
  document.getElementById('subtitle').textContent = doc.file;
  const body = document.getElementById('body');
  body.innerHTML = mdToHtml(doc.markdown);
  document.querySelectorAll('.tree button').forEach(b => {
    b.classList.toggle('active', b.dataset.doc === id);
  });
  if (window.mermaid) {
    const nodes = body.querySelectorAll('.mermaid');
    if (nodes.length) {
      await window.mermaid.run({ nodes });
    }
  }
}

async function boot() {
  const res = await fetch('data/content.json');
  DATA = await res.json();
  const treeEl = document.getElementById('tree');
  renderTree(DATA.tree, treeEl);
  document.getElementById('search').addEventListener('input', (e) => {
    renderTree(DATA.tree, treeEl, e.target.value);
  });
  const first = '00-indice';
  const start = DATA.docs[first] ? first : Object.keys(DATA.docs)[0];
  const go = () => openDoc(start);
  if (window.mermaid) go();
  else window.addEventListener('mermaid-ready', go, { once: true });
  // fallback
  setTimeout(go, 400);
}

boot();
