// Trading-time axes are numeric: invert each tick back to its real instant.
// Mirrors TradingClock.at() in trading_time.py.
function numericTradingTicks(chart) {
  const meta = chart.layout.meta;
  const start = Date.parse(meta.session_start);
  const closed = meta.closed.map((pair) => pair.map((value) => Date.parse(value)));
  const end = Date.parse(meta.session_end);
  const at = (coordinate) => {
    // The chart's end may be a close; do not label it as the next open.
    if (Math.abs(coordinate - meta.extent) < 0.001) return end;
    const raw = (coordinate + meta.origin_offset) * 1000;
    let value = start + raw;
    let elapsed = 0;
    for (const [close, opening] of closed) {
      if (raw >= close - start - elapsed) value += opening - close;
      elapsed += opening - close;
    }
    return value;
  };
  const format = new Intl.DateTimeFormat('en-US', {
    timeZone: meta.timezone,
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZoneName: 'shortOffset',
  });
  const label = (value) => {
    const p = Object.fromEntries(format.formatToParts(value).map((x) => [x.type, x.value]));
    return [`${p.month} ${p.day} ${p.hour}:${p.minute}`, p.timeZoneName];
  };
  let busy = false;
  let pending = false;
  function ticks() {
    if (busy) {
      pending = true;
      return;
    }
    const axis = chart._fullLayout.xaxis;
    // Autorange pads past the data; do not label time outside the chart's bounds.
    let [lo, hi] = axis.range.map(Number);
    if (lo < meta.extent && hi > 0) [lo, hi] = [Math.max(lo, 0), Math.min(hi, meta.extent)];
    if (!(hi > lo)) return;
    const count = Math.max(2, Math.min(8, Math.floor(axis._length / 90)));
    const values = Array.from({ length: count }, (_, i) => lo + ((hi - lo) * i) / (count - 1));
    const parts = values.map((v) => label(at(v)));
    const labels = parts.map(([text, offset]) =>
      parts.filter((other) => other[0] === text).length > 1 ? `${text} ${offset}` : text,
    );
    busy = true;
    Plotly.relayout(chart, {
      'xaxis.tickmode': 'array',
      'xaxis.tickvals': values,
      'xaxis.ticktext': labels,
    }).finally(() => {
      busy = false;
      if (pending) {
        pending = false;
        ticks();
      }
    });
  }
  chart.on('plotly_relayout', (e) => {
    if (
      Object.keys(e).some(
        (k) => k.startsWith('xaxis.range') || k === 'xaxis.autorange' || k === 'autosize',
      )
    )
      ticks();
  });
  const observer = new ResizeObserver(() => ticks());
  observer.observe(chart);
  ticks();
  return () => observer.disconnect();
}

