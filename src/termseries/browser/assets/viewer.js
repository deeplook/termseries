(() => {
  /*PAYLOAD*/
  /*TICKS*/
  const $ = (id) => document.getElementById(id),
    chart = $('chart');
  let revision = 0,
    uiRevision = 0,
    cleanupTicks = () => {},
    pending = null,
    reloading = false;
  let manualZoom = {};
  function reset() {
    manualZoom = {};
    uiRevision++;
    for (const [k, v] of Object.entries(initial)) if ($(k)) $(k).value = String(v);
    if (live) $('series').value = initial.inputs;
    $('range').value = '1';
    for (const option of $('calculation').options) option.selected = true;
  }
  function state() {
    return {
      ...Object.fromEntries(
        [...document.querySelectorAll('select:not([multiple])')].map((el) => [
          el.id,
          el.value,
        ]),
      ),
      theme: $('theme').value,
      reloadInterval,
      reloadPaused,
    };
  }
  async function draw() {
    const s = state(),
      mode = s.mode,
      mine = ++revision;
    document.documentElement.style.colorScheme = s.theme === 'auto' ? 'light dark' : s.theme;
    $('theme-label').textContent = s.theme[0].toUpperCase() + s.theme.slice(1);
    $('theme-icon').textContent = { auto: '◐', dark: '☾', light: '☀' }[s.theme];
    $('theme-toggle').setAttribute(
      'aria-label',
      'Theme: ' +
        s.theme +
        '. Switch to ' +
        { auto: 'dark', dark: 'light', light: 'auto' }[s.theme],
    );
    if (live && $('series').value.trim() !== initial.inputs) {
      $('status').textContent = 'Press Enter in the source field to load the new inputs.';
      return;
    }
    const modeLabel = $('mode').selectedOptions[0].textContent;
    $('mode-settings-toggle').setAttribute('aria-label', 'Mode options for ' + modeLabel);
    const subject =
      {
        yahoo: 'Yahoo price series',
        csv: 'CSV columns',
        hass: 'Home Assistant sensors',
        polymarket: 'Polymarket series',
        obsidian: 'Obsidian fields',
      }[source] || 'loaded series';
    const notes = {
      absolute: 'Original values.',
      indexed: 'Rebase each series to 100 at its first observation.',
      log: 'Logarithmic values require positive observations.',
      drawdown: 'Percentage change from each running peak.',
      returns: 'Percentage changes between consecutive observations.',
      relative: 'Choose exactly two series for a ratio.',
      cumulative: 'Running sum of observations.',
      delta: 'Absolute changes between consecutive observations.',
      seasonal: 'Overlay cycles; each season keeps its own color.',
      ridge: 'Compare peak-normalized distributions across periods.',
      aligned: 'Align to the configured events or first finite observations.',
      rank: 'Rank 1 means the highest value; include at least two comparable series.',
    };
    $('mode-note').textContent =
      modeLabel +
      ' · ' +
      subject +
      ' · ' +
      (notes[mode] || (mode === 'indexed-end'
        ? 'Rebase each series to 100 at its last observation.'
        : 'Rebase at the first finite observation on or after the selected date.')) +
      (live
        ? ' Calculation selection uses the current snapshot.'
        : ' Calculation inputs are fixed in this offline export.');
    $('cycles').hidden = !['ridge', 'seasonal'].includes(mode);
    for (const m of ['ridge', 'rank', 'aligned']) $(m).hidden = mode !== m;
    $('line_style').disabled = mode === 'ridge';
    $('range').disabled = mode === 'ridge';
    const key = JSON.stringify([
      mode,
      ...[
        'cycle',
        'ridge_values',
        'ridge_layout',
        'rank_ties',
        'line_style',
        'aligned_values',
      ].map((k) =>
        (k === 'cycle' && ['ridge', 'seasonal'].includes(mode)) ||
        (k.startsWith('ridge_') && mode === 'ridge') ||
        (['rank_ties', 'line_style'].includes(k) && mode === 'rank') ||
        (k === 'aligned_values' && mode === 'aligned')
          ? s[k]
          : '',
      ),
    ]);
    const included = [...$('calculation').selectedOptions].map((option) => option.value);
    const cacheKey = live ? key + '|' + JSON.stringify(included) : key;
    if (live && !views[cacheKey]) {
      pending?.abort();
      pending = new AbortController();
      $('status').textContent = 'Preparing ' + mode + '…';
      try {
        const response = await fetch(
          '/view?' +
            new URLSearchParams({
              items: JSON.stringify(sourceInputs),
              state: JSON.stringify({ ...s, included, snapshot: initial.snapshot }),
            }),
          { signal: pending.signal },
        );
        if (!response.ok) {
          const text = await response.text();
          throw new Error(new DOMParser().parseFromString(text, 'text/html').body.textContent);
        }
        const prepared = await response.json();
        if (mine !== revision) return;
        views[cacheKey] = prepared;
      } catch (error) {
        if (error.name === 'AbortError' || mine !== revision) return;
        $('error').textContent = error.message;
        chart.hidden = !chart.data?.length;
        $('status').textContent = 'Could not update chart; previous chart retained.';
        return;
      }
    }
    if (!views[cacheKey]) {
      $('error').textContent = errors[key] || 'This view is unavailable.';
      chart.hidden = true;
      return;
    }
    chart.hidden = false;
    $('error').textContent = '';
    cleanupTicks();
    if (chart.removeAllListeners) {
      chart.removeAllListeners('plotly_relayout');
      chart.removeAllListeners('plotly_legendclick');
      chart.removeAllListeners('plotly_legenddoubleclick');
    }
    const fig = JSON.parse(JSON.stringify(views[cacheKey])),
      dark =
        s.theme === 'dark' ||
        (s.theme === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches);
    const palette = palettes[s.colors];
    fig.data.forEach((trace, i) => {
      const owners = fig.viewer_sources[i] || [];
      const ownerGroup = JSON.stringify(owners);
      trace.legendgroup =
        s.legend_clicks === 'series' || mode === 'rank'
          ? ownerGroup
          : 'curve-' + (mode === 'ridge' ? Math.floor(i / 2) : i);
      if (s.legend_clicks === 'series' && owners.length) {
        const safeTitle = document.createElement('span');
        safeTitle.textContent = owners.join(' / ');
        trace.legendgrouptitle = { text: safeTitle.innerHTML };
      } else delete trace.legendgrouptitle;
      const colorIndex = mode === 'seasonal' ? i : Math.max(0, seriesNames.indexOf(owners[0]));
      const color = palette[colorIndex % palette.length];
      trace.line ??= {};
      trace.line.color = color;
      if (trace.marker) trace.marker.color = color;
    });
    document.documentElement.style.colorScheme = dark ? 'dark' : 'light';
    fig.layout.template = {};
    fig.layout.paper_bgcolor = dark ? '#15191f' : '#fff';
    fig.layout.plot_bgcolor = dark ? '#15191f' : '#fff';
    fig.layout.font = { color: dark ? '#e5e7eb' : '#263241', family: 'system-ui, sans-serif' };
    fig.layout.legend = {
      ...fig.layout.legend,
      groupclick: 'togglegroup',
      traceorder: 'grouped',
      uirevision: cacheKey + '|' + uiRevision + '|' + s.legend_clicks,
    };
    fig.layout.uirevision = cacheKey + '|' + uiRevision;
    fig.layout.showlegend = s.legend === 'true';
    fig.layout.autosize = true;
    fig.layout.margin = { l: 85, r: 25, t: 60, b: 65 };
    for (const axis of ['xaxis', 'yaxis']) {
      fig.layout[axis] ??= {};
      fig.layout[axis].automargin = true;
      fig.layout[axis].gridcolor = dark ? '#ffffff18' : '#00000015';
    }
    if (mode === 'rank') {
      const r = fig.layout.yaxis.range;
      fig.layout.yaxis.range =
        s.rank_one === 'top'
          ? [Math.max(...r), Math.min(...r)]
          : [Math.min(...r), Math.max(...r)];
    }
    if (!['rank', 'ridge'].includes(mode))
      for (const trace of fig.data)
        if (trace.line)
          trace.line.shape = {
            linear: 'linear',
            'step-post': 'hv',
            'step-pre': 'vh',
            'step-mid': 'hvh',
          }[s.line_style];
    if (mode !== 'ridge' && s.range !== '1') {
      const numeric = mode === 'aligned',
        xs = fig.data
          .flatMap((t) =>
            (t.x || [])
              .filter((v) => v !== null)
              .map((v) => (numeric ? Number(v) : Date.parse(v))),
          )
          .filter(Number.isFinite);
      if (xs.length) {
        const lo = xs.reduce((a, b) => Math.min(a, b), Infinity),
          hi = xs.reduce((a, b) => Math.max(a, b), -Infinity),
          start = hi - (hi - lo) * Number(s.range);
        fig.layout.xaxis.range = numeric
          ? [start, hi]
          : [new Date(start).toISOString(), new Date(hi).toISOString()];
      }
    }
    if (manualZoom.mode === mode)
      for (const axis of ['xaxis', 'yaxis']) {
        const range = manualZoom[axis];
        if (Array.isArray(range) && range.length === 2) {
          fig.layout[axis].range = range;
          fig.layout[axis].autorange = false;
        }
      }
    $('status').textContent =
      'Loaded data · ' +
      mode +
      ' · ' +
      (mode === 'aligned'
        ? 'Event origins fixed at export'
        : mode === 'ridge'
          ? 'Peak-normalized distributions'
          : 'Zoom and hover to inspect');
    await Plotly.react(chart, fig.data, fig.layout, { responsive: true, displaylogo: false });
    if (mine !== revision) return;
    chart.on('plotly_relayout', (event) => {
      if (manualZoom.mode !== mode) manualZoom = { mode };
      for (const axis of ['xaxis', 'yaxis']) {
        if (event[axis + '.autorange'] === true) delete manualZoom[axis];
        else if (event[axis + '.range'] || event[axis + '.range[0]'] !== undefined) {
          const range = chart.layout[axis]?.range;
          if (range) manualZoom[axis] = [...range];
        }
      }
    });
    chart.on('plotly_legendclick', (event) => {
      if (!event.event?.shiftKey) return;
      const owners = fig.viewer_sources[event.curveNumber];
      if (!owners?.length) return;
      const key = JSON.stringify(owners),
        indices = [];
      fig.viewer_sources.forEach((source, index) => {
        if (JSON.stringify(source) === key) indices.push(index);
      });
      const visible = indices.every(
        (index) =>
          chart.data[index].visible === 'legendonly' || chart.data[index].visible === false,
      );
      Plotly.restyle(chart, { visible: visible ? true : 'legendonly' }, indices);
      return false;
    });
    chart.on('plotly_legenddoubleclick', (event) => {
      if (event.event?.shiftKey) return false;
    });
    if (fig.layout.meta?.timezone) cleanupTicks = installTicks(chart);
  }
  $('refresh').hidden = !live;
  if (live && initial.fetched_at) {
    // A failed refresh leaves this page, so the time stays that of the data shown.
    const fetched = new Date(initial.fetched_at);
    $('updated').textContent =
      'Updated ' +
      (fetched.toDateString() === new Date().toDateString()
        ? fetched.toLocaleTimeString()
        : fetched.toLocaleString());
    $('updated').hidden = false;
  }
  if (live) {
    $('source-label').hidden = false;
    $('calculation-label').hidden = false;
    for (const name of seriesNames) {
      const option = new Option(name, name, true, true);
      $('calculation').add(option);
    }
    const labels = {
      yahoo: 'Yahoo tickers (commas or spaces)',
      csv: 'CSV files / columns (quote paths with spaces)',
      hass: 'Home Assistant entity IDs',
      polymarket: 'Polymarket markets / tokens',
      obsidian: 'Obsidian directories / fields (quote paths with spaces)',
    };
    document.querySelector('label:has(#series)').firstChild.textContent =
      (labels[source] || 'Source inputs') + ' · Enter to load';
    $('series').placeholder = 'Press Enter to load';
    document.querySelector('footer').textContent =
      'Legend clicks hide curves; Shift-click toggles a whole source series. Refresh data fetches a new snapshot.';
  }
  async function reloadData(refresh = false) {
    if (reloading) return;
    const inputs = refresh ? initial.inputs : $('series').value.trim();
    if (!inputs) {
      $('error').textContent = 'Enter at least one source input.';
      return;
    }
    pending?.abort();
    ++revision;
    reloading = true;
    $('series').readOnly = true;
    $('refresh').disabled = true;
    $('refresh').setAttribute('aria-busy', 'true');
    $('status').textContent = refresh ? 'Refreshing source data…' : 'Loading source inputs…';
    try {
      const params = new URLSearchParams({
        inputs,
        refresh: refresh ? '1' : '0',
        state: JSON.stringify({
          ...state(),
          zoom: refresh ? manualZoom : {},
          allIncluded:
            $('calculation').selectedOptions.length === $('calculation').options.length,
          included: [...$('calculation').selectedOptions].map((option) => option.value),
        }),
      });
      const response = await fetch('/chart?' + params);
      const html = await response.text();
      if (!response.ok)
        throw new Error(new DOMParser().parseFromString(html, 'text/html').body.textContent);
      cleanupTicks();
      Plotly.purge(chart);
      history.replaceState(null, '', '/chart?' + params);
      document.open();
      document.write(html);
      document.close();
    } catch (error) {
      $('error').textContent = error.message;
      $('revert').hidden = false;
      $('status').textContent = 'Load failed; previous chart and controls retained.';
      reloading = false;
      $('series').readOnly = false;
      $('refresh').disabled = false;
      $('refresh').removeAttribute('aria-busy');
    }
  }
  $('refresh').onclick = () => reloadData(true);
  const reloadMinimum = initial.reload_minimum || 0,
    reloadMaximum = Math.floor(0x7fffffff / 1000),
    validInterval = (seconds) =>
      seconds === 0 || (seconds >= reloadMinimum && seconds <= reloadMaximum);
  let reloadTimer = null,
    reloadInterval = validInterval(initial.reload_interval) ? initial.reload_interval : 0,
    reloadPaused = false;
  try {
    const saved = JSON.parse(new URLSearchParams(location.search).get('state') || '{}');
    if (
      Number.isSafeInteger(saved.reloadInterval) &&
      saved.reloadInterval >= 0 &&
      validInterval(saved.reloadInterval)
    )
      reloadInterval = saved.reloadInterval;
    if (typeof saved.reloadPaused === 'boolean') reloadPaused = saved.reloadPaused;
  } catch {}
  const reloadButton = $('auto-reload'),
    reloadInput = $('reload-interval');
  function updateReload() {
    if (reloadTimer !== null) clearInterval(reloadTimer);
    reloadTimer = null;
    if (!live) return;
    $('reload-controls').hidden = false;
    $('reload-status').hidden = false;
    reloadInput.value = String(reloadInterval) + 's';
    if (reloadInterval === 0) reloadInput.value = '0';
    reloadButton.disabled = reloadInterval === 0;
    reloadButton.setAttribute(
      'aria-label',
      reloadInterval === 0
        ? 'Auto-reload disabled; set an interval'
        : reloadPaused
          ? 'Resume auto-reload'
          : 'Pause auto-reload',
    );
    reloadButton.setAttribute('aria-pressed', String(reloadInterval > 0 && !reloadPaused));
    $('reload-status').textContent =
      reloadInterval === 0
        ? 'Reload off'
        : reloadPaused
          ? 'Reload paused'
          : 'Every ' + reloadInterval + 's';
    if (reloadInterval > 0 && !reloadPaused)
      reloadTimer = setInterval(() => reloadData(true), reloadInterval * 1000);
  }
  reloadButton.onclick = () => {
    reloadPaused = !reloadPaused;
    updateReload();
  };
  reloadInput.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter') return;
    event.preventDefault();
    event.stopPropagation();
    const value = reloadInput.value,
      match = /^([0-9]+)([smhd]?)$/.exec(value);
    const seconds = match
      ? Number(match[1]) * { '': 1, s: 1, m: 60, h: 3600, d: 86400 }[match[2]]
      : NaN;
    if (!Number.isSafeInteger(seconds) || seconds < 0 || (seconds === 0 && value !== '0')) {
      $('reload-error').textContent = 'Use 0, positive integer seconds, or 30s, 5m, 1h, 1d.';
      return;
    }
    if (!validInterval(seconds)) {
      $('reload-error').textContent =
        seconds > reloadMaximum
          ? 'Use at most ' + reloadMaximum + 's.'
          : 'Use 0 or at least ' + reloadMinimum + 's for this source.';
      return;
    }
    $('reload-error').textContent = '';
    reloadInterval = seconds;
    updateReload();
  });
  updateReload();

  $('revert').onclick = () => {
    $('series').value = initial.inputs;
    $('error').textContent = '';
    $('revert').hidden = true;
    draw();
  };
  const controlHelp = {
    'theme-toggle':
      'Cycle appearance between Auto (system), Dark, and Light. Applies to the page and chart.',
    'reload-interval':
      'Auto-reload interval: use 0 to disable, integer seconds, or 30s, 5m, 1h, 1d. Press Enter to apply. Invalid values retain the current schedule.',
    'auto-reload':
      'Pause or resume scheduled refreshes without changing the interval. Manual Refresh data remains available.',
    'settings-toggle':
      'Open colors, line style, legend behavior, visible range, and reset controls. Close this panel with Escape.',
    'mode-settings-toggle':
      'Open calculation inputs and options for the selected mode. The description identifies the current data source. Close with Escape.',
    series: live
      ? source === 'yahoo'
        ? 'Enter Yahoo symbols separated by commas or spaces, then press Enter to load. Editing alone does not fetch data. Retained snapshots are reused; Refresh data forces a fresh fetch.'
        : 'Enter source inputs separated by spaces; quote paths with spaces. Preserve commas in column/field selectors. Press Enter to load. Retained snapshots are reused; Refresh data forces a fresh fetch.'
      : 'Source inputs are fixed in an offline export.',

    refresh:
      'Fetch fresh data for the currently loaded inputs, then replace the snapshot and all prepared views together. Unsubmitted input edits are ignored. A failure retains the previous chart.',
    revert:
      'Restore the input field to the currently loaded inputs and clear the load error. Does not fetch data or reset chart controls.',
    calculation:
      'Choose which loaded series participate in calculations. Excluding B from ranks A=1, B=2, C=3 makes C rank 2. Uses the same snapshot; no fetch. Ctrl/Cmd-click to select multiple. Rank needs at least two; relative needs exactly two.',
    colors:
      'Choose the color palette. Seasonal curves get separate colors; ridge periods retain each source series color. Does not fetch data.',
    mode: 'Choose the chart calculation. Live views use the same data snapshot until Refresh data; offline views use exported observations.',
    line_style:
      'Connect observations with slopes or steps. Rank connections follow this choice. Intermediate slopes are visual, not observed ranks. Unavailable for ridge densities.',
    cycle:
      'Choose period boundaries for seasonal overlays or ridge distributions. Uses loaded observations; does not fetch a longer history.',
    ridge_values:
      'Estimate distributions of raw observations, percentage returns, or absolute changes. Missing observations break consecutive changes.',
    ridge_layout:
      'Stack one row per series and period, or overlay series within each period. Each density is normalized to its own peak; counts are shown in labels.',
    rank_ties:
      'Shared rank connections alternate series colors (dashed) or fan into close curves that rejoin at observation points (curved). Underlying integer ranks are unchanged.',
    rank_one:
      'Place rank 1 at the top or bottom. Higher values still receive rank 1; only axis orientation changes.',
    aligned_values:
      'Keep raw units or index each series to 100 at its first finite observation at or after the event. Event timestamps are set at launch with --align.',
    legend_clicks:
      'Individual curve hides one season or distribution. Whole series hides every curve from the same source series. Rank markers and their lines always stay together. Shift-click always toggles the whole source series. Changing this setting shows all curves again. Visibility only; calculations are unchanged.',
    legend:
      'Show or hide the legend. Legend clicks hide a curve or source group according to Legend clicks, without removing series from calculations. Shift-click always toggles the whole source series.',
    range:
      'Zoom to all loaded data, its last half, or last quarter. Does not filter calculation inputs, change baselines, or fetch history. Unavailable for ridge value axes.',
    reset:
      'Restore launch controls, include all loaded series, and reset visibility and range. Does not refresh data or return to an earlier snapshot.',
  };
  const settingsMenus = [$('settings'), $('mode-settings')];
  function positionSettings() {
    for (const menu of settingsMenus) {
      const bottom = menu.querySelector('summary').getBoundingClientRect().bottom;
      const panel = menu.querySelector('.settings-panel');
      panel.style.top = bottom + 8 + 'px';
      panel.style.maxHeight = Math.max(120, innerHeight - bottom - 24) + 'px';
    }
  }
  for (const menu of settingsMenus)
    menu.addEventListener('toggle', () => {
      if (menu.open) for (const other of settingsMenus) if (other !== menu) other.open = false;
      positionSettings();
    });
  addEventListener('resize', positionSettings);
  document.addEventListener('pointerdown', (event) => {
    for (const menu of settingsMenus) if (!menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') for (const menu of settingsMenus) menu.open = false;
  });
  const tip = $('control-tip');
  for (const [id, text] of Object.entries(controlHelp)) {
    const el = $(id);
    if (!el) continue;
    const description = document.createElement('span');
    description.id = 'help-' + id;
    description.className = 'sr-only';
    description.textContent = text;
    document.body.append(description);
    el.setAttribute('aria-describedby', description.id);
  }
  function hideTip() {
    tip.hidden = true;
  }
  function showTip(el) {
    if (!el || !controlHelp[el.id]) return;
    tip.textContent = controlHelp[el.id];
    tip.hidden = false;
    const rect = el.getBoundingClientRect(),
      width = tip.offsetWidth,
      height = tip.offsetHeight;
    tip.style.left = Math.max(12, Math.min(rect.left, innerWidth - width - 12)) + 'px';
    tip.style.top =
      Math.max(
        12,
        rect.bottom + 8 + height < innerHeight ? rect.bottom + 8 : rect.top - height - 8,
      ) + 'px';
  }
  function helpTarget(target) {
    const label = target.closest('label');
    return label ? label.querySelector('input,select') : target.closest('button,summary');
  }
  document
    .querySelector('header')
    .addEventListener('pointerover', (event) => showTip(helpTarget(event.target)));
  document.querySelector('header').addEventListener('pointerout', hideTip);
  document
    .querySelector('header')
    .addEventListener('focusin', (event) => showTip(event.target));
  document.querySelector('header').addEventListener('focusout', hideTip);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') hideTip();
  });
  addEventListener('resize', hideTip);
  addEventListener('scroll', hideTip, true);
  $('series').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      if (live) reloadData(false);
    }
  });
  $('theme-toggle').onclick = () => {
    $('theme').value = { auto: 'dark', dark: 'light', light: 'auto' }[$('theme').value];
    draw().catch((e) => ($('error').textContent = e.message));
  };
  $('controls').addEventListener('submit', (event) => event.preventDefault());
  $('controls').addEventListener('change', (event) => {
    if (
      [
        'range',
        'mode',
        'cycle',
        'ridge_values',
        'ridge_layout',
        'aligned_values',
        'rank_one',
        'calculation',
      ].includes(event.target.id)
    )
      manualZoom = {};
    draw().catch((e) => ($('error').textContent = e.message));
  });
  $('reset').onclick = () => {
    reset();
    draw();
  };
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if ($('theme').value === 'auto') draw();
  });
  reset();
  try {
    const restored = JSON.parse(new URLSearchParams(location.search).get('state') || '{}');
    if (restored.zoom && typeof restored.zoom === 'object') manualZoom = restored.zoom;
    if (['auto', 'dark', 'light'].includes(restored.theme)) $('theme').value = restored.theme;
    for (const [key, value] of Object.entries(restored)) {
      const el = $(key);
      if (
        el?.tagName === 'SELECT' &&
        !el.multiple &&
        [...el.options].some((option) => option.value === String(value))
      )
        el.value = String(value);
    }
    if (live) {
      const kept = Array.isArray(restored.included)
        ? restored.included.filter((name) => seriesNames.includes(name))
        : [];
      if (kept.length && !restored.allIncluded)
        for (const option of $('calculation').options)
          option.selected = kept.includes(option.value);
    }
  } catch {}
  draw().catch((e) => ($('error').textContent = e.message));
})();
