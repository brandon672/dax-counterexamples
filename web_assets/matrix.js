(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const data = JSON.parse(byId('matrix-data').textContent);
  const axes = ['fact', 'dimension'].filter(axis => axis in data.views);
  const cells = data.coordinates;
  const fields = {fact: 'Sales[SaleDate]', dimension: 'D[Date]'};

  const node = (tag, value, className) => {
    const el = document.createElement(tag);
    if (value !== undefined && value !== null) el.textContent = value;
    if (className) el.className = className;
    return el;
  };
  const axisName = axis => data.axis_names[axis];
  const storeLabel = name => data.store_labels?.[name] ?? name;
  function coordName(cell) {
    if (cell.level === 'total') return 'Grand total';
    return storeLabel(cell.store) + ' · ' + (cell.level === 'subtotal' ? 'Subtotal' : cell.day);
  }
  let mode = 'matrix';
  let axis = axes[0];
  let selected = -1;
  const view = a => data.views[a][mode];
  const at = (a, i) => view(a).cells[i];
  const hasIssue = i => axes.some(a => at(a, i).state !== 'passed');
  function initial(indices) {
    const paired = i => axes.length === 2 && at(axes[0], i).value !== at(axes[1], i).value;
    const rank = i => (hasIssue(i) ? 8 : 0) + (paired(i) ? 4 : 0) +
      (cells[i].level === 'detail' ? 2 : 0) + (cells[i].ids.length > 1 ? 1 : 0);
    return indices.reduce((best, i) => best < 0 || rank(i) > rank(best) ? i : best, -1);
  }
  function status(cell) {
    return node('span', data.states[cell.state], 'state' + (cell.state === 'passed' ? '' : ' issue'));
  }
  function resultText(cell) {
    return cell.value !== undefined ? cell.value : '—';
  }
  const visibleIndices = () => cells.map((_, i) => i).filter(i => !byId('issues-only').checked || hasIssue(i));
  byId('case-title').textContent = data.title;
  byId('facts').textContent = data.domain.stores + ' stores · ' + data.domain.transactions +
    ' transactions · ' + data.domain.calendar_days + ' calendar days';
  const sources = {'initial-qwen-coder-7b-07': 'Qwen Coder 7B draft', 'initial-phi4-mini-07': 'Phi-4 Mini draft', user: 'Submitted measure'};
  byId('source').textContent = (sources[data.source] || data.source) + ' · ' + data.engine + ' ' + data.version;
  byId('expression').textContent = data.expression;
  byId('digest').textContent = 'Expression SHA-256 · ' + data.expression_sha256;
  if (data.raw !== undefined) {
    byId('raw-details').hidden = false;
    byId('raw').textContent = data.raw;
  }

  function tableHeader() {
    const row = node('tr');
    row.append(node('th', 'Store / date'), node('th', 'Expected margin'));
    for (const a of axes) {
      const summary = view(a).summary;
      const h = node('th', axisName(a));
      h.append(node('small', fields[a]), node('small', view(a).pass_label));
      const excluded = summary.expected_cells - summary.scored;
      if (excluded) h.append(node('small', excluded + ' cells excluded'));
      row.append(h);
    }
    Array.from(row.children).forEach(th => th.scope = 'col');
    byId('columns').replaceChildren(row);
  }
  function select(i, a) {
    selected = i;
    axis = a;
    for (const button of byId('cells').querySelectorAll('button[aria-pressed="true"]')) {
      button.setAttribute('aria-pressed','false');
      button.closest('tr').classList.remove('active');
    }
    const enabled = byId('cell-' + a + '-' + i);
    enabled.setAttribute('aria-pressed','true');
    enabled.closest('tr').classList.add('active');
    evidence();
    if (matchMedia('(max-width: 850px)').matches) byId('evidence').focus();
  }
  function draw() {
    const indices = visibleIndices();
    if (!indices.includes(selected)) {
      selected = initial(indices);
      if (selected >= 0) axis = axes.find(a => at(a, selected).state !== 'passed') || axes[0];
    }
    byId('mode-matrix').setAttribute('aria-pressed', String(mode === 'matrix'));
    byId('mode-scalar').setAttribute('aria-pressed', String(mode === 'scalar'));
    byId('count').textContent = indices.length + ' / ' + cells.length + ' cells';
    const empty = byId('empty');
    empty.hidden = Boolean(indices.length);
    empty.textContent = cells.length ? 'All expected cells passed for this query.' : 'This ledger contains no transaction cells to compare.';
    tableHeader();
    const rows = document.createDocumentFragment();
    for (const i of indices) {
      const cell = cells[i], row = node('tr');
      if (cell.level !== 'detail') row.classList.add('rollup');
      if (i === selected) row.classList.add('active');
      const name = node('th', cell.level === 'total' ? 'Grand total' : storeLabel(cell.store));
      name.scope = 'row';
      if (cell.level !== 'total') name.append(node('small', cell.level === 'subtotal' ? 'Store subtotal' : cell.day));
      row.append(name, node('td', cell.expected));
      for (const a of axes) {
        const actual = at(a,i);
        const button = node('button', null, 'cell');
        button.type = 'button';
        button.id = 'cell-' + a + '-' + i;
        button.setAttribute('aria-pressed', String(i === selected && a === axis));
        button.setAttribute('aria-label', coordName(cell) + ', ' + axisName(a) + ', ' + resultText(actual) + ', ' + data.states[actual.state]);
        button.append(node('span', resultText(actual), 'value'), status(actual));
        button.addEventListener('click', () => select(i, a));
        const td = node('td');
        td.append(button);
        row.append(td);
      }
      rows.append(row);
    }
    byId('cells').replaceChildren(rows);
    evidence();
    diagnostics();
  }
  function comparison(i) {
    const table = node('table', null, 'comparison');
    table.setAttribute('aria-label','Date axes for the selected cell');
    const top = table.createTHead().insertRow();
    const headers = ['Observation', ...axes.map(axisName)];
    headers.forEach((text, j) => {
      const th = node('th', text, j > 0 && axes[j-1] === axis ? 'selected' : undefined);
      th.scope = 'col';
      top.append(th);
    });
    const body = table.createTBody();
    for (const [label, field] of [['Candidate measure','value'], ['Native reference','reference'], ['Visible dates','visible'],
                                 ['Grouped columns','scope'], ['Result','state']]) {
      const row = body.insertRow();
      const th = node('th',label);
      th.scope = 'row';
      row.append(th);
      for (const a of axes) {
        const cell = at(a,i), td = row.insertCell();
        if (field === 'state') td.append(status(cell));
        else if (field === 'scope' && cell.scope !== undefined) {
          const scopeLabel = {0:'None', 1:'Date', 10:'Store', 11:'Store and date'};
          td.textContent = scopeLabel[cell.scope] || String(cell.scope);
        } else td.textContent = cell[field] === undefined ? '—' : cell[field];
      }
    }
    return table;
  }
  function evidence() {
    const out = byId('detail');
    out.replaceChildren();
    byId('back').hidden = selected < 0;
    if (selected < 0) {
      byId('detail-title').textContent = 'No cell selected';
      return;
    }
    const c = cells[selected], observed = at(axis, selected);
    byId('detail-title').textContent = coordName(c);
    const calc = node('div', null, 'formula');
    const result = c.revenue === '0' ? 'Revenue is 0 → ' + c.expected :
      '(' + c.revenue + ' − ' + c.cost + ') ÷ ' + c.revenue + ' = ' + c.expected;
    calc.append(node('b',result), node('small', 'Revenue ' + c.revenue + ' · Cost ' + c.cost + ' · ' +
      (c.level === 'detail' ? 'sum of the selected transactions' : 'margin recalculated from the underlying transactions')));
    out.append(node('h3','Expected margin'), calc, node('h3', 'Date axes'), comparison(selected));
    const note = fields[axis] + ' · ' + (mode === 'matrix' ? 'matrix query' : 'single-cell query') + ' · Expected visible dates: ' + observed.visible_expected;
    out.append(node('p',note,'evidence-note'));
    if (observed.state === 'evidence_disagreement') {
      const names = {LineIDs:'Transaction IDs',RowsPresent:'Transaction count',VisibleDimensionDates:'Visible dates',ScopeValue:'Grouping code'};
      const fail = (observed.evidence_mismatches || []).map(k => names[k] || k).join(', ');
      out.append(node('p','Evidence mismatch: ' + fail + '. The engine returned ' + observed.rows + ' transactions (' + observed.ids +
        '), grouping code ' + observed.scope + '; expected ' + observed.scope_expected + '.','evidence-note'));
    }
    if (observed.row_count !== undefined) out.append(node('p','The query returned ' + observed.row_count + ' rows.','evidence-note'));
    if (observed.batch_number !== undefined) out.append(node('p','See query diagnostics for batch ' + observed.batch_number + '.','evidence-note'));
    out.append(node('h3','Ledger transactions · ' + c.ids.length));
    const wrapper = node('div',null,'lines-wrap');
    const lines = node('table',null,'lines');
    lines.setAttribute('aria-label','Transactions used in the expected margin');
    const tr = lines.createTHead().insertRow();
    for (const label of ['ID','Date','Store','Revenue','Cost']) {
      const h = node('th',label);
      h.scope = 'col';
      tr.append(h);
    }
    const body = lines.createTBody();
    for (const id of c.ids) {
      const sale = data.sales[id];
      const row = body.insertRow();
      for (const v of [id, sale[1], storeLabel(sale[0]), sale[2], sale[3]]) row.insertCell().textContent = v;
    }
    wrapper.append(lines);
    out.append(wrapper);
  }
  function diagnostics() {
    const body = byId('diagnostic-body');
    body.replaceChildren();
    if (data.definition_error) body.append(node('p','Measure definition error · ' + data.definition_error));
    for (const a of axes) {
      for (const err of view(a).errors) body.append(node('p',axisName(a) + ' · Batch ' + err.batch_number + ' · ' + err.message));
      for (const extra of view(a).extra) {
        body.append(node('p',axisName(a) + ' · Unexpected cell ' + extra.coordinate + ' returned ' + extra.row_count + ' rows.'));
      }
    }
    byId('diagnostics').hidden = !body.childElementCount;
  }
  for (const m of ['matrix','scalar']) byId('mode-' + m).addEventListener('click', () => { mode = m; draw(); });
  byId('issues-only').addEventListener('change', draw);
  byId('back').addEventListener('click', () => byId('cell-' + axis + '-' + selected).focus());
  draw();
})();
