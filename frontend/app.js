/**
 * Profit Analyzer — Main Application JavaScript
 * SPA rendering all dashboard views from the API
 */

// ── State ──
const state = {
  currentPage: 'dashboard',
  summary: null,
  skuData: null,
  skuPage: 1,
  skuSort: { by: null, dir: 'desc' },
  skuSearch: '',
  skuFilters: { wholesaler: '', channel: '', status: '' },
  performers: null,
  channelComparison: null,
  orders: null,
  validation: null,
  breakeven: null,
  undefinedPriority: null,
  alerts: null,
  history: null,
  allOrders: null,
  allSkus: null,
  orderState: {
    timeframe: 'this_year', // this_year, last_30, last_week, today, last_year
    searchSku: '',
  },
  undefinedState: {
    filter: 'all', // all, instock, outofstock
  },
  hideProfit: false
};

const CHANNEL_COLORS = {
  'Amazon': { color: '#ff9900', bg: 'rgba(255,153,0,0.1)', cls: 'amazon' },
  'eBay': { color: '#e53238', bg: 'rgba(229,50,56,0.1)', cls: 'ebay' },
  'Temu': { color: '#fb7701', bg: 'rgba(251,119,1,0.1)', cls: 'temu' },
  'Walmart': { color: '#0071ce', bg: 'rgba(0,113,206,0.1)', cls: 'walmart' },
  'Book Delivered': { color: '#95bf47', bg: 'rgba(149,191,71,0.1)', cls: 'book_delivered' },
};

function getChannelColor(name) {
  if (!name) return { color: '#667eea', bg: 'rgba(102,126,234,0.1)', cls: 'shopify' };
  if (name.includes('Shopify')) return { color: '#95bf47', bg: 'rgba(149,191,71,0.1)', cls: 'shopify' };
  return CHANNEL_COLORS[name] || { color: '#95bf47', bg: 'rgba(149,191,71,0.1)', cls: 'shopify' };
}

function normalizeChannel(ch) {
  if (['Amazon', 'eBay', 'Walmart', 'Temu'].includes(ch)) return ch;
  return 'Shopify Stores';
}

function groupShopify(channelsObj, isArray = false) {
  if (!channelsObj) return isArray ? [] : {};
  const grouped = {};
  const storeCount = {};
  
  const entries = isArray ? channelsObj.map(c => [c.channel || c.name, c]) : Object.entries(channelsObj);

  for (const [ch, data] of entries) {
    const norm = normalizeChannel(ch);
    if (!grouped[norm]) {
      grouped[norm] = JSON.parse(JSON.stringify(data));
      storeCount[norm] = 1;
      if (!isArray) grouped[norm].name = norm;
    } else {
      storeCount[norm]++;
      const g = grouped[norm];
      if (g.total_profit !== undefined) g.total_profit += (data.total_profit || 0);
      if (g.total_revenue !== undefined) g.total_revenue += (data.total_revenue || 0);
      if (g.order_count !== undefined) g.order_count += (data.order_count || 0);
      if (g.priced_skus !== undefined) g.priced_skus += (data.priced_skus || 0);
      if (g.unpriced_skus !== undefined) g.unpriced_skus += (data.unpriced_skus || 0);
      if (g.positive_profit_skus !== undefined) g.positive_profit_skus += (data.positive_profit_skus || 0);
      // Weighted avg_margin accumulation
      if (g.avg_margin !== undefined && data.avg_margin != null) {
        g.avg_margin = ((g.avg_margin * (storeCount[norm] - 1)) + data.avg_margin) / storeCount[norm];
      }
    }
  }
  
  if (!isArray) {
    const shop = grouped['Shopify Stores'];
    if (shop && shop.order_count > 0 && shop.total_profit !== undefined) {
      shop.avg_profit = shop.total_profit / shop.order_count;
    }
  }
  return isArray ? Object.values(grouped) : grouped;
}

