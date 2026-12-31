const chartColor = '#50e3c2';

async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error('Request failed');
  return r.json();
}

function showValue(key, value) {
  const el = document.querySelector(`[data-stat="${key}"]`);
  if (el) el.textContent = value === null || value === undefined ? '—' : value;
}

async function loadDashboardStats() {
  try {
    const data = await getJSON('/api/dashboard/stats');
    Object.entries(data).forEach(([key, value]) => {
      let display = value;
      if (key === 'average_reward' || key === 'average_localization_confidence') {
        const num = Number(value || 0);
        display = (num * (key === 'average_localization_confidence' ? 100 : 10)).toFixed(1) + '%';
        if (num === 0) display = '0%';
      }
      showValue(key, display);
    });

    const banner = document.getElementById('cleanBanner');
    if (banner) {
      if (data.episodes > 0 && data.clean_scans === data.episodes) {
        banner.classList.remove('d-none');
      } else {
        banner.classList.add('d-none');
      }
    }
  } catch (e) {
    console.warn(e);
  }
}

function chartDefaults() {
  return {
    responsive: true,
    plugins: {
      legend: {
        labels: {
          color: '#8ca4b2',
          font: { family: 'DM Sans' }
        }
      }
    },
    scales: {
      x: {
        ticks: { color: '#8ca4b2' },
        grid: { color: 'rgba(174,213,228,.08)' }
      },
      y: {
        ticks: { color: '#8ca4b2' },
        grid: { color: 'rgba(174,213,228,.08)' }
      }
    }
  };
}

async function renderRewardChart() {
  const data = await getJSON('/api/dashboard/rewards');
  const emptyEl = document.getElementById('rewardEmpty');
  if (!data || !data.length) {
    if (emptyEl) emptyEl.classList.remove('d-none');
    return;
  }
  if (emptyEl) emptyEl.classList.add('d-none');

  new Chart(document.getElementById('rewardChart'), {
    type: 'line',
    data: {
      labels: data.map(x => '#' + x.id + (x.is_clean_scan ? ' (clean)' : '')),
      datasets: [{
        label: 'Reward signal',
        data: data.map(x => x.reward !== undefined && x.reward !== null ? x.reward : 0),
        borderColor: chartColor,
        backgroundColor: 'rgba(80,227,194,.12)',
        fill: true,
        tension: 0.35,
        pointRadius: 4,
        pointHoverRadius: 6
      }]
    },
    options: chartDefaults()
  });
}

async function renderTestChart() {
  const d = await getJSON('/api/dashboard/tests');
  new Chart(document.getElementById('testChart'), {
    type: 'doughnut',
    data: {
      labels: ['Passed', 'Failed', 'Timeout'],
      datasets: [{
        data: [d.passed, d.failed, d.timeout],
        backgroundColor: ['#50e3c2', '#ff6b7c', '#ffb45b'],
        borderWidth: 0
      }]
    },
    options: {
      responsive: true,
      plugins: {
        legend: {
          position: 'bottom',
          labels: { color: '#8ca4b2' }
        }
      }
    }
  });
}

async function renderRankLists() {
  const [strategies, prompts] = await Promise.all([
    getJSON('/api/dashboard/strategies'),
    getJSON('/api/dashboard/prompts')
  ]);
  for (const [id, items] of [['strategyList', strategies], ['promptList', prompts]]) {
    const target = document.getElementById(id);
    if (!target) continue;
    target.innerHTML = items
      .sort((a, b) => b.usage - a.usage)
      .slice(0, 6)
      .map(item => `
        <div class="rank-row">
          <div>
            <div class="rank-name">${item.name}</div>
            <div class="rank-meta">${item.usage} selections</div>
          </div>
          <div class="rank-value">${Number(item.average_reward || 0).toFixed(2)}</div>
        </div>
      `).join('');
  }
}

async function renderLocalizationTelemetry() {
  try {
    const loc = await getJSON('/api/dashboard/localization');
    const emptyEl = document.getElementById('localizationEmpty');
    const tableEl = document.getElementById('localizationTable');
    const bodyEl = document.getElementById('localizationBody');
    if (!loc || !loc.length) {
      if (emptyEl) emptyEl.classList.remove('d-none');
      if (tableEl) tableEl.classList.add('d-none');
    } else {
      if (emptyEl) emptyEl.classList.add('d-none');
      if (tableEl) tableEl.classList.remove('d-none');
      if (bodyEl) {
        bodyEl.innerHTML = loc.map(item => `
          <tr>
            <td>#${item.rank}</td>
            <td><code>${item.file}</code></td>
            <td><strong>${Number(item.score || 0).toFixed(3)}</strong></td>
          </tr>
        `).join('');
      }
    }
  } catch (e) {
    console.warn(e);
  }
}

loadDashboardStats();
renderRewardChart().catch(console.warn);
renderTestChart().catch(console.warn);
renderRankLists().catch(console.warn);
renderLocalizationTelemetry().catch(console.warn);