function installTicks(chart) {
  const meta = chart.layout.meta;
  if (meta.trading) return numericTradingTicks(chart);
  const zone = meta.timezone;
  const dateFormat = (options) =>
    new Intl.DateTimeFormat('en-GB', { timeZone: zone, ...options });
  const partsFormat = dateFormat({
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  });
  const parts = (value) =>
    Object.fromEntries(
      partsFormat
        .formatToParts(value)
        .filter((p) => p.type !== 'literal')
        .map((p) => [p.type, Number(p.value)]),
    );
  const wallTime = (value) => {
    const p = parts(value);
    return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
  };
  const instant = (wall) => {
    let value = wall;
    for (let i = 0; i < 4; i++) value += wall - wallTime(value);
    return value;
  };
  const millis = (value) =>
    typeof value === 'number' ? value : Date.parse(value.replace(' ', 'T') + 'Z');
  let busy = false;
  let pending = false;
  function ticks() {
    if (busy) {
      pending = true;
      return;
    }
    const axis = chart._fullLayout.xaxis;
    const [lo, hi] = axis.range.map(millis);
    const span = hi - lo;
    if (!Number.isFinite(span) || span <= 0) return;
    const count = Math.max(3, Math.min(14, Math.floor(axis._length / 78)));
    const day = 86400000;
    const target = span / count;
    const values = [];
    const steps = [
      1000,
      5000,
      15000,
      30000,
      60000,
      300000,
      900000,
      1800000,
      3600000,
      7200000,
      10800000,
      21600000,
      43200000,
      day,
      2 * day,
      7 * day,
      14 * day,
    ];
    const step = steps.reduce((best, value) =>
      Math.abs(Math.log(value / target)) < Math.abs(Math.log(best / target)) ? value : best,
    );
    let calendar = false;
    if (target > 21 * day || (meta.seasonal && meta.cycle === 'year' && span > 180 * day)) {
      calendar = true;
      const months = Math.max(1, target / (30.44 * day));
      const stride =
        months > 120
          ? Math.ceil(months / 120) * 120
          : [1, 2, 3, 6, 12, 24, 60, 120].reduce((best, value) =>
              Math.abs(Math.log(value / months)) < Math.abs(Math.log(best / months))
                ? value
                : best,
            );
      const p = parts(lo);
      let month = Math.floor((p.year * 12 + p.month - 1) / stride) * stride;
      for (let i = 0; i < 100; i++, month += stride) {
        const t = instant(Date.UTC(Math.floor(month / 12), month % 12, 1));
        if (t > hi) break;
        if (t >= lo) values.push(t);
      }
    } else if (step >= day) {
      let wall = Math.floor(wallTime(lo) / step) * step;
      for (let i = 0; i < 100; i++, wall += step) {
        const t = instant(wall);
        if (t > hi) break;
        if (t >= lo) values.push(t);
      }
    } else {
      const offset = wallTime(lo) - Math.floor(lo / 1000) * 1000;
      const first = Math.ceil((lo + offset) / step) * step - offset;
      for (let t = first; t <= hi && values.length < 100; t += step) {
        values.push(t);
      }
    }
    let format;
    if (meta.weekly) {
      const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
      format = {
        format: (v) =>
          days[((Math.floor((wallTime(v) - Date.UTC(2000, 0, 1)) / day) % 7) + 7) % 7],
      };
    } else if (meta.seasonal && meta.cycle !== 'year') {
      format = {
        format: (v) => 'Day ' + ((wallTime(v) - Date.UTC(2000, 0, 1)) / day + 1).toFixed(0),
      };
    } else if (calendar) {
      format = dateFormat(
        meta.seasonal
          ? { month: 'short' }
          : span > 700 * day
            ? { month: 'short', year: '2-digit' }
            : { month: 'short' },
      );
    } else if (span <= 2 * day) {
      format = dateFormat({
        hour: '2-digit',
        minute: '2-digit',
        hourCycle: 'h23',
        ...(span < 120000 ? { second: '2-digit' } : {}),
      });
    } else {
      format = dateFormat({
        day: 'numeric',
        month: 'short',
        ...(span > 700 * day ? { year: '2-digit' } : {}),
      });
    }
    let labels = values.map((v) => format.format(v));
    // Distinguish repeated hours at DST without repeating offsets everywhere.
    if (!meta.seasonal && span <= 2 * day) {
      labels = labels.map((label, i, all) => {
        if (all.indexOf(label) === all.lastIndexOf(label)) return label;
        const sameDay = values
          .filter((v, j) => all[j] === label)
          .every((v) => parts(v).day === parts(values[i]).day);
        const context = dateFormat(
          sameDay ? { timeZoneName: 'shortOffset' } : { day: 'numeric', month: 'short' },
        );
        const suffix = sameDay
          ? context.formatToParts(values[i]).find((p) => p.type === 'timeZoneName').value
          : context.format(values[i]);
        return label + '<br>' + suffix;
      });
    }
    const years = [parts(lo).year, parts(hi).year];
    const context = meta.seasonal
      ? chart.layout.xaxis.title.text
      : 'Time (' +
        zone +
        ') · ' +
        (years[0] === years[1] ? years[0] : years[0] + '–' + years[1]);
    busy = true;
    Plotly.relayout(chart, {
      'xaxis.tickmode': 'array',
      'xaxis.tickangle': 0,
      'xaxis.tickvals': values.map((v) => new Date(v).toISOString().slice(0, -1)),
      'xaxis.ticktext': labels,
      'xaxis.title.text': context,
    }).finally(() => {
      busy = false;
      if (pending) {
        pending = false;
        ticks();
      }
    });
  }
  chart.on('plotly_relayout', (e) => {
    if (
      Object.keys(e).some(
        (k) => k.startsWith('xaxis.range') || k === 'xaxis.autorange' || k === 'autosize',
      )
    )
      ticks();
  });
  const observer = new ResizeObserver(() => ticks());
  observer.observe(chart);
  ticks();
  return () => observer.disconnect();
}