// ── API ──
async function api(endpoint) {
  try {
    const resp = await fetch(`/api/${endpoint}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return await resp.json();
  } catch (e) {
    console.error(`API error (${endpoint}):`, e);
    return null;
  }
}

// ── Format helpers ──
function $(amt) {
  if (state.hideProfit) return '•••';
  if (amt == null) return '—';
  const n = parseFloat(amt);
  return (n < 0 ? '-' : '') + '$' + Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function pct(val) {
  if (state.hideProfit) return '•••';
  if (val == null) return '—';
  return parseFloat(val).toFixed(1) + '%';
}

function num(val) {
  if (val == null) return '—';
  return parseInt(val).toLocaleString();
}

// ── Secret Ctrl+H to toggle hide-profit mode ──
document.addEventListener('keydown', function(e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'h') {
    e.preventDefault();
    state.hideProfit = !state.hideProfit;
    renderPage();
  }
});

function profitClass(val) {
  if (val == null) return '';
  return parseFloat(val) >= 0 ? 'positive' : 'negative';
}

function truncate(str, len = 40) {
  if (!str) return '';
  return str.length > len ? str.substring(0, len) + '…' : str;
}

function chKey(name) {
  return name.toLowerCase().replace(/ /g, '_');
}

// ── Navigation ──
document.querySelectorAll('.nav-item').forEach(item => {
  item.addEventListener('click', () => {
    const page = item.dataset.page;
    if (page) navigateTo(page);
  });
});

function navigateTo(page) {
  state.currentPage = page;
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  const navEl = document.getElementById(`nav-${page}`);
  if (navEl) navEl.classList.add('active');
  renderPage();
}

// ── Main Render ──
async function renderPage() {
  const main = document.getElementById('main-content');
  main.innerHTML = '<div class="loading-overlay"><div class="spinner"></div><div class="loading-text">Loading data...</div></div>';

  switch (state.currentPage) {
    case 'dashboard': await renderDashboard(); break;
    case 'skus': await renderSKUExplorer(); break;
    case 'performers': await renderPerformers(); break;
    case 'channels': await renderChannelMatrix(); break;
    case 'orders': await renderOrders(); break;
    case 'validation': await renderValidation(); break;
    case 'shipping': await renderShipping(); break;
    case 'undefined': await renderUndefined(); break;
    case 'breakeven': await renderBreakEven(); break;
    case 'alerts': await renderAlerts(); break;
    case 'export': renderExport(); break;
    default: renderDashboard();
  }
}

// ══════════════════════════════════════════
// DASHBOARD
// ══════════════════════════════════════════
async function renderDashboard() {
  if (!state.summary) state.summary = await api('summary');
  if (!state.allOrders) state.allOrders = await api('all_orders');
  const s = state.summary;
  if (!s) return showError();

  const main = document.getElementById('main-content');
  const channels = s.channel_summaries || {};
  const wholesalers = s.wholesaler_summaries || {};

  // Timeframe filtering on orders
  const tf = state.orderState.timeframe || 'this_year';
  const allO = state.allOrders || [];
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  let filtered = allO;

  if (tf === 'today') {
    filtered = filtered.filter(o => new Date(o.date) >= today);
  } else if (tf === 'last_week') {
    const start = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
    filtered = filtered.filter(o => new Date(o.date) >= start);
  } else if (tf === 'last_30') {
    const start = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
    filtered = filtered.filter(o => new Date(o.date) >= start);
  } else if (tf === 'this_year') {
    const start = new Date(now.getFullYear(), 0, 1);
    filtered = filtered.filter(o => new Date(o.date) >= start);
  } else if (tf === 'last_12_months') {
    const start = new Date(now.getTime() - 365 * 24 * 60 * 60 * 1000);
    filtered = filtered.filter(o => new Date(o.date) >= start);
  } else if (tf === 'last_year') {
    const start = new Date(now.getFullYear() - 1, 0, 1);
    const end = new Date(now.getFullYear() - 1, 11, 31, 23, 59, 59);
    filtered = filtered.filter(o => { const d = new Date(o.date); return d >= start && d <= end; });
  }
  // 'all' — no filter

  // Compute filtered KPIs
  const filteredRevenue = filtered.reduce((acc, o) => acc + (o.revenue || 0), 0);
  const filteredProfit = filtered.reduce((acc, o) => acc + (o.actual_profit || 0), 0);
  const filteredOrders = filtered.length;
  const avgProfitPerOrder = filteredOrders ? filteredProfit / filteredOrders : 0;

  // Per-channel breakdown from filtered orders (individual channels, NOT grouped)
  const byCh = {};
  filtered.forEach(o => {
    const ch = o.channel; // Use raw channel name
    if (!byCh[ch]) byCh[ch] = { orders: 0, revenue: 0, profit: 0 };
    byCh[ch].orders++;
    byCh[ch].revenue += (o.revenue || 0);
    if (o.actual_profit != null) byCh[ch].profit += o.actual_profit;
  });

  // Total profit across all channels (catalog potential — not order-based)
  let totalProfit = 0;
  Object.values(channels).forEach(c => totalProfit += c.total_profit || 0);

  // Avg margin across channels
  const margins = Object.values(channels).map(c => c.avg_margin).filter(m => m);
  const avgMargin = margins.length ? (margins.reduce((a, b) => a + b, 0) / margins.length) : 0;

  // Timeline for dashboard
  const timelineHtml = generateTimelineHtml(filtered, tf);

  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>📊 Dashboard</h2>
        <p>Real-time profit overview across all sales channels</p>
      </div>

      <div class="health-bar">
        <div class="dot"></div>
        <span class="label">Status:</span> <span class="value text-success">Live</span>
        <span class="label">SKUs:</span> <span class="value">${num(s.total_skus)}</span>
        <span class="label">Channels:</span> <span class="value">${s.total_channels}</span>
        <span class="label">Orders:</span> <span class="value">${num(s.total_orders)}</span>
        <button class="btn btn-primary" onclick="refreshData()" style="margin-left:auto">🔄 Refresh</button>
      </div>

      <div class="table-controls" style="margin-bottom: 20px;">
        <div class="filter-chips">
          <button class="chip ${tf === 'today' ? 'active' : ''}" onclick="setDashboardTimeframe('today')">Today</button>
          <button class="chip ${tf === 'last_week' ? 'active' : ''}" onclick="setDashboardTimeframe('last_week')">Last 7 Days</button>
          <button class="chip ${tf === 'last_30' ? 'active' : ''}" onclick="setDashboardTimeframe('last_30')">Last 30 Days</button>
          <button class="chip ${tf === 'this_year' ? 'active' : ''}" onclick="setDashboardTimeframe('this_year')">This Year</button>
          <button class="chip ${tf === 'last_12_months' ? 'active' : ''}" onclick="setDashboardTimeframe('last_12_months')">Last 12 Months</button>
          <button class="chip ${tf === 'last_year' ? 'active' : ''}" onclick="setDashboardTimeframe('last_year')">Last Year</button>
          <button class="chip ${tf === 'all' ? 'active' : ''}" onclick="setDashboardTimeframe('all')">All Time</button>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card total">
          <div class="kpi-label">✅ Actual Profit (from Orders)</div>
          <div class="kpi-value ${profitClass(filteredProfit)}">${$(filteredProfit)}</div>
          <div class="kpi-sub">${num(filteredOrders)} completed orders</div>
        </div>
        <div class="kpi-card total">
          <div class="kpi-label">Total Revenue</div>
          <div class="kpi-value">${$(filteredRevenue)}</div>
          <div class="kpi-sub">${$(avgProfitPerOrder)} avg profit/order</div>
        </div>
        <div class="kpi-card total">
          <div class="kpi-label">Total SKUs in Catalog</div>
          <div class="kpi-value">${num(s.total_skus)}</div>
          <div class="kpi-sub"><span class="tag blue">${Object.keys(wholesalers).length} wholesalers</span> <span class="tag green">${s.total_channels} channels</span></div>
        </div>
        <div class="kpi-card total">
          <div class="kpi-label">Avg Margin</div>
          <div class="kpi-value ${avgMargin >= 0 ? 'positive' : 'negative'}">${pct(avgMargin)}</div>
          <div class="kpi-sub">Best: <span style="color:${getChannelColor(s.best_channel).color}">${s.best_channel || '—'}</span></div>
        </div>
      </div>

      <div class="card" style="margin-bottom:24px; padding:12px 16px; background:rgba(102,126,234,0.05); border-left:3px solid var(--accent);">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
          <div><strong>📊 Per-SKU Catalog Potential:</strong> ${$(totalProfit)} <span style="color:var(--text-muted); font-size:0.8rem">(theoretical sum if every SKU sold once on its best channel — not actual earnings)</span></div>
        </div>
      </div>

      ${timelineHtml}

      <h3 style="margin:24px 0 16px; font-weight:700;">Performance by Channel (Filtered)</h3>
      <div class="channel-grid">
        ${Object.entries(byCh).sort((a,b) => b[1].profit - a[1].profit).map(([ch, data]) => {
          const cc = getChannelColor(ch);
          const avgP = data.orders ? data.profit / data.orders : 0;
          const margin = data.revenue ? (data.profit / data.revenue * 100) : 0;
          return `
            <div class="channel-card" style="border-top:3px solid ${cc.color}; cursor:pointer" onclick="this.querySelector('.channel-detail').classList.toggle('hidden')">
              <div class="channel-card-header">
                <div class="channel-name">
                  <span class="channel-dot" style="background:${cc.color}"></span>
                  ${ch}
                </div>
                <span class="tag ${data.profit >= 0 ? 'green' : 'red'}">${num(data.orders)} orders</span>
              </div>
              <div class="channel-profit ${profitClass(data.profit)}">${$(data.profit)}</div>
              <div class="channel-stats">
                <div class="channel-stat">
                  <span class="channel-stat-label">Revenue</span>
                  <span class="channel-stat-value">${$(data.revenue)}</span>
                </div>
                <div class="channel-stat">
                  <span class="channel-stat-label">Avg Profit/Order</span>
                  <span class="channel-stat-value ${profitClass(avgP)}">${$(avgP)}</span>
                </div>
              </div>
              <div class="channel-detail hidden" style="margin-top:12px; padding-top:12px; border-top:1px solid var(--border)">
                <div class="channel-stats">
                  <div class="channel-stat">
                    <span class="channel-stat-label">Margin</span>
                    <span class="channel-stat-value ${margin >= 0 ? 'text-success' : 'text-danger'}">${margin.toFixed(1)}%</span>
                  </div>
                  <div class="channel-stat">
                    <span class="channel-stat-label">Avg Revenue/Order</span>
                    <span class="channel-stat-value">${$(data.orders ? data.revenue / data.orders : 0)}</span>
                  </div>
                  <div class="channel-stat">
                    <span class="channel-stat-label">Total Cost</span>
                    <span class="channel-stat-value">${$(data.revenue - data.profit)}</span>
                  </div>
                  <div class="channel-stat">
                    <span class="channel-stat-label">% of Total Profit</span>
                    <span class="channel-stat-value">${filteredProfit ? (data.profit / filteredProfit * 100).toFixed(1) : 0}%</span>
                  </div>
                </div>
              </div>
            </div>
          `;
        }).join('')}
      </div>

      <h3 style="margin:24px 0 16px; font-weight:700;">Channel Catalog Overview</h3>
      <div class="channel-grid">
        ${Object.entries(channels).map(([name, ch]) => renderChannelCard(name, ch)).join('')}
      </div>

      <h3 style="margin:24px 0 16px; font-weight:700;">Wholesaler Overview</h3>
      <div class="kpi-grid">
        ${Object.entries(wholesalers).map(([name, ws]) => `
          <div class="kpi-card total">
            <div class="kpi-label">${name}</div>
            <div class="kpi-value">${num(ws.total_skus)}</div>
            <div class="kpi-sub">
              Avg Cost: ${$(ws.avg_cost)} &nbsp;|&nbsp; Ship: ${$(ws.shipping_cost)}
            </div>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

function setDashboardTimeframe(tf) {
  state.orderState.timeframe = tf;
  renderDashboard();
}

function renderChannelCard(name, ch) {
  const cc = getChannelColor(name);
  const totalSkus = (ch.priced_skus || 0) + (ch.unpriced_skus || 0);
  const profitPerSku = ch.priced_skus ? (ch.total_profit || 0) / ch.priced_skus : 0;
  const underpricedCount = (ch.priced_skus || 0) - (ch.positive_profit_skus || 0);
  return `
    <div class="channel-card" style="border-top: 3px solid ${cc.color}; cursor:pointer" onclick="this.querySelector('.channel-detail').classList.toggle('hidden')">
      <div class="channel-card-header">
        <div class="channel-name">
          <span class="channel-dot" style="background:${cc.color}"></span>
          ${name}
        </div>
        <span class="tag ${ch.avg_margin >= 0 ? 'green' : 'red'}">${pct(ch.avg_margin)} margin</span>
      </div>
      <div class="channel-profit" style="color:var(--text-primary)">${num(totalSkus)} <span style="font-size:0.7rem; color:var(--text-muted)">catalog SKUs</span></div>
      <div class="channel-stats">
        <div class="channel-stat">
          <span class="channel-stat-label">Priced</span>
          <span class="channel-stat-value">${num(ch.priced_skus)}</span>
        </div>
        <div class="channel-stat">
          <span class="channel-stat-label">Unpriced</span>
          <span class="channel-stat-value text-warning">${num(ch.unpriced_skus)}</span>
        </div>
        <div class="channel-stat">
          <span class="channel-stat-label">Avg Price</span>
          <span class="channel-stat-value">${$(ch.avg_price)}</span>
        </div>
        <div class="channel-stat">
          <span class="channel-stat-label">Profitable</span>
          <span class="channel-stat-value text-success">${num(ch.positive_profit_skus)}</span>
        </div>
      </div>
      <div class="coverage-bar">
        <div class="coverage-fill" style="width:${ch.coverage_pct}%; background:${cc.color}"></div>
      </div>
      <div style="text-align:right; margin-top:4px; font-size:0.7rem; color:var(--text-muted)">
        ${pct(ch.coverage_pct)} coverage
      </div>
      <div class="channel-detail hidden" style="margin-top:12px; padding-top:12px; border-top:1px solid var(--border)">
        <div class="channel-stats">
          <div class="channel-stat">
            <span class="channel-stat-label">Catalog Profit</span>
            <span class="channel-stat-value ${profitClass(ch.total_profit)}">${$(ch.total_profit)}</span>
          </div>
          <div class="channel-stat">
            <span class="channel-stat-label">Avg Profit/SKU</span>
            <span class="channel-stat-value ${profitClass(profitPerSku)}">${$(profitPerSku)}</span>
          </div>
          <div class="channel-stat">
            <span class="channel-stat-label">Underpriced</span>
            <span class="channel-stat-value text-danger">${num(underpricedCount)}</span>
          </div>
          <div class="channel-stat">
            <span class="channel-stat-label">Avg Revenue</span>
            <span class="channel-stat-value">${$(ch.avg_revenue)}</span>
          </div>
        </div>
      </div>
    </div>
  `;
}

// ══════════════════════════════════════════
// SKU EXPLORER
// ══════════════════════════════════════════
async function renderSKUExplorer() {
  const params = new URLSearchParams({
    page: state.skuPage,
    page_size: 50,
    search: state.skuSearch,
    wholesaler: state.skuFilters.wholesaler,
    channel: state.skuFilters.channel,
    status: state.skuFilters.status,
  });
  if (state.skuSort.by) {
    params.set('sort_by', state.skuSort.by);
    params.set('sort_dir', state.skuSort.dir);
  }

  state.skuData = await api(`skus?${params}`);
  const d = state.skuData;
  if (!d) return showError();
  if (!state.summary) state.summary = await api('summary');

  const channels = Object.keys(state.summary?.channel_summaries || {});
  const wholesalers = Object.keys(state.summary?.wholesaler_summaries || {});

  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>📦 SKU Explorer</h2>
        <p>Browse, search, and filter all ${num(d.total)} SKUs with per-channel profit</p>
      </div>

      <div class="table-controls">
        <div class="search-box">
          <span class="icon">🔍</span>
          <input type="text" id="sku-search" placeholder="Search by SKU or title..."
                 value="${state.skuSearch}" oninput="debounceSearch(this.value)">
        </div>
        <select class="filter-select" id="filter-wholesaler" onchange="filterWholesaler(this.value)">
          <option value="">All Wholesalers</option>
          ${wholesalers.map(w => `<option value="${w}" ${state.skuFilters.wholesaler === w ? 'selected' : ''}>${w}</option>`).join('')}
        </select>
        <select class="filter-select" id="filter-sort" onchange="sortSKUs(this.value)">
          <option value="">Sort by...</option>
          <option value="best_profit:desc" ${state.skuSort.by === 'best_profit' && state.skuSort.dir === 'desc' ? 'selected' : ''}>Best Profit ↓</option>
          <option value="best_profit:asc" ${state.skuSort.by === 'best_profit' && state.skuSort.dir === 'asc' ? 'selected' : ''}>Best Profit ↑</option>
          <option value="actual_cost:desc">Cost ↓</option>
          <option value="actual_cost:asc">Cost ↑</option>
          ${channels.map(ch => `<option value="${chKey(ch)}_profit:desc">${ch} Profit ↓</option>`).join('')}
        </select>
      </div>

      <div class="card">
        <div class="data-table-wrap" style="max-height:65vh; overflow-y:auto">
          <table class="data-table">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Title</th>
                <th>Wholesaler</th>
                <th>Cost</th>
                ${channels.map(ch => `
                  <th style="color:${getChannelColor(ch).color}">${ch}<br><small>Profit</small></th>
                `).join('')}
                <th>Best Channel</th>
                <th>Best Profit</th>
              </tr>
            </thead>
            <tbody>
              ${d.data.map(row => `
                <tr>
                  <td class="sku">${row.sku}</td>
                  <td class="title" title="${row.title || ''}">${truncate(row.title, 30)}</td>
                  <td>${row.wholesaler}</td>
                  <td>${$(row.actual_cost)}</td>
                  ${channels.map(ch => {
                    const k = chKey(ch);
                    const status = row[`${k}_status`];
                    const profit = row[`${k}_profit`];
                    if (status && status !== 'Undefined') {
                      return `<td><span class="profit ${profitClass(profit)}">${$(profit)}</span></td>`;
                    } else {
                      return `<td><span class="status-badge undefined">—</span></td>`;
                    }
                  }).join('')}
                  <td style="color:${row.best_channel ? getChannelColor(row.best_channel).color : 'inherit'}">${row.best_channel || '—'}</td>
                  <td><span class="profit ${profitClass(row.best_profit)}">${$(row.best_profit)}</span></td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>

        <div class="pagination">
          <div class="pagination-info">
            Showing ${(d.page - 1) * d.page_size + 1}–${Math.min(d.page * d.page_size, d.total)} of ${num(d.total)}
          </div>
          <div class="pagination-buttons">
            <button onclick="skuPrev()" ${d.page <= 1 ? 'disabled' : ''}>← Prev</button>
            ${renderPageButtons(d.page, d.total_pages)}
            <button onclick="skuNext()" ${d.page >= d.total_pages ? 'disabled' : ''}>Next →</button>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderPageButtons(current, total) {
  const pages = [];
  const start = Math.max(1, current - 2);
  const end = Math.min(total, current + 2);
  for (let i = start; i <= end; i++) {
    pages.push(`<button class="${i === current ? 'active' : ''}" onclick="skuGo(${i})">${i}</button>`);
  }
  return pages.join('');
}

let searchTimeout;
function debounceSearch(val) {
  clearTimeout(searchTimeout);
  searchTimeout = setTimeout(() => {
    state.skuSearch = val;
    state.skuPage = 1;
    renderSKUExplorer();
  }, 300);
}

function filterWholesaler(val) { state.skuFilters.wholesaler = val; state.skuPage = 1; renderSKUExplorer(); }
function sortSKUs(val) {
  if (val) {
    const [by, dir] = val.split(':');
    state.skuSort = { by, dir };
  } else {
    state.skuSort = { by: null, dir: 'desc' };
  }
  state.skuPage = 1;
  renderSKUExplorer();
}
function skuPrev() { state.skuPage = Math.max(1, state.skuPage - 1); renderSKUExplorer(); }
function skuNext() { state.skuPage++; renderSKUExplorer(); }
function skuGo(p) { state.skuPage = p; renderSKUExplorer(); }

// ══════════════════════════════════════════
// TOP PERFORMERS
// ══════════════════════════════════════════
async function renderPerformers() {
  if (!state.performers) state.performers = await api('top-performers?n=20');
  const p = state.performers;
  if (!p) return showError();

  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>🏆 Top & Bottom Performers</h2>
        <p>The most and least profitable SKUs across all channels</p>
      </div>
      <div class="performers-grid">
        <div class="card">
          <div class="card-header">
            <span class="card-title">🚀 Top 20 Most Profitable</span>
          </div>
          <ul class="performer-list">
            ${(p.top || []).map((item, i) => renderPerformerItem(item, i, 'top')).join('')}
          </ul>
        </div>
        <div class="card">
          <div class="card-header">
            <span class="card-title">⚠️ Bottom 20 Least Profitable</span>
          </div>
          <ul class="performer-list">
            ${(p.bottom || []).map((item, i) => renderPerformerItem(item, i, 'bottom')).join('')}
          </ul>
        </div>
      </div>
    </div>
  `;
}

function renderPerformerItem(item, index, type) {
  const cc = getChannelColor(item.best_channel);
  return `
    <li class="performer-item">
      <div class="performer-rank ${index < 3 ? 'top-3' : 'other'}">${index + 1}</div>
      <div class="performer-info">
        <div class="performer-sku">${item.sku}</div>
        <div class="performer-title">${truncate(item.title, 35)}</div>
      </div>
      <div style="text-align:right">
        <div class="performer-profit ${profitClass(item.best_profit)}">${$(item.best_profit)}</div>
        <div class="performer-channel" style="color:${cc.color}">${item.best_channel || '—'}</div>
      </div>
    </li>
  `;
}

// ══════════════════════════════════════════
// CHANNEL MATRIX
// ══════════════════════════════════════════
async function renderChannelMatrix() {
  if (!state.channelComparison) state.channelComparison = await api('channel-comparison');
  const c = state.channelComparison;
  if (!c) return showError();

  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>🔀 Channel Optimization Matrix</h2>
        <p>${num(c.total_multi_channel)} SKUs listed on 2+ channels — which channel wins for each?</p>
      </div>

      <h3 style="margin-bottom:16px; font-weight:600;">Channel Wins</h3>
      <div class="wins-grid" style="margin-bottom:28px">
        ${Object.entries(c.channel_wins || {})
          .sort((a, b) => b[1] - a[1])
          .map(([name, count]) => {
            const cc = getChannelColor(name);
            return `
              <div class="wins-card" style="border-top:3px solid ${cc.color}">
                <div class="wins-count" style="color:${cc.color}">${num(count)}</div>
                <div class="wins-label">${name}</div>
              </div>
            `;
          }).join('')}
      </div>

      <div class="card">
        <div class="card-header">
          <span class="card-title">Multi-Channel SKUs (Top 100)</span>
        </div>
        <div class="data-table-wrap" style="max-height:50vh; overflow-y:auto">
          <table class="data-table">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Wholesaler</th>
                <th>Cost</th>
                <th>Best Channel</th>
                <th>Best Profit</th>
              </tr>
            </thead>
            <tbody>
              ${(c.data || []).map(row => `
                <tr>
                  <td class="sku">${row.sku}</td>
                  <td>${row.wholesaler}</td>
                  <td>${$(row.actual_cost)}</td>
                  <td style="color:${row.best_channel ? getChannelColor(row.best_channel).color : 'inherit'}">${row.best_channel || '—'}</td>
                  <td><span class="profit ${profitClass(row.best_profit)}">${$(row.best_profit)}</span></td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>

      <h3 style="margin:24px 0 16px; font-weight:700;">Channel Catalog Overview</h3>
      <div class="channel-grid">
        ${state.summary ? Object.entries(state.summary.channel_summaries || {}).map(([name, ch]) => renderChannelCard(name, ch)).join('') : '<div style="color:var(--text-muted)">Loading channel data...</div>'}
      </div>
    </div>
  `;
}

// ══════════════════════════════════════════
// ORDER HISTORY
// ══════════════════════════════════════════
async function renderOrders() {
  if (!state.allOrders) state.allOrders = await api('all_orders');
  const allO = state.allOrders;
  if (!allO) return showError();

  let filtered = allO;
  const search = state.orderState.searchSku.trim().toUpperCase();
  if (search) {
     filtered = filtered.filter(o => 
       (o.skus && o.skus.some(s => s.toUpperCase().includes(search))) || 
       (o.item_title && o.item_title.toUpperCase().includes(search)) ||
       (o.order_id && o.order_id.toString().toUpperCase().includes(search))
     );
  }

  let timeFiltered = filtered;
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  
  if (state.orderState.timeframe === 'this_year') {
      const start = new Date(now.getFullYear(), 0, 1);
      timeFiltered = timeFiltered.filter(o => new Date(o.date) >= start);
  } else if (state.orderState.timeframe === 'last_30') {
      const start = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
      timeFiltered = timeFiltered.filter(o => new Date(o.date) >= start);
  } else if (state.orderState.timeframe === 'last_week') {
      const start = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
      timeFiltered = timeFiltered.filter(o => new Date(o.date) >= start);
  } else if (state.orderState.timeframe === 'today') {
      timeFiltered = timeFiltered.filter(o => new Date(o.date) >= today);
  } else if (state.orderState.timeframe === 'last_year') {
      const start = new Date(now.getFullYear() - 1, 0, 1);
      const end = new Date(now.getFullYear() - 1, 11, 31, 23, 59, 59);
      timeFiltered = timeFiltered.filter(o => {
          const d = new Date(o.date);
          return d >= start && d <= end;
      });
  }

  let totalOrders = timeFiltered.length;
  let totalItems = 0;
  let byCh = {};
  
  timeFiltered.forEach(o => {
      totalItems += o.item_count;
      const normCh = normalizeChannel(o.channel);
      if (!byCh[normCh]) byCh[normCh] = { order_count: 0, total_revenue: 0, total_profit: 0, shipping_sum: 0, _profits: [] };
      byCh[normCh].order_count++;
      byCh[normCh].total_revenue += (o.revenue || 0);
      if (o.actual_profit !== null && o.actual_profit !== undefined) {
         byCh[normCh].total_profit += o.actual_profit;
         byCh[normCh]._profits.push(o.actual_profit);
      }
      byCh[normCh].shipping_sum += ((o.shipping_per_item || o.shipping_flat || 6) * o.item_count);
  });

  const timelineHtml = generateTimelineHtml(timeFiltered, state.orderState.timeframe);

  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>📋 Order History & Actuals</h2>
        <p>${num(totalOrders)} completed orders in this view — real P&L data</p>
      </div>

      <div class="table-controls" style="margin-bottom: 24px;">
        <div class="search-box">
          <span class="icon">🔍</span>
          <input type="text" placeholder="Search by item name, SKU, or Order ID..." value="${state.orderState.searchSku}" oninput="debounceOrderSearch(this.value)">
        </div>
        <div class="filter-chips">
          <button class="chip ${state.orderState.timeframe === 'today' ? 'active' : ''}" onclick="setOrderTimeframe('today')">Today</button>
          <button class="chip ${state.orderState.timeframe === 'last_week' ? 'active' : ''}" onclick="setOrderTimeframe('last_week')">Last 7 Days</button>
          <button class="chip ${state.orderState.timeframe === 'last_30' ? 'active' : ''}" onclick="setOrderTimeframe('last_30')">Last 30 Days</button>
          <button class="chip ${state.orderState.timeframe === 'this_year' ? 'active' : ''}" onclick="setOrderTimeframe('this_year')">This Year</button>
          <button class="chip ${state.orderState.timeframe === 'last_year' ? 'active' : ''}" onclick="setOrderTimeframe('last_year')">Last Year</button>
          <button class="chip ${state.orderState.timeframe === 'all' ? 'active' : ''}" onclick="setOrderTimeframe('all')">All Time</button>
        </div>
      </div>

      ${timelineHtml}

      <div class="kpi-grid" style="margin-top: 24px;">
        <div class="kpi-card total">
          <div class="kpi-label">Filtered Orders</div>
          <div class="kpi-value">${num(totalOrders)}</div>
        </div>
        <div class="kpi-card total">
          <div class="kpi-label">Avg Items/Order</div>
          <div class="kpi-value">${totalOrders ? (totalItems/totalOrders).toFixed(2) : 0}</div>
        </div>
      </div>

      <h3 style="margin:20px 0 16px; font-weight:600;">Performance by Channel (Grouped)</h3>
      <div class="order-grid">
        ${Object.entries(byCh).map(([ch, data]) => {
          const cc = getChannelColor(ch);
          const avgProfit = data._profits.length ? (data.total_profit / data._profits.length) : 0;
          const avgShip = data.order_count ? (data.shipping_sum / data.order_count) : 0;
          return `
            <div class="order-card" style="border-top:3px solid ${cc.color}">
              <h4 style="color:${cc.color}">${ch}</h4>
              <div class="order-stat-row"><span class="label">Orders</span><span class="value">${num(data.order_count)}</span></div>
              <div class="order-stat-row"><span class="label">Total Revenue</span><span class="value">${$(data.total_revenue)}</span></div>
              <div class="order-stat-row"><span class="label">Total Profit</span><span class="value ${profitClass(data.total_profit)}">${$(data.total_profit)}</span></div>
              <div class="order-stat-row"><span class="label">Avg Profit/Order</span><span class="value ${profitClass(avgProfit)}">${$(avgProfit)}</span></div>
              <div class="order-stat-row"><span class="label">Avg Ship/Order</span><span class="value">${$(avgShip)}</span></div>
            </div>
          `;
        }).join('')}
      </div>

      <h3 style="margin:20px 0 16px; font-weight:600;">Filtered Orders List (Latest 200)</h3>
      <div class="card">
        <div class="data-table-wrap" style="max-height:40vh; overflow-y:auto">
          <table class="data-table">
            <thead>
              <tr><th>Order ID</th><th>Date</th><th>Channel</th><th>Item</th><th>SKU</th><th>Revenue</th><th>Cost</th><th>Profit</th></tr>
            </thead>
            <tbody>
              ${timeFiltered.slice(-200).reverse().map(r => {
                const skuText = (r.skus || []).join(', ') || '—';
                const titleText = truncate(r.item_title || '', 40);
                return `
                <tr>
                  <td class="font-mono">${r.order_id}</td>
                  <td>${r.date ? r.date.substring(0, 10) : ''}</td>
                  <td style="color:${getChannelColor(normalizeChannel(r.channel)).color}">${normalizeChannel(r.channel)}</td>
                  <td class="title" title="${r.item_title || ''}">${titleText}</td>
                  <td class="sku">${skuText}</td>
                  <td>${$(r.revenue)}</td>
                  <td>${$(r.order_cost)}</td>
                  <td><span class="profit ${profitClass(r.actual_profit)}">${$(r.actual_profit)}</span></td>
                </tr>
              `}).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

// ── Order History helpers ──
function setOrderTimeframe(tf) {
  state.orderState.timeframe = tf;
  renderOrders();
}

let orderSearchTimeout;
function debounceOrderSearch(val) {
  clearTimeout(orderSearchTimeout);
  orderSearchTimeout = setTimeout(() => {
    state.orderState.searchSku = val;
    renderOrders();
  }, 300);
}

function generateTimelineHtml(orders, timeframe) {
  if (!orders || orders.length === 0) return '<div class="card" style="padding:24px; text-align:center; color:var(--text-muted)">No orders in this timeframe to chart.</div>';

  const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

  // Smart bucketing based on timeframe
  function getBucketKey(dateStr) {
    const d = new Date(dateStr);
    if (timeframe === 'today') {
      return 'H:' + String(d.getHours()).padStart(2, '0');
    } else if (timeframe === 'last_week' || timeframe === 'last_30') {
      // Daily
      return 'D:' + dateStr.substring(0, 10);
    } else if (timeframe === 'this_year' || timeframe === 'last_12_months') {
      // Weekly — group by ISO week start (Monday)
      const day = d.getDay();
      const diff = d.getDate() - day + (day === 0 ? -6 : 1);
      const monday = new Date(d.getFullYear(), d.getMonth(), diff);
      const mm = String(monday.getMonth() + 1).padStart(2, '0');
      const dd = String(monday.getDate()).padStart(2, '0');
      return 'W:' + monday.getFullYear() + '-' + mm + '-' + dd;
    } else {
      // Monthly for last_year, all
      return 'M:' + dateStr.substring(0, 7);
    }
  }

  function formatLabel(key) {
    const type = key.substring(0, 2);
    const val = key.substring(2);
    if (type === 'H:') return val + ':00';
    if (type === 'D:') {
      const d = new Date(val);
      return months[d.getMonth()] + ' ' + d.getDate();
    }
    if (type === 'W:') {
      const d = new Date(val);
      const end = new Date(d.getTime() + 6 * 24 * 60 * 60 * 1000);
      if (d.getMonth() === end.getMonth()) {
        return months[d.getMonth()] + ' ' + d.getDate() + '–' + end.getDate();
      }
      return months[d.getMonth()] + ' ' + d.getDate() + '–' + months[end.getMonth()] + ' ' + end.getDate();
    }
    if (type === 'M:') {
      const parts = val.split('-');
      return months[parseInt(parts[1]) - 1];
    }
    return val;
  }

  const buckets = {};
  orders.forEach(o => {
    if (!o.date) return;
    const key = getBucketKey(o.date);
    if (!buckets[key]) buckets[key] = { revenue: 0, profit: 0, orders: 0 };
    buckets[key].revenue += (o.revenue || 0);
    if (o.actual_profit != null) buckets[key].profit += o.actual_profit;
    buckets[key].orders++;
  });

  const sortedKeys = Object.keys(buckets).sort();
  if (sortedKeys.length === 0) return '';

  const maxProfit = Math.max(...sortedKeys.map(k => Math.abs(buckets[k].profit)), 1);
  const showValues = sortedKeys.length <= 20;
  const showEveryNthLabel = sortedKeys.length > 30 ? Math.ceil(sortedKeys.length / 20) : 1;
  const bucketType = timeframe === 'today' ? 'hourly' :
    (timeframe === 'last_week' || timeframe === 'last_30') ? 'daily' :
    (timeframe === 'this_year' || timeframe === 'last_12_months') ? 'weekly' : 'monthly';

  let barsHtml = '';
  sortedKeys.forEach((key, idx) => {
    const b = buckets[key];
    const profitH = Math.max(Math.abs(b.profit) / maxProfit * 180, 4);
    const color = b.profit >= 0 ? 'var(--success)' : 'var(--danger)';
    const label = formatLabel(key);
    const valText = state.hideProfit ? '•••' : '$' + b.profit.toFixed(0);
    const tipText = state.hideProfit ? '•••' : label + ' | Revenue: $' + b.revenue.toFixed(0) + ' | Profit: $' + b.profit.toFixed(0) + ' | ' + b.orders + ' orders';
    const showLabel = (idx % showEveryNthLabel === 0) || idx === sortedKeys.length - 1;

    barsHtml += '<div class="timeline-bar" title="' + tipText + '">' +
      (showValues ? '<div class="timeline-bar-value">' + valText + '</div>' : '') +
      '<div class="timeline-bar-fill profit" style="height:' + profitH + 'px; background:' + color + '"></div>' +
      (showLabel ? '<div class="timeline-bar-label">' + label + '</div>' : '') +
    '</div>';
  });

  return '<div class="card" style="margin-bottom:24px; padding:20px">' +
    '<div class="card-header" style="margin-bottom:8px"><span class="card-title">📈 Profit Timeline</span>' +
      '<span style="font-size:0.78rem; color:var(--text-muted)">' + sortedKeys.length + ' ' + bucketType + ' periods</span>' +
    '</div>' +
    '<div class="timeline-chart" style="height:240px">' + barsHtml + '</div>' +
    '<div class="timeline-legend">' +
      '<span>🟩 Profit</span>' +
      '<span>🟥 Loss</span>' +
    '</div>' +
  '</div>';
}

// ══════════════════════════════════════════
// ESTIMATE vs ACTUAL
// ══════════════════════════════════════════
async function renderValidation() {
  if (!state.validation) state.validation = await api('validation');
  const v = state.validation;
  if (!v || v.mae == null) {
    const main = document.getElementById('main-content');
    main.innerHTML = `<div class="page"><div class="page-header"><h2>✅ Estimate vs Actual</h2></div><div class="empty-state"><div class="icon">📭</div><p>No validation data available yet. Need completed orders with both actual and estimated profit.</p></div></div>`;
    return;
  }

  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>✅ Estimate vs Actual Accuracy</h2>
        <p>How well do profit estimates match real order outcomes?</p>
      </div>

      <div class="validation-grid">
        <div class="validation-card">
          <div class="validation-value text-info">${$(v.mae)}</div>
          <div class="validation-label">Mean Absolute Error</div>
        </div>
        <div class="validation-card">
          <div class="validation-value ${v.bias >= 0 ? 'text-warning' : 'text-info'}">${v.bias >= 0 ? '+' : ''}${$(v.bias)}</div>
          <div class="validation-label">Systematic Bias<br><small>${v.bias >= 0 ? 'Estimates too high' : 'Estimates too low'}</small></div>
        </div>
        <div class="validation-card">
          <div class="validation-value text-success">${pct(v.within_1_dollar)}</div>
          <div class="validation-label">Within $1.00</div>
        </div>
        <div class="validation-card">
          <div class="validation-value text-success">${pct(v.within_5_dollars)}</div>
          <div class="validation-label">Within $5.00</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <span class="card-title">Comparison Details (${num(v.total_compared)} orders)</span>
        </div>
        <div class="data-table-wrap" style="max-height:45vh; overflow-y:auto">
          <table class="data-table">
            <thead><tr><th>Order</th><th>Channel</th><th>Items</th><th>Estimated</th><th>Actual</th><th>Difference</th></tr></thead>
            <tbody>
              ${(v.comparisons || []).map(r => {
                const diff = (r.actual_profit || 0) - (r.estimated_profit || 0);
                return `
                  <tr>
                    <td class="font-mono">${r.order_id}</td>
                    <td style="color:${getChannelColor(r.channel).color}">${r.channel}</td>
                    <td>${r.item_count}</td>
                    <td>${$(r.estimated_profit)}</td>
                    <td>${$(r.actual_profit)}</td>
                    <td><span class="profit ${profitClass(diff)}">${$(diff)}</span></td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

// ══════════════════════════════════════════
// SHIPPING INSIGHTS
// ══════════════════════════════════════════
async function renderShipping() {
  if (!state.orders) state.orders = await api('orders');
  const o = state.orders;
  if (!o) return showError();
  const sa = o.shipping_amortization || {};

  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>🚚 Shipping Amortization Insights</h2>
        <p>How multi-item orders reduce effective shipping costs and improve margins</p>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card total">
          <div class="kpi-label">Single-Item Orders</div>
          <div class="kpi-value">${num(sa.single_item_orders)}</div>
          <div class="kpi-sub">Ship/item: ${$(sa.avg_shipping_single || 6)}</div>
        </div>
        <div class="kpi-card total">
          <div class="kpi-label">Multi-Item Orders</div>
          <div class="kpi-value text-success">${num(sa.multi_item_orders)}</div>
          <div class="kpi-sub">Ship/item: <span class="text-success fw-bold">${$(sa.avg_shipping_per_item_multi)}</span></div>
        </div>
        <div class="kpi-card total">
          <div class="kpi-label">Avg Items (Multi)</div>
          <div class="kpi-value">${sa.avg_items_multi}</div>
          <div class="kpi-sub">Items per multi-item order</div>
        </div>
        <div class="kpi-card total">
          <div class="kpi-label">Savings per Order</div>
          <div class="kpi-value text-success">${$((sa.avg_shipping_single || 6) - (sa.avg_shipping_per_item_multi || 6))}</div>
          <div class="kpi-sub">vs single-item shipping</div>
        </div>
      </div>

      <div class="insights-grid">
        <div class="card">
          <div class="card-header"><span class="card-title">Shipping Cost per Item by Channel</span></div>
          <div class="chart-container">
            <div class="bar-chart">
              ${Object.entries(o.by_channel || {}).map(([ch, data]) => {
                const cc = getChannelColor(ch);
                const maxShip = 7;
                const pctW = (data.avg_shipping_per_item / maxShip) * 100;
                return `
                  <div class="bar-row">
                    <div class="bar-label">${ch}</div>
                    <div class="bar-track">
                      <div class="bar-fill" style="width:${pctW}%; background:${cc.color}">${$(data.avg_shipping_per_item)}</div>
                    </div>
                    <div class="bar-value">${data.avg_items_per_order} items/order</div>
                  </div>
                `;
              }).join('')}
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-header"><span class="card-title">💡 Key Insights</span></div>
          <div style="padding:8px 0; font-size:0.9rem; line-height:1.8; color:var(--text-secondary)">
            <p>✦ Multi-item orders save <strong class="text-success">${$((sa.avg_shipping_single || 6) - (sa.avg_shipping_per_item_multi || 6))}</strong> per item on shipping</p>
            <p>✦ The <strong>Conservative Estimate</strong> assumes $6–7 per item (worst case)</p>
            <p>✦ The <strong>Adjusted Estimate</strong> uses per-channel historical shipping amortization</p>
            <p>✦ Channels with more multi-item orders are <strong>more profitable</strong> than the estimator suggests</p>
            <p style="margin-top:12px; color:var(--text-muted)">Tip: Encourage bundles and multi-item orders on channels where single-item orders dominate.</p>
          </div>
        </div>
      </div>
    </div>
  `;
}

// ══════════════════════════════════════════
// UNDEFINED PROFIT PRIORITY
// ══════════════════════════════════════════
async function renderUndefined() {
  if (!state.allSkus) state.allSkus = await api('all_skus');
  if (!state.allSkus) return showError();

  const channels = [...new Set(Object.keys(state.allSkus[0] || {}).filter(k => k.endsWith('_status')).map(k => k.replace('_status', '')))];
  const filter = state.undefinedState.filter;
  const showAll = filter === 'all';
  
  const issuesByCh = {};
  channels.forEach(ch => {
    issuesByCh[ch] = { missing: [], underpricedInStock: [], underpricedOut: [] };
  });

  state.allSkus.forEach(row => {
    channels.forEach(ch => {
      const st = row[ch + '_status'];
      const item = { sku: row.sku, title: row.title, cost: row.actual_cost, profit: row[ch + '_profit'], qty: row[ch + '_qty'] || 0 };
      if (st === 'Undefined') issuesByCh[ch].missing.push(item);
      else if (st === 'Underpriced (In Stock)') issuesByCh[ch].underpricedInStock.push(item);
      else if (st === 'Underpriced (Out of Stock)') issuesByCh[ch].underpricedOut.push(item);
      else if (st === 'Underpriced') issuesByCh[ch].underpricedInStock.push(item);
    });
  });

  // Build channel cards procedurally to avoid nested template issues
  let channelCardsHtml = '';
  channels.forEach(ch => {
    const cc = getChannelColor(ch);
    const data = issuesByCh[ch];
    
    let displayList = [];
    if (showAll) {
      displayList = [...data.underpricedInStock.map(i=>({...i, type: 'Underpriced (In Stock)', badge: 'danger'})),
                     ...data.missing.map(i=>({...i, type: 'Missing Price', badge: 'warning'})),
                     ...data.underpricedOut.map(i=>({...i, type: 'Underpriced (Out of Stock)', badge: 'muted'}))];
    } else if (filter === 'instock') {
      displayList = data.underpricedInStock.map(i=>({...i, type: 'Underpriced (In Stock)', badge: 'danger'}));
    } else if (filter === 'outofstock') {
      displayList = data.underpricedOut.map(i=>({...i, type: 'Underpriced (Out of Stock)', badge: 'muted'}));
    } else if (filter === 'missing') {
      displayList = data.missing.map(i=>({...i, type: 'Missing Price', badge: 'warning'}));
    }
    
    displayList.sort((a,b) => b.cost - a.cost);
    const limitCount = displayList.length;
    const top50 = displayList.slice(0, 50);
    if (limitCount === 0) return;

    let rowsHtml = top50.map(item =>
      '<tr>' +
        '<td><span class="status-badge ' + item.badge + '">' + item.type + '</span></td>' +
        '<td class="sku">' + item.sku + '</td>' +
        '<td class="title" title="' + (item.title || '') + '">' + truncate(item.title, 35) + '</td>' +
        '<td>' + item.qty + '</td>' +
        '<td class="fw-bold">' + $(item.cost) + '</td>' +
        '<td><span class="profit ' + profitClass(item.profit) + '">' + (item.profit != null ? $(item.profit) : '—') + '</span></td>' +
      '</tr>'
    ).join('');

    if (limitCount > 50) {
      rowsHtml += '<tr><td colspan="6" style="text-align:center;color:var(--text-muted)">Showing top 50 matches (export to see all)...</td></tr>';
    }

    channelCardsHtml += '<div class="card mb-4" style="margin-bottom:20px; border-left:4px solid ' + cc.color + '">' +
      '<div class="card-header"><span class="card-title" style="color:' + cc.color + '">' + ch + ' — ' + num(limitCount) + ' Issues</span></div>' +
      '<div class="data-table-wrap" style="max-height: 400px; overflow-y: auto;">' +
        '<table class="data-table">' +
          '<thead><tr><th>Type</th><th>SKU</th><th>Title</th><th>Stock</th><th>Cost</th><th>Profit Loss</th></tr></thead>' +
          '<tbody>' + rowsHtml + '</tbody>' +
        '</table>' +
      '</div>' +
    '</div>';
  });

  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>🔍 Pricing Issues & Underpriced Items</h2>
        <p>Fix missing prices and address items losing money, prioritized by stock level.</p>
      </div>

      <div class="table-controls" style="margin-bottom: 24px;">
        <div class="filter-chips">
          <button class="chip ${filter === 'all' ? 'active' : ''}" onclick="setUndefinedFilter('all')">Show All Issues</button>
          <button class="chip ${filter === 'instock' ? 'active' : ''}" onclick="setUndefinedFilter('instock')">Underpriced (In Stock) 🔥</button>
          <button class="chip ${filter === 'outofstock' ? 'active' : ''}" onclick="setUndefinedFilter('outofstock')">Underpriced (Out of Stock)</button>
          <button class="chip ${filter === 'missing' ? 'active' : ''}" onclick="setUndefinedFilter('missing')">Missing Prices</button>
        </div>
      </div>

      ${channelCardsHtml}
    </div>
  `;
}

function setUndefinedFilter(filter) {
  state.undefinedState.filter = filter;
  renderUndefined();
}
// ══════════════════════════════════════════
// BREAK-EVEN
// ══════════════════════════════════════════
async function renderBreakEven() {
  if (!state.breakeven) state.breakeven = await api('break-even');
  const b = state.breakeven;
  if (!b) return showError();

  const main = document.getElementById('main-content');
  const mpNames = [...new Set(b.flatMap(item => Object.keys(item).filter(k => k.endsWith('_break_even')).map(k => k.replace('_break_even', ''))))];

  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>⚖️ Break-Even Analysis</h2>
        <p>Minimum price needed per SKU per channel to break even</p>
      </div>
      <div class="card">
        <div class="data-table-wrap" style="max-height:65vh; overflow-y:auto">
          <table class="data-table">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Wholesaler</th>
                <th>Cost</th>
                ${mpNames.map(mp => `<th>${mp.charAt(0).toUpperCase() + mp.slice(1)}<br><small>Break-Even</small></th>`).join('')}
              </tr>
            </thead>
            <tbody>
              ${b.map(item => `
                <tr>
                  <td class="sku">${item.sku}</td>
                  <td>${item.wholesaler}</td>
                  <td>${$(item.cost)}</td>
                  ${mpNames.map(mp => `<td class="text-warning fw-bold">${$(item[mp + '_break_even'])}</td>`).join('')}
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

// ══════════════════════════════════════════
// ALERTS
// ══════════════════════════════════════════
async function renderAlerts() {
  if (!state.alerts) state.alerts = await api('alerts?days=30');
  const a = state.alerts || [];

  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>🔔 Alerts & Warnings</h2>
        <p>Margin erosion alerts, price changes, and system warnings</p>
      </div>
      ${a.length === 0 ? `
        <div class="empty-state">
          <div class="icon">✅</div>
          <p>No alerts — everything looks healthy!</p>
        </div>
      ` : a.map(alert => `
        <div class="alert-item">
          <div class="alert-icon">${alert.severity === 'warning' ? '⚠️' : '🔴'}</div>
          <div class="alert-content">
            <div class="alert-message">${alert.message}</div>
            <div class="alert-meta">${alert.date} · ${alert.alert_type} · ${alert.channel || 'System'}</div>
          </div>
        </div>
      `).join('')}
    </div>
  `;
}

// ══════════════════════════════════════════
// EXPORT CENTER
// ══════════════════════════════════════════
function renderExport() {
  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="page">
      <div class="page-header">
        <h2>📥 Export Center</h2>
        <p>Download data locally generated from the embedded snapshot without hitting the API</p>
      </div>
      <div class="export-grid">
        <div class="export-card" onclick="downloadExport('full_snapshot')">
          <div class="export-icon">📊</div>
          <h4>Full Profit Matrix</h4>
          <p>All SKUs with per-channel profit and stock quantity</p>
        </div>
        <div class="export-card" onclick="downloadExport('issues')">
          <div class="export-icon">🔍</div>
          <h4>Pricing Issues List</h4>
          <p>Underpriced and unpriced SKUs across all channels</p>
        </div>
        <div class="export-card" onclick="downloadExport('orders')">
          <div class="export-icon">📋</div>
          <h4>Order History</h4>
          <p>Every logged order with estimated and actual true profit</p>
        </div>
      </div>
    </div>
  `;
}

function downloadExport(type) {
  let headers = [];
  let rows = [];
  let filename = `export_${type}_${new Date().toISOString().split('T')[0]}.csv`;

  if (type === 'full_snapshot') {
      const allSkus = state.allSkus || [];
      if (!allSkus.length) return alert("Data not loaded, please visit a page that loads SKU data first.");
      headers = Object.keys(allSkus[0]);
      rows = allSkus.map(row => headers.map(h => JSON.stringify(row[h] ?? '')).join(','));
  } else if (type === 'orders') {
      const allOrders = state.allOrders || [];
      if (!allOrders.length) return alert("Data not loaded, please visit the Order History tab first.");
      headers = ['order_id', 'date', 'channel', 'item_count', 'item_skus', 'revenue', 'order_cost', 'actual_profit', 'analyzer_calculated', 'shipping_per_item', 'shipping_flat'];
      rows = allOrders.map(row => headers.map(h => JSON.stringify(row[h] ?? '')).join(','));
  } else if (type === 'issues') {
      const allSkus = state.allSkus || [];
      const channels = [...new Set(Object.keys(allSkus[0] || {}).filter(k => k.endsWith('_status')).map(k => k.replace('_status', '')))];
      headers = ['channel', 'issue_type', 'sku', 'title', 'qty', 'cost', 'profit'];
      allSkus.forEach(row => {
          channels.forEach(ch => {
              const st = row[ch + '_status'];
              if (st && st.includes('Underpriced') || st === 'Undefined') {
                  const issueType = st;
                  const item = [ch, issueType, row.sku, row.title, row[ch + '_qty'] || 0, row.actual_cost, row[ch + '_profit']];
                  rows.push(item.map(v => JSON.stringify(v ?? '')).join(','));
              }
          });
      });
  }

  const csvContent = [headers.join(','), ...rows].join('\n');
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.setAttribute("href", url);
  link.setAttribute("download", filename);
  link.style.visibility = 'hidden';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

// ══════════════════════════════════════════
// UTILITIES
// ══════════════════════════════════════════
function showError() {
  const main = document.getElementById('main-content');
  main.innerHTML = `
    <div class="empty-state">
      <div class="icon">⚠️</div>
      <p>Failed to load data. Check the server connection.</p>
      <button class="btn btn-primary mt-4" onclick="renderPage()">Retry</button>
    </div>
  `;
}

async function refreshData() {
  const main = document.getElementById('main-content');
  main.innerHTML = '<div class="loading-overlay"><div class="spinner"></div><div class="loading-text">Refreshing pipeline...</div></div>';
  await fetch('/api/refresh', { method: 'POST' });
  // Clear cached data
  state.summary = null;
  state.skuData = null;
  state.performers = null;
  state.channelComparison = null;
  state.orders = null;
  state.validation = null;
  state.breakeven = null;
  state.undefinedPriority = null;
  state.alerts = null;
  renderPage();
}

// ── Init ──
renderPage();
