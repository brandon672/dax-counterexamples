(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const data = JSON.parse(byId('matrix-data').textContent);
  const axes = ['fact', 'dimension'].filter(axis => axis in data.views);
  const cells = data.coordinates;
  const blank = '空白（BLANK）';
  const fields = {fact: 'Sales[SaleDate]', dimension: 'D[Date]'};
  const short = value => value === blank ? '空白' : value;
  const node = (tag, value, className) => {
    const el = document.createElement(tag);
    if (value !== undefined && value !== null) el.textContent = value;
    if (className) el.className = className;
    return el;
  };
  const axisName = axis => data.axis_names[axis];
  function coordName(cell) {
    if (cell.level === 'total') return '公司总计';
    return cell.store + ' · ' + (cell.level === 'subtotal' ? '小计' : cell.day);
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
    return cell.value !== undefined ? short(cell.value) : '—';
  }
  const visibleIndices = () => cells.map((_, i) => i).filter(i => !byId('issues-only').checked || hasIssue(i));
  byId('case-title').textContent = data.title;
  byId('facts').textContent = data.domain.stores + ' 家门店 · ' + data.domain.transactions +
    ' 笔交易 · ' + data.domain.calendar_days + ' 天日历';
  const sources = {'initial-qwen-coder-7b-07': 'Qwen Coder 7B 初稿', 'initial-phi4-mini-07': 'Phi-4 Mini 初稿', user: '自定义公式'};
  byId('source').textContent = (sources[data.source] || data.source) + ' · ' + data.engine + ' ' + data.version;
  byId('expression').textContent = data.expression;
  byId('digest').textContent = '表达式 SHA-256 · ' + data.expression_sha256;
  if (data.raw !== undefined) {
    byId('raw-details').hidden = false;
    byId('raw').textContent = data.raw;
  }

  function tableHeader() {
    const row = node('tr');
    row.append(node('th', '门店 / 日期'), node('th', '业务预期'));
    for (const a of axes) {
      const summary = view(a).summary;
      const h = node('th', axisName(a));
      h.append(node('small', fields[a]), node('small', view(a).pass_label));
      const excluded = summary.expected_cells - summary.scored;
      if (excluded) h.append(node('small', excluded + ' 格未计分'));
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
    byId('count').textContent = indices.length + ' / ' + cells.length + ' 个坐标';
    const empty = byId('empty');
    empty.hidden = Boolean(indices.length);
    empty.textContent = cells.length ? '当前查询的所有预期坐标均已通过。' : '账本中没有可比较的交易坐标。';
    tableHeader();
    const rows = document.createDocumentFragment();
    for (const i of indices) {
      const cell = cells[i], row = node('tr');
      if (cell.level !== 'detail') row.classList.add('rollup');
      if (i === selected) row.classList.add('active');
      const name = node('th', cell.level === 'total' ? '公司总计' : cell.store);
      name.scope = 'row';
      if (cell.level !== 'total') name.append(node('small', cell.level === 'subtotal' ? '门店小计' : cell.day));
      row.append(name, node('td', short(cell.expected)));
      for (const a of axes) {
        const actual = at(a,i);
        const button = node('button', null, 'cell');
        button.type = 'button';
        button.id = 'cell-' + a + '-' + i;
        button.setAttribute('aria-pressed', String(i === selected && a === axis));
        button.setAttribute('aria-label', coordName(cell) + '，' + axisName(a) + '，' + resultText(actual) + '，' + data.states[actual.state]);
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
    table.setAttribute('aria-label','所选坐标的日期轴证据');
    const top = table.createTHead().insertRow();
    const headers = ['执行结果', ...axes.map(axisName)];
    headers.forEach((text, j) => {
      const th = node('th', text, j > 0 && axes[j-1] === axis ? 'selected' : undefined);
      th.scope = 'col';
      top.append(th);
    });
    const body = table.createTBody();
    for (const [label, field] of [['候选公式','value'], ['原生参考','reference'], ['可见日期数','visible'],
                                 ['当前分组列','scope'], ['判定','state']]) {
      const row = body.insertRow();
      const th = node('th',label);
      th.scope = 'row';
      row.append(th);
      for (const a of axes) {
        const cell = at(a,i), td = row.insertCell();
        if (field === 'state') td.append(status(cell));
        else if (field === 'scope' && cell.scope !== undefined) {
          const scopeLabel = {0:'无', 1:'日期', 10:'门店', 11:'门店、日期'};
          td.textContent = scopeLabel[cell.scope] || String(cell.scope);
        } else td.textContent = cell[field] === undefined ? '—' : short(cell[field]);
      }
    }
    return table;
  }
  function evidence() {
    const out = byId('detail');
    out.replaceChildren();
    byId('back').hidden = selected < 0;
    if (selected < 0) {
      byId('detail-title').textContent = '没有可选坐标';
      return;
    }
    const c = cells[selected], observed = at(axis, selected);
    byId('detail-title').textContent = coordName(c);
    const calc = node('div', null, 'formula');
    const result = c.revenue === '0' ? '收入为 0 → ' + short(c.expected) :
      '(' + c.revenue + ' − ' + c.cost + ') ÷ ' + c.revenue + ' = ' + short(c.expected);
    calc.append(node('b',result), node('small', '收入 ' + c.revenue + '　成本 ' + c.cost + '　·　' +
      (c.level === 'detail' ? '按本格交易汇总' : '汇总交易后重新计算毛利率')));
    out.append(node('h3','业务预期'), calc, node('h3', '日期轴对照'), comparison(selected));
    const note = fields[axis] + ' · ' + (mode === 'matrix' ? '矩阵查询' : '单格查询') + ' · 预期可见 ' + observed.visible_expected + ' 个日期';
    out.append(node('p',note,'evidence-note'));
    if (observed.state === 'evidence_disagreement') {
      const names = {LineIDs:'交易编号',RowsPresent:'交易笔数',VisibleDimensionDates:'可见日期数',ScopeValue:'层级范围编码'};
      const fail = (observed.evidence_mismatches || []).map(k => names[k] || k).join('、');
      out.append(node('p','核对失败项为' + fail + '。原生结果返回 ' + observed.rows + ' 笔交易（' + observed.ids +
        '），层级范围编码 ' + observed.scope + '，预期 ' + observed.scope_expected + '。','evidence-note'));
    }
    if (observed.row_count !== undefined) out.append(node('p','原生查询为该坐标返回 ' + observed.row_count + ' 行。','evidence-note'));
    if (observed.batch_number !== undefined) out.append(node('p','该坐标所在批次 ' + observed.batch_number + ' 的失败原因见查询诊断。','evidence-note'));
    out.append(node('h3','账本交易 · ' + c.ids.length + ' 笔'));
    const wrapper = node('div',null,'lines-wrap');
    const lines = node('table',null,'lines');
    lines.setAttribute('aria-label','参与业务预期计算的交易');
    const tr = lines.createTHead().insertRow();
    for (const label of ['编号','日期','门店','收入','成本']) {
      const h = node('th',label);
      h.scope = 'col';
      tr.append(h);
    }
    const body = lines.createTBody();
    for (const id of c.ids) {
      const sale = data.sales[id];
      const row = body.insertRow();
      for (const v of [id, sale[1], sale[0], sale[2], sale[3]]) row.insertCell().textContent = v;
    }
    wrapper.append(lines);
    out.append(wrapper);
  }
  function diagnostics() {
    const body = byId('diagnostic-body');
    body.replaceChildren();
    if (data.definition_error) body.append(node('p','公式定义失败 · ' + data.definition_error));
    for (const a of axes) {
      for (const err of view(a).errors) body.append(node('p',axisName(a) + ' · 批次 ' + err.batch_number + ' · ' + err.message));
      for (const extra of view(a).extra) {
        body.append(node('p',axisName(a) + ' · 域外坐标 ' + extra.coordinate + '，返回 ' + extra.row_count + ' 行。'));
      }
    }
    byId('diagnostics').hidden = !body.childElementCount;
  }
  for (const m of ['matrix','scalar']) byId('mode-' + m).addEventListener('click', () => { mode = m; draw(); });
  byId('issues-only').addEventListener('change', draw);
  byId('back').addEventListener('click', () => byId('cell-' + axis + '-' + selected).focus());
  draw();
})();
